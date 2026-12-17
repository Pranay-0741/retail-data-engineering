
-- =============================================
-- RETAIL DATA ENGINEERING PROJECT
-- Centralized Data Warehouse
-- MySQL 8
-- =============================================

CREATE DATABASE IF NOT EXISTS retail_dw
    CHARACTER SET utf8mb4
    COLLATE utf8mb4_0900_ai_ci;

USE retail_dw;


-- =============================================
-- 1. OUTLET DIMENSION
-- =============================================

CREATE TABLE IF NOT EXISTS dim_outlet (

    outlet_id VARCHAR(20) PRIMARY KEY,
    outlet_name VARCHAR(150) NOT NULL,

    country VARCHAR(100) NOT NULL,
    region VARCHAR(100) NOT NULL,
    timezone VARCHAR(100) NOT NULL,

    source_path VARCHAR(500) NOT NULL,

    collection_interval_hours SMALLINT UNSIGNED
        NOT NULL DEFAULT 24,

    collection_time_local TIME
        NOT NULL DEFAULT '02:00:00',

    operating_days VARCHAR(20)
        NOT NULL DEFAULT '1,2,3,4,5,6,7',

    closure_dates JSON,

    activation_date DATE NOT NULL,
    deactivation_date DATE,

    is_active BOOLEAN NOT NULL DEFAULT TRUE,

    last_collection_attempt_utc DATETIME,
    last_successful_collection_utc DATETIME,

    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,

    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        ON UPDATE CURRENT_TIMESTAMP,

    CONSTRAINT chk_collection_interval
        CHECK (collection_interval_hours > 0),

    CONSTRAINT chk_outlet_dates
        CHECK (
            deactivation_date IS NULL
            OR deactivation_date >= activation_date
        ),

    INDEX idx_outlet_geography (region, country),
    INDEX idx_outlet_active (is_active)

) ENGINE = InnoDB;


-- =============================================
-- 2. DATE DIMENSION
-- =============================================

CREATE TABLE IF NOT EXISTS dim_date (

    business_date DATE PRIMARY KEY,

    calendar_year SMALLINT NOT NULL,
    calendar_quarter TINYINT NOT NULL,
    month_number TINYINT NOT NULL,
    month_name VARCHAR(15) NOT NULL,
    year_month_label CHAR(7) NOT NULL,

    day_of_month TINYINT NOT NULL,
    day_of_week TINYINT NOT NULL,
    day_name VARCHAR(15) NOT NULL,

    is_weekend BOOLEAN NOT NULL,

    INDEX idx_date_year_month (
        calendar_year, month_number
    )

) ENGINE = InnoDB;


-- =============================================
-- 3. INGESTION LOG
-- =============================================

CREATE TABLE IF NOT EXISTS ingestion_log (

    batch_id BIGINT UNSIGNED AUTO_INCREMENT
        PRIMARY KEY,

    outlet_id VARCHAR(20) NOT NULL,

    source_file VARCHAR(500) NOT NULL,
    file_hash CHAR(64),

    ingestion_mode ENUM(
        'AUTOMATED',
        'MANUAL',
        'RETRY',
        'CORRECTION'
    ) NOT NULL,

    status ENUM(
        'RUNNING',
        'SUCCESS',
        'PARTIAL',
        'FAILED',
        'DUPLICATE',
        'REJECTED'
    ) NOT NULL DEFAULT 'RUNNING',

    started_at_utc DATETIME NOT NULL,
    completed_at_utc DATETIME,

    rows_read INT UNSIGNED DEFAULT 0,
    rows_inserted INT UNSIGNED DEFAULT 0,
    rows_updated INT UNSIGNED DEFAULT 0,
    rows_skipped INT UNSIGNED DEFAULT 0,
    rows_rejected INT UNSIGNED DEFAULT 0,

    error_message TEXT,
    validation_details JSON,

    triggered_by VARCHAR(100) NOT NULL,

    CONSTRAINT fk_ingestion_outlet
        FOREIGN KEY (outlet_id)
        REFERENCES dim_outlet(outlet_id),

    INDEX idx_ingestion_outlet_status (
        outlet_id, status
    ),

    INDEX idx_ingestion_file (
        outlet_id, file_hash, status
    ),

    INDEX idx_ingestion_time (started_at_utc)

) ENGINE = InnoDB;


