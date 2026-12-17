
import argparse
import hashlib
import time

from pathlib import Path

from db import get_connection

from etl import (
    get_registered_outlets,
    process_file,
    create_batch,
    finish_batch,
    utc_now
)

from monitoring import is_collection_due


BASE_DIR = Path(__file__).resolve().parents[1]


def get_processed_hashes(outlet_id):

    connection = get_connection()
    cursor = connection.cursor()

    try:

        cursor.execute("""
            SELECT DISTINCT file_hash
            FROM ingestion_log
            WHERE outlet_id = %s
              AND status IN ('SUCCESS', 'DUPLICATE')
              AND file_hash IS NOT NULL
        """, (outlet_id,))

        return {
            row[0]
            for row in cursor.fetchall()
        }

    finally:

        cursor.close()
        connection.close()


def update_attempt(outlet_id):

    connection = get_connection()
    cursor = connection.cursor()

    try:

        cursor.execute("""
            UPDATE dim_outlet
            SET last_collection_attempt_utc = %s
            WHERE outlet_id = %s
        """, (utc_now(), outlet_id))

        connection.commit()

    finally:

        cursor.close()
        connection.close()


def log_source_failure(
    outlet_id,
    source_path,
    message
):

    connection = get_connection()
    cursor = connection.cursor()

    try:

        batch_id = create_batch(
            cursor,
            outlet_id,
            source_path,
            None,
            "AUTOMATED",
            "scheduler"
        )

        stats = {
            "read": 0,
            "inserted": 0,
            "updated": 0,
            "skipped": 0,
            "rejected": 0
        }

        finish_batch(
            cursor,
            batch_id,
            "FAILED",
            stats,
            [{"error": message}]
        )

        connection.commit()

    except Exception:

        connection.rollback()
        raise

    finally:

        cursor.close()
        connection.close()


def dispatch(force=False):

    start = time.perf_counter()

    outlets = get_registered_outlets()

    totals = {
        "due_outlets": 0,
        "not_due": 0,
        "unchanged_files": 0,
        "processed_files": 0,
        "inserted": 0,
        "rejected": 0,
        "failures": 0
    }

    print("AUTOMATED COLLECTION DISPATCHER")
    print("Registered outlets:", len(outlets))
    print("Forced execution:", force)
    print("-" * 60)

    for outlet in outlets:

        outlet_id = outlet["outlet_id"]

        try:

            if not force and not is_collection_due(outlet):

                totals["not_due"] += 1
                continue

            totals["due_outlets"] += 1

            update_attempt(outlet_id)

            source_dir = (
                BASE_DIR / outlet["source_path"]
            ).resolve()

            files = sorted(
                source_dir.glob("*.csv")
            )

            if not source_dir.is_dir() or not files:

                log_source_failure(
                    outlet_id,
                    source_dir,
                    "Source unavailable or no CSV files."
                )

                totals["failures"] += 1

                print(
                    f"{outlet_id}: SOURCE UNAVAILABLE"
                )

                continue

            processed_hashes = get_processed_hashes(
                outlet_id
            )

            for file_path in files:

                file_hash = hashlib.sha256(
                    file_path.read_bytes()
                ).hexdigest()

                if file_hash in processed_hashes:

                    totals["unchanged_files"] += 1
                    continue

                status, stats = process_file(
                    outlet,
                    file_path,
                    mode="AUTOMATED",
                    triggered_by="scheduler"
                )

                totals["processed_files"] += 1
                totals["inserted"] += stats["inserted"]
                totals["rejected"] += stats["rejected"]

                if status == "FAILED":

                    totals["failures"] += 1

                elif status in ("SUCCESS", "DUPLICATE"):

                    processed_hashes.add(file_hash)

                print(
                    f"{outlet_id} | "
                    f"{file_path.name} | "
                    f"{status}"
                )

        except Exception as error:

            totals["failures"] += 1

            print(f"{outlet_id}: ERROR: {error}")

            try:

                log_source_failure(
                    outlet_id,
                    outlet["source_path"],
                    str(error)
                )

            except Exception as log_error:

                print("Logging failed:", log_error)

    print("-" * 60)

    for key, value in totals.items():

        print(f"{key:20}: {value:,}")

    print(
        f"Execution time: "
        f"{time.perf_counter() - start:.2f} seconds"
    )

    return totals


if __name__ == "__main__":

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--force",
        action="store_true",
        help="Ignore collection interval for testing."
    )

    args = parser.parse_args()

    dispatch(force=args.force)
