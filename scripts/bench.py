"""Benchmark: full dashboard computation over the contest snapshot."""
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src", "python"))
import holiday_rush as hr

ROOT = os.path.join(os.path.dirname(__file__), "..")
DATA = os.environ.get("CRUNCHCO_DATA", os.path.join(ROOT, "..", "_setup", "dataset"))
HUM = os.path.join(ROOT, "data", "humidity_harrisburg.csv")

if __name__ == "__main__":
    runs = 20
    t0 = time.perf_counter()
    for _ in range(runs):
        d = hr.dashboard(DATA, HUM)
    dt = (time.perf_counter() - t0) / runs
    print(f"dashboard x{runs}: {dt*1000:.1f} ms/run "
          f"(suppliers={len(d['supplier_otd'])}, open_orders={d['open_orders']}, "
          f"alerts={len(d['humidity_alerts'])})")
