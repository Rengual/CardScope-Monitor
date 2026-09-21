import os
import subprocess
import sys
import unittest

os.environ.setdefault("NTFY_TOPIC", "structure-test")

from bs4 import BeautifulSoup

import monitor as runner
import monitor_engine as engine
import retailer_catalog


class MonitorStructureTests(unittest.TestCase):
    def test_active_shop_ids_are_unique_and_retired_are_absent(self):
        ids = [shop["id"] for shop in runner.monitor.SHOPS]
        self.assertEqual(len(ids), 149)
        self.assertEqual(len(ids), len(set(ids)))
        self.assertTrue(set(ids).isdisjoint(retailer_catalog.RETIRED_SHOP_IDS))

    def test_retailer_catalog_is_single_active_source(self):
        self.assertTrue({shop["id"] for shop in retailer_catalog.CORE_SHOPS}.isdisjoint(retailer_catalog.RETIRED_SHOP_IDS))
        self.assertTrue({shop["id"] for shop in retailer_catalog.ALL_PROSPECTS}.isdisjoint(retailer_catalog.RETIRED_SHOP_IDS))
        self.assertTrue(set(retailer_catalog.DIRECT_SEEDS).isdisjoint(retailer_catalog.RETIRED_SHOP_IDS))

    def test_shopify_tracking_parameters_collapse_to_one_identity(self):
        plain = "https://www.mentastore.com/de/products/pokemon-30th-celebration-elite-trainer-box-eng"
        tracked = plain + "?_pos=1&_sid=abc123&_ss=r&variant=999"
        self.assertEqual(runner._canonical_product_url(plain), runner._canonical_product_url(tracked))

    def test_shopify_collection_path_collapses_in_runner(self):
        direct = "https://shop.example/de/products/pokemon-30th-etb"
        collection = "https://shop.example/de/collections/preorders/products/pokemon-30th-etb?_sid=x"
        self.assertEqual(runner._canonical_product_url(direct), runner._canonical_product_url(collection))

    def test_preorder_stays_preorder_when_shopify_variant_is_available(self):
        original_fetch = engine.monitor.fetch

        class Response:
            def json(self):
                return {
                    "title": "Pokemon 30th Celebration Ultra-Premium Collection Preorder English",
                    "options": [],
                    "variants": [{"title": "Default Title", "available": True, "price": "24999"}],
                }

        try:
            engine.monitor.fetch = lambda *args, **kwargs: Response()
            soup = BeautifulSoup(
                "<main><h1>Pokemon 30th Celebration Ultra-Premium Collection Preorder English</h1>"
                "<button>Add to cart</button></main>",
                "html.parser",
            )
            state, _, _ = engine.monitor.shopify_variant_state(
                "https://shop.example/products/pokemon-30th-upc",
                "",
                soup,
                {"id": "example", "name": "Example", "assume_english": True},
            )
            self.assertEqual(state, "PREORDER")
        finally:
            engine.monitor.fetch = original_fetch

    def test_targeted_retailer_optimizations_are_configured(self):
        shops = {shop["id"]: shop for shop in runner.monitor.SHOPS}
        self.assertTrue(shops["saturn"].get("listing_only"))
        for shop_id in ("cardcorner", "bazaarofmagic", "lichcards", "danihagebeuk", "kingcards"):
            self.assertTrue(shops[shop_id].get("target_link_filter"), shop_id)

    def test_allow_empty_unreachable_is_not_probed_twice(self):
        original_fetch = engine.monitor.fetch
        calls = []

        def failing_fetch(url, *args, **kwargs):
            calls.append(url)
            raise RuntimeError("offline")

        shop = {
            "id": "empty-test",
            "name": "Empty Test",
            "base": "https://empty.example",
            "discovery": "/search?q=30th",
            "allow_empty": True,
            "reader_fallback": False,
        }
        try:
            engine.monitor.fetch = failing_fetch
            with self.assertRaises(RuntimeError):
                engine.monitor.discover_product_links(shop, known_product_urls=[])
            self.assertEqual(calls, ["https://empty.example/search?q=30th"])
        finally:
            engine.monitor.fetch = original_fetch

    def test_engine_import_does_not_require_ntfy_secret(self):
        env = os.environ.copy()
        env.pop("NTFY_TOPIC", None)
        result = subprocess.run(
            [sys.executable, "-c", "import monitor_engine; print('ok')"],
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("ok", result.stdout)


if __name__ == "__main__":
    unittest.main()
