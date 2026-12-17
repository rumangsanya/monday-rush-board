"""Monday Rush Board core logic.

Pure-Python (stdlib only) implementation of the four Holiday Rush tasks.
Runs standalone for tests/benchmarks and inside InterSystems IRIS as
Embedded Python (see src/cls/HolidayRush/EmbeddedPython.cls), reading the
same CrunchCo snapshot that SCO loads.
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


def _rows(data_dir: str, name: str) -> list[dict]:
    with open(os.path.join(data_dir, name), newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def _d(value: str) -> date:
    return datetime.strptime(value[:10], "%Y-%m-%d").date()


# --- Task 1: Supplier Performance KPI -------------------------------------
def supplier_otd(data_dir: str) -> list[dict]:
    """On-time delivery per supplier vs the committed delivery date.

    Delivered shipments only; in-transit shipments are reported separately
    so a Monday-morning KPI never mixes promises with outcomes.
    """
    names = {r["ID"]: r["Name"] for r in _rows(data_dir, "suppliers.csv")}
    stats: dict[str, dict] = {}
    for sid, name in names.items():
        stats[sid] = {"supplier_id": sid, "supplier": name, "delivered": 0,
                      "on_time": 0, "late": 0, "in_transit": 0,
                      "late_days_total": 0}
    for r in _rows(data_dir, "supplyShipments.csv"):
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
def next_lot(data_dir: str, product_id: str, as_of: date = SNAPSHOT_DATE,
             cutoff_days: int = SHIP_CUTOFF_DAYS) -> dict | None:
    """FEFO pick: earliest-expiring in-stock lot that is still shippable.

    Skips expired lots and lots expiring within ``cutoff_days`` of ``as_of``
    (too soon to ship, per the contest task).
    """
    horizon = as_of + timedelta(days=cutoff_days)
    candidates = []
    for r in _rows(data_dir, "productInventory.csv"):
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


def fefo_plan(data_dir: str, as_of: date = SNAPSHOT_DATE) -> list[dict]:
    """Next shippable lot for every stocked part, soonest expiry first."""
    parts = sorted({r["ProductId"] for r in _rows(data_dir, "productInventory.csv")})
    plan = [next_lot(data_dir, p, as_of) for p in parts]
    return sorted((p for p in plan if p), key=lambda p: p["expiration_date"])


def expiry_risk(data_dir: str, as_of: date = SNAPSHOT_DATE) -> dict:
    """Units expired / expiring inside the ship cutoff / healthy."""
    horizon = as_of + timedelta(days=SHIP_CUTOFF_DAYS)
    buckets = Counter()
    for r in _rows(data_dir, "productInventory.csv"):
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
def dashboard(data_dir: str, humidity_csv: str | None = None) -> dict:
    orders = _rows(data_dir, "salesOrders.csv")
    open_orders = [o for o in orders if o["Status"] in ("Open", "PartialShip")]
    late_promises = [o for o in open_orders
                     if o["CommittedDeliveryDate"] and o["RequestedDeliveryDate"]
                     and _d(o["CommittedDeliveryDate"]) > _d(o["RequestedDeliveryDate"])]
    revenue: dict[str, float] = defaultdict(float)
    lines = _rows(data_dir, "salesOrderLines.csv")
    for ln in lines:  # Value is the extended line value in the SCO snapshot
        try:
            revenue[ln["ProductId"]] += float(ln["Value"])
        except (KeyError, TypeError, ValueError):
            pass
    summary = {
        "snapshot_date": SNAPSHOT_DATE.isoformat(),
        "supplier_otd": supplier_otd(data_dir),
        "expiry_risk": expiry_risk(data_dir),
        "fefo_next_lots": fefo_plan(data_dir),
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
    data = sys.argv[1] if len(sys.argv) > 1 else "data/crunchco"
    hum = sys.argv[2] if len(sys.argv) > 2 else "data/humidity_harrisburg.csv"
    print(json.dumps(dashboard(data, hum), indent=2))