-- =============================================
-- 4. DAILY OUTLET FACT TABLE
-- =============================================

CREATE TABLE IF NOT EXISTS fact_outlet_daily (

    outlet_id VARCHAR(20) NOT NULL,
    business_date DATE NOT NULL,

    -- Snapshot metrics
    registered_customers BIGINT UNSIGNED NOT NULL,
    active_customers BIGINT UNSIGNED NOT NULL,
    registered_products BIGINT UNSIGNED NOT NULL,

    -- Additive daily activity metrics
    sales_transactions BIGINT UNSIGNED NOT NULL,
    invoices_generated BIGINT UNSIGNED NOT NULL,
    refund_transactions BIGINT UNSIGNED NOT NULL,
    online_orders BIGINT UNSIGNED NOT NULL,
    online_cancellations BIGINT UNSIGNED NOT NULL,

    -- Collection metadata
    collection_timestamp_utc DATETIME NOT NULL,

    processing_status ENUM(
        'VALIDATED',
        'CORRECTED',
        'CONFIRMED_ZERO'
    ) NOT NULL DEFAULT 'VALIDATED',

    payload_hash CHAR(64) NOT NULL,
    batch_id BIGINT UNSIGNED NOT NULL,

    PRIMARY KEY (outlet_id, business_date),

    CONSTRAINT fk_fact_outlet
        FOREIGN KEY (outlet_id)
        REFERENCES dim_outlet(outlet_id),

    CONSTRAINT fk_fact_date
        FOREIGN KEY (business_date)
        REFERENCES dim_date(business_date),

    CONSTRAINT fk_fact_batch
        FOREIGN KEY (batch_id)
        REFERENCES ingestion_log(batch_id),

    CONSTRAINT chk_active_customers
        CHECK (
            active_customers <= registered_customers
        ),

    INDEX idx_fact_date (business_date),
    INDEX idx_fact_collection (
        collection_timestamp_utc
    )

) ENGINE = InnoDB;


-- =============================================
-- 5. CORRECTION AUDIT
-- =============================================

CREATE TABLE IF NOT EXISTS correction_audit (

    correction_id BIGINT UNSIGNED AUTO_INCREMENT
        PRIMARY KEY,

    outlet_id VARCHAR(20) NOT NULL,
    business_date DATE NOT NULL,

    batch_id BIGINT UNSIGNED NOT NULL,

    old_values JSON NOT NULL,
    new_values JSON NOT NULL,

    correction_reason TEXT NOT NULL,
    corrected_by VARCHAR(100) NOT NULL,
    corrected_at_utc DATETIME NOT NULL,

    CONSTRAINT fk_correction_fact
        FOREIGN KEY (outlet_id, business_date)
        REFERENCES fact_outlet_daily(
            outlet_id, business_date
        ),

    CONSTRAINT fk_correction_batch
        FOREIGN KEY (batch_id)
        REFERENCES ingestion_log(batch_id),

    INDEX idx_correction_time (corrected_at_utc)

) ENGINE = InnoDB;


-- =============================================
-- 6. POWER BI REFRESH LOG
-- =============================================

CREATE TABLE IF NOT EXISTS refresh_log (

    refresh_id BIGINT UNSIGNED AUTO_INCREMENT
        PRIMARY KEY,

    batch_id BIGINT UNSIGNED,

    requested_at_utc DATETIME NOT NULL,
    completed_at_utc DATETIME,

    status ENUM(
        'PENDING',
        'SUCCESS',
        'FAILED'
    ) NOT NULL DEFAULT 'PENDING',

    refresh_mode ENUM(
        'MANUAL',
        'AUTOMATED'
    ) NOT NULL DEFAULT 'MANUAL',

    triggered_by VARCHAR(100) NOT NULL,
    error_message TEXT,

    CONSTRAINT fk_refresh_batch
        FOREIGN KEY (batch_id)
        REFERENCES ingestion_log(batch_id),

    INDEX idx_refresh_status (status),
    INDEX idx_refresh_time (requested_at_utc)

) ENGINE = InnoDB;


-- =============================================
-- VERIFY SCHEMA
-- =============================================

SHOW TABLES;
