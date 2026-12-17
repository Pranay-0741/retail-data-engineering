
import hashlib
import io
import json
import time
from pathlib import Path
from datetime import datetime, timezone

import pandas as pd

from db import get_connection

from validation import (
    METRIC_COLUMNS,
    validate_file,
    validate_row,
    calculate_payload_hash,
    detect_anomaly
)


BASE_DIR = Path(__file__).resolve().parents[1]


def utc_now():

    return datetime.now(timezone.utc).replace(
        tzinfo=None
    )


def get_registered_outlets():

    connection = get_connection()
    cursor = connection.cursor(dictionary=True)

    try:

        cursor.execute("""
            SELECT *
            FROM dim_outlet
            WHERE is_active = 1
            ORDER BY outlet_id
        """)

        return cursor.fetchall()

    finally:

        cursor.close()
        connection.close()


def create_batch(cursor, outlet_id, source_file,
                 file_hash, mode, triggered_by):

    cursor.execute("""
        INSERT INTO ingestion_log (
            outlet_id,
            source_file,
            file_hash,
            ingestion_mode,
            status,
            started_at_utc,
            triggered_by
        )
        VALUES (
            %s, %s, %s, %s,
            'RUNNING', %s, %s
        )
    """, (
        outlet_id,
        str(source_file),
        file_hash,
        mode,
        utc_now(),
        triggered_by
    ))

    return cursor.lastrowid


def finish_batch(cursor, batch_id, status,
                 stats, errors=None):

    cursor.execute("""
        UPDATE ingestion_log
        SET
            status = %s,
            completed_at_utc = %s,
            rows_read = %s,
            rows_inserted = %s,
            rows_updated = %s,
            rows_skipped = %s,
            rows_rejected = %s,
            error_message = %s,
            validation_details = %s
        WHERE batch_id = %s
    """, (
        status,
        utc_now(),
        stats["read"],
        stats["inserted"],
        stats["updated"],
        stats["skipped"],
        stats["rejected"],
        str(errors[0]) if errors else None,
        json.dumps(errors or [], default=str),
        batch_id
    ))


