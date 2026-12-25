# Monday Rush Board

**TL;DR** — Sam's Monday-morning board for CrunchCo on InterSystems Supply
Chain Orchestrator, reading SCO's own `SC_Data.*` tables live through
Embedded Python (`iris.sql.exec`): which suppliers are late (North Pole
Confections worst at 55.6% on-time), which lot to pack next (FEFO with the
21-day ship cutoff), when damp air threatens the soft goods (8 humidity
alert windows), and the warehouse state on one screen (520 open orders, 394
promised late, 56.7% of units expired or inside the ship cutoff). All four
contest tasks, one tested Embedded Python core, IRIS REST API on top, plus a
`/health` route that reports live `SC_Data` row counts.

Built for the InterSystems Programming Contest: Holiday Rush Supply Chain.

## Live SCO interface (the data path)

The board does **not** read CSV snapshots at runtime. Inside IRIS, the
Embedded Python bridge builds a `holiday_rush.ScoSource`, which queries
Supply Chain Orchestrator's tables directly in the SC namespace:

| Board input | Live SCO table |
|---|---|
| Suppliers | `SC_Data.Supplier` |
| Supplier OTD KPI (Task 1) | `SC_Data.SupplyShipment` (`actualTimeOfArrival` vs `committedTimeOfArrival`) |
| FEFO next lot (Task 2) | `SC_Data.ProductInventory` (`expirationDate`, `siteLocationId`) |
| Open orders / late promises (Task 4) | `SC_Data.SalesOrder` (`orderStatus`, `requestedDeliveryDate`, `committedDeliveryDate`) |
| Revenue by product (Task 4) | `SC_Data.SalesOrderLine` (`value`) |

Every dashboard payload carries `"data_source": "sco-live"`, and
`GET /health` returns `{"data_source": "sco-live", "tables": {...}}` with a
live `SELECT COUNT(*)` per `SC_Data` table — a one-call proof that the
interface to SCO answers. There is no silent CSV fallback: outside IRIS,
`ScoSource` raises instead of quietly serving snapshot numbers (covered by a
unit test).

The one file the live path reads is `data/humidity_harrisburg.csv`, the
authored humidity forecast dataset for Task 3 (own dataset, see Bonus
Table) — SCO has no humidity feed, so that input is authored by design.

## What Sam sees on Monday morning

| Question | Answer on the contest data |
|---|---|
| Which suppliers deliver late? | North Pole Confections 55.6% OTD (135/304 late, avg 2.47 days), Golden Oven Bakery 56.5%, Prairie Crunch Snacks 57.3%; best is Cocoa Ridge Chocolatiers at 67.0%. 110 shipments still in transit are tracked separately, never mixed into the KPI. |
| Which lot do we pack next? | FEFO per part, skipping expired lots and lots expiring within 21 days. First up: PART002 Peppermint Bark expiring 2027-01-02 (1,560 units), then PART010 Roasted Cinnamon Almonds 2027-01-03. |
| When does humidity bite? | 8 alert windows at ≥80% RH in the authored Harrisburg forecast (Dec 11–25), each collapsed into one issue payload with severity and a concrete action. |
| Warehouse on one screen | 520 open/partial orders worth $52,189.67; 394 promised after the requested date; 5,091 units expired and 64,569 inside the 21-day cutoff of 122,783 total (56.7% at risk). Revenue by basket led by PROD007 Winter Wonderland Grand Basket ($79,641). |

## Architecture

- `src/python/holiday_rush.py` — pure-Python (stdlib only) core implementing
  all four tasks over a data-source object: `ScoSource` (live `SC_Data.*`
  via `iris.sql.exec`, label `sco-live`) for IRIS, `CsvSource` (label
  `csv-snapshot-offline`) for offline unit tests/benchmarks only.
- `src/cls/HolidayRush/EmbeddedPython.cls` — Embedded Python bridge; load in
  the SC namespace so `SC_Data.*` resolves. Every method uses `ScoSource`.
- `src/cls/HolidayRush/REST.cls` — IRIS REST dispatch: `GET /ui` (the board
  page), `GET /health`, `GET /dashboard`, `GET /suppliers/otd`,
  `GET /lots/next/:productId`, `GET /humidity/alerts`.
- `dashboard/index.html` — the one-screen board UI. It holds **no data**:
  on every load and on "Reload live data" it fetches `GET /dashboard`
  (same-origin sibling route when served from `/holiday-rush/ui`), which
  reads `SC_Data.*` live at request time, and displays the payload's
  `data_source` plus fetch time. There is no static JSON file behind the
  UI and no snapshot fallback — if the live endpoint is unreachable the
  page says so and shows start instructions instead of stale numbers.
- `data/humidity_harrisburg.csv` — authored humidity forecast dataset for
  the warehouse location (own dataset, see Bonus Table).
