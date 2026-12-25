/// Embedded Python bridge: runs the tested pure-Python core
/// (src/python/holiday_rush.py) inside IRIS, reading Supply Chain
/// Orchestrator's own SC_Data tables directly via iris.sql.exec
/// (holiday_rush.ScoSource). No CSV snapshot is involved on this path;
/// the only file read is the authored humidity forecast dataset.
/// Load in the SC namespace so SC_Data.* resolves.
Class HolidayRush.EmbeddedPython Extends %RegisteredObject
{

Parameter HUMIDITYCSV = "/opt/holiday-rush/data/humidity_harrisburg.csv";

/// Board page markup. The page itself holds no data: it fetches
/// GET /dashboard (live SC_Data) in the browser on load/refresh.
ClassMethod BoardHTML() As %String [ Language = python ]
{
    with open("/opt/holiday-rush/dashboard/index.html", encoding="utf-8") as fh:
        return fh.read()
}

/// Live-interface proof: row counts of the SC_Data tables the board reads.
ClassMethod HealthJSON() As %String [ Language = python ]
{
    import json, sys
    sys.path.insert(0, "/opt/holiday-rush/src/python")
    import holiday_rush
    return json.dumps(holiday_rush.ScoSource().health())
}

/// Full Monday-morning dashboard summary as JSON, from live SCO tables.
ClassMethod DashboardJSON() As %String [ Language = python ]
{
    import json, sys
    sys.path.insert(0, "/opt/holiday-rush/src/python")
    import holiday_rush
    return json.dumps(holiday_rush.dashboard(
        holiday_rush.ScoSource(),
        "/opt/holiday-rush/data/humidity_harrisburg.csv"))
}

/// Supplier on-time-delivery KPI rows as JSON (Task 1), from
/// SC_Data.Supplier + SC_Data.SupplyShipment.
ClassMethod SupplierOTDJSON() As %String [ Language = python ]
{
    import json, sys
    sys.path.insert(0, "/opt/holiday-rush/src/python")
    import holiday_rush
    return json.dumps(holiday_rush.supplier_otd(holiday_rush.ScoSource()))
}

/// Next shippable FEFO lot for one part as JSON, "" when none (Task 2),
/// from SC_Data.ProductInventory.
ClassMethod NextLotJSON(productId As %String) As %String [ Language = python ]
{
    import json, sys
    sys.path.insert(0, "/opt/holiday-rush/src/python")
    import holiday_rush
    lot = holiday_rush.next_lot(holiday_rush.ScoSource(), productId)
    return json.dumps(lot) if lot else ""
}

/// Humidity alert windows (issue payloads) as JSON (Task 3).
/// Input is the authored humidity forecast dataset, by design.
ClassMethod HumidityAlertsJSON() As %String [ Language = python ]
{
    import json, sys
    sys.path.insert(0, "/opt/holiday-rush/src/python")
    import holiday_rush
    return json.dumps(holiday_rush.humidity_alerts(
        "/opt/holiday-rush/data/humidity_harrisburg.csv"))
}

}
