import unittest

import product_catalog as catalog


class ProductCatalogTests(unittest.TestCase):
    def test_etb_synonyms_share_identity(self):
        a = catalog.canonical_identity(
            "Pokémon TCG 30th Anniversary Elite Trainer Box English",
            "https://shop.example/products/pokemon-30th-etb-english",
        )
        b = catalog.canonical_identity(
            "Pokemon 30th Anniversary ETB - Preorder (EN)",
            "https://other.example/products/30th-anniversary-etb-en",
        )
        self.assertEqual(a["canonical_id"], b["canonical_id"])
        self.assertEqual(a["product_type"], "ELITE_TRAINER_BOX")
        self.assertEqual(a["language"], "EN")

    def test_top_trainer_box_with_hyphens_is_etb(self):
        item = catalog.canonical_identity(
            "Pokémon Sammelkartenspiel Top-Trainer-Box - 30th Celebration English"
        )
        self.assertEqual(item["product_type"], "ELITE_TRAINER_BOX")
        self.assertEqual(item["packaging"], "SINGLE")
        self.assertEqual(item["pack_quantity"], 1)

    def test_30th_after_box_is_not_pack_quantity(self):
        item = catalog.canonical_identity(
            "Pokémon Top Trainer Box 30th Anniversary English"
        )
        self.assertEqual(item["packaging"], "SINGLE")
        self.assertEqual(item["pack_quantity"], 1)

    def test_single_upc_and_case_are_distinct(self):
        single = catalog.canonical_identity(
            "Pokemon 30th Anniversary Ultra Premium Collection English"
        )
        case = catalog.canonical_identity(
            "Pokemon 30th Anniversary UPC Sealed Case x4 UPC Pre-order English"
        )
        self.assertNotEqual(single["canonical_id"], case["canonical_id"])
        self.assertEqual(case["product_type"], "ULTRA_PREMIUM_COLLECTION")
        self.assertEqual(case["packaging"], "CASE")
        self.assertEqual(case["pack_quantity"], 4)

    def test_bulk_booster_bundle_box_is_case(self):
        item = catalog.canonical_identity(
            "Pokemon 30th Anniversary Booster Bundle Box x25 Bundles Pre-order English"
        )
        self.assertEqual(item["product_type"], "BOOSTER_BUNDLE")
        self.assertEqual(item["packaging"], "CASE")
        self.assertEqual(item["pack_quantity"], 25)
        self.assertEqual(item["identity_core"], "standard")

    def test_boosterbundle_spelling_is_recognized(self):
        item = catalog.canonical_identity("Pokemon 30th Anniversary Boosterbundle EN")
        self.assertEqual(item["product_type"], "BOOSTER_BUNDLE")
        self.assertEqual(item["identity_core"], "standard")

    def test_plural_mini_tins_are_recognized(self):
        item = catalog.canonical_identity("Pokemon 30th Anniversary Mini Tins Espeon EN")
        self.assertEqual(item["product_type"], "MINI_TIN")
        self.assertEqual(item["identity_core"], "espeon")

    def test_ex_box_order_variants_share_identity(self):
        a = catalog.canonical_identity("Pokemon 30th Anniversary Greninja ex Box EN")
        b = catalog.canonical_identity("Pokemon 30th Anniversary ex Box Greninja English")
        self.assertEqual(a["product_type"], "EX_BOX")
        self.assertEqual(a["canonical_id"], b["canonical_id"])

    def test_battle_deck_is_recognized(self):
        item = catalog.canonical_identity("Pokemon 30th Anniversary Battle Deck Espeon ex EN")
        self.assertEqual(item["product_type"], "BATTLE_DECK")
        self.assertEqual(item["identity_core"], "espeon ex")

    def test_pokemon_day_title_variants_share_identity(self):
        a = catalog.canonical_identity(
            "Pokémon 30th Anniversary Collection Pokémon Day 2026 Englisch"
        )
        b = catalog.canonical_identity(
            "Pokemon Day 2026 - 30th Anniversary Collection EN"
        )
        self.assertEqual(a["canonical_id"], b["canonical_id"])
        self.assertEqual(a["product_type"], "COLLECTION")
        self.assertEqual(a["identity_core"], "day 2026")

    def test_storefront_locale_does_not_change_product_language(self):
        item = catalog.canonical_identity(
            "Pokemon 30th Anniversary ETB English",
            "https://shop.example/de/products/pokemon-30th-etb-english",
        )
        self.assertEqual(item["language"], "EN")

    def test_explicit_french_code_is_rejected(self):
        product = {
            "shop": "Example",
            "shop_id": "example",
            "title": "Pokemon 30th Anniversary Boosterbundle FR",
            "url": "https://example.test/products/pokemon-30th-boosterbundle-fr",
            "state": "OUT_OF_STOCK",
            "available": False,
            "price": "39.99",
        }
        self.assertEqual(catalog.detect_language(product["title"], product["url"]), "FR")
        self.assertIsNone(catalog.enrich_product(product))
        self.assertFalse(catalog.candidate_allowed(product["title"], product["url"]))

    def test_dutch_japans_marker_is_rejected(self):
        product = {
            "shop": "Example",
            "shop_id": "example",
            "title": "Pokemon 30th Celebration Premium Deck Set Japans",
            "url": "https://example.test/products/pokemon-30th-premium-deck-japans",
            "state": "OUT_OF_STOCK",
            "available": False,
            "price": "99.99",
        }
        self.assertEqual(catalog.detect_language(product["title"], product["url"]), "JA")
        self.assertIsNone(catalog.enrich_product(product))

    def test_single_card_is_rejected(self):
        product = {
            "shop": "Example",
            "shop_id": "example",
            "title": "Mew ex - 30th Celebration (Double Rare) [30C-066]",
            "url": "https://example.test/products/mew-ex-30th-celebration-double-rare-066",
            "state": "IN_STOCK",
            "available": True,
            "price": "4.99",
        }
        self.assertTrue(catalog.looks_like_single_card(product["title"]))
        self.assertIsNone(catalog.enrich_product(product))

    def test_spider_man_false_positive_is_rejected(self):
        product = {
            "shop": "Example",
            "shop_id": "example",
            "title": "Spider Man 2 - 30th Anniversary Booster Pack (EN)",
            "url": "https://example.test/products/spider-man-30th-anniversary",
            "state": "OUT_OF_STOCK",
            "available": False,
            "price": "4.99",
        }
        self.assertIsNone(catalog.enrich_product(product))
        self.assertFalse(catalog.candidate_allowed(product["title"], product["url"]))

    def test_shopify_collection_path_collapses(self):
        a = catalog.collapse_shopify_collection_path(
            "https://shop.example/collections/preorders/products/pokemon-30th-etb"
        )
        b = catalog.collapse_shopify_collection_path(
            "https://shop.example/products/pokemon-30th-etb"
        )
        self.assertEqual(a, b)

        localized = catalog.collapse_shopify_collection_path(
            "https://shop.example/de/collections/preorders/products/pokemon-30th-etb"
        )
        self.assertEqual(
            localized,
            "https://shop.example/de/products/pokemon-30th-etb",
        )

    def test_catalog_groups_same_product_across_shops(self):
        status = {
            "products": {
                "https://a.example/products/etb": {
                    "shop": "A",
                    "shop_id": "a",
                    "title": "Pokemon 30th Anniversary Elite Trainer Box English",
                    "url": "https://a.example/products/etb",
                    "state": "PREORDER",
                    "available": False,
                    "price": "59.99",
                },
                "https://b.example/products/etb": {
                    "shop": "B",
                    "shop_id": "b",
                    "title": "Pokémon TCG 30th Anniversary ETB (EN)",
                    "url": "https://b.example/products/etb",
                    "state": "IN_STOCK",
                    "available": True,
                    "price": "64.99",
                },
            },
            "shops": {
                "a": {"name": "A", "ok": True},
                "b": {"name": "B", "ok": True},
            },
        }
        enriched, rejected = catalog.enrich_status(status)
        self.assertEqual(rejected, [])
        self.assertEqual(len(enriched["products"]), 2)
        self.assertEqual(len(enriched["catalog"]), 1)
        group = next(iter(enriched["catalog"].values()))
        self.assertEqual(group["shop_count"], 2)
        self.assertEqual(group["listing_count"], 2)
        self.assertEqual(group["aggregate_state"], "IN_STOCK")
        self.assertEqual(enriched["catalog_meta"]["canonical_products"], 1)


if __name__ == "__main__":
    unittest.main()