def process_file(
    outlet,
    file_path,
    mode="MANUAL",
    triggered_by="analyst",
    simulate_failure=False
):

    connection = get_connection()
    cursor = connection.cursor()

    outlet_id = outlet["outlet_id"]

    batch_id = None

    stats = {
        "read": 0,
        "inserted": 0,
        "updated": 0,
        "skipped": 0,
        "rejected": 0
    }

    errors = []

    try:

        cursor.execute(
            "SELECT GET_LOCK(%s, 10)",
            (f"retail_etl_{outlet_id}",)
        )

        if cursor.fetchone()[0] != 1:
            raise RuntimeError(
                "Outlet is being processed by another session."
            )

        # 1. Register collection attempt

        cursor.execute("""
            UPDATE dim_outlet
            SET last_collection_attempt_utc = %s
            WHERE outlet_id = %s
        """, (utc_now(), outlet_id))

        batch_id = create_batch(
            cursor,
            outlet_id,
            file_path,
            None,
            mode,
            triggered_by
        )

        connection.commit()

        # 2. Extract file and calculate hash

        file_bytes = file_path.read_bytes()

        file_hash = hashlib.sha256(
            file_bytes
        ).hexdigest()

        cursor.execute("""
            UPDATE ingestion_log
            SET file_hash = %s
            WHERE batch_id = %s
        """, (file_hash, batch_id))

        df = pd.read_csv(
            io.BytesIO(file_bytes),
            dtype=str,
            keep_default_na=False
        )

        stats["read"] = len(df)

        validate_file(df)

        # 4. Retrieve existing record hashes

        cursor.execute("""
            SELECT business_date, payload_hash
            FROM fact_outlet_daily
            WHERE outlet_id = %s
        """, (outlet_id,))

        existing = dict(cursor.fetchall())

        cursor.execute("""
            SELECT business_date, sales_transactions
            FROM fact_outlet_daily
            WHERE outlet_id = %s
            """, (outlet_id,))

        transaction_history = dict(cursor.fetchall())

        # 5. Retrieve valid warehouse dates

        cursor.execute("""
            SELECT business_date
            FROM dim_date
        """)

        valid_dates = {
            row[0] for row in cursor.fetchall()
        }

        # 6. Validate and prepare records

        records_to_insert = []

        for index, row in df.sort_values(
            "business_date"
        ).iterrows():

            record, row_errors = validate_row(
                row,
                outlet_id
            )

            if not row_errors:

                business_date = record["business_date"]

                if business_date not in valid_dates:
                    row_errors.append(
                        "Date outside warehouse calendar."
                    )

                if business_date < outlet["activation_date"]:
                     row_errors.append(
                         "Date before outlet activation."
                    )

                if (
                    outlet["deactivation_date"]
                    and business_date > outlet["deactivation_date"]
                ):
                 row_errors.append(
                    "Date after outlet deactivation."
                 )

                operating_days = {
                    int(day)
                    for day in outlet["operating_days"].split(",")
                }

                if business_date.isoweekday() not in operating_days:
                     row_errors.append(
                      "Outlet closed on this weekday."
                )

                closure_dates = outlet["closure_dates"] or []

                if isinstance(closure_dates, str):
                    closure_dates = json.loads(closure_dates)

                if business_date.isoformat() in closure_dates:
                    row_errors.append(
                     "Outlet closed on this business date."
                )

            if row_errors:

                stats["rejected"] += 1

                errors.append({
                    "csv_row": index + 2,
                    "errors": row_errors,
                    "payload": row.to_dict()
                })

                continue

            business_date = record["business_date"]

            payload_hash = calculate_payload_hash(
                record
            )

            # Record-level duplicate detection

            if business_date in existing:

                if existing[business_date] == payload_hash:

                    stats["skipped"] += 1

                else:

                    stats["rejected"] += 1

                    errors.append({
                        "csv_row": index + 2,
                        "business_date": business_date,
                        "errors": [
                            "Conflicting record. "
                            "Controlled correction required."
                        ],
                        "payload": row.to_dict()
                    })

                continue
            
            anomalies = detect_anomaly(
                record,
                transaction_history
            )

            if anomalies:
                stats["rejected"] += 1
                errors.append({
                    "csv_row": index + 2,
                    "business_date": business_date,
                    "type": "ANOMALY",
                    "errors": anomalies,
                    "payload": row.to_dict()
                })
                continue

            # Prepare accepted record
            values = (
                outlet_id,
                business_date,
                *[record[column] for column in METRIC_COLUMNS],
                utc_now(),
                "VALIDATED",
                payload_hash,
                batch_id
            )
            records_to_insert.append(values)
            existing[business_date] = payload_hash
            transaction_history[business_date] = (
                record["sales_transactions"]
            )

        # 7. Bulk insert accepted records

        insert_query = """
            INSERT INTO fact_outlet_daily (
                outlet_id,
                business_date,
                registered_customers,
                active_customers,
                registered_products,
                sales_transactions,
                invoices_generated,
                refund_transactions,
                online_orders,
                online_cancellations,
                collection_timestamp_utc,
                processing_status,
                payload_hash,
                batch_id
            )
            VALUES (
                %s, %s, %s, %s, %s, %s, %s,
                %s, %s, %s, %s, %s, %s, %s
            )
        """

        if records_to_insert:

            if simulate_failure:

                midpoint = max(
                    1,
                    len(records_to_insert) // 2
                )

                cursor.executemany(
                    insert_query,
                    records_to_insert[:midpoint]
                )

                raise RuntimeError(
                    "SIMULATED FAILURE: "
                    "Ingestion interrupted after partial insertion."
                )

            cursor.executemany(
                insert_query,
                records_to_insert
            )

            stats["inserted"] = len(
                records_to_insert
            )

        # 8. Determine batch status

        if stats["rejected"] > 0:

            if stats["inserted"] > 0:
                status = "PARTIAL"
            else:
                status = "REJECTED"

        elif stats["inserted"] == 0:

            status = "DUPLICATE"

        else:

            status = "SUCCESS"

        # 9. Update successful collection timestamp

        if status == "SUCCESS":

            cursor.execute("""
                UPDATE dim_outlet
                SET last_successful_collection_utc = %s
                WHERE outlet_id = %s
            """, (utc_now(), outlet_id))

        # 10. Request Power BI refresh

        if stats["inserted"] > 0:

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
                triggered_by
            ))

        # 11. Finalize and commit transaction

        finish_batch(
            cursor,
            batch_id,
            status,
            stats,
            errors
        )

        connection.commit()

        return status, stats

    except Exception as error:

        # Roll back uncommitted fact records

        connection.rollback()

        stats["inserted"] = 0
        stats["updated"] = 0

        if batch_id is not None:

            finish_batch(
                cursor,
                batch_id,
                "FAILED",
                stats,
                [{"error": str(error)}]
            )

            connection.commit()

        print(f"ERROR [{outlet_id}]: {error}")

        return "FAILED", stats

    finally:

        cursor.close()
        connection.close()


def run_collection():

    start_time = time.perf_counter()

    outlets = get_registered_outlets()

    total_inserted = 0
    total_skipped = 0
    total_rejected = 0
    failed_batches = 0
    processed_files = 0

    print(f"Registered outlets: {len(outlets)}")
    print("-" * 65)

    for outlet in outlets:

        source_dir = (
            BASE_DIR / outlet["source_path"]
        ).resolve()

        files = sorted(source_dir.glob("*.csv"))

        if not files:

            print(
                f"{outlet['outlet_id']}: "
                "No source files found."
            )

            continue

        for file_path in files:

            status, stats = process_file(
                outlet,
                file_path
            )

            processed_files += 1

            total_inserted += stats["inserted"]
            total_skipped += stats["skipped"]
            total_rejected += stats["rejected"]

            if status == "FAILED":
                failed_batches += 1

            print(
                f"{outlet['outlet_id']} | "
                f"{status} | "
                f"Inserted: {stats['inserted']} | "
                f"Skipped: {stats['skipped']} | "
                f"Rejected: {stats['rejected']}"
            )

    elapsed = time.perf_counter() - start_time

    print("-" * 65)
    print("COLLECTION COMPLETED")
    print(f"Outlets discovered : {len(outlets)}")
    print(f"Files processed    : {processed_files}")
    print(f"Records inserted   : {total_inserted:,}")
    print(f"Records skipped    : {total_skipped:,}")
    print(f"Records rejected   : {total_rejected:,}")
    print(f"Failed batches     : {failed_batches}")
    print(f"Execution time     : {elapsed:.2f} seconds")


if __name__ == "__main__":
    run_collection()
