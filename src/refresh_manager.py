from db import get_connection
from etl import utc_now


def record_refresh_result(
    refresh_ids,
    status,
    analyst,
    error_message=None
):

    refresh_ids = sorted({
        int(i) for i in refresh_ids
    })

    if not refresh_ids:
        raise ValueError("Select refresh requests.")

    if status not in ("SUCCESS", "FAILED"):
        raise ValueError("Invalid refresh status.")

    if not analyst.strip():
        raise ValueError("Analyst name is required.")

    if status == "FAILED":
        if not error_message or not error_message.strip():
            raise ValueError("Failure reason is required.")

        error_message = error_message.strip()

    else:
        error_message = None

    connection = get_connection()
    cursor = connection.cursor()

    try:

        placeholders = ",".join(
            ["%s"] * len(refresh_ids)
        )

        cursor.execute(f"""
            UPDATE refresh_log

            SET status = %s,
                completed_at_utc = %s,
                triggered_by = %s,
                error_message = %s

            WHERE refresh_id IN ({placeholders})
              AND status = 'PENDING'

        """, (
            status,
            utc_now(),
            analyst,
            error_message,
            *refresh_ids
        ))

        affected = cursor.rowcount

        if affected != len(refresh_ids):
            raise ValueError(
                "One or more requests are no longer "
                "pending. Refresh the application."
            )

        connection.commit()

        return affected

    except Exception:

        connection.rollback()
        raise

    finally:

        cursor.close()
        connection.close()


def create_refresh_retries(
    failed_refresh_ids,
    analyst
):

    failed_refresh_ids = sorted({
        int(i) for i in failed_refresh_ids
    })

    if not failed_refresh_ids:
        raise ValueError("Select failed refresh requests.")

    if not analyst.strip():
        raise ValueError("Analyst name is required.")

    connection = get_connection()
    cursor = connection.cursor(dictionary=True)

    lock_acquired = False

    try:

        cursor.execute("""
            SELECT GET_LOCK(
                'retail_refresh_retry', 10
            ) AS acquired
        """)

        lock_acquired = (
            cursor.fetchone()["acquired"] == 1
        )

        if not lock_acquired:
            raise RuntimeError(
                "Another retry operation is running."
            )

        connection.commit()
        connection.start_transaction()

        created = []

        for refresh_id in failed_refresh_ids:

            cursor.execute("""
                SELECT refresh_id, batch_id, status

                FROM refresh_log

                WHERE refresh_id = %s

                FOR UPDATE
            """, (refresh_id,))

            original = cursor.fetchone()

            if not original:
                raise ValueError(
                    f"Refresh {refresh_id} not found."
                )

            if original["status"] != "FAILED":
                raise ValueError(
                    f"Refresh {refresh_id} is not failed."
                )

            batch_id = original["batch_id"]

            if batch_id is None:
                raise ValueError(
                    "Retry requires an ingestion batch ID."
                )

            cursor.execute("""
                SELECT refresh_id, status

                FROM refresh_log

                WHERE batch_id = %s

                ORDER BY refresh_id DESC

                LIMIT 1

                FOR UPDATE

            """, (batch_id,))

            latest = cursor.fetchone()

            if latest["refresh_id"] != refresh_id:
                raise ValueError(
                    f"Batch {batch_id} already has "
                    "a newer refresh attempt."
                )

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

            created.append({
                "batch_id": batch_id,
                "failed_refresh_id": refresh_id,
                "new_refresh_id": cursor.lastrowid
            })

        connection.commit()

        return created

    except Exception:

        connection.rollback()
        raise

    finally:

        try:

            if lock_acquired:

                cursor.execute("""
                    SELECT RELEASE_LOCK(
                        'retail_refresh_retry'
                    )
                """)

                cursor.fetchone()

        finally:

            cursor.close()
            connection.close()