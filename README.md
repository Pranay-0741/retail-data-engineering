# Retail Data Engineering & Business Intelligence

A local, configuration-driven platform for collecting daily aggregate retail statistics, validating and consolidating them in MySQL, and reporting through Power BI. Implemented as a technical assessment by Pranay Matsa, December 2026.

## Results

- Expanded the existing warehouse from 57 to 500 registered outlets across 14 countries and five regions.
- Generated 365,000 synthetic daily records; inserted 323,390 new records without replacing existing outlets, bringing the warehouse to 364,280 fact rows.
- Expansion: 168.394 seconds, 1,920.44 rows/s. Duplicate replay: 97.630 seconds, 323,390 skipped, zero inserts or rejected records.
- Earlier functional demonstrations cover missing data, controlled corrections, transaction rollback, refresh recovery, time zones, and forecasting.

## Architecture

![Architecture](docs/architecture.png)

Python and pandas ingest independent CSV exports into MySQL 8. Streamlit provides analyst operations; Windows Task Scheduler dispatches collection; Power BI Desktop imports warehouse tables and views using a read-only account.

## Quick start

See [deployment guide](docs/deployment_guide.md) for the exact SQL execution order, credentials and reproduction steps. Install Python dependencies from `requirements.txt`, configure `.env` locally, initialize the database, generate or retain source data, load dimensions and run ETL. Launch `run_app.bat` and open `powerbi/Retail_Analytics.pbix` after configuring MySQL credentials.

## Documentation

- [Technical report](docs/Technical_Project_Report.pdf)
- [ER diagram](docs/er_diagram.png)
- [Data dictionary](docs/data_dictionary.md)
- [KPI reference](docs/kpi_reference.md)
- [Deployment guide](docs/deployment_guide.md)
- [Maintenance SOP](docs/maintenance_sop.md)
- [Mandatory test results](docs/test_results.md)
- [Scalability results](docs/scalability_results.md)
- [Mandatory Demonstration Scenarios Report](docs/Mandatory_Demonstration_Scenarios_Report.pdf)

## Scope and limitations

Synthetic aggregate data only; customer and product counts are outlet-level snapshots, not globally deduplicated entities. CSV exports simulate independent POS systems. Power BI Desktop refresh is manually coordinated, not a service API integration. The forecast is an explainable baseline, not a validated predictive model. Scale-specific incremental/failure testing was skipped; earlier functional tests cover those mechanisms. Post-expansion monitoring, forecast and PBIX counts are not independently confirmed in the supplied benchmark screenshots.
