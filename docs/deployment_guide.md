# Deployment and configuration

## Prerequisites
Windows, Python 3 with venv, MySQL 8 Server and Workbench, Power BI Desktop and compatible MySQL connector, Git. Use a local account with administrator privileges only for schema provisioning. Install dependencies from the repository requirements file.

```bash
python -m venv .venv
source .venv/Scripts/activate
pip install -r requirements.txt
cp .env.example .env
```

Edit `.env` locally: DB_HOST=localhost, DB_PORT=3306, DB_NAME=retail_dw, DB_USER=retail_etl, DB_PASSWORD=<your local password>. Never commit `.env`. Replace example passwords in a local copy of users.sql before executing; do not commit that edited copy.

## Fresh database only
Execute in MySQL Workbench as administrator, in order:
1. database/schema.sql
2. database/users.sql (local password substitutions)
3. database/monitoring_extension.sql
4. database/forecast_extension.sql
5. database/views.sql
6. database/refresh_extension.sql (must follow views.sql)

The ETL account requires DELETE on the two derived tables because deadline synchronization and forecast generation replace obsolete records. Execute these grants as administrator if not already present:
```sql
GRANT DELETE ON retail_dw.submission_deadline TO 'retail_etl'@'localhost';
GRANT DELETE ON retail_dw.fact_outlet_forecast TO 'retail_etl'@'localhost';
```

```bash
python src/db.py
python src/generate_data.py --outlets 56 --output baseline
python src/load_dimensions.py
python src/etl.py
python src/sync_deadlines.py
python src/forecast.py
```
Do not regenerate or reload baseline configuration into the existing completed warehouse without backup: configuration upserts can alter existing settings. Fresh setup produces baseline data, not the original audit history. To reproduce expansion, first register IND005 through the analyst UI (activation 2027-01-01, India, Asia/Kolkata, Mon–Sat, closure 2027-01-26, interval 12 hours, local time 02:00, source data/sources/IND005), then generate the separate scale dataset and run the expansion script. Demonstration records and audit history require replay of the original scenarios or a separately transferred database backup.

```bash
python src/generate_data.py --outlets 500 --output scale_test
python src/scale_expand.py --mode expand
python src/scale_expand.py --mode duplicates
python src/sync_deadlines.py
python src/forecast.py
```

## Application and BI
Run `run_app.bat` or `python -m streamlit run src/app.py --server.address 127.0.0.1`. Use the four operational tabs. Open the PBIX, set MySQL source to localhost / retail_dw, authenticate as retail_bi, refresh, then record the refresh outcome in the application. Refresh again to import audit changes.

## Automation
In Windows Task Scheduler create a recurring task (e.g. hourly) pointing to the absolute path of run_scheduler.bat, with project root as Start in. Disable overlapping task instances. The dispatcher checks outlet-specific intervals and local collection schedules. Inspect logs/scheduler.log. Disable the task during controlled tests and maintenance; re-enable after verification. Keep the machine running for scheduled execution.

## Verification
Run database/reconciliation.sql; adapt date and outlet filters to the intended scenario. Confirm unique outlet/date grain, coverage, snapshot and transaction totals, forecast eligibility and refresh history. A fresh deployment has different audit IDs and timestamps from the submitted demonstration.
