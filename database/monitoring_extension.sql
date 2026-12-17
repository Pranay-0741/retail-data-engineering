/*creating submission_deadline table*/

USE retail_dw;

CREATE TABLE IF NOT EXISTS submission_deadline (

    outlet_id VARCHAR(20) NOT NULL,
    business_date DATE NOT NULL,

    deadline_utc DATETIME NOT NULL,
    timezone VARCHAR(100) NOT NULL,
    collection_time_local TIME NOT NULL,
    generated_at_utc DATETIME NOT NULL,

    PRIMARY KEY (outlet_id, business_date),

    CONSTRAINT fk_deadline_outlet
        FOREIGN KEY (outlet_id)
        REFERENCES dim_outlet(outlet_id),

    CONSTRAINT fk_deadline_date
        FOREIGN KEY (business_date)
        REFERENCES dim_date(business_date),

    INDEX idx_deadline_utc (deadline_utc)

) ENGINE = InnoDB;

