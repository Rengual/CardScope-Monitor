import unittest

import product_catalog as catalog


class ProductCatalogTests(unittest.TestCase):
    def test_official_family_count(self):
        self.assertEqual(len(catalog.OFFICIAL_PRODUCTS), 14)

    def test_etb_synonyms_share_identity(self):
        a = catalog.canonical_identity(
            "Pokémon TCG 30th Celebration Elite Trainer Box English",
            "https://shop.example/products/pokemon-30th-etb-english",
        )
        b = catalog.canonical_identity(
            "Pokemon 30th Anniversary ETB - Preorder (EN)",
            "https://other.example/products/30th-anniversary-etb-en",
        )
        self.assertEqual(a["canonical_id"], b["canonical_id"])
        self.assertEqual(a["product_type"], "ELITE_TRAINER_BOX")
        self.assertEqual(a["language"], "EN")

    def test_pokemon_center_etb_is_separate_family(self):
        normal = catalog.canonical_identity("Pokemon 30th Celebration ETB English")
        pc = catalog.canonical_identity("Pokemon Center 30th Celebration Elite Trainer Box EN")
        self.assertEqual(normal["product_type"], "ELITE_TRAINER_BOX")
        self.assertEqual(pc["product_type"], "POKEMON_CENTER_ELITE_TRAINER_BOX")
        self.assertNotEqual(normal["canonical_id"], pc["canonical_id"])

    def test_top_trainer_box_with_hyphens_is_etb(self):
        item = catalog.canonical_identity(
            "Pokémon Sammelkartenspiel Top-Trainer-Box - 30th Celebration English"
        )
        self.assertEqual(item["product_type"], "ELITE_TRAINER_BOX")
        self.assertEqual(item["packaging"], "SINGLE")
        self.assertEqual(item["pack_quantity"], 1)

    def test_case_is_packaging_not_new_catalog_product(self):
        single = catalog.canonical_identity(
            "Pokemon 30th Celebration Ultra Premium Collection Day English"
        )
        case = catalog.canonical_identity(
            "Pokemon 30th Celebration UPC Day Sealed Case x4 UPC English"
        )
        self.assertEqual(single["canonical_id"], case["canonical_id"])
        self.assertEqual(case["packaging"], "CASE")
        self.assertEqual(case["pack_quantity"], 4)
        self.assertEqual(case["official_variant"], "DAY")

    def test_upc_day_and_night_are_variants_of_same_family(self):
        day = catalog.canonical_identity("Pokemon 30th Celebration UPC Day English")
        night = catalog.canonical_identity("Pokemon 30th Celebration UPC Night English")
        self.assertEqual(day["canonical_id"], night["canonical_id"])
        self.assertEqual(day["official_variant"], "DAY")
        self.assertEqual(night["official_variant"], "NIGHT")

    def test_booster_bundle_is_official(self):
        item = catalog.canonical_identity("Pokemon 30th Celebration Boosterbundle EN")
        self.assertEqual(item["product_type"], "BOOSTER_BUNDLE")
        self.assertTrue(item["official_product"])

    def test_booster_display_is_not_official_family(self):
        product = {
            "shop": "Example",
            "shop_id": "example",
            "title": "Pokemon 30th Celebration Booster Display English",
            "url": "https://example.test/products/pokemon-30th-booster-display-en",
            "state": "PREORDER",
            "available": False,
            "price": "149.99",
        }
        self.assertIsNone(catalog.enrich_product(product))
        self.assertFalse(catalog.candidate_allowed(product["title"], product["url"]))

    def test_single_booster_pack_is_not_official_family(self):
        product = {
            "shop": "Example",
            "shop_id": "example",
            "title": "Pokemon 30th Celebration Booster Pack English",
            "url": "https://example.test/products/pokemon-30th-booster-pack-en",
            "state": "IN_STOCK",
            "available": True,
            "price": "7.99",
        }
        self.assertIsNone(catalog.enrich_product(product))

    def test_tech_sticker_variants(self):
        a = catalog.canonical_identity(
            "Pokemon 30th Celebration Tech Sticker Collection Alolan Exeggutor English"
        )
        b = catalog.canonical_identity(
            "Pokemon 30th Celebration Sticker Collection Lucario EN"
        )
        self.assertEqual(a["canonical_id"], b["canonical_id"])
        self.assertEqual(a["official_variant"], "ALOLAN_EXEGGUTOR")
        self.assertEqual(b["official_variant"], "LUCARIO")

    def test_ex_box_variants_share_family(self):
        a = catalog.canonical_identity("Pokemon 30th Celebration Greninja ex Box EN")
        b = catalog.canonical_identity("Pokemon 30th Celebration ex Box Sylveon English")
        self.assertEqual(a["product_type"], "EX_BOX")
        self.assertEqual(a["canonical_id"], b["canonical_id"])
        self.assertEqual(a["official_variant"], "GRENINJA_EX")
        self.assertEqual(b["official_variant"], "SYLVEON_EX")

    def test_battle_deck_variants_share_family(self):
        a = catalog.canonical_identity("Pokemon 30th Celebration Battle Deck Espeon ex EN")
        b = catalog.canonical_identity("Pokemon 30th Celebration Battle Deck Umbreon ex EN")
        self.assertEqual(a["canonical_id"], b["canonical_id"])
        self.assertEqual(a["official_variant"], "ESPEON_EX")
        self.assertEqual(b["official_variant"], "UMBREON_EX")

    def test_figure_collection_variants_share_family(self):
        a = catalog.canonical_identity("Pokemon 30th Celebration Figure Collection Mew EN")
        b = catalog.canonical_identity("Pokemon 30th Celebration Figure Collection Mewtwo EN")
        self.assertEqual(a["canonical_id"], b["canonical_id"])
        self.assertEqual(a["official_variant"], "MEW")
        self.assertEqual(b["official_variant"], "MEWTWO")

    def test_all_official_families_are_recognized(self):
        titles = {
            "TECH_STICKER_COLLECTION": "Pokemon 30th Celebration Tech Sticker Collection Lucario EN",
            "TWO_PACK_BLISTER": "Pokemon 30th Celebration 2-Pack Blister Eevee EN",
            "KNOCK_OUT_COLLECTION": "Pokemon 30th Celebration Knock Out Collection Eevee EN",
            "BINDER_COLLECTION": "Pokemon 30th Celebration Binder Collection EN",
            "POSTER_COLLECTION": "Pokemon 30th Celebration Poster Collection EN",
            "EX_BOX": "Pokemon 30th Celebration Sylveon ex Box EN",
            "POKEMON_CENTER_ELITE_TRAINER_BOX": "Pokemon Center 30th Celebration Elite Trainer Box EN",
            "ELITE_TRAINER_BOX": "Pokemon 30th Celebration Elite Trainer Box EN",
            "BOOSTER_BUNDLE": "Pokemon 30th Celebration Booster Bundle EN",
            "MINI_TIN": "Pokemon 30th Celebration Mini Tin EN",
            "BATTLE_DECK": "Pokemon 30th Celebration Battle Deck Espeon ex EN",
            "DITTO_PREMIUM_COLLECTION": "Pokemon 30th Celebration Ditto Premium Collection EN",
            "ULTRA_PREMIUM_COLLECTION": "Pokemon 30th Celebration Ultra-Premium Collection Day EN",
            "FIGURE_COLLECTION": "Pokemon 30th Celebration Figure Collection Mew EN",
        }
        self.assertEqual(set(titles), set(catalog.OFFICIAL_PRODUCT_MAP))
        for expected, title in titles.items():
            with self.subTest(expected=expected):
                self.assertEqual(catalog.detect_product_type(title), expected)
                self.assertTrue(catalog.candidate_allowed(title))

    def test_generic_anniversary_collection_is_rejected(self):
        product = {
            "shop": "Example",
            "shop_id": "example",
            "title": "Pokemon Day 2026 - 30th Anniversary Collection EN",
            "url": "https://example.test/products/pokemon-day-30th-collection-en",
            "state": "OUT_OF_STOCK",
            "available": False,
            "price": "49.99",
        }
        self.assertIsNone(catalog.enrich_product(product))

    def test_storefront_locale_does_not_change_product_language(self):
        item = catalog.canonical_identity(
            "Pokemon 30th Celebration ETB English",
            "https://shop.example/de/products/pokemon-30th-etb-english",
        )
        self.assertEqual(item["language"], "EN")

    def test_explicit_french_code_is_rejected(self):
        product = {
            "shop": "Example",
            "shop_id": "example",
            "title": "Pokemon 30th Celebration Booster Bundle FR",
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
            "title": "Pokemon 30th Celebration Ditto Premium Collection Japans",
            "url": "https://example.test/products/pokemon-30th-ditto-premium-japans",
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

    def test_catalog_groups_variants_and_cases_under_official_family(self):
        status = {
            "products": {
                "https://a.example/products/upc-day": {
                    "shop": "A",
                    "shop_id": "a",
                    "title": "Pokemon 30th Celebration UPC Day English",
                    "url": "https://a.example/products/upc-day",
                    "state": "PREORDER",
                    "available": False,
                    "price": "249.99",
                },
                "https://b.example/products/upc-night-case": {
                    "shop": "B",
                    "shop_id": "b",
                    "title": "Pokemon 30th Celebration Ultra Premium Collection Night Case x4 UPC EN",
                    "url": "https://b.example/products/upc-night-case",
                    "state": "IN_STOCK",
                    "available": True,
                    "price": "999.99",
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
        self.assertEqual(group["variants"], ["DAY", "NIGHT"])
        self.assertEqual(enriched["catalog_meta"]["official_family_count"], 14)


    def test_official_retailer_aliases_are_normalized(self):
        cases = {
            "POSTER_COLLECTION": "Pokemon 30th Anniversary Celebration Poster Box Englisch",
            "TECH_STICKER_COLLECTION": "Pokemon 30th Celebration Tech Sticker Blister Lucario EN",
            "TWO_PACK_BLISTER": "Pokemon 30th Celebration 2 Booster Blister Eevee EN",
            "EX_BOX": "Pokemon 30th Celebration ex Collection EN",
            "ULTRA_PREMIUM_COLLECTION": "Pokemon 30 Jahre Ultra-Premium-Kollektionen Nacht englisch",
        }
        for expected, title in cases.items():
            with self.subTest(expected=expected, title=title):
                self.assertEqual(catalog.detect_product_type(title), expected)
                self.assertTrue(catalog.candidate_allowed(title))

    def test_ex_tin_is_not_an_official_family(self):
        product = {
            "shop": "Example",
            "shop_id": "example",
            "title": "Pokemon 30th Celebration Sylveon ex Tin English",
            "url": "https://example.test/products/pokemon-30th-sylveon-ex-tin-en",
            "state": "PREORDER",
            "available": False,
            "price": "39.99",
        }
        self.assertIsNone(catalog.enrich_product(product))
        self.assertFalse(catalog.candidate_allowed(product["title"], product["url"]))


if __name__ == "__main__":
    unittest.main()