- `docker-compose.yml` — SCO Community Edition `2026.1-1.7.3` with this
  repo mounted at `/opt/holiday-rush`.
- `module.xml` — IPM package definition (version 1.0.2).

## Install and run

### Option A — on Supply Chain Orchestrator (live)

```bash
docker compose up -d             # SCO CE 2026.1-1.7.3, repo at /opt/holiday-rush
```

No data download is needed: the board reads the `SC_Data` tables SCO
already holds. In the **SC namespace**, load the classes and mount the REST
app:

```objectscript
do $system.OBJ.LoadDir("/opt/holiday-rush/src/cls", "ck", , 1)
write ##class(HolidayRush.EmbeddedPython).HealthJSON()
write ##class(HolidayRush.EmbeddedPython).DashboardJSON()
```

Create a web application (e.g. `/holiday-rush`) with dispatch class
`HolidayRush.REST`, then:

```bash
curl localhost:52773/holiday-rush/health          # live SC_Data row counts
curl localhost:52773/holiday-rush/dashboard       # "data_source": "sco-live"
curl localhost:52773/holiday-rush/suppliers/otd
curl localhost:52773/holiday-rush/lots/next/PART004
curl localhost:52773/holiday-rush/humidity/alerts
```

Then open **http://localhost:52773/holiday-rush/ui** in a browser: the
board page is served by `HolidayRush.REST` itself and fetches
`GET /holiday-rush/dashboard` live on load and on every "Reload live
data" click (header shows `data_source=sco-live` and the fetch time, so
changing SCO data and reloading changes the board).

IPM alternative: `zpm "install monday-rush-board"` from a registry that
carries this module, or load `module.xml` from the repo root.

### Option B — offline logic check only (no IRIS needed)

```bash
git clone <this-repo> monday-rush-board && cd monday-rush-board
./scripts/fetch-data.sh          # official CrunchCo snapshot -> data/crunchco/ (tests only)
python3 -m unittest discover -s tests -v
python3 scripts/bench.py
```

There is intentionally no static demo data file: opening
`dashboard/index.html` without SCO running shows "Live SCO endpoint
unreachable" plus start instructions, never snapshot numbers.

`fetch-data.sh` and the snapshot exist only so the test suite can verify
the computation offline; nothing on the live SCO path reads them, and
offline payloads are labelled `csv-snapshot-offline` so they can never be
mistaken for live answers.

## Verification

- **18 unit tests green**: the 8 original snapshot tests (supplier OTD
  totals reconcile to 1,667 delivered + 110 in transit; FEFO cutoff, expiry
  buckets, humidity windows, dashboard shape), 6 `ScoSource` tests with a
  fake `iris.sql.exec` (queries touch all five `SC_Data` tables with the
  real arrival column names, no `.csv` in any query, OTD/next-lot/dashboard
  computed from SCO-shaped rows, `/health` counts, and no silent CSV
  fallback outside IRIS), and an equivalence test proving the SCO path fed
  the contest values in `SC_Data` column order produces dashboard numbers
  identical to the snapshot path — only the `data_source` label differs —
  plus 3 live-UI tests proving `dashboard/index.html` fetches the
  `/dashboard` endpoint with `cache: 'no-store'`, references no static
  JSON file, `dashboard/summary.json` does not exist, and the REST class
  serves the page at `/ui` same-origin with the live API.
- Benchmark: full dashboard computation ≈67 ms/run over the 30,938-row
  snapshot (20-run average, `scripts/bench.py`).
- Honest limit: the ObjectScript classes, compose stack and queries against
  a real SCO instance have not been executed in the author's environment
  (no Docker/IRIS available there); the `SC_Data` column names follow the
  official SCO data model and community schema notes, and the Python core
  they call is the exact code the 15 tests verify.

## Bonus Table

| Bonus | Claim | Proof |
|---|---|---|
| Build Your Own Dataset (3) | ✅ | `data/humidity_harrisburg.csv` — authored hourly humidity forecast for LOC-WARE-001, Dec 11–25 2026, consumed by Task 3 |
| Embedded Python (3) | ✅ | `src/cls/HolidayRush/EmbeddedPython.cls` runs `src/python/holiday_rush.py` inside IRIS, querying `SC_Data.*` live via `iris.sql.exec` for KPI, FEFO and dashboard |
| Docker Container Usage (2) | ✅ | `docker-compose.yml` launches SCO CE 2026.1-1.7.3 with the app mounted; commands above |
| IPM Package Deployment (2) | ✅ | `module.xml` in repo root; install command above |
| Business Intelligence Visualization (3) | — | not claimed |
| Online Demo (2) | — | not claimed |
| Implement a Community Idea (4) | — | not claimed |
| Find a Bug in SCO (≤3) | — | not claimed |
| Complete the Survey (1) | — | not claimed |
| First/Second Article (2+1) | — | not claimed |
| Video (3) | — | not claimed |

## License

MIT
