# Warehouse data dictionary

MySQL 8 / InnoDB. DDL in database/ is authoritative. UTC audit timestamps are separate from local business dates.

## `dim_outlet`
| Field | SQL type |
|---|---|
| `outlet_id` | VARCHAR |
| `outlet_name` | VARCHAR |
| `country` | VARCHAR |
| `region` | VARCHAR |
| `timezone` | VARCHAR |
| `source_path` | VARCHAR |
| `collection_interval_hours` | SMALLINT UNSIGNED |
| `collection_time_local` | TIME |
| `operating_days` | VARCHAR |
| `closure_dates` | JSON |
| `activation_date` | DATE |
| `deactivation_date` | DATE |
| `is_active` | BOOLEAN |
| `last_collection_attempt_utc` | DATETIME |
| `last_successful_collection_utc` | DATETIME |
| `created_at` | TIMESTAMP |
| `updated_at` | TIMESTAMP |
## `dim_date`
| Field | SQL type |
|---|---|
| `business_date` | DATE |
| `calendar_year` | SMALLINT |
| `calendar_quarter` | TINYINT |
| `month_number` | TINYINT |
| `month_name` | VARCHAR |
| `year_month_label` | CHAR |
| `day_of_month` | TINYINT |
| `day_of_week` | TINYINT |
| `day_name` | VARCHAR |
| `is_weekend` | BOOLEAN |
## `ingestion_log`
| Field | SQL type |
|---|---|
| `batch_id` | BIGINT UNSIGNED |
| `outlet_id` | VARCHAR |
| `source_file` | VARCHAR |
| `file_hash` | CHAR |
| `ingestion_mode` | ENUM |
| `status` | ENUM |
| `started_at_utc` | DATETIME |
| `completed_at_utc` | DATETIME |
| `rows_read` | INT UNSIGNED |
| `rows_inserted` | INT UNSIGNED |
| `rows_updated` | INT UNSIGNED |
| `rows_skipped` | INT UNSIGNED |
| `rows_rejected` | INT UNSIGNED |
| `error_message` | TEXT |
| `validation_details` | JSON |
| `triggered_by` | VARCHAR |
## `fact_outlet_daily`
| Field | SQL type |
|---|---|
| `outlet_id` | VARCHAR |
| `business_date` | DATE |
| `registered_customers` | BIGINT UNSIGNED |
| `active_customers` | BIGINT UNSIGNED |
| `registered_products` | BIGINT UNSIGNED |
| `sales_transactions` | BIGINT UNSIGNED |
| `invoices_generated` | BIGINT UNSIGNED |
| `refund_transactions` | BIGINT UNSIGNED |
| `online_orders` | BIGINT UNSIGNED |
| `online_cancellations` | BIGINT UNSIGNED |
| `collection_timestamp_utc` | DATETIME |
| `processing_status` | ENUM |
| `payload_hash` | CHAR |
| `batch_id` | BIGINT UNSIGNED |
## `correction_audit`
| Field | SQL type |
|---|---|
| `correction_id` | BIGINT UNSIGNED |
| `outlet_id` | VARCHAR |
| `business_date` | DATE |
| `batch_id` | BIGINT UNSIGNED |
| `old_values` | JSON |
| `new_values` | JSON |
| `correction_reason` | TEXT |
| `corrected_by` | VARCHAR |
| `corrected_at_utc` | DATETIME |
## `refresh_log`
| Field | SQL type |
|---|---|
| `refresh_id` | BIGINT UNSIGNED |
| `batch_id` | BIGINT UNSIGNED |
| `requested_at_utc` | DATETIME |
| `completed_at_utc` | DATETIME |
| `status` | ENUM |
| `refresh_mode` | ENUM |
| `triggered_by` | VARCHAR |
| `error_message` | TEXT |
## `submission_deadline`
| Field | SQL type |
|---|---|
| `outlet_id` | VARCHAR |
| `business_date` | DATE |
| `deadline_utc` | DATETIME |
| `timezone` | VARCHAR |
| `collection_time_local` | TIME |
| `generated_at_utc` | DATETIME |
## `fact_outlet_forecast`
| Field | SQL type |
|---|---|
| `outlet_id` | VARCHAR |
| `forecast_month` | DATE |
| `baseline_month` | DATE |
| `baseline_transactions` | BIGINT UNSIGNED |
| `annual_transactions_2025` | BIGINT UNSIGNED |
| `annual_transactions_2026` | BIGINT UNSIGNED |
| `annual_growth_rate` | DECIMAL |
| `forecast_transactions` | BIGINT UNSIGNED |
| `training_start_date` | DATE |
| `training_end_date` | DATE |
| `forecast_method` | VARCHAR |
| `generated_at_utc` | DATETIME |
## Grain and relationships
dim_outlet: one per outlet; dim_date: one per calendar day; fact_outlet_daily and submission_deadline: outlet/date; fact_outlet_forecast: outlet/month; ingestion_log: batch; correction_audit: correction; refresh_log: refresh attempt. Fact records reference outlet, date and ingestion batch. Corrections reference fact and batch. Refresh attempts reference batch.
## Views
vw_expected_submissions applies activation, deactivation, operating weekdays and closures; vw_submission_status joins facts and deadlines, distinguishing MISSING, RECEIVED and ZERO. vw_missing_submissions filters missing; vw_daily_coverage aggregates expected/received; vw_outlet_health exposes collection health; vw_ingestion_exceptions exposes failures/rejections; vw_latest_refresh_attempt and vw_refresh_health track retry outcomes.
