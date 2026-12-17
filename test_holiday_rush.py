import os
import sys
import unittest
from datetime import date

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src", "python"))
import holiday_rush as hr

ROOT = os.path.join(os.path.dirname(__file__), "..")
DATA = os.environ.get("CRUNCHCO_DATA", os.path.join(ROOT, "..", "_setup", "dataset"))
HUM = os.path.join(ROOT, "data", "humidity_harrisburg.csv")


@unittest.skipUnless(os.path.isdir(DATA), "contest dataset not present")
class TestContestData(unittest.TestCase):
    def test_supplier_otd_covers_all_suppliers(self):
        otd = hr.supplier_otd(DATA)
        self.assertEqual(len(otd), 6)
        total_delivered = sum(s["delivered"] for s in otd)
        self.assertEqual(total_delivered, 1667)
        self.assertEqual(sum(s["in_transit"] for s in otd), 110)
        for s in otd:
            self.assertEqual(s["on_time"] + s["late"], s["delivered"])
            self.assertTrue(0 <= s["otd_pct"] <= 100)

    def test_worst_supplier_is_first(self):
        otd = hr.supplier_otd(DATA)
        self.assertEqual(otd[0]["supplier"], "North Pole Confections")
        self.assertAlmostEqual(otd[0]["otd_pct"], 55.6, places=1)

    def test_next_lot_respects_21_day_cutoff(self):
        for part in ("PART001", "PART004", "PART007"):
            lot = hr.next_lot(DATA, part)
            if lot:
                self.assertGreater(lot["days_until_expiry"], 21)
                self.assertGreater(lot["quantity"], 0)

    def test_next_lot_unknown_product(self):
        self.assertIsNone(hr.next_lot(DATA, "NOPE999"))

    def test_expiry_risk_buckets_sum_to_total(self):
        r = hr.expiry_risk(DATA)
        self.assertEqual(r["expired_units"] + r["within_cutoff_units"] + r["healthy_units"],
                         r["total_units"])

    def test_dashboard_shape(self):
        d = hr.dashboard(DATA, HUM)
        self.assertEqual(d["snapshot_date"], "2026-12-11")
        self.assertGreater(d["open_orders"], 0)
        self.assertIn("humidity_alerts", d)
        self.assertTrue(d["fefo_next_lots"])


class TestHumidity(unittest.TestCase):
    def test_alerts_collapse_into_windows(self):
        alerts = hr.humidity_alerts(HUM)
        self.assertTrue(alerts)
        for a in alerts:
            self.assertGreaterEqual(a["peak_rh_pct"], 80.0)
            self.assertIn(a["severity"], ("medium", "high"))
            self.assertTrue(a["issue_title"])

    def test_high_threshold_filters(self):
        self.assertEqual(hr.humidity_alerts(HUM, threshold=99.0), [])


if __name__ == "__main__":
    unittest.main()
