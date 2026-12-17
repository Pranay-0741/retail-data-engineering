
from pathlib import Path

import pandas as pd

from db import get_connection


BASE_DIR = Path(__file__).resolve().parents[1]

CONFIG_FILE = BASE_DIR / "data" / "outlet_config.csv"

START_DATE = "2025-01-01"
END_DATE = "2027-12-31"


def load_outlets(cursor):

    df = pd.read_csv(CONFIG_FILE)

    columns = [
        "outlet_id",
        "outlet_name",
        "country",
        "region",
        "timezone",
        "source_path",
        "collection_interval_hours",
        "collection_time_local",
        "operating_days",
        "activation_date",
        "is_active"
    ]

    records = list(
        df[columns].itertuples(index=False, name=None)
    )

    query = """
        INSERT INTO dim_outlet (
            outlet_id,
            outlet_name,
            country,
            region,
            timezone,
            source_path,
            collection_interval_hours,
            collection_time_local,
            operating_days,
            activation_date,
            is_active
        )
        VALUES (
            %s, %s, %s, %s, %s, %s,
            %s, %s, %s, %s, %s
        )
        ON DUPLICATE KEY UPDATE
            outlet_id = dim_outlet.outlet_id
    """

    cursor.executemany(query, records)

    print(f"Outlet configurations processed: {len(records)}")


def load_dates(cursor):

    dates = pd.date_range(
        START_DATE,
        END_DATE,
        freq="D"
    )

    records = []

    for date in dates:

        records.append((
            date.date(),
            date.year,
            date.quarter,
            date.month,
            date.strftime("%B"),
            date.strftime("%Y-%m"),
            date.day,
            date.isoweekday(),
            date.strftime("%A"),
            int(date.day_of_week >= 5)
        ))

    query = """
        INSERT INTO dim_date (
            business_date,
            calendar_year,
            calendar_quarter,
            month_number,
            month_name,
            year_month_label,
            day_of_month,
            day_of_week,
            day_name,
            is_weekend
        )
        VALUES (
            %s, %s, %s, %s, %s,
            %s, %s, %s, %s, %s
        )
        ON DUPLICATE KEY UPDATE
            business_date = dim_date.business_date
    """

    cursor.executemany(query, records)

    print(f"Calendar dates processed: {len(records)}")


def main():

    connection = get_connection()
    cursor = connection.cursor()

    try:

        load_outlets(cursor)
        load_dates(cursor)

        connection.commit()

        print("Dimension loading completed successfully.")

    except Exception:

        connection.rollback()
        raise

    finally:

        cursor.close()
        connection.close()


if __name__ == "__main__":
    main()
