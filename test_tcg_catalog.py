import unittest

import tcg_catalog


class MultiGameCatalogTests(unittest.TestCase):
    def test_only_into_the_inkdark_collector_display_is_accepted(self):
        title = "Disney Lorcana: Into the Inkdark Collector Booster Display with 12 Collector Booster Packs"
        self.assertTrue(tcg_catalog.candidate_allowed(title))
        self.assertFalse(tcg_catalog.candidate_allowed(
            "Disney Lorcana: Into the Inkdark Collector Booster Pack"
        ))
        self.assertFalse(tcg_catalog.candidate_allowed(
            "Disney Lorcana: Into the Inkdark Booster Display"
        ))
        self.assertTrue(tcg_catalog.candidate_allowed(
            "Disney Lorcana: Into the Inkdark Collector Booster Display (German)"
        ))  # Lorcana language check was intentionally removed.

    def test_one_piece_peb01_english_pack_display_and_case(self):
        accepted = (
            "One Piece Card Game PEB-01 Premium Extra Booster Pack (EN)",
            "One Piece Card Game PEB-01 Premium Extra Booster Display 12 Packs English",
            "One Piece Card Game PEB-01 Premium Extra Booster Sealed Case (EN)",
        )
        for title in accepted:
            with self.subTest(title=title):
                self.assertTrue(tcg_catalog.candidate_allowed(title))
        self.assertFalse(tcg_catalog.candidate_allowed(
            "One Piece Card Game PEB-01 Premium Extra Booster Display (Japanese)"
        ))
        self.assertFalse(tcg_catalog.candidate_allowed(
            "One Piece Card Game OP-17 Booster Display (EN)"
        ))
        self.assertTrue(tcg_catalog.candidate_allowed(
            "Premium Extra Booster PEB-01 Booster Display (EN)",
            "https://shop.example/products/premium-extra-booster-peb-01-display"
        ))

    def test_enrichment_assigns_separate_game_catalogs(self):
        products = {
            "https://shop.example/products/lorcana": {
                "shop": "Shop", "shop_id": "shop",
                "title": "Disney Lorcana Into the Inkdark Collector Booster Display (12 Packs)",
                "url": "https://shop.example/products/lorcana",
                "state": "PREORDER", "available": True, "price": "149.99", "currency": "EUR",
            },
            "https://shop.example/products/one-piece-peb-01": {
                "shop": "Shop", "shop_id": "shop",
                "title": "One Piece Card Game PEB-01 Premium Extra Booster Display 12 Packs (EN)",
                "url": "https://shop.example/products/one-piece-peb-01",
                "state": "IN_STOCK", "available": True, "price": "119.99", "currency": "EUR",
            },
        }
        enriched, rejected = tcg_catalog.enrich_status({"products": products, "shops": {"shop": {"ok": True}}})
        self.assertEqual(rejected, [])
        self.assertEqual(set(item["franchise"] for item in enriched["products"].values()), {"LORCANA", "ONE_PIECE"})
        self.assertEqual(len(enriched["catalog"]), 2)
        self.assertEqual(enriched["catalog_meta"]["franchise_counts"], {"LORCANA": 1, "ONE_PIECE": 1})


if __name__ == "__main__":
    unittest.main()
