/// Embedded Python bridge: runs the tested pure-Python core
/// (src/python/holiday_rush.py) inside IRIS so the same logic that the
/// unit tests verify also serves the SCO namespace.
Class HolidayRush.EmbeddedPython Extends %RegisteredObject
{

/// Directory holding the CrunchCo snapshot CSVs inside the container.
Parameter DATADIR = "/opt/holiday-rush/data/crunchco";

Parameter HUMIDITYCSV = "/opt/holiday-rush/data/humidity_harrisburg.csv";

/// Full Monday-morning dashboard summary as JSON.
ClassMethod DashboardJSON() As %String [ Language = python ]
{
    import json, sys
    sys.path.insert(0, "/opt/holiday-rush/src/python")
    import holiday_rush
    return json.dumps(holiday_rush.dashboard(
        "/opt/holiday-rush/data/crunchco",
        "/opt/holiday-rush/data/humidity_harrisburg.csv"))
}

/// Supplier on-time-delivery KPI rows as JSON (Task 1).
ClassMethod SupplierOTDJSON() As %String [ Language = python ]
{
    import json, sys
    sys.path.insert(0, "/opt/holiday-rush/src/python")
    import holiday_rush
    return json.dumps(holiday_rush.supplier_otd("/opt/holiday-rush/data/crunchco"))
}

/// Next shippable FEFO lot for one part as JSON, "" when none (Task 2).
ClassMethod NextLotJSON(productId As %String) As %String [ Language = python ]
{
    import json, sys
    sys.path.insert(0, "/opt/holiday-rush/src/python")
    import holiday_rush
    lot = holiday_rush.next_lot("/opt/holiday-rush/data/crunchco", productId)
    return json.dumps(lot) if lot else ""
}

/// Humidity alert windows (issue payloads) as JSON (Task 3).
ClassMethod HumidityAlertsJSON() As %String [ Language = python ]
{
    import json, sys
    sys.path.insert(0, "/opt/holiday-rush/src/python")
    import holiday_rush
    return json.dumps(holiday_rush.humidity_alerts(
        "/opt/holiday-rush/data/humidity_harrisburg.csv"))
}

}
