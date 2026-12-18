import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from bs4 import BeautifulSoup
import monitor
import product_catalog as catalog


def page(title, body='', state=None, price='199.99'):
    schema = '' if state is None else '<script type="application/ld+json">' + json.dumps({
        '@type': 'Product', 'name': title,
        'offers': {'@type': 'Offer', 'availability': 'https://schema.org/' + state,
                   'price': price, 'priceCurrency': 'EUR'}}) + '</script>'
    return BeautifulSoup(f'<section id="ProductInfo-main"><h1>{title}</h1>{body}</section>{schema}', 'html.parser')


class ProductAccuracyTests(unittest.TestCase):
    def test_tiny_price_movements_do_not_trigger_alerts(self):
        self.assertFalse(monitor._material_price_change("100.00", "100.25"))
        self.assertFalse(monitor._material_price_change("100.00", "100.49"))

    def test_material_price_movements_trigger_alerts(self):
        self.assertTrue(monitor._material_price_change("100.00", "101.00"))
        self.assertTrue(monitor._material_price_change("20.00", "19.40"))
        self.assertTrue(monitor._material_price_change("0.50", "1.00"))

    def test_preorder_label_overrides_generic_instock_schema(self):
        title = 'Pokemon 30th UPC English | Pre-order'
        soup = page(title, '<button name="add">Add to cart</button>', 'InStock')
        self.assertEqual(monitor._availability(soup, title, ''), 'PREORDER')

    def test_sold_out_preorder_remains_unavailable(self):
        title = 'Pokemon 30th UPC English | Pre-order'
        for state in ('OutOfStock', 'InStock'):
            soup = page(title, '<button name="add" disabled>Sold out</button>', state)
            self.assertEqual(monitor._availability(soup, title, ''), 'OUT_OF_STOCK')

    def test_preorder_in_description_and_enabled_button(self):
        title = 'Pokemon 30th UPC English'
        soup = page(title, '<p>PRE-ORDER: ships on release day.</p><button name="add">Add to cart</button>', 'InStock')
        self.assertEqual(monitor._availability(soup, title, ''), 'PREORDER')

    def test_unrelated_faq_does_not_change_product_status(self):
        title = 'Pokemon 30th ETB English'
        soup = page(title, '<p>Ausverkauft</p>')
        soup.append(BeautifulSoup('<footer>Vorbestellung startet bald. Add to cart</footer>', 'html.parser'))
        self.assertEqual(monitor._availability(soup, title, soup.get_text()), 'OUT_OF_STOCK')

    def test_notify_only_is_not_a_preorder(self):
        title = 'Pokemon 30th UPC English'
        soup = page(title, '<p>Laat het me weten wanneer het beschikbaar is</p><button>Meld me aan</button>')
        self.assertEqual(monitor._availability(soup, title, 'Pre-order'), 'OUT_OF_STOCK')

    def test_no_buy_signal_is_unknown_even_with_preorder_title(self):
        title = 'Pokemon 30th UPC English Pre-order'
        self.assertEqual(monitor._availability(page(title), title, ''), 'UNKNOWN')

    def test_cookie_heading_does_not_replace_product_title(self):
        soup = BeautifulSoup('<h1>So nice you’re here!</h1><h1>Pokemon 30th UPC Night English</h1>', 'html.parser')
        self.assertEqual(monitor._page_title(soup), 'Pokemon 30th UPC Night English')

    def test_full_schema_name_beats_truncated_social_title(self):
        title = 'Pokemon 30th UPC Umbreon English + Booster Bundle'
        soup = page(title, state='InStock')
        soup.h1.decompose()
        soup.append(BeautifulSoup('<meta property="og:title" content="Pokemon 30th UPC">', 'html.parser'))
        self.assertEqual(monitor._page_title(soup), title)

    def test_recommendation_offer_is_not_main_product_offer(self):
        title = 'Pokemon 30th UPC Night English'
        soup = page(title, state='OutOfStock', price='499.99')
        recommendation = {'@type': 'Product', 'name': 'Other product', 'offers': {
            '@type': 'Offer', 'availability': 'https://schema.org/InStock', 'price': '9.99', 'priceCurrency': 'EUR'}}
        soup.insert(0, BeautifulSoup('<script type="application/ld+json">'+json.dumps(recommendation)+'</script>', 'html.parser'))
        self.assertEqual(monitor._schema_availability(soup), 'OUT_OF_STOCK')
        self.assertEqual(monitor._extract_price(soup, str(soup), soup.get_text(), title), ('499.99', 'EUR'))

    def test_announced_unpriced_product_does_not_use_recommendation_price(self):
        title = 'Pokemon 30th UPC English'
        soup = page(title, '<p>Verkauf startet bald</p><p>Ausverkauft</p>')
        soup.append(BeautifulSoup('<div class="related"><span class="price">249,99 €</span></div>', 'html.parser'))
        primary = monitor._primary_product_context(soup, title)
        self.assertEqual(monitor._availability(soup, title, soup.get_text()), 'COMING_SOON')
        self.assertEqual(monitor._extract_price(soup, str(soup), soup.get_text(), primary)[0], '')

    def test_explicit_product_language_overrides_inferred_english(self):
        self.assertFalse(catalog.candidate_allowed('Pokemon 30 Jahre Top Trainer Box', page_text='Sprache: deutsch'))
        self.assertTrue(catalog.candidate_allowed('Pokemon 30th ETB English', page_text='Sprache: Englisch'))

    def test_sealed_scope_excludes_live_breaks_and_mixed_upc_bundles(self):
        self.assertFalse(catalog.candidate_allowed('Live break - Pokemon 30th ETB English'))
        self.assertFalse(catalog.candidate_allowed('Bundle Pokemon 30th UPC Umbreon + Booster Bundle ENG'))
        self.assertTrue(catalog.candidate_allowed('Pokemon 30th UPC Day & Night Set of 2 English'))

    def test_case_quantity_and_currency_survive_catalog_build(self):
        product = {'title': 'Pokemon 30th ETB Case English', 'url': 'https://example.test/a',
                   'shop_id': 'a', 'pack_quantity': 10, 'currency': 'CHF', 'price': '1700', 'state': 'IN_STOCK'}
        status, _ = catalog.enrich_status({'products': {product['url']: product}, 'shops': {}})
        self.assertEqual(status['products'][product['url']]['pack_quantity'], 10)
        listing = next(iter(status['catalog'].values()))['listings'][0]
        self.assertEqual((listing['pack_quantity'], listing['currency']), (10, 'CHF'))

    def test_set_of_two_is_not_a_single_box(self):
        self.assertEqual(catalog.detect_packaging('Pokemon 30th UPC English (set of 2)'), ('MULTIPACK', 2))

    def test_stale_offer_does_not_make_catalog_currently_available(self):
        self.assertEqual(catalog._aggregate_state([{'state': 'IN_STOCK', 'stale': True}]), 'UNKNOWN')

    def test_variant_case_keeps_own_price_stock_and_quantity(self):
        title = 'Pokemon 30th ETB English'
        offers = [
            {'@type': 'Offer', 'url': 'https://example.test/a?variant=1', 'price': 100, 'priceCurrency': 'EUR', 'availability': 'https://schema.org/OutOfStock'},
            {'@type': 'Offer', 'url': 'https://example.test/a?variant=2', 'price': 900, 'priceCurrency': 'EUR', 'availability': 'https://schema.org/InStock'},
        ]
        soup = page(title)
        soup.append(BeautifulSoup('<script type="application/ld+json">'+json.dumps({'@type': 'Product','name': title,'offers': offers})+'</script>', 'html.parser'))
        soup.append(BeautifulSoup('<select name="id"><option value="1">1 ETB</option><option value="2">Factory Sealed Case of 10 ETBs</option></select>', 'html.parser'))
        product = catalog.enrich_product({'title':title,'url':'https://example.test/a','state':'OUT_OF_STOCK','price':'100','currency':'EUR'})
        expanded = monitor._expand_offer_variants(soup, product, title)
        case = expanded['_variants'][0]
        self.assertEqual((case['price'],case['state'],case['pack_quantity'],case['packaging']), ('900.00','IN_STOCK',10,'CASE'))
        self.assertEqual(case['url'], 'https://example.test/a?variant=2')
        self.assertEqual(expanded['state'], 'OUT_OF_STOCK')

    def test_multi_pack_quantity_from_offer_label(self):
        self.assertEqual(catalog.detect_packaging('Pokemon 30th UPC English · 2 x UPC'), ('MULTIPACK', 2))
        self.assertEqual(catalog.detect_packaging('Pokemon 30th ETB English · 2 x Pokémon 30TH Celebration Elite Trainer Box ENG'), ('MULTIPACK', 2))
        self.assertEqual(catalog.detect_packaging('Pokemon 30th ETB English · Factory Sealed Case of 10 Elite Trainer Boxes'), ('CASE', 10))
        self.assertEqual(catalog.detect_packaging('Pokemon 30th UPC English · Set (1 X Day + 1 X Night)'), ('MULTIPACK', 2))

    def test_failed_parent_read_preserves_all_variant_listings(self):
        old = {url: {'shop_id':'a','url':url} for url in ('https://example.test/a','https://example.test/a?variant=2')}
        status = {'ok':False,'discovery_ok':True,'failed_product_urls':['https://example.test/a']}
        merged = monitor.merge_shop_products('a',old,{},status)
        self.assertEqual(set(merged),set(old))
        self.assertTrue(all(x['stale'] for x in merged.values()))

    def test_explicit_german_listing_does_not_trigger_a_detail_request(self):
        shop = {'id':'a','name':'A','base':'https://example.test'}
        with patch.object(monitor, 'discover', return_value=({'https://example.test/de-etb':'Pokemon 30th ETB Deutsch'},200,1,shop['base'])), patch.object(monitor, 'inspect_product') as inspect:
            products, status = monitor.process_shop(shop,{},[])
        inspect.assert_not_called()
        self.assertTrue(status['ok'])
        self.assertEqual(products,{})


class RemoteStateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with patch.dict(os.environ, {'MONITOR_SYNC_SECRET': 'test-only', 'CONTROL_CENTER_URL': 'https://cardscope-monitor.test'}):
            import cardscope_monitor
        cls.wrapper = cardscope_monitor

    def test_invalid_remote_snapshot_stops_run(self):
        with patch.object(self.wrapper.requests, 'get') as request:
            request.return_value.json.return_value = {'ok': True, 'status': None}
            with self.assertRaises(RuntimeError):
                self.wrapper.load_remote_state()

    def test_http_code_in_product_url_is_not_a_block(self):
        with tempfile.TemporaryDirectory() as directory:
            previous = os.getcwd()
            try:
                os.chdir(directory)
                Path('status.json').write_text(json.dumps({'shops': {'saturn': {'ok': False,
                    'last_error': '404 Client Error: https://shop.test/product/403'}}}))
                Path('monitor_health.json').write_text('{}')
                self.wrapper.classify_known_external_blocks()
                health = json.loads(Path('monitor_health.json').read_text())
                self.assertEqual((health['blocked_shops'], health['failed_shops']), (0, 1))
            finally:
                os.chdir(previous)


if __name__ == '__main__':
    unittest.main()
