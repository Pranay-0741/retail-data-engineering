from datetime import datetime, timezone
from time import perf_counter

from db import get_connection
from monitoring import submission_deadline_utc


BATCH_SIZE = 5000


def sync_deadlines():

    started = perf_counter()

    connection = get_connection()
    cursor = connection.cursor(dictionary=True)

    lock_acquired = False

    try:

        cursor.execute("""
            SELECT GET_LOCK(
                'retail_deadline_sync', 30
            ) AS acquired
        """)

        lock_acquired = (
            cursor.fetchone()["acquired"] == 1
        )

        if not lock_acquired:
            raise RuntimeError(
                "Could not acquire deadline sync lock."
            )

        connection.commit()
        connection.start_transaction()

        cursor.execute("""
            SELECT
                outlet_id,
                business_date,
                timezone,
                collection_time_local
            FROM vw_expected_submissions
            ORDER BY outlet_id, business_date
        """)

        expected = cursor.fetchall()

        generated_at = datetime.now(
            timezone.utc
        ).replace(tzinfo=None)

        records = []

        for record in expected:

            deadline = submission_deadline_utc(
                record,
                record["business_date"]
            )

            records.append((
                record["outlet_id"],
                record["business_date"],
                deadline.replace(tzinfo=None),
                record["timezone"],
                record["collection_time_local"],
                generated_at
            ))

        upsert_sql = """
            INSERT INTO submission_deadline (
                outlet_id,
                business_date,
                deadline_utc,
                timezone,
                collection_time_local,
                generated_at_utc
            )
            VALUES (%s, %s, %s, %s, %s, %s)

            ON DUPLICATE KEY UPDATE
                deadline_utc = VALUES(deadline_utc),
                timezone = VALUES(timezone),
                collection_time_local =
                    VALUES(collection_time_local),
                generated_at_utc =
                    VALUES(generated_at_utc)
        """

        for start in range(
            0, len(records), BATCH_SIZE
        ):

            batch = records[
                start:start + BATCH_SIZE
            ]

            cursor.executemany(
                upsert_sql,
                batch
            )

        cursor.execute("""
            DELETE sd
            FROM submission_deadline sd

            LEFT JOIN vw_expected_submissions e
                ON sd.outlet_id = e.outlet_id
                AND sd.business_date = e.business_date

            WHERE e.outlet_id IS NULL
        """)

        removed = cursor.rowcount

        connection.commit()

        elapsed = round(
            perf_counter() - started,
            2
        )

        result = {
            "status": "SUCCESS",
            "deadlines_synchronized": len(records),
            "obsolete_deadlines_removed": removed,
            "runtime_seconds": elapsed
        }

        return result

    except Exception:

        connection.rollback()
        raise

    finally:

        try:

            if lock_acquired:

                cursor.execute("""
                    SELECT RELEASE_LOCK(
                        'retail_deadline_sync'
                    )
                """)

                cursor.fetchone()

        finally:

            cursor.close()
            connection.close()


if __name__ == "__main__":

    try:

        result = sync_deadlines()

        print("\nDeadline synchronization completed")
        print("-" * 40)

        for key, value in result.items():
            print(f"{key}: {value}")

    except Exception as error:

        print("\nDeadline synchronization failed")
        print(error)

        raise SystemExit(1)