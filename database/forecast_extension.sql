USE retail_dw;

CREATE TABLE IF NOT EXISTS fact_outlet_forecast (

    outlet_id VARCHAR(20) NOT NULL,
    forecast_month DATE NOT NULL,

    baseline_month DATE NOT NULL,
    baseline_transactions BIGINT UNSIGNED NOT NULL,

    annual_transactions_2025 BIGINT UNSIGNED NOT NULL,
    annual_transactions_2026 BIGINT UNSIGNED NOT NULL,

    annual_growth_rate DECIMAL(20,10) NOT NULL,

    forecast_transactions BIGINT UNSIGNED NOT NULL,

    training_start_date DATE NOT NULL,
    training_end_date DATE NOT NULL,

    forecast_method VARCHAR(100) NOT NULL,
    generated_at_utc DATETIME NOT NULL,

    PRIMARY KEY (
        outlet_id,
        forecast_month
    ),

    CONSTRAINT fk_forecast_outlet
        FOREIGN KEY (outlet_id)
        REFERENCES dim_outlet(outlet_id),

    CONSTRAINT fk_forecast_date
        FOREIGN KEY (forecast_month)
        REFERENCES dim_date(business_date),

    INDEX idx_forecast_month (
        forecast_month
    )

) ENGINE = InnoDB;