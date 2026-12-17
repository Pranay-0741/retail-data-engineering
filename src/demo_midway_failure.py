from pathlib import Path

from db import get_connection
from etl import get_registered_outlets, process_file


BASE_DIR = Path(__file__).resolve().parents[1]

OUTLET_ID = "IND005"

FILE_PATH = (
    BASE_DIR
    / "data"
    / "test_scenarios"
    / "06_midway_failure.csv"
)


def get_record_count():

    connection = get_connection()
    cursor = connection.cursor()

    try:

        cursor.execute("""
            SELECT COUNT(*)

            FROM fact_outlet_daily

            WHERE outlet_id = %s

            AND business_date IN (
                '2027-01-07',
                '2027-01-08'
            )

        """, (OUTLET_ID,))

        return cursor.fetchone()[0]

    finally:

        cursor.close()
        connection.close()


def main():

    outlets = {
        outlet["outlet_id"]: outlet
        for outlet in get_registered_outlets()
    }

    outlet = outlets[OUTLET_ID]

    before = get_record_count()

    print("Records before ingestion:", before)

    if before != 0:
        raise RuntimeError(
            "Demo dates already contain records."
        )

    print("\nTEST 1: Inject midway failure")

    status, stats = process_file(
        outlet,
        FILE_PATH,
        mode="MANUAL",
        triggered_by="scenario_06",
        simulate_failure=True
    )

    print("Status:", status)
    print("Statistics:", stats)

    after_failure = get_record_count()

    print(
        "Records after failure:",
        after_failure
    )

    assert status == "FAILED"
    assert after_failure == 0

    print("PASS: Partial insertion rolled back.")

    print("\nTEST 2: Retry original file")

    status, stats = process_file(
        outlet,
        FILE_PATH,
        mode="RETRY",
        triggered_by="scenario_06"
    )

    print("Status:", status)
    print("Statistics:", stats)

    after_retry = get_record_count()

    print("Records after retry:", after_retry)

    assert status == "SUCCESS"
    assert after_retry == 2

    print("PASS: Retry completed successfully.")

    print("\nTEST 3: Duplicate prevention")

    status, stats = process_file(
        outlet,
        FILE_PATH,
        mode="MANUAL",
        triggered_by="scenario_06"
    )

    print("Status:", status)
    print("Statistics:", stats)

    assert status == "DUPLICATE"
    assert get_record_count() == 2

    print("PASS: No duplicate records.")

    print("\nSCENARIO 06 PASSED")


if __name__ == "__main__":
    main()