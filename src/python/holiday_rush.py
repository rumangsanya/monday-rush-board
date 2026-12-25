"""Monday Rush Board core logic.

Pure-Python (stdlib only) implementation of the four Holiday Rush tasks.

Data source: inside InterSystems Supply Chain Orchestrator the board reads
SCO's own tables directly through Embedded Python SQL (``ScoSource`` ->
``iris.sql.exec`` over ``SC_Data.*`` in the SC namespace). That is the
default and the only path the IRIS classes use. ``CsvSource`` exists solely
for offline unit tests / benchmarks against the contest snapshot files and
is always labelled ``csv-snapshot-offline`` in the dashboard payload, so a
snapshot answer can never be mistaken for a live SCO answer.
"""
from __future__ import annotations

import csv
import json
import os
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta

SNAPSHOT_DATE = date(2026, 12, 11)   # Friday snapshot in the contest data
SHIP_CUTOFF_DAYS = 21                # skip lots expiring within 3 weeks
HUMIDITY_ALERT_PCT = 80.0            # issue threshold for damp-air risk


# Logical dataset -> contest snapshot file (offline tests only).
_CSV_FILES = {
    "suppliers": "suppliers.csv",
    "supplyShipments": "supplyShipments.csv",
    "productInventory": "productInventory.csv",
    "salesOrders": "salesOrders.csv",
    "salesOrderLines": "salesOrderLines.csv",
}

# Logical dataset -> live SCO query. Column names are the SC_Data schema as
# loaded by SCO (note SupplyShipment arrival columns: the CSV DeliveryDate /
# CommittedDeliveryDate land in actualTimeOfArrival / committedTimeOfArrival).
# Results are aliased back to the snapshot names the core logic uses.
_SCO_QUERIES = {
    "suppliers": (
        "SELECT uid AS ID, name AS Name FROM SC_Data.Supplier",
        ("ID", "Name")),
    "supplyShipments": (
        "SELECT supplierId AS SupplierId, "
        "actualTimeOfArrival AS DeliveryDate, "
        "committedTimeOfArrival AS CommittedDeliveryDate "
        "FROM SC_Data.SupplyShipment",
        ("SupplierId", "DeliveryDate", "CommittedDeliveryDate")),
    "productInventory": (
        "SELECT uid AS id, siteLocationId AS LocationId, "
        "productId AS ProductId, quantity AS Quantity, "
        "expirationDate AS ExpirationDate FROM SC_Data.ProductInventory",
        ("id", "LocationId", "ProductId", "Quantity", "ExpirationDate")),
    "salesOrders": (
        "SELECT orderStatus AS Status, "
        "committedDeliveryDate AS CommittedDeliveryDate, "
        "requestedDeliveryDate AS RequestedDeliveryDate, "
        "orderValue AS OrderValue FROM SC_Data.SalesOrder",
        ("Status", "CommittedDeliveryDate", "RequestedDeliveryDate",
         "OrderValue")),
    "salesOrderLines": (
        "SELECT productId AS ProductId, value AS Value "
        "FROM SC_Data.SalesOrderLine",
        ("ProductId", "Value")),
}

_SCO_TABLES = {
    "suppliers": "SC_Data.Supplier",
    "supplyShipments": "SC_Data.SupplyShipment",
    "productInventory": "SC_Data.ProductInventory",
    "salesOrders": "SC_Data.SalesOrder",
    "salesOrderLines": "SC_Data.SalesOrderLine",
}


class CsvSource:
    """Offline snapshot files. Tests/benchmarks only, never the IRIS path."""

    label = "csv-snapshot-offline"

    def __init__(self, data_dir: str):
        self.data_dir = data_dir

    def rows(self, dataset: str) -> list[dict]:
        path = os.path.join(self.data_dir, _CSV_FILES[dataset])
        with open(path, newline="", encoding="utf-8") as fh:
            return list(csv.DictReader(fh))


class ScoSource:
    """Live SCO tables via Embedded Python SQL (iris.sql.exec).

    ``executor`` is injectable for unit tests; in IRIS it defaults to
    ``iris.sql.exec``. If the iris module or the SC_Data tables are not
    reachable this raises -- it never silently falls back to CSV.
    """

    label = "sco-live"

    def __init__(self, executor=None):
        self._executor = executor

    def _exec(self, query: str):
        if self._executor is not None:
            return self._executor(query)
        import iris  # Embedded Python only; absent outside IRIS by design.
        return iris.sql.exec(query)

    def rows(self, dataset: str) -> list[dict]:
        query, columns = _SCO_QUERIES[dataset]
        out = []
        for row in self._exec(query):
            values = list(row)
            out.append({col: ("" if val is None else val)
                        for col, val in zip(columns, values)})
        return out

    def health(self) -> dict:
        """Row counts per SC_Data table: proof the live interface answers."""
        tables = {}
        for dataset, table in _SCO_TABLES.items():
            result = list(self._exec(f"SELECT COUNT(*) FROM {table}"))
            tables[table] = int(result[0][0]) if result else 0
        return {"data_source": self.label, "tables": tables}


def _source(data) -> CsvSource | ScoSource:
    """Accept a source object, or a snapshot directory (offline tests)."""
    return CsvSource(data) if isinstance(data, str) else data


def _rows(data, dataset: str) -> list[dict]:
    return _source(data).rows(dataset)


def _d(value) -> date:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    return datetime.strptime(str(value)[:10], "%Y-%m-%d").date()


# --- Task 1: Supplier Performance KPI -------------------------------------
def supplier_otd(data) -> list[dict]:
    """On-time delivery per supplier vs the committed delivery date.

    Delivered shipments only; in-transit shipments are reported separately
    so a Monday-morning KPI never mixes promises with outcomes.
    """
    names = {r["ID"]: r["Name"] for r in _rows(data, "suppliers")}
    stats: dict[str, dict] = {}
    for sid, name in names.items():
        stats[sid] = {"supplier_id": sid, "supplier": name, "delivered": 0,
                      "on_time": 0, "late": 0, "in_transit": 0,
                      "late_days_total": 0}
    for r in _rows(data, "supplyShipments"):
        s = stats.setdefault(r["SupplierId"], {"supplier_id": r["SupplierId"],
                            "supplier": names.get(r["SupplierId"], "?"),
                            "delivered": 0, "on_time": 0, "late": 0,
                            "in_transit": 0, "late_days_total": 0})
        if not r["DeliveryDate"]:
            s["in_transit"] += 1
            continue
        s["delivered"] += 1
        delta = (_d(r["DeliveryDate"]) - _d(r["CommittedDeliveryDate"])).days
        if delta <= 0:
            s["on_time"] += 1
        else:
            s["late"] += 1
            s["late_days_total"] += delta
    out = []
    for s in stats.values():
        d = s["delivered"]
        s["otd_pct"] = round(100.0 * s["on_time"] / d, 1) if d else None
        s["avg_late_days"] = round(s["late_days_total"] / s["late"], 2) if s["late"] else 0.0
        out.append(s)
    return sorted(out, key=lambda s: (s["otd_pct"] is None, s["otd_pct"]))


# --- Task 2: Next-Expiring Lot API ----------------------------------------
def next_lot(data, product_id: str, as_of: date = SNAPSHOT_DATE,
             cutoff_days: int = SHIP_CUTOFF_DAYS) -> dict | None:
    """FEFO pick: earliest-expiring in-stock lot that is still shippable.

    Skips expired lots and lots expiring within ``cutoff_days`` of ``as_of``
    (too soon to ship, per the contest task).
    """
    return _next_lot_rows(_rows(data, "productInventory"), product_id,
                          as_of, cutoff_days)


def _next_lot_rows(inventory, product_id: str, as_of: date = SNAPSHOT_DATE,
                   cutoff_days: int = SHIP_CUTOFF_DAYS) -> dict | None:
    horizon = as_of + timedelta(days=cutoff_days)
    candidates = []
    for r in inventory:
        if r["ProductId"] != product_id or float(r["Quantity"]) <= 0:
            continue
        exp = _d(r["ExpirationDate"])
        if exp > horizon:
            candidates.append((exp, r))
    if not candidates:
        return None
    exp, r = min(candidates, key=lambda t: t[0])
    return {"product_id": product_id, "lot_id": r["id"],
            "location_id": r["LocationId"], "quantity": float(r["Quantity"]),
            "expiration_date": exp.isoformat(),
            "days_until_expiry": (exp - as_of).days}


def fefo_plan(data, as_of: date = SNAPSHOT_DATE) -> list[dict]:
    """Next shippable lot for every stocked part, soonest expiry first."""
    inventory = _rows(data, "productInventory")
    parts = sorted({r["ProductId"] for r in inventory})
    plan = [_next_lot_rows(inventory, p, as_of) for p in parts]
    return sorted((p for p in plan if p), key=lambda p: p["expiration_date"])


