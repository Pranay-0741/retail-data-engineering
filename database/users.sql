-- Replace the example passwords before execution.
-- Do not commit actual credentials to Git.

CREATE USER IF NOT EXISTS
    'retail_etl'@'localhost'
    IDENTIFIED BY 'REPLACE_WITH_ETL_PASSWORD';

CREATE USER IF NOT EXISTS
    'retail_bi'@'localhost'
    IDENTIFIED BY 'REPLACE_WITH_BI_PASSWORD';


-- ETL and Streamlit permissions

GRANT SELECT, INSERT, UPDATE
ON retail_dw.*
TO 'retail_etl'@'localhost';


-- Power BI read-only permissions

GRANT SELECT
ON retail_dw.*
TO 'retail_bi'@'localhost';


-- Verify permissions

SHOW GRANTS FOR 'retail_etl'@'localhost';

SHOW GRANTS FOR 'retail_bi'@'localhost';