import os
import unittest

os.environ.setdefault("NTFY_TOPIC", "structure-test")

import monitor
import retailer_catalog


class BaselineMonitorTests(unittest.TestCase):
    def test_all_configured_shops_are_in_one_run(self):
        expected = {s["id"] for s in retailer_catalog.CORE_SHOPS} | {s["id"] for s in retailer_catalog.ALL_PROSPECTS}
        actual = {s["id"] for s in monitor.SHOPS}
        self.assertEqual(actual, expected)
        self.assertEqual(len(actual), len(monitor.SHOPS))

    def test_no_fallback_or_worker_configuration_survives(self):
        forbidden = {"fallback_discoveries", "fallback_product_urls", "reader_fallback", "max_workers", "prospect_discoveries"}
        for shop in monitor.SHOPS:
            self.assertTrue(forbidden.isdisjoint(shop), shop["id"])

    def test_target_filter_accepts_only_etb_upc_families(self):
        self.assertTrue(monitor._looks_target("Pokemon 30th Elite Trainer Box"))
        self.assertTrue(monitor._looks_target("Pokemon 30th Ultra Premium Collection"))
        self.assertFalse(monitor._looks_target("Pokemon 30th Booster Bundle"))

    def test_30th_filter(self):
        self.assertTrue(monitor._looks_30th("Pokemon 30th Celebration ETB"))
        self.assertFalse(monitor._looks_30th("Pokemon Journey Together ETB"))


if __name__ == "__main__":
    unittest.main()
