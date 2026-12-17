
import json

from db import get_connection

from etl import utc_now, create_batch, finish_batch

from validation import (
    METRIC_COLUMNS,
    validate_row,
    calculate_payload_hash
)


def approve_submission(
    outlet_id,
    payload,
    reason,
    analyst,
    expected_hash=None
):

    if not reason.strip() or not analyst.strip():
        raise ValueError(
            "Correction reason and analyst are required."
        )

    record, errors = validate_row(
        payload,
        outlet_id
    )

    if errors:
        raise ValueError("; ".join(errors))

    business_date = record["business_date"]

    connection = get_connection()
    cursor = connection.cursor(dictionary=True)

    try:

        # Prevent concurrent modifications

        cursor.execute(
            "SELECT GET_LOCK(%s, 10) AS acquired",
            (f"retail_etl_{outlet_id}",)
        )

        if cursor.fetchone()["acquired"] != 1:
            raise RuntimeError(
                "Outlet is currently being processed."
            )

        # Validate outlet and calendar

        cursor.execute("""
            SELECT *
            FROM dim_outlet
            WHERE outlet_id = %s
        """, (outlet_id,))

        outlet = cursor.fetchone()

        if not outlet:
            raise ValueError("Unknown outlet.")

        if business_date < outlet["activation_date"]:
            raise ValueError("Date before activation.")

        if (
            outlet["deactivation_date"]
            and business_date > outlet["deactivation_date"]
        ):
            raise ValueError("Date after deactivation.")

        operating_days = {
            int(day)
            for day in outlet["operating_days"].split(",")
        }

        if business_date.isoweekday() not in operating_days:
            raise ValueError("Outlet closed on this weekday.")

        closures = outlet["closure_dates"] or []

        if isinstance(closures, str):
            closures = json.loads(closures)

        if business_date.isoformat() in closures:
            raise ValueError("Outlet closed on this date.")

        cursor.execute("""
            SELECT business_date
            FROM dim_date
            WHERE business_date = %s
        """, (business_date,))

        if not cursor.fetchone():
            raise ValueError(
                "Date outside warehouse calendar."
            )

        # Retrieve current warehouse values

        cursor.execute("""
            SELECT *
            FROM fact_outlet_daily
            WHERE outlet_id = %s
              AND business_date = %s
            FOR UPDATE
        """, (outlet_id, business_date))

        existing = cursor.fetchone()

        current_hash = (
            existing["payload_hash"]
            if existing else None
        )

        # Prevent overwriting changes made after review

        if current_hash != expected_hash:
            raise ValueError(
                "Warehouse record changed. "
                "Review current values before approval."
            )

        new_hash = calculate_payload_hash(record)

        if current_hash == new_hash:
            return "No changes required."

        old_values = {
            column: existing[column]
            for column in METRIC_COLUMNS
        } if existing else {}

        new_values = {
            column: record[column]
            for column in METRIC_COLUMNS
        }

        # Create correction batch

        batch_id = create_batch(
            cursor,
            outlet_id,
            "analyst_approved_submission",
            None,
            "CORRECTION",
            analyst
        )

        processing_status = (
            "CONFIRMED_ZERO"
            if record["sales_transactions"] == 0
            else "CORRECTED"
        )

        if existing:

            assignments = ", ".join(
                f"{column} = %s"
                for column in METRIC_COLUMNS
            )

            cursor.execute(f"""
                UPDATE fact_outlet_daily
                SET {assignments},
                    collection_timestamp_utc = %s,
                    processing_status = %s,
                    payload_hash = %s,
                    batch_id = %s
                WHERE outlet_id = %s
                  AND business_date = %s
            """, (
                *new_values.values(),
                utc_now(),
                processing_status,
                new_hash,
                batch_id,
                outlet_id,
                business_date
            ))

        else:

            columns = ", ".join(METRIC_COLUMNS)

            placeholders = ", ".join(
                ["%s"] * 14
            )

            cursor.execute(f"""
                INSERT INTO fact_outlet_daily (
                    outlet_id,
                    business_date,
                    {columns},
                    collection_timestamp_utc,
                    processing_status,
                    payload_hash,
                    batch_id
                )
                VALUES ({placeholders})
            """, (
                outlet_id,
                business_date,
                *new_values.values(),
                utc_now(),
                processing_status,
                new_hash,
                batch_id
            ))

        # Preserve correction history

        cursor.execute("""
            INSERT INTO correction_audit (
                outlet_id,
                business_date,
                batch_id,
                old_values,
                new_values,
                correction_reason,
                corrected_by,
                corrected_at_utc
            )
            VALUES (
                %s, %s, %s, %s,
                %s, %s, %s, %s
            )
        """, (
            outlet_id,
            business_date,
            batch_id,
            json.dumps(old_values),
            json.dumps(new_values),
            reason,
            analyst,
            utc_now()
        ))

        # Update collection freshness

        cursor.execute("""
            UPDATE dim_outlet
            SET last_successful_collection_utc = %s
            WHERE outlet_id = %s
        """, (utc_now(), outlet_id))

        # Request Power BI refresh

        cursor.execute("""
            INSERT INTO refresh_log (
                batch_id,
                requested_at_utc,
                status,
                refresh_mode,
                triggered_by
            )
            VALUES (
                %s, %s, 'PENDING', 'MANUAL', %s
            )
        """, (
            batch_id,
            utc_now(),
            analyst
        ))

        stats = {
            "read": 1,
            "inserted": int(existing is None),
            "updated": int(existing is not None),
            "skipped": 0,
            "rejected": 0
        }

        finish_batch(
            cursor,
            batch_id,
            "SUCCESS",
            stats
        )

        connection.commit()

        return "Submission approved successfully."

    except Exception:

        connection.rollback()
        raise

    finally:

        cursor.close()
        connection.close()
