
from pathlib import Path
from datetime import date

import pandas as pd

from db import get_connection

from etl import (
    get_registered_outlets,
    process_file
)

from corrections import approve_submission


BASE_DIR = Path(__file__).resolve().parents[1]

TEST_DIR = BASE_DIR / "data" / "test_scenarios"

TEST_DIR.mkdir(parents=True, exist_ok=True)


def get_record(outlet_id, business_date):

    connection = get_connection()
    cursor = connection.cursor(dictionary=True)

    try:

        cursor.execute("""
            SELECT *
            FROM fact_outlet_daily
            WHERE outlet_id = %s
              AND business_date = %s
        """, (outlet_id, business_date))

        return cursor.fetchone()

    finally:

        cursor.close()
        connection.close()


def main():

    outlet = next(
        item
        for item in get_registered_outlets()
        if item["outlet_id"] == "IND001"
    )

    source = (
        BASE_DIR
        / outlet["source_path"]
        / "historical.csv"
    )

    sample = pd.read_csv(source).tail(1)

    test_dates = [
        date(2027, 1, 1),
        date(2027, 1, 2),
        date(2027, 1, 3)
    ]

    # Avoid misleading results on repeated test runs

    for day in test_dates:

        if get_record("IND001", day):
            raise RuntimeError(
                f"Test record already exists: {day}. "
                "Do not rerun against the same test dates."
            )

    # --------------------------------------
    # TEST 1: Unexpected zero
    # --------------------------------------

    zero_data = sample.copy()

    zero_data["business_date"] = "2027-01-01"

    for column in [
        "sales_transactions",
        "invoices_generated",
        "refund_transactions",
        "online_orders",
        "online_cancellations"
    ]:
        zero_data[column] = 0

    zero_file = TEST_DIR / "unexpected_zero.csv"

    zero_data.to_csv(zero_file, index=False)

    status, stats = process_file(
        outlet,
        zero_file,
        triggered_by="test_analyst"
    )

    assert status == "REJECTED", status

    assert get_record(
        "IND001", test_dates[0]
    ) is None

    print("PASS: Unexpected zero flagged.")

    # --------------------------------------
    # TEST 2: Analyst confirms genuine zero
    # --------------------------------------

    payload = pd.read_csv(
        zero_file,
        dtype=str
    ).iloc[0].to_dict()

    approve_submission(
        outlet_id="IND001",
        payload=payload,
        reason="Simulated zero confirmed by outlet.",
        analyst="test_analyst"
    )

    record = get_record(
        "IND001", test_dates[0]
    )

    assert record["sales_transactions"] == 0

    assert (
        record["processing_status"]
        == "CONFIRMED_ZERO"
    )

    print("PASS: Confirmed zero accepted.")

    # --------------------------------------
    # TEST 3: Partial ingestion failure
    # --------------------------------------

    first = sample.copy()
    second = sample.copy()

    first["business_date"] = "2027-01-02"
    second["business_date"] = "2027-01-03"

    failure_data = pd.concat(
        [first, second],
        ignore_index=True
    )

    failure_file = TEST_DIR / "failure_retry.csv"

    failure_data.to_csv(
        failure_file,
        index=False
    )

    status, stats = process_file(
        outlet,
        failure_file,
        simulate_failure=True,
        triggered_by="test_analyst"
    )

    assert status == "FAILED", status

    assert get_record(
        "IND001", test_dates[1]
    ) is None

    assert get_record(
        "IND001", test_dates[2]
    ) is None

    print("PASS: Partial inserts rolled back.")

    # --------------------------------------
    # TEST 4: Safe retry
    # --------------------------------------

    status, stats = process_file(
        outlet,
        failure_file,
        mode="RETRY",
        triggered_by="test_analyst"
    )

    assert status == "SUCCESS", status
    assert stats["inserted"] == 2

    print("PASS: Failed batch retried safely.")

    # --------------------------------------
    # TEST 5: Controlled correction
    # --------------------------------------

    current = get_record(
        "IND001", test_dates[1]
    )

    corrected_payload = pd.read_csv(
        failure_file,
        dtype=str
    ).iloc[0].to_dict()

    corrected_payload["sales_transactions"] = str(
        current["sales_transactions"] + 500
    )

    approve_submission(
        outlet_id="IND001",
        payload=corrected_payload,
        reason="Simulated outlet reporting correction.",
        analyst="test_analyst",
        expected_hash=current["payload_hash"]
    )

    updated = get_record(
        "IND001", test_dates[1]
    )

    assert updated["sales_transactions"] == (
        current["sales_transactions"] + 500
    )

    assert (
        updated["processing_status"]
        == "CORRECTED"
    )

    print("PASS: Controlled correction successful.")

    print("-" * 50)
    print("ALL FIVE ADVANCED ETL TESTS PASSED")


if __name__ == "__main__":
    main()
