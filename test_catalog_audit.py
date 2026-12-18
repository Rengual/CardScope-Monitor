import unittest
from catalog_audit import audit_snapshot


class MultiGameCatalogAuditTests(unittest.TestCase):
    def test_audit_reports_all_three_franchises_separately(self):
        products = {
            "https://shop.example/pokemon": {"shop_id": "shop", "shop": "Shop", "title": "Pokémon 30th Anniversary Ultra Premium Collection English", "url": "https://shop.example/pokemon", "state": "IN_STOCK", "price": "199.99", "currency": "EUR", "available": True},
            "https://shop.example/lorcana": {"shop_id": "shop", "shop": "Shop", "title": "Disney Lorcana Into the Inkdark Collector Booster Display English", "url": "https://shop.example/lorcana", "state": "PREORDER", "price": "99.99", "currency": "EUR", "available": True},
            "https://shop.example/one-piece": {"shop_id": "shop", "shop": "Shop", "title": "One Piece PEB-01 Premium Extra Booster Display EN", "url": "https://shop.example/one-piece", "state": "IN_STOCK", "price": "119.99", "currency": "EUR", "available": True},
        }
        report = audit_snapshot({"products": products, "shops": {"shop": {"ok": True}}})
        self.assertEqual(set(report["franchise_counts"]), {"POKEMON", "LORCANA", "ONE_PIECE"})
        self.assertEqual(report["listings_after"], 3)
        self.assertEqual(report["catalog_groups"], 3)
        self.assertEqual(report["inconsistencies"], [])
        self.assertEqual(report["rejected"], [])

    def test_equivalent_names_are_merged(self):
        products = {
            "https://shop-a.example/etb": {"shop_id": "a", "shop": "A", "title": "Pokémon 30th Anniversary Elite Trainer Box English", "url": "https://shop-a.example/etb", "state": "IN_STOCK", "price": "89.99", "currency": "EUR", "available": True},
            "https://shop-b.example/etb": {"shop_id": "b", "shop": "B", "title": "Pokemon 30th ETB EN", "url": "https://shop-b.example/etb", "state": "PREORDER", "price": "94.99", "currency": "EUR", "available": True},
        }
        report = audit_snapshot({"products": products, "shops": {}})
        self.assertEqual(report["catalog_groups"], 1)
        self.assertEqual(report["merged_groups"], 1)
        self.assertEqual(len(next(iter(report["status"]["catalog"].values()))["listings"]), 2)


if __name__ == "__main__":
    unittest.main()
