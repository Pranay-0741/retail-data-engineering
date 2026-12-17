# Operational maintenance SOP

## Daily operation
1. Verify scheduler execution and logs; inspect outlet health and overdue submissions in Streamlit.
2. Review rejected/partial/failed ingestion batches and retained validation details. Missing is not zero; check source availability and operating calendars.
3. For manual collection select outlet, upload the standardized CSV and record analyst identity. Preserve the original file for traceability.
4. Retry failed batches after resolving the cause. Do not manually edit fact rows. Identical payloads are skipped; conflicting payloads require approval.
5. Review corrections using existing values and reason; approve only after verifying source evidence. Audit stores old/new values and real UTC timestamps.
6. Capture pending refresh IDs, refresh Power BI, record success/failure for those IDs only. For failure, retain error, create a retry attempt and refresh again. Refresh once more to import audit updates.

## Configuration changes
Register outlets via UI with unique ID, country, region, IANA time zone, source path, interval, local collection time, operating weekdays, closures and activation date. Ensure CSV export location exists. Synchronize deadlines after changes; historical calendar edits can alter historical coverage. Regenerate forecasts after historical corrections or outlet expansion. Forecast horizon is fixed Jan–Jun 2027.

## Recovery and security
Pause scheduled work before database maintenance. Back up schema and data outside Git, including logs and audit tables. Restore only after confirming target and backup integrity. Keep MySQL local, restrict BI to SELECT and ETL to required DML. Streamlit analyst name is an audit label, not authentication. Do not expose localhost app to public networks without authentication and TLS. Rotate exposed credentials. Keep backups, .env, local logs and virtual environments out of Git.

## Scale operations
The expansion runner protects existing configurations and processes only the new cohort. If interrupted, inspect batch logs and source files before rerun; committed records are skipped. Do not regenerate source files in place. Deadline synchronization materializes expected dates and may become costly at larger scale; benchmark before increasing scheduling frequency. Monitor storage, query latency and refresh time.
