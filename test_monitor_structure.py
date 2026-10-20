import os
import unittest
from unittest.mock import patch

import requests

os.environ.setdefault("NTFY_TOPIC", "structure-test")

import monitor
import retailer_catalog


class BaselineMonitorTests(unittest.TestCase):
    def test_partial_product_failure_keeps_old_listing_and_successful_update(self):
        shop = {"id": "example", "name": "Example", "base": "https://example.test"}
        good, failed, removed = [f"https://example.test/{name}" for name in ("good", "failed", "removed")]
        old = {url: {"shop_id": "example", "url": url, "price": "100", "last_checked": 10}
               for url in (good, failed, removed)}
        updated = dict(old[good], price="120", last_checked=20)
        with patch.object(monitor, "discover", return_value=({good: "", failed: "", removed: ""}, 200, 1, shop["base"])), \
             patch.object(monitor, "inspect_product", side_effect=[(updated, 1), requests.Timeout("timed out"), (None, 1)]):
            products, status = monitor.process_shop(shop, {"last_success": 10}, list(old))
        self.assertFalse(status["ok"])
        self.assertEqual(status["failures"], 1)
        self.assertEqual(status["last_success"], 10)
        merged = monitor.merge_shop_products("example", old, products, status)
        self.assertEqual(merged[good]["price"], "120")
        self.assertEqual(merged[failed]["last_checked"], 10)
        self.assertTrue(merged[failed]["stale"])
        self.assertNotIn(removed, merged)
        self.assertEqual(status["product_count"], 2)
        self.assertNotIn("stale", old[failed])

    def test_all_product_reads_failing_is_not_a_successful_empty_shop(self):
        shop = {"id": "example", "name": "Example", "base": "https://example.test"}
        url = "https://example.test/product"
        with patch.object(monitor, "discover", return_value=({url: ""}, 200, 1, shop["base"])), \
             patch.object(monitor, "inspect_product", side_effect=requests.Timeout("timeout")):
            products, status = monitor.process_shop(shop, {"failures": 2}, [])
        self.assertFalse(status["ok"])
        self.assertEqual(status["failures"], 3)
        self.assertEqual(status["failed_product_urls"], [url])
        self.assertEqual(products, {})

    def test_discovery_failure_preserves_previous_products_and_last_success(self):
        shop = {"id": "example", "name": "Example", "base": "https://example.test"}
        old = {"https://example.test/a": {"shop_id": "example", "last_checked": 10}}
        with patch.object(monitor, "discover", side_effect=requests.Timeout("timeout")):
            products, status = monitor.process_shop(shop, {"last_success": 9}, list(old))
        merged = monitor.merge_shop_products("example", old, products, status)
        self.assertEqual(status["last_success"], 9)
        self.assertEqual(merged["https://example.test/a"]["last_checked"], 10)
        self.assertTrue(merged["https://example.test/a"]["stale"])

    def test_successful_empty_discovery_is_valid_and_recovery_clears_staleness(self):
        shop = {"id": "example", "name": "Example", "base": "https://example.test"}
        with patch.object(monitor, "discover", return_value=({}, 200, 1, shop["base"])):
            products, status = monitor.process_shop(shop, {"failures": 4}, [])
        self.assertTrue(status["ok"])
        self.assertEqual(status["failures"], 0)
        url = "https://example.test/a"
        merged = monitor.merge_shop_products("example", {url: {"shop_id": "example", "stale": True}},
                                             {url: {"shop_id": "example", "last_checked": 20}}, status)
        self.assertNotIn("stale", merged[url])

    def test_all_active_configured_shops_are_in_one_run(self):
        configured = {s["id"] for s in retailer_catalog.CORE_SHOPS} | {s["id"] for s in retailer_catalog.ALL_PROSPECTS}
        expected = configured - monitor.INACTIVE_SHOP_IDS
        actual = {s["id"] for s in monitor.SHOPS}
        self.assertEqual(actual, expected)
        self.assertEqual(len(actual), len(monitor.SHOPS))

    def test_no_fallback_or_worker_configuration_survives(self):
        forbidden = {"fallback_discoveries", "fallback_product_urls", "reader_fallback", "max_workers", "prospect_discoveries"}
        for shop in monitor.SHOPS:
            self.assertTrue(forbidden.isdisjoint(shop), shop["id"])

    def test_european_chain_shops_are_registered_once(self):
        chain_ids = {
            "smythstoys_nl", "bol_nl", "dreamland_be", "intertoys_nl",
            "kingjouet_fr", "foetex_dk", "bilka_dk", "br_dk",
            "prisma_fi", "verkkokauppa_fi", "webhallen_se", "outland_no",
        }
        ids = [shop["id"] for shop in monitor.SHOPS]
        self.assertEqual(chain_ids.intersection(ids), chain_ids)
        self.assertEqual(len(ids), len(set(ids)))
        self.assertIn("smythstoys", ids)  # retain original DE site
        self.assertEqual(next(s for s in monitor.SHOPS if s["id"] == "bol_nl")["require_seller"], "bol")

    def test_direct_product_seeds_keep_same_shop_domain(self):
        from urllib.parse import urljoin, urlparse
        for shop in monitor.SHOPS:
            for seed in shop.get("product_urls", ()):
                self.assertEqual(urlparse(urljoin(shop["base"], seed)).netloc, urlparse(shop["base"]).netloc)

    def test_bol_only_first_party_buybox(self):
        from bs4 import BeautifulSoup
        shop = {"require_seller": "bol"}
        own = BeautifulSoup('<div id="product-buy-block">Verkoop door bol</div>', 'html.parser')
        third_party = BeautifulSoup('<div id="product-buy-block">Verkoop door Andere Winkel</div>', 'html.parser')
        # No seller verification is safer than accepting a marketplace listing.
        self.assertFalse(monitor._seller_allowed(shop, third_party))
        self.assertFalse(monitor._seller_allowed(shop, BeautifulSoup('<h1>30th ETB</h1>', 'html.parser')))
        # An explicitly identified bol seller in structured product data is valid.
        own_json = BeautifulSoup('<script type="application/ld+json">'
                                 '{"@type":"Product","name":"Pokemon 30th ETB","offers":'
                                 '{"@type":"Offer","seller":{"@type":"Organization","name":"bol.com"}}}'
                                 '</script>', 'html.parser')
        self.assertTrue(monitor._seller_allowed(shop, own_json))

    def test_nordic_currencies(self):
        for code in ("DKK", "SEK", "NOK"):
            self.assertEqual(monitor._normalize_currency(code), code)

    def test_target_filter_accepts_only_etb_upc_families(self):
        self.assertTrue(monitor._looks_target("Pokemon 30th Elite Trainer Box"))
        self.assertTrue(monitor._looks_target("Pokemon 30th Ultra Premium Collection"))
        self.assertFalse(monitor._looks_target("Pokemon 30th Booster Bundle"))

    def test_30th_filter(self):
        self.assertTrue(monitor._looks_30th("Pokemon 30th Celebration ETB"))
        self.assertFalse(monitor._looks_30th("Pokemon Journey Together ETB"))

    def test_notification_price_labels_keep_real_currency(self):
        self.assertEqual(monitor._price_label({"currency": "EUR"}, "199.99"), "199.99 EUR")
        self.assertEqual(monitor._price_label({"currency": "CHF"}, "199.99"), "199.99 CHF")
        self.assertEqual(monitor._price_label({"currency": "PLN"}, "799.00"), "799.00 PLN")
        self.assertEqual(monitor._price_label({"currency": "USD"}, "249.99"), "249.99 USD")


if __name__ == "__main__":
    unittest.main()
