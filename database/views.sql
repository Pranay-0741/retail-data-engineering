
USE retail_dw;


-- =============================================
-- 1. EXPECTED BUSINESS DATES
-- =============================================

CREATE OR REPLACE VIEW vw_expected_submissions AS

SELECT
    o.outlet_id,
    o.outlet_name,
    o.country,
    o.region,
    o.timezone,
    o.collection_interval_hours,
    o.collection_time_local,
    d.business_date

FROM dim_outlet o

CROSS JOIN dim_date d

WHERE d.business_date >= o.activation_date

AND (
    o.deactivation_date IS NULL
    OR d.business_date <= o.deactivation_date
)

AND FIND_IN_SET(
    d.day_of_week,
    o.operating_days
) > 0

AND (
    o.closure_dates IS NULL
    OR JSON_CONTAINS(
        o.closure_dates,
        JSON_QUOTE(
            DATE_FORMAT(d.business_date, '%Y-%m-%d')
        )
    ) = 0
);


-- =============================================
-- 2. SUBMISSION STATUS
-- =============================================

CREATE OR REPLACE VIEW vw_submission_status AS

SELECT
    e.*,

    f.collection_timestamp_utc,
    f.processing_status,
    f.sales_transactions,

    CASE
        WHEN f.outlet_id IS NULL THEN 'MISSING'
        WHEN f.sales_transactions = 0 THEN 'ZERO'
        ELSE 'RECEIVED'
    END AS submission_status,

    sd.deadline_utc,
    sd.generated_at_utc AS deadline_generated_at_utc

FROM vw_expected_submissions e

LEFT JOIN fact_outlet_daily f
    ON e.outlet_id = f.outlet_id
    AND e.business_date = f.business_date

LEFT JOIN submission_deadline sd
    ON e.outlet_id = sd.outlet_id
    AND e.business_date = sd.business_date
    AND e.timezone = sd.timezone
    AND e.collection_time_local =
        sd.collection_time_local;

-- =============================================
-- 3. MISSING SUBMISSIONS
-- =============================================

CREATE OR REPLACE VIEW vw_missing_submissions AS

SELECT *
FROM vw_submission_status
WHERE submission_status = 'MISSING';


-- =============================================
-- 4. DAILY COLLECTION COVERAGE
-- =============================================

CREATE OR REPLACE VIEW vw_daily_coverage AS

SELECT
    business_date,
    country,
    region,

    COUNT(*) AS expected_submissions,

    SUM(
        submission_status <> 'MISSING'
    ) AS received_submissions,

    SUM(
        submission_status = 'MISSING'
    ) AS missing_submissions,

    SUM(
        submission_status = 'ZERO'
    ) AS zero_submissions,

    ROUND(
        100.0 * SUM(
            submission_status <> 'MISSING'
        ) / COUNT(*),
        2
    ) AS coverage_percentage

FROM vw_submission_status

GROUP BY
    business_date,
    country,
    region;


-- =============================================
-- 5. OUTLET COLLECTION HEALTH
-- =============================================

CREATE OR REPLACE VIEW vw_outlet_health AS

SELECT
    o.outlet_id,
    o.outlet_name,
    o.country,
    o.region,
    o.timezone,
    o.is_active,

    o.collection_interval_hours,
    o.collection_time_local,

    o.last_collection_attempt_utc,
    o.last_successful_collection_utc,

    (
        SELECT MAX(f.business_date)
        FROM fact_outlet_daily f
        WHERE f.outlet_id = o.outlet_id
    ) AS latest_business_date,

    (
        SELECT l.status
        FROM ingestion_log l
        WHERE l.outlet_id = o.outlet_id
        ORDER BY l.batch_id DESC
        LIMIT 1
    ) AS latest_batch_status

FROM dim_outlet o;


-- =============================================
-- 6. INGESTION EXCEPTIONS
-- =============================================

CREATE OR REPLACE VIEW vw_ingestion_exceptions AS

SELECT
    l.batch_id,
    l.outlet_id,
    o.country,
    o.region,
    l.source_file,
    l.ingestion_mode,
    l.status,
    l.started_at_utc,
    l.completed_at_utc,
    l.rows_rejected,
    l.error_message,
    l.validation_details

FROM ingestion_log l

JOIN dim_outlet o
    ON l.outlet_id = o.outlet_id

WHERE l.status IN (
    'FAILED',
    'PARTIAL',
    'REJECTED'
);


-- =============================================
-- 7. POWER BI REFRESH HEALTH
-- =============================================

CREATE OR REPLACE VIEW vw_refresh_health AS

SELECT
    COUNT(*) AS total_requests,

    COALESCE(SUM(status = 'PENDING'), 0)
        AS pending_requests,

    COALESCE(SUM(status = 'FAILED'), 0)
        AS failed_requests,

    MAX(
        CASE
            WHEN status = 'SUCCESS'
            THEN completed_at_utc
        END
    ) AS last_successful_refresh_utc,

    MAX(requested_at_utc)
        AS latest_refresh_request_utc

FROM refresh_log;
-------------------------------------------------------------------
