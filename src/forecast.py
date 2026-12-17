from datetime import date, datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from time import perf_counter

from db import get_connection


TRAINING_START = date(2025, 1, 1)
TRAINING_END = date(2026, 12, 31)

FORECAST_YEAR = 2027
FORECAST_MONTHS = range(1, 7)

FORECAST_METHOD = "SEASONAL_ANNUAL_GROWTH_V1"


def generate_forecast():

    started = perf_counter()

    connection = get_connection()
    cursor = connection.cursor(dictionary=True)

    lock_acquired = False

    try:

        cursor.execute("""
            SELECT GET_LOCK(
                'retail_forecast_generation', 30
            ) AS acquired
        """)

        lock_acquired = (
            cursor.fetchone()["acquired"] == 1
        )

        if not lock_acquired:
            raise RuntimeError(
                "Could not acquire forecast lock."
            )

        connection.commit()
        connection.start_transaction()

        # Retrieve all registered outlets.

        cursor.execute("""
            SELECT
                outlet_id,
                activation_date,
                deactivation_date,
                is_active
            FROM dim_outlet
            ORDER BY outlet_id
        """)

        outlets = cursor.fetchall()

        # Check annual historical coverage and totals.

        cursor.execute("""
            SELECT
                outlet_id,
                YEAR(business_date) AS sales_year,

                COUNT(*) AS expected_days,

                SUM(
                    submission_status <> 'MISSING'
                ) AS received_days,

                SUM(
                    COALESCE(sales_transactions, 0)
                ) AS total_transactions

            FROM vw_submission_status

            WHERE business_date BETWEEN %s AND %s

            GROUP BY
                outlet_id,
                YEAR(business_date)

        """, (TRAINING_START, TRAINING_END))

        annual_records = cursor.fetchall()

        annual_lookup = {
            (
                row["outlet_id"],
                row["sales_year"]
            ): row
            for row in annual_records
        }

        # Retrieve monthly seasonal baseline.

        cursor.execute("""
            SELECT
                outlet_id,
                MONTH(business_date) AS sales_month,

                COUNT(*) AS expected_days,

                SUM(
                    submission_status <> 'MISSING'
                ) AS received_days,

                SUM(
                    COALESCE(sales_transactions, 0)
                ) AS total_transactions

            FROM vw_submission_status

            WHERE business_date BETWEEN
                '2026-01-01' AND '2026-06-30'

            GROUP BY
                outlet_id,
                MONTH(business_date)

        """)

        monthly_records = cursor.fetchall()

        monthly_lookup = {
            (
                row["outlet_id"],
                row["sales_month"]
            ): row
            for row in monthly_records
        }

        generated_at = datetime.now(
            timezone.utc
        ).replace(tzinfo=None)

        forecast_records = []
        excluded_outlets = []
        eligible_outlets = []

        for outlet in outlets:

            outlet_id = outlet["outlet_id"]

            # Require two complete historical years.

            if outlet["activation_date"] > TRAINING_START:

                excluded_outlets.append((
                    outlet_id,
                    "Insufficient historical period"
                ))

                continue

            if not outlet["is_active"]:

                excluded_outlets.append((
                    outlet_id,
                    "Inactive outlet"
                ))

                continue

            if (
                outlet["deactivation_date"]
                and outlet["deactivation_date"]
                < date(2027, 6, 30)
            ):

                excluded_outlets.append((
                    outlet_id,
                    "Not operating throughout forecast horizon"
                ))

                continue

            year_2025 = annual_lookup.get(
                (outlet_id, 2025)
            )

            year_2026 = annual_lookup.get(
                (outlet_id, 2026)
            )

            if not year_2025 or not year_2026:

                excluded_outlets.append((
                    outlet_id,
                    "Missing annual history"
                ))

                continue

            if (
                year_2025["received_days"]
                != year_2025["expected_days"]

                or

                year_2026["received_days"]
                != year_2026["expected_days"]
            ):

                excluded_outlets.append((
                    outlet_id,
                    "Incomplete historical coverage"
                ))

                continue

            total_2025 = int(
                year_2025["total_transactions"]
            )

            total_2026 = int(
                year_2026["total_transactions"]
            )

            if total_2025 <= 0:

                excluded_outlets.append((
                    outlet_id,
                    "Zero annual growth baseline"
                ))

                continue

            growth_rate = (
                Decimal(total_2026)
                / Decimal(total_2025)
            ) - Decimal(1)

            # Validate all six baseline months before
            # generating any records for this outlet.

            valid_baseline = all(

                (outlet_id, month) in monthly_lookup

                and

                monthly_lookup[
                    (outlet_id, month)
                ]["expected_days"]

                ==

                monthly_lookup[
                    (outlet_id, month)
                ]["received_days"]

                for month in FORECAST_MONTHS
            )

            if not valid_baseline:

                excluded_outlets.append((
                    outlet_id,
                    "Incomplete seasonal baseline"
                ))

                continue

            eligible_outlets.append(outlet_id)

            for month in FORECAST_MONTHS:

                baseline = int(
                    monthly_lookup[
                        (outlet_id, month)
                    ]["total_transactions"]
                )

                forecast_value = (
                    Decimal(baseline)
                    * (Decimal(1) + growth_rate)
                )

                forecast_value = int(
                    forecast_value.quantize(
                        Decimal("1"),
                        rounding=ROUND_HALF_UP
                    )
                )

                forecast_records.append((

                    outlet_id,

                    date(FORECAST_YEAR, month, 1),

                    date(2026, month, 1),

                    baseline,

                    total_2025,
                    total_2026,

                    growth_rate.quantize(
                        Decimal("0.0000000001"),
                        rounding=ROUND_HALF_UP
                    ),

                    max(0, forecast_value),

                    TRAINING_START,
                    TRAINING_END,

                    FORECAST_METHOD,

                    generated_at

                ))

        if not forecast_records:

            raise RuntimeError(
                "No eligible outlets for forecasting."
            )

        # Replace the forecast horizon atomically.
        # Previous results remain intact if this
        # transaction fails.

        cursor.execute("""
            DELETE FROM fact_outlet_forecast

            WHERE forecast_month BETWEEN
                '2027-01-01' AND '2027-06-01'
        """)

        cursor.executemany("""
            INSERT INTO fact_outlet_forecast (

                outlet_id,
                forecast_month,
                baseline_month,
                baseline_transactions,

                annual_transactions_2025,
                annual_transactions_2026,
                annual_growth_rate,

                forecast_transactions,

                training_start_date,
                training_end_date,

                forecast_method,
                generated_at_utc
            )

            VALUES (
                %s, %s, %s, %s,
                %s, %s, %s, %s,
                %s, %s, %s, %s
            )

        """, forecast_records)

        connection.commit()

        result = {

            "status": "SUCCESS",

            "registered_outlets": len(outlets),

            "eligible_outlets": len(eligible_outlets),

            "excluded_outlets": len(excluded_outlets),

            "forecast_records": len(forecast_records),

            "total_forecast_transactions": sum(
                row[7] for row in forecast_records
            ),

            "runtime_seconds": round(
                perf_counter() - started,
                2
            )

        }

        print("\nForecast generation completed")
        print("-" * 45)

        for key, value in result.items():
            print(f"{key}: {value}")

        print("\nExcluded outlets:")

        for outlet_id, reason in excluded_outlets:
            print(f"{outlet_id}: {reason}")

        return result

    except Exception:

        connection.rollback()
        raise

    finally:

        try:

            if lock_acquired:

                cursor.execute("""
                    SELECT RELEASE_LOCK(
                        'retail_forecast_generation'
                    )
                """)

                cursor.fetchone()

        finally:

            cursor.close()
            connection.close()


if __name__ == "__main__":

    try:

        generate_forecast()

    except Exception as error:

        print("\nForecast generation failed")
        print(error)

        raise SystemExit(1)