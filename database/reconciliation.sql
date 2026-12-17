/*Verify record count and coverage*/
USE retail_dw;

SELECT
    COUNT(*) AS total_records,
    COUNT(DISTINCT outlet_id) AS total_outlets,
    MIN(business_date) AS first_date,
    MAX(business_date) AS last_date
FROM fact_outlet_daily;

/*Verify outlet-level completeness*/
SELECT
    outlet_id,
    COUNT(*) AS total_records
FROM fact_outlet_daily
GROUP BY outlet_id
HAVING COUNT(*) <> 730;

/*Verify duplicate prevention*/
SELECT
    outlet_id,
    business_date,
    COUNT(*) AS duplicate_count
FROM fact_outlet_daily
GROUP BY outlet_id, business_date
HAVING COUNT(*) > 1;

/*Verify ingestion logs*/
SELECT
    status,
    COUNT(*) AS total_batches,
    SUM(rows_read) AS records_read,
    SUM(rows_inserted) AS records_inserted,
    SUM(rows_skipped) AS records_skipped,
    SUM(rows_rejected) AS records_rejected
FROM ingestion_log
GROUP BY status;

/*Verify business data*/
SELECT
    o.country,
    COUNT(DISTINCT f.outlet_id) AS outlets,
    SUM(f.sales_transactions) AS total_transactions,
    SUM(f.invoices_generated) AS total_invoices,
    SUM(f.refund_transactions) AS total_refunds,
    SUM(f.online_orders) AS total_online_orders
FROM fact_outlet_daily f
JOIN dim_outlet o
    ON f.outlet_id = o.outlet_id
GROUP BY o.country
ORDER BY total_transactions DESC;

/*Verify refresh requests*/
SELECT
    status,
    COUNT(*) AS total_requests
FROM refresh_log
GROUP BY status;

/*Verify accepted and corrected records*/
SELECT
    outlet_id,
    business_date,
    sales_transactions,
    processing_status
FROM fact_outlet_daily
WHERE outlet_id = 'IND001'
  AND business_date >= '2027-01-01'
ORDER BY business_date;

/*Verify correction audit*/
SELECT
    correction_id,
    outlet_id,
    business_date,
    old_values,
    new_values,
    correction_reason,
    corrected_by,
    corrected_at_utc
FROM correction_audit
ORDER BY correction_id DESC;

/*Verify failure and retry*/
SELECT
    batch_id,
    outlet_id,
    ingestion_mode,
    status,
    rows_inserted,
    rows_updated,
    error_message
FROM ingestion_log
WHERE outlet_id = 'IND001'
ORDER BY batch_id DESC
LIMIT 10;

/*Verify historical data remains intact*/
SELECT COUNT(*) AS historical_records
FROM fact_outlet_daily
WHERE business_date BETWEEN
    '2025-01-01' AND '2026-12-31';
