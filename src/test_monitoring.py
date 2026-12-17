
from datetime import (
    date,
    datetime,
    timedelta,
    timezone
)

from monitoring import (
    submission_deadline_utc,
    is_operating_day,
    is_collection_due
)


def main():

    outlet = {
        "outlet_id": "TEST001",
        "timezone": "Asia/Kolkata",
        "collection_time_local": "02:00:00",
        "collection_interval_hours": 24,
        "operating_days": "1,2,3,4,5",
        "closure_dates": ["2026-12-25"],
        "activation_date": date(2025, 1, 1),
        "deactivation_date": None,
        "is_active": 1,
        "last_collection_attempt_utc": None
    }

    # Test 1: India collection deadline

    deadline = submission_deadline_utc(
        outlet,
        date(2026, 12, 14)
    )

    assert deadline == datetime(
        2026, 12, 14, 20, 30,
        tzinfo=timezone.utc
    )

    print("PASS: India deadline converted to UTC.")

    # Test 2: US collection deadline

    usa = {
        **outlet,
        "timezone": "America/New_York"
    }

    deadline = submission_deadline_utc(
        usa,
        date(2026, 12, 14)
    )

    assert deadline == datetime(
        2026, 12, 15, 7, 0,
        tzinfo=timezone.utc
    )

    print("PASS: US deadline converted to UTC.")

    # Test 3: Weekend closure

    assert not is_operating_day(
        outlet,
        date(2026, 12, 19)
    )

    print("PASS: Weekend closure respected.")

    # Test 4: Holiday closure

    assert not is_operating_day(
        outlet,
        date(2026, 12, 25)
    )

    print("PASS: Holiday closure respected.")

    # Test 5: Normal operating day

    assert is_operating_day(
        outlet,
        date(2026, 12, 14)
    )

    print("PASS: Normal operating day recognized.")

    # Test 6: Collection interval

    now = datetime(
        2026, 12, 15, 8, 0,
        tzinfo=timezone.utc
    )

    outlet["last_collection_attempt_utc"] = (
        now - timedelta(hours=12)
    ).replace(tzinfo=None)

    assert not is_collection_due(outlet, now)

    outlet["last_collection_attempt_utc"] = (
        now - timedelta(hours=25)
    ).replace(tzinfo=None)

    assert is_collection_due(outlet, now)

    print("PASS: Collection interval respected.")

    # Test 7: Daylight saving time

    deadline = submission_deadline_utc(
        usa,
        date(2026, 7, 14)
    )

    assert deadline == datetime(
        2026, 7, 15, 6, 0,
        tzinfo=timezone.utc
    )

    print("PASS: Daylight saving time handled.")

    # Test 8: Inactive outlet

    outlet["is_active"] = 0

    assert not is_collection_due(outlet, now)

    print("PASS: Inactive outlet skipped.")

    print("-" * 50)
    print("ALL EIGHT MONITORING TESTS PASSED")


if __name__ == "__main__":
    main()
