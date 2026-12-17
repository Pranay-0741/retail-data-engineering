
import json

from datetime import (
    datetime,
    time,
    timedelta,
    timezone
)

from zoneinfo import ZoneInfo

from db import get_connection


def get_local_time(outlet):

    return datetime.now(
        ZoneInfo(outlet["timezone"])
    )


def parse_collection_time(value):

    # MySQL Connector may return TIME as timedelta.

    if isinstance(value, timedelta):

        seconds = int(value.total_seconds())

        if not 0 <= seconds < 86400:
            raise ValueError(
                "Invalid collection time."
            )

        return time(
            seconds // 3600,
            (seconds % 3600) // 60,
            seconds % 60
        )

    if isinstance(value, time):
        return value

    return time.fromisoformat(str(value))


def is_operating_day(outlet, business_date):

    if business_date < outlet["activation_date"]:
        return False

    deactivation = outlet.get("deactivation_date")

    if deactivation and business_date > deactivation:
        return False

    operating_days = {
        int(day)
        for day in outlet["operating_days"].split(",")
    }

    if business_date.isoweekday() not in operating_days:
        return False

    closures = outlet.get("closure_dates") or []

    if isinstance(closures, str):
        closures = json.loads(closures)

    return business_date.isoformat() not in closures


def submission_deadline_utc(
    outlet,
    business_date
):

    collection_time = parse_collection_time(
        outlet["collection_time_local"]
    )

    local_deadline = datetime.combine(
        business_date + timedelta(days=1),
        collection_time,
        tzinfo=ZoneInfo(outlet["timezone"])
    )

    return local_deadline.astimezone(
        timezone.utc
    )


def is_collection_due(outlet, now_utc=None):

    now_utc = now_utc or datetime.now(timezone.utc)

    if not outlet["is_active"]:
        return False

    local_now = now_utc.astimezone(
        ZoneInfo(outlet["timezone"])
    )

    if local_now.date() < outlet["activation_date"]:
        return False

    deactivation = outlet.get("deactivation_date")

    if (
        deactivation
        and local_now.date()
        > deactivation + timedelta(days=1)
    ):
        return False

    interval = timedelta(
        hours=outlet["collection_interval_hours"]
    )

    last_attempt = outlet.get(
        "last_collection_attempt_utc"
    )

    if last_attempt:

        last_attempt = last_attempt.replace(
            tzinfo=timezone.utc
        )

        if now_utc - last_attempt < interval:
            return False

    # Daily or longer intervals respect the local
    # collection time. Shorter intervals use the
    # configured elapsed-hour interval.

    if outlet["collection_interval_hours"] >= 24:

        collection_time = parse_collection_time(
            outlet["collection_time_local"]
        )

        if local_now.time() < collection_time:
            return False

    return True


def get_overdue_submissions(
    start_date,
    end_date,
    now_utc=None
):

    now_utc = now_utc or datetime.now(timezone.utc)

    connection = get_connection()

    cursor = connection.cursor(dictionary=True)

    try:

        cursor.execute("""
            SELECT *
            FROM vw_missing_submissions
            WHERE business_date BETWEEN %s AND %s
        """, (start_date, end_date))

        missing = cursor.fetchall()

        overdue = []

        for record in missing:

            deadline = submission_deadline_utc(
                record,
                record["business_date"]
            )

            if now_utc >= deadline:

                record["deadline_utc"] = deadline

                record["overdue_hours"] = round(
                    (
                        now_utc - deadline
                    ).total_seconds() / 3600,
                    2
                )

                overdue.append(record)

        return overdue

    finally:

        cursor.close()
        connection.close()


if __name__ == "__main__":

    # Explicit simulated reporting time.
    # The synthetic dataset extends beyond today's
    # real-world date.

    simulated_now = datetime(
        2027, 1, 5, 12, 0,
        tzinfo=timezone.utc
    )

    overdue = get_overdue_submissions(
        "2027-01-01",
        "2027-01-04",
        simulated_now
    )

    print("Simulated monitoring time:", simulated_now)
    print("Total overdue submissions:", len(overdue))

    for record in overdue[:10]:

        print(
            record["outlet_id"],
            record["business_date"],
            record["overdue_hours"],
            "hours overdue"
        )
