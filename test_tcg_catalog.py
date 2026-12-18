import unittest
import tcg_catalog


class MultiGameCatalogTests(unittest.TestCase):
    def test_lorcana_collector_boosters_only(self):
        accepted = (
            "Disney Lorcana – Into the Inkdark Collector Booster Display English",
            "Disney Lorcana – Into the Inkdark Collector Booster Pack English",
        )
        for title in accepted:
            with self.subTest(title=title):
                self.assertTrue(tcg_catalog.candidate_allowed(title))
        rejected = (
            "Disney Lorcana – Into the Inkdark Booster Display (24 Booster) English",
            "Disney Lorcana – Into the Inkdark Booster Pack English",
            "Disney Lorcana – Into the Inkdark Illumineer's Trove English",
            "Disney Lorcana – Into the Inkdark Prerelease Kit English",
            "Disney Lorcana – In die Dunkeltinte Collector Booster Display Deutsch",
            "Disney Lorcana – Into the Inkdark Collector Booster Playmat English",
        )
        for title in rejected:
            with self.subTest(title=title):
                self.assertFalse(tcg_catalog.candidate_allowed(title))

    def test_lorcana_product_types_are_not_merged(self):
        titles = (
            "Disney Lorcana Into the Inkdark Collector Booster Display English",
            "Disney Lorcana Into the Inkdark Collector Booster Pack English",
        )
        identities = [tcg_catalog.canonical_identity({"title": title}) for title in titles]
        self.assertEqual(len({item["canonical_id"] for item in identities}), 2)

    def test_lorcana_packaging_quantities(self):
        display = tcg_catalog.enrich_product({
            "title": "Disney Lorcana Into the Inkdark Collector Booster Display English"
        })
        pack = tcg_catalog.enrich_product({
            "title": "Disney Lorcana Into the Inkdark Collector Booster Pack English"
        })
        self.assertEqual((display["packaging"], display["pack_quantity"]), ("DISPLAY", 12))
        self.assertEqual((pack["packaging"], pack["pack_quantity"]), ("SINGLE", 1))
        self.assertIsNone(tcg_catalog.enrich_product({
            "title": "Disney Lorcana Into the Inkdark Booster Display English"
        }))

    def test_one_piece_peb01_english_products(self):
        accepted = (
            "One Piece Card Game – Premium Extra Booster PEB-01 Booster Display (12 Booster) (EN)",
            "One Piece Card Game PEB-01 Premium Extra Booster Pack (EN)",
            "Premium Extra Booster PEB-01 Booster Display (EN)",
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

    def test_enrichment_keeps_games_separate(self):
        products = {
            "https://shop.example/lorcana": {
                "shop": "Shop", "shop_id": "shop",
                "title": "Disney Lorcana Into the Inkdark Collector Booster Display English",
                "url": "https://shop.example/lorcana", "state": "PREORDER",
                "available": True, "price": "149.99", "currency": "EUR",
            },
            "https://shop.example/one-piece": {
                "shop": "Shop", "shop_id": "shop",
                "title": "One Piece Card Game PEB-01 Premium Extra Booster Display 12 Packs (EN)",
                "url": "https://shop.example/one-piece", "state": "IN_STOCK",
                "available": True, "price": "119.99", "currency": "EUR",
            },
        }
        enriched, rejected = tcg_catalog.enrich_status({"products": products, "shops": {"shop": {"ok": True}}})
        self.assertEqual(rejected, [])
        self.assertEqual({p["franchise"] for p in enriched["products"].values()}, {"LORCANA", "ONE_PIECE"})
        self.assertEqual(len(enriched["catalog"]), 2)


if __name__ == "__main__":
    unittest.main()
