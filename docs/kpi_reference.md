# Power BI KPI and DAX reference

The model uses active single-direction dimension-to-fact relationships. Dim Date filters Fact Daily and Submission Status; Dim Outlet filters those tables plus Ingestion Log, Correction Audit, Outlet Health and Fact Forecast. Refresh Log is disconnected and filtered by batch IDs using TREATAS. Forecast has no historical date relationship. Monitoring Mode and Simulation Date are disconnected controls.

| KPI | Definition / aggregation |
|---|---|
| Total Sales Transactions | SUM Fact Daily[sales_transactions] |
| Total Invoices | SUM invoices_generated |
| Total Refunds | SUM refund_transactions |
| Total Online Orders | SUM online_orders |
| Total Online Cancellations | SUM online_cancellations |
| Registered Outlets | DISTINCTCOUNT Dim Outlet[outlet_id] |
| Reporting Outlets | DISTINCTCOUNT Fact Daily[outlet_id] |
| Expected Outlets | DISTINCTCOUNT Submission Status[outlet_id] |
| Expected Submissions | COUNTROWS Submission Status |
| Received Submissions | Count RECEIVED or ZERO |
| Missing Submissions | Expected minus received |
| Collection Coverage % | Received / expected |
| Confirmed Zero Submissions | Count ZERO |
| Registered Customers / Active Customers / Registered Products | Sum latest available snapshot per outlet as of selected end date |
| Active Customer Ratio % | Active / registered customers |
| Refund Rate % | Refunds / sales |
| Online Cancellation Rate % | Cancellations / online orders |
| Online Order Share % | Online orders / sales |
| Invoice Generation Rate % | Invoices / sales |
| Net Online Orders | Orders minus cancellations |
| Outlet Reporting Coverage % | Reporting / expected outlets |
| Complete Reporting Days | Expected > 0 and missing = 0 |
| Incomplete Reporting Days | Expected > 0 and missing > 0 |
| Average Daily Transactions | Average consolidated daily sales on complete dates |
| Peak Daily Transactions | Maximum consolidated daily sales on complete dates |
| Peak Transaction Date | Earliest date tied for peak |
| Peak to Average Ratio | Peak / average |
| Transactions per Reporting Outlet | Sales / reporting outlets |
| Customer MoM / YoY | Snapshot growth vs prior month/year as-of date, preserving month-end |
| Sales MoM / YoY | Shifted period growth; comparable measures require complete calendar and coverage |
| Outlet Sales Rank | Dense rank within selected outlet context |
| Outlet Sales Contribution % | Outlet sales / selected total |
| Overdue Submissions | Missing with deadline <= monitoring clock |
| Not Yet Due Submissions | Missing with deadline > monitoring clock |
| Missing Deadline Configurations | Missing with null deadline |
| Deadline Reconciliation Check | Missing minus overdue, not yet due and missing deadline counts |
| Failed Ingestion Batches | Count FAILED |
| Rejected Ingestion Batches | Count REJECTED |
| Total Corrections | Count correction audit rows |
| Refresh monitoring | Count attempts by status; latest attempt per batch distinguishes unresolved from historical failures |
| Forecast Transactions | SUM forecast_transactions |
| Forecast Baseline Transactions | SUM baseline_transactions |
| Forecast Growth % | (Forecast - baseline) / baseline |
| Forecast Eligible Outlets | DISTINCTCOUNT Fact Forecast[outlet_id] |
| Forecast Outlet Coverage % | Eligible / registered outlets |

## Representative DAX definitions
```dax
Total Sales Transactions = SUM('Fact Daily'[sales_transactions])
Expected Submissions = COUNTROWS('Submission Status')
Received Submissions = COALESCE(CALCULATE(COUNTROWS('Submission Status'), 'Submission Status'[submission_status] IN {"RECEIVED", "ZERO"}),0)
Missing Submissions = [Expected Submissions] - [Received Submissions]
Collection Coverage % = DIVIDE([Received Submissions],[Expected Submissions])
Reporting Date = MAX('Dim Date'[business_date])
Registered Customers =
VAR AsOfDate = [Reporting Date]
RETURN SUMX(VALUES('Dim Outlet'[outlet_id]),
 VAR LatestDate = CALCULATE(MAX('Fact Daily'[business_date]),REMOVEFILTERS('Dim Date'),'Fact Daily'[business_date]<=AsOfDate)
 RETURN IF(NOT ISBLANK(LatestDate),CALCULATE(SUM('Fact Daily'[registered_customers]),REMOVEFILTERS('Dim Date'),'Fact Daily'[business_date]=LatestDate)))
Average Daily Transactions = AVERAGEX(FILTER(VALUES('Dim Date'[business_date]),[Expected Submissions]>0 && [Missing Submissions]=0),[Total Sales Transactions])
Peak Daily Transactions = MAXX(FILTER(VALUES('Dim Date'[business_date]),[Expected Submissions]>0 && [Missing Submissions]=0),[Total Sales Transactions])
Forecast Transactions = SUM('Fact Forecast'[forecast_transactions])
Forecast Growth % = DIVIDE([Forecast Transactions]-[Forecast Baseline Transactions],[Forecast Baseline Transactions])
```
These are documented definitions and representative expressions from the implementation discussions, not an automated export of the final PBIX. Snapshot counts may include stale last-known values; they are not unique global customer counts. Comparable growth is not same-store growth. Forecast and audit logs intentionally ignore the historical date slicer. Undefined ratios remain blank.