def expiry_risk(data, as_of: date = SNAPSHOT_DATE) -> dict:
    """Units expired / expiring inside the ship cutoff / healthy."""
    horizon = as_of + timedelta(days=SHIP_CUTOFF_DAYS)
    buckets = Counter()
    for r in _rows(data, "productInventory"):
        exp, qty = _d(r["ExpirationDate"]), float(r["Quantity"])
        key = "expired" if exp <= as_of else "within_cutoff" if exp <= horizon else "healthy"
        buckets[key] += qty
        buckets[key + "_lots"] += 1
    total = buckets["expired"] + buckets["within_cutoff"] + buckets["healthy"]
    return {"as_of": as_of.isoformat(), "total_units": total,
            "expired_units": buckets["expired"],
            "within_cutoff_units": buckets["within_cutoff"],
            "healthy_units": buckets["healthy"],
            "at_risk_pct": round(100.0 * (buckets["expired"] + buckets["within_cutoff"]) / total, 2) if total else 0.0}


# --- Task 3: Humidity Alerts ----------------------------------------------
def humidity_alerts(humidity_csv: str, threshold: float = HUMIDITY_ALERT_PCT) -> list[dict]:
    """Issue payloads for every forecast slot at/above the humidity threshold.

    Consecutive slots collapse into one alert window so Sam gets one issue
    per damp spell, not one per reading.
    """
    with open(humidity_csv, newline="", encoding="utf-8") as fh:
        readings = list(csv.DictReader(fh))
    alerts, window = [], None
    for r in readings:
        rh = float(r["relative_humidity_pct"])
        if rh >= threshold:
            if window is None:
                window = {"location_id": r["location_id"], "starts": r["timestamp"],
                          "ends": r["timestamp"], "peak_rh_pct": rh, "readings": 0}
            window["ends"] = r["timestamp"]
            window["peak_rh_pct"] = max(window["peak_rh_pct"], rh)
            window["readings"] += 1
        elif window is not None:
            alerts.append(window)
            window = None
    if window is not None:
        alerts.append(window)
    for a in alerts:
        a["severity"] = "high" if a["peak_rh_pct"] >= 90 else "medium"
        a["issue_title"] = (f"Humidity {a['peak_rh_pct']:.0f}% forecast at "
                            f"{a['location_id']} from {a['starts']}")
        a["action"] = ("Inspect soft goods (cookies, gingerbread) and move "
                       "exposed lots to dry storage before the window starts.")
    return alerts


# --- Task 4: Warehouse Dashboard summary ----------------------------------
def dashboard(data, humidity_csv: str | None = None) -> dict:
    orders = _rows(data, "salesOrders")
    open_orders = [o for o in orders if o["Status"] in ("Open", "PartialShip")]
    late_promises = [o for o in open_orders
                     if o["CommittedDeliveryDate"] and o["RequestedDeliveryDate"]
                     and _d(o["CommittedDeliveryDate"]) > _d(o["RequestedDeliveryDate"])]
    revenue: dict[str, float] = defaultdict(float)
    lines = _rows(data, "salesOrderLines")
    for ln in lines:  # Value is the extended line value in the SCO snapshot
        try:
            revenue[ln["ProductId"]] += float(ln["Value"])
        except (KeyError, TypeError, ValueError):
            pass
    summary = {
        "data_source": _source(data).label,
        "snapshot_date": SNAPSHOT_DATE.isoformat(),
        "supplier_otd": supplier_otd(data),
        "expiry_risk": expiry_risk(data),
        "fefo_next_lots": fefo_plan(data),
        "open_orders": len(open_orders),
        "late_promises": len(late_promises),
        "open_order_value_usd": round(sum(float(o["OrderValue"]) for o in open_orders), 2),
        "revenue_by_product_usd": {k: round(v, 2) for k, v in
                                   sorted(revenue.items(), key=lambda kv: -kv[1])},
    }
    if humidity_csv and os.path.exists(humidity_csv):
        summary["humidity_alerts"] = humidity_alerts(humidity_csv)
    return summary


if __name__ == "__main__":
    import sys
    args = [a for a in sys.argv[1:] if a != "--sco"]
    if "--sco" in sys.argv:
        # Live SCO tables; only works inside IRIS Embedded Python.
        data = ScoSource()
    else:
        # Offline snapshot directory (tests/demo), labelled as such.
        data = args[0] if args else "data/crunchco"
    hum = args[1] if len(args) > 1 else "data/humidity_harrisburg.csv"
    print(json.dumps(dashboard(data, hum), indent=2))
