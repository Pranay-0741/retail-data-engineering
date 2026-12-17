
import hashlib
import json
import re
from datetime import date
from statistics import median
from datetime import timedelta

import pandas as pd


METRIC_COLUMNS = [
    "registered_customers",
    "active_customers",
    "registered_products",
    "sales_transactions",
    "invoices_generated",
    "refund_transactions",
    "online_orders",
    "online_cancellations"
]

REQUIRED_COLUMNS = [
    "outlet_id",
    "business_date"
] + METRIC_COLUMNS


def validate_file(df):

    missing = [
        column
        for column in REQUIRED_COLUMNS
        if column not in df.columns
    ]

    if missing:
        raise ValueError(
            f"Missing required columns: {missing}"
        )

    if df.empty:
        raise ValueError("CSV file contains no records.")


def validate_row(row, expected_outlet):

    errors = []
    record = {}

    # Outlet validation

    outlet_id = str(row["outlet_id"]).strip()

    if outlet_id != expected_outlet:
        errors.append("Outlet ID does not match source.")

    record["outlet_id"] = outlet_id

    # Business date validation

    try:

        raw_date = str(row["business_date"]).strip()

        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", raw_date):
            raise ValueError

        record["business_date"] = date.fromisoformat(
            raw_date
        )

    except (ValueError, TypeError):

        errors.append("Invalid business date.")

    # Numerical validation

    for column in METRIC_COLUMNS:

        value = row[column]

        try:

            if pd.isna(value):
                raise ValueError

            raw_value = str(value).strip()

            if not re.fullmatch(r"\d+", raw_value):
                raise ValueError

            number = int(raw_value)

            if number > 18446744073709551615:
                raise ValueError

            record[column] = number

        except (ValueError, TypeError, OverflowError):

            errors.append(
                f"{column}: expected nonnegative integer."
            )

    # Business rule validation

    if not errors:

        if (
            record["active_customers"]
            > record["registered_customers"]
        ):

            errors.append(
                "Active customers exceed registered customers."
            )

    return record, errors


def calculate_payload_hash(record):

    payload = json.dumps(
        record,
        sort_keys=True,
        default=str
    )

    return hashlib.sha256(
        payload.encode("utf-8")
    ).hexdigest()

def detect_anomaly(record, transaction_history):

    business_date = record["business_date"]
    current_count = record["sales_transactions"]

    start_date = business_date - timedelta(days=30)

    previous_counts = [
        count
        for day, count in transaction_history.items()
        if start_date <= day < business_date
    ]

    # Insufficient history for reliable comparison
    if len(previous_counts) < 7:
        return []

    baseline = median(previous_counts)

    if baseline == 0:
        return []

    if current_count == 0:
        return [
            f"Unexpected zero transactions. "
            f"Historical daily median: {baseline:,.0f}."
        ]

    if current_count < baseline * 0.20:
        return [
            f"Unusually low transaction volume. "
            f"Historical median: {baseline:,.0f}."
        ]

    if current_count > baseline * 3:
        return [
            f"Unusually high transaction volume. "
            f"Historical median: {baseline:,.0f}."
        ]

    return []