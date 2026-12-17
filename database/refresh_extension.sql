USE retail_dw;

-- Latest refresh attempt for each ingestion batch

CREATE OR REPLACE VIEW vw_latest_refresh_attempt AS

SELECT r.*

FROM refresh_log r

WHERE NOT EXISTS (

    SELECT 1

    FROM refresh_log newer

    WHERE newer.batch_id <=> r.batch_id

      AND newer.refresh_id > r.refresh_id

);


-- Extended refresh health monitoring

CREATE OR REPLACE VIEW vw_refresh_health AS

SELECT

    COUNT(*) AS total_requests,

    COALESCE(
        SUM(status = 'PENDING'), 0
    ) AS pending_requests,

    COALESCE(
        SUM(status = 'FAILED'), 0
    ) AS failed_requests,

    MAX(
        CASE
            WHEN status = 'SUCCESS'
            THEN completed_at_utc
        END
    ) AS last_successful_refresh_utc,

    MAX(requested_at_utc)
        AS latest_refresh_request_utc,

    COALESCE(
        SUM(status = 'SUCCESS'), 0
    ) AS successful_requests,

    (
        SELECT COUNT(*)

        FROM vw_latest_refresh_attempt

        WHERE status = 'FAILED'

    ) AS unresolved_failures

FROM refresh_log;