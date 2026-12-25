/// IRIS REST API for the Monday Rush Board (Task 2 is the headline route).
/// Mount as a web application, e.g. /holiday-rush, dispatch class
/// HolidayRush.REST, in the SC namespace. All data routes read SCO's
/// SC_Data tables live; /health reports their row counts.
Class HolidayRush.REST Extends %CSP.REST
{

Parameter CONTENTTYPE = "application/json";

XData UrlMap
{
<Routes>
  <Route Url="/health" Method="GET" Call="Health"/>
  <Route Url="/dashboard" Method="GET" Call="Dashboard"/>
  <Route Url="/suppliers/otd" Method="GET" Call="SupplierOTD"/>
  <Route Url="/lots/next/:productId" Method="GET" Call="NextLot"/>
  <Route Url="/humidity/alerts" Method="GET" Call="HumidityAlerts"/>
</Routes>
}

ClassMethod Health() As %Status
{
    Write ##class(HolidayRush.EmbeddedPython).HealthJSON()
    Quit $$$OK
}

ClassMethod Dashboard() As %Status
{
    Write ##class(HolidayRush.EmbeddedPython).DashboardJSON()
    Quit $$$OK
}

ClassMethod SupplierOTD() As %Status
{
    Write ##class(HolidayRush.EmbeddedPython).SupplierOTDJSON()
    Quit $$$OK
}

ClassMethod NextLot(productId As %String) As %Status
{
    Set json = ##class(HolidayRush.EmbeddedPython).NextLotJSON(productId)
    If json = "" {
        Set %response.Status = "404 Not Found"
        Write {"error":"no shippable lot for product","productId":(productId)}.%ToJSON()
    } Else {
        Write json
    }
    Quit $$$OK
}

ClassMethod HumidityAlerts() As %Status
{
    Write ##class(HolidayRush.EmbeddedPython).HumidityAlertsJSON()
    Quit $$$OK
}

}
