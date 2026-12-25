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

    def test_sco_path_matches_snapshot_numbers(self):
        # Feed ScoSource the snapshot values in SCO column order (what
        # SC_Data holds after SCO loads the contest data): every board
        # number must match the offline path exactly.
        import csv as _csv
        colmap = {
            "SC_Data.Supplier": ("suppliers.csv", ["ID", "Name"]),
            "SC_Data.SupplyShipment": ("supplyShipments.csv",
                ["SupplierId", "DeliveryDate", "CommittedDeliveryDate"]),
            "SC_Data.ProductInventory": ("productInventory.csv",
                ["id", "LocationId", "ProductId", "Quantity",
                 "ExpirationDate"]),
            "SC_Data.SalesOrder": ("salesOrders.csv",
                ["Status", "CommittedDeliveryDate",
                 "RequestedDeliveryDate", "OrderValue"]),
            "SC_Data.SalesOrderLine": ("salesOrderLines.csv",
                                       ["ProductId", "Value"]),
        }
        def fake(query):
            for table, (fname, cols) in sorted(
                    colmap.items(), key=lambda kv: -len(kv[0])):
                if table in query:
                    with open(os.path.join(DATA, fname), newline="",
                              encoding="utf-8") as fh:
                        return [tuple(r[c] for c in cols)
                                for r in _csv.DictReader(fh)]
            raise AssertionError(query)
        offline = hr.dashboard(DATA, HUM)
        live = hr.dashboard(hr.ScoSource(executor=fake), HUM)
        self.assertEqual(offline["data_source"], "csv-snapshot-offline")
        self.assertEqual(live["data_source"], "sco-live")
        for key in offline:
            if key != "data_source":
                self.assertEqual(offline[key], live[key], key)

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


class FakeSco:
    """Stands in for iris.sql.exec: answers by SC_Data table, records SQL."""

    ROWS = {
        "SC_Data.Supplier": [("SUP-1", "Alpha"), ("SUP-2", "Beta")],
        "SC_Data.SupplyShipment": [
            ("SUP-1", "2026-12-10 09:00:00", "2026-12-10 09:00:00"),
            ("SUP-1", "2026-12-12 09:00:00", "2026-12-10 09:00:00"),
            ("SUP-2", None, "2026-12-20 09:00:00"),
        ],
        "SC_Data.ProductInventory": [
            ("lot-old", "LOC-WARE-001", "PART001", 5, "2026-12-20 00:00:00"),
            ("lot-soon", "LOC-WARE-001", "PART001", 7, "2026-12-25 00:00:00"),
            ("lot-good", "LOC-WARE-001", "PART001", 9, "2027-02-01 00:00:00"),
        ],
        "SC_Data.SalesOrder": [
            ("Open", "2027-01-15", "2026-12-28", 100.0),
            ("PartialShip", "2026-12-20", "2026-12-28", 50.0),
            ("Closed", "2026-12-01", "2026-12-02", 999.0),
        ],
        "SC_Data.SalesOrderLine": [("PROD001", 44.99), ("PROD001", 10.01),
                                   ("PROD002", 20.0)],
    }

    def __init__(self):
        self.queries = []

    def __call__(self, query):
        self.queries.append(query)
        for table, rows in sorted(self.ROWS.items(), key=lambda kv: -len(kv[0])):
            if table in query:
                if "COUNT(*)" in query:
                    return [(len(rows),)]
                return list(rows)
        raise AssertionError(f"unexpected query: {query}")


class TestScoSource(unittest.TestCase):
    def setUp(self):
        self.fake = FakeSco()
        self.sco = hr.ScoSource(executor=self.fake)

    def test_queries_hit_sc_data_tables(self):
        hr.dashboard(self.sco, HUM)
        joined = "\n".join(self.fake.queries)
        for table in FakeSco.ROWS:
            self.assertIn(table, joined)
        # Shipment arrival columns as SCO actually stores them.
        self.assertIn("actualTimeOfArrival", joined)
        self.assertIn("committedTimeOfArrival", joined)
        self.assertNotIn(".csv", joined)

    def test_supplier_otd_from_sco_rows(self):
        otd = {s["supplier_id"]: s for s in hr.supplier_otd(self.sco)}
        self.assertEqual(otd["SUP-1"]["delivered"], 2)
        self.assertEqual(otd["SUP-1"]["on_time"], 1)
        self.assertEqual(otd["SUP-1"]["late"], 1)
        self.assertEqual(otd["SUP-1"]["avg_late_days"], 2.0)
        self.assertEqual(otd["SUP-2"]["in_transit"], 1)
        self.assertIsNone(otd["SUP-2"]["otd_pct"])

    def test_next_lot_skips_expired_and_within_cutoff(self):
        lot = hr.next_lot(self.sco, "PART001")
        self.assertEqual(lot["lot_id"], "lot-good")
        self.assertEqual(lot["location_id"], "LOC-WARE-001")

    def test_dashboard_labels_live_source(self):
        d = hr.dashboard(self.sco, HUM)
        self.assertEqual(d["data_source"], "sco-live")
        self.assertEqual(d["open_orders"], 2)
        self.assertEqual(d["late_promises"], 1)
        self.assertEqual(d["open_order_value_usd"], 150.0)
        self.assertEqual(d["revenue_by_product_usd"]["PROD001"], 55.0)

    def test_health_counts_tables(self):
        h = self.sco.health()
        self.assertEqual(h["data_source"], "sco-live")
        self.assertEqual(h["tables"]["SC_Data.Supplier"], 2)
        self.assertEqual(h["tables"]["SC_Data.SalesOrder"], 3)

    def test_no_silent_csv_fallback_outside_iris(self):
        # Without Embedded Python's iris module the live source must fail
        # loudly, never answer from snapshot files.
        with self.assertRaises(ImportError):
            hr.ScoSource().rows("suppliers")


class TestLiveUi(unittest.TestCase):
    """Moderator feedback 25 Dec 2026: UI must not render static JSON."""

    def _read(self, *parts):
        with open(os.path.join(ROOT, *parts), encoding="utf-8") as fh:
            return fh.read()

    def test_ui_fetches_live_dashboard_endpoint(self):
        html = self._read("dashboard", "index.html")
        self.assertIn("/dashboard", html)
        self.assertIn("fetch(", html)
        self.assertIn("no-store", html)  # never a cached snapshot answer
        self.assertIn("data_source", html)  # header proves the live source

    def test_no_static_summary_json_anywhere_in_ui_path(self):
        html = self._read("dashboard", "index.html")
        self.assertNotIn("summary.json", html)
        self.assertFalse(os.path.exists(
            os.path.join(ROOT, "dashboard", "summary.json")))
        self.assertNotIn("summary.json",
                         self._read("scripts", "fetch-data.sh"))

    def test_rest_serves_ui_same_origin_with_live_api(self):
        rest = self._read("src", "cls", "HolidayRush", "REST.cls")
        self.assertIn('Url="/ui"', rest)
        self.assertIn('Url="/dashboard"', rest)
        bridge = self._read("src", "cls", "HolidayRush",
                            "EmbeddedPython.cls")
        self.assertIn("BoardHTML", bridge)
        self.assertIn("/opt/holiday-rush/dashboard/index.html", bridge)
