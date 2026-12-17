
import json
import re
import uuid

from pathlib import Path
from datetime import date, datetime, time, timezone
from zoneinfo import ZoneInfo, available_timezones

import pandas as pd
import streamlit as st

from db import get_connection

from etl import (
    get_registered_outlets,
    process_file,
    utc_now
)

from refresh_manager import record_refresh_result, create_refresh_retries
from corrections import approve_submission
from monitoring import get_overdue_submissions
from scheduler import dispatch
from validation import METRIC_COLUMNS


BASE_DIR = Path(__file__).resolve().parents[1]

st.set_page_config(
    page_title="Retail Data Operations",
    page_icon="📊",
    layout="wide"
)


# ==========================================
# DATABASE HELPERS
# ==========================================

def query(sql, params=()):

    connection = get_connection()
    cursor = connection.cursor(dictionary=True)

    try:
        cursor.execute(sql, params)
        return pd.DataFrame(cursor.fetchall())

    finally:
        cursor.close()
        connection.close()


def execute(sql, params=()):

    connection = get_connection()
    cursor = connection.cursor()

    try:
        cursor.execute(sql, params)
        connection.commit()
        return cursor.rowcount

    except Exception:
        connection.rollback()
        raise

    finally:
        cursor.close()
        connection.close()


def show_table(df):

    if df.empty:
        st.info("No records found.")
    else:
        st.dataframe(
            df,
            use_container_width=True,
            hide_index=True
        )


def safe_source_path(value):

    path = (BASE_DIR / value).resolve()
    allowed = (BASE_DIR / "data" / "sources").resolve()

    if not path.is_relative_to(allowed):
        raise ValueError(
            "Source must be inside data/sources."
        )

    return path


# ==========================================
# APPLICATION HEADER
# ==========================================

st.title("Retail Data Operations")

st.caption(
    "Centralized outlet collection and "
    "data quality management"
)

analyst = st.sidebar.text_input(
    "Analyst name",
    value="analyst"
).strip()

report_start = st.sidebar.date_input(
    "Reporting start date",
    value=date(2025, 1, 1)
)

report_end = st.sidebar.date_input(
    "Reporting end date",
    value=date(2026, 12, 31)
)

if report_start > report_end:
    st.error("Invalid reporting date range.")
    st.stop()

if not analyst:
    st.warning("Enter an analyst name.")
    st.stop()

if st.sidebar.button("Refresh application"):
    st.rerun()


# ==========================================
# SUMMARY METRICS
# ==========================================

summary = query("""
    SELECT
        COUNT(*) AS outlets,
        COUNT(DISTINCT country) AS countries
    FROM dim_outlet
""").iloc[0]

coverage = query("""
    SELECT
        COUNT(*) AS expected,
        COALESCE(
            SUM(submission_status <> 'MISSING'), 0
        ) AS received
    FROM vw_submission_status
    WHERE business_date BETWEEN %s AND %s
""", (report_start, report_end)).iloc[0]

expected = int(coverage["expected"])
received = int(coverage["received"])

percentage = (
    received / expected * 100
    if expected else None
)

c1, c2, c3, c4 = st.columns(4)

c1.metric("Registered outlets", int(summary["outlets"]))
c2.metric("Countries", int(summary["countries"]))
c3.metric("Received submissions", f"{received:,}")
c4.metric(
    "Collection coverage",
    f"{percentage:.2f}%" if percentage is not None
    else "N/A"
)


tab1, tab2, tab3, tab4 = st.tabs([
    "Outlet management",
    "Data collection",
    "Corrections & exceptions",
    "Monitoring & refresh"
])


# ==========================================
# TAB 1: OUTLET MANAGEMENT
# ==========================================

with tab1:

    st.subheader("Registered outlets")

    outlets_df = query("""
        SELECT
            outlet_id,
            outlet_name,
            country,
            region,
            timezone,
            collection_interval_hours,
            collection_time_local,
            operating_days,
            activation_date,
            is_active
        FROM dim_outlet
        ORDER BY outlet_id
    """)

    show_table(outlets_df)

    st.divider()

    with st.expander("Register new outlet"):

        with st.form("register_outlet"):

            outlet_id = st.text_input("Outlet ID")
            outlet_name = st.text_input("Outlet name")
            country = st.text_input("Country")
            region = st.text_input("Region")

            outlet_timezone = st.selectbox(
                "Time zone",
                sorted(available_timezones())
            )

            interval = st.number_input(
                "Collection interval (hours)",
                min_value=1,
                max_value=168,
                value=24
            )

            collection_time = st.time_input(
                "Local collection time",
                value=time(2, 0)
            )

            days = st.multiselect(
                "Operating days (1=Monday, 7=Sunday)",
                list(range(1, 8)),
                default=list(range(1, 8))
            )

            activation = st.date_input(
                "Activation date",
                value=date.today()
            )

            submitted = st.form_submit_button(
                "Register outlet"
            )

        if submitted:

            try:

                outlet_id = outlet_id.strip().upper()

                if not re.fullmatch(
                    r"[A-Z0-9_-]{3,20}", outlet_id
                ):
                    raise ValueError("Invalid outlet ID.")

                if not all([
                    outlet_name.strip(),
                    country.strip(),
                    region.strip(),
                    days
                ]):
                    raise ValueError(
                        "Complete all required fields."
                    )

                source_path = f"data/sources/{outlet_id}"

                source_dir = safe_source_path(source_path)

                source_dir.mkdir(
                    parents=True,
                    exist_ok=True
                )

                execute("""
                    INSERT INTO dim_outlet (
                        outlet_id,
                        outlet_name,
                        country,
                        region,
                        timezone,
                        source_path,
                        collection_interval_hours,
                        collection_time_local,
                        operating_days,
                        activation_date,
                        closure_dates,
                        is_active
                    )
                    VALUES (
                        %s, %s, %s, %s, %s, %s,
                        %s, %s, %s, %s, %s, 1
                    )
                """, (
                    outlet_id,
                    outlet_name.strip(),
                    country.strip(),
                    region.strip(),
                    outlet_timezone,
                    source_path,
                    int(interval),
                    collection_time.isoformat(),
                    ",".join(map(str, sorted(days))),
                    activation,
                    json.dumps([])
                ))

                st.success(
                    f"Outlet {outlet_id} registered."
                )

                st.info(
                    "Refresh the application to see "
                    "the new outlet."
                )

            except Exception as error:
                st.error(str(error))

    st.divider()

    with st.expander("Configure existing outlet"):

        selected_id = st.selectbox(
            "Select outlet",
            outlets_df["outlet_id"].tolist(),
            key="configure_outlet"
        )

        config = query("""
            SELECT *
            FROM dim_outlet
            WHERE outlet_id = %s
        """, (selected_id,)).iloc[0].to_dict()

        from monitoring import parse_collection_time

        closures = config["closure_dates"]

        if isinstance(closures, str):
            closures = json.loads(closures)

        closures = closures or []

        with st.form("update_outlet"):

            source = st.text_input(
                "Source directory",
                value=config["source_path"]
            )

            new_timezone = st.text_input(
                "IANA time zone",
                value=config["timezone"]
            )

            new_interval = st.number_input(
                "Collection interval (hours)",
                min_value=1,
                max_value=168,
                value=int(
                    config["collection_interval_hours"]
                )
            )

            new_time = st.time_input(
                "Collection time",
                value=parse_collection_time(
                    config["collection_time_local"]
                )
            )

            new_days = st.multiselect(
                "Operating days",
                list(range(1, 8)),
                default=[
                    int(day)
                    for day in config[
                        "operating_days"
                    ].split(",")
                ]
            )

            closure_text = st.text_area(
                "Closure dates (YYYY-MM-DD, one per line)",
                value="\n".join(closures)
            )

            active = st.checkbox(
                "Active outlet",
                value=bool(config["is_active"])
            )

            update = st.form_submit_button(
                "Save configuration"
            )

        if update:

            try:

                ZoneInfo(new_timezone)

                safe_source_path(source)

                if not new_days:
                    raise ValueError(
                        "Select at least one operating day."
                    )

                new_closures = sorted({
                    date.fromisoformat(
                        value.strip()
                    ).isoformat()
                    for value in closure_text.splitlines()
                    if value.strip()
                })

                execute("""
                    UPDATE dim_outlet
                    SET source_path = %s,
                        timezone = %s,
                        collection_interval_hours = %s,
                        collection_time_local = %s,
                        operating_days = %s,
                        closure_dates = %s,
                        is_active = %s
                    WHERE outlet_id = %s
                """, (
                    source,
                    new_timezone,
                    int(new_interval),
                    new_time.isoformat(),
                    ",".join(
                        map(str, sorted(new_days))
                    ),
                    json.dumps(new_closures),
                    int(active),
                    selected_id
                ))

                st.success("Configuration updated.")

            except Exception as error:
                st.error(str(error))


# ==========================================
# TAB 2: DATA COLLECTION
# ==========================================

with tab2:

    st.subheader("Manual CSV submission")

    active_outlets = {
        outlet["outlet_id"]: outlet
        for outlet in get_registered_outlets()
    }

    if active_outlets:

        selected = st.selectbox(
            "Outlet",
            list(active_outlets),
            key="collection_outlet"
        )

        uploaded = st.file_uploader(
            "Upload aggregate daily statistics",
            type=["csv"]
        )

        if uploaded is not None:

            try:

                preview = pd.read_csv(uploaded)

                st.write(
                    f"Uploaded records: {len(preview):,}"
                )

                show_table(preview.head(10))

            except Exception as error:
                st.error(str(error))

        if st.button(
            "Validate and collect",
            disabled=uploaded is None
        ):

            try:

                outlet = active_outlets[selected]

                upload_dir = (
                    BASE_DIR
                    / "data"
                    / "manual_uploads"
                    / selected
                )

                upload_dir.mkdir(
                    parents=True,
                    exist_ok=True
                )

                filename = (
                    uuid.uuid4().hex
                    + "_"
                    + Path(uploaded.name).name
                )

                file_path = upload_dir / filename

                file_path.write_bytes(
                    uploaded.getvalue()
                )

                with st.spinner("Processing submission..."):

                    status, stats = process_file(
                        outlet,
                        file_path,
                        mode="MANUAL",
                        triggered_by=analyst
                    )

                if status in ("SUCCESS", "DUPLICATE"):
                    st.success(status)

                elif status in ("PARTIAL", "REJECTED"):
                    st.warning(status)

                else:
                    st.error(status)

                show_table(
                    pd.DataFrame([stats])
                )

            except Exception as error:
                st.error(str(error))

    else:
        st.info("No active outlets available.")

    st.divider()

    st.subheader("Run configured collection")

    force = st.checkbox(
        "Ignore collection interval for this run"
    )

    if st.button("Run collection"):

        try:

            with st.spinner("Running dispatcher..."):
                totals = dispatch(force=force)

            show_table(pd.DataFrame([totals]))

            if totals["failures"]:
                st.warning("Collection completed with failures.")
            else:
                st.success("Collection run completed.")

        except Exception as error:
            st.error(str(error))

    st.divider()

    st.subheader("Retry failed submissions")

    failed = query("""
        SELECT
            batch_id,
            outlet_id,
            source_file,
            error_message
        FROM ingestion_log
        WHERE status = 'FAILED'
        ORDER BY batch_id DESC
        LIMIT 100
    """)

    show_table(failed)

    if not failed.empty:

        retry_id = st.selectbox(
            "Failed batch",
            failed["batch_id"].tolist()
        )

        if st.button("Retry selected batch"):

            try:

                batch = failed[
                    failed["batch_id"] == retry_id
                ].iloc[0]

                source_file = Path(batch["source_file"])

                if not source_file.is_absolute():
                    source_file = BASE_DIR / source_file

                source_file = source_file.resolve()

                if not source_file.is_relative_to(
                    (BASE_DIR / "data").resolve()
                ):
                    raise ValueError("Invalid retry path.")

                if not source_file.is_file():
                    raise ValueError(
                        "Original file unavailable. "
                        "Restore it or upload it again."
                    )

                outlet = active_outlets[
                    batch["outlet_id"]
                ]

                status, stats = process_file(
                    outlet,
                    source_file,
                    mode="RETRY",
                    triggered_by=analyst
                )

                st.write("Retry status:", status)
                show_table(pd.DataFrame([stats]))

            except Exception as error:
                st.error(str(error))


# ==========================================
# TAB 3: CORRECTIONS AND EXCEPTIONS
# ==========================================

with tab3:

    rejected_rows = []
    rejected = None

    st.subheader("Ingestion exceptions")

    exceptions = query("""
        SELECT *
        FROM vw_ingestion_exceptions
        ORDER BY batch_id DESC
        LIMIT 100
    """)

    show_table(exceptions)

    st.divider()

    st.subheader("Review rejected submissions")

    if not exceptions.empty:

        exception_id = st.selectbox(
            "Select exception batch",
            exceptions["batch_id"].tolist()
        )

        exception = exceptions[
            exceptions["batch_id"] == exception_id
        ].iloc[0]

        details = exception["validation_details"]

        if isinstance(details, str):
            details = json.loads(details)

        details = details or []

        rejected_rows = [
            item for item in details
            if isinstance(item, dict)
            and "payload" in item
        ]

        if rejected_rows:

            row_index = st.selectbox(
                "Select rejected record",
                range(len(rejected_rows)),
                format_func=lambda i: (
                    f"CSV row "
                    f"{rejected_rows[i].get('csv_row', i)}"
                )
            )

            rejected = rejected_rows[row_index]

            st.json(rejected)

        else:
            st.info(
                "No row-level payload retained "
                "for this batch."
            )

    st.divider()

    st.subheader("Approve or correct daily statistics")

    all_outlets = query("""
        SELECT outlet_id
        FROM dim_outlet
        ORDER BY outlet_id
    """)

    correction_outlet = st.selectbox(
        "Outlet to review",
        all_outlets["outlet_id"].tolist(),
        key="correction_outlet"
    )

    correction_date = st.date_input(
        "Business date to review",
        value=date(2026, 12, 31)
    )

    if st.button("Load warehouse record"):

        current = query("""
            SELECT *
            FROM fact_outlet_daily
            WHERE outlet_id = %s
              AND business_date = %s
        """, (
            correction_outlet,
            correction_date
        ))

        st.session_state["correction_review"] = {
            "outlet_id": correction_outlet,
            "business_date": correction_date.isoformat(),
            "existing": (
                current.iloc[0].to_dict()
                if not current.empty else None
            )
        }

        st.session_state["review_token"] = uuid.uuid4().hex

    if st.button("Load selected rejected payload"):

        try:

            if not rejected_rows:
                raise ValueError(
                    "Select a rejected payload first."
                )

            payload = rejected["payload"]

            current = query("""
                SELECT *
                FROM fact_outlet_daily
                WHERE outlet_id = %s
                  AND business_date = %s
            """, (
                payload["outlet_id"],
                payload["business_date"]
            ))

            st.session_state["correction_review"] = {
                "outlet_id": payload["outlet_id"],
                "business_date": payload["business_date"],
                "existing": (
                    current.iloc[0].to_dict()
                    if not current.empty else None
                ),
                "proposed": payload
            }

            st.session_state["review_token"] = (
                uuid.uuid4().hex
            )

        except Exception as error:
            st.error(str(error))

    review = st.session_state.get("correction_review")

    if review:

        existing = review["existing"]

        st.write(
            "Reviewing:",
            review["outlet_id"],
            review["business_date"]
        )

        if existing:
            show_table(pd.DataFrame([existing]))
        else:
            st.info("No existing warehouse record.")

        proposed = review.get(
            "proposed",
            existing or {}
        )

        token = st.session_state["review_token"]

        with st.form(f"correction_form_{token}"):

            corrected = {
                "outlet_id": review["outlet_id"],
                "business_date": review["business_date"]
            }

            for metric in METRIC_COLUMNS:

                corrected[metric] = st.text_input(
                    metric.replace("_", " ").title(),
                    value=str(proposed.get(metric, 0))
                )

            reason = st.text_area(
                "Reason for approval or correction"
            )

            confirmed = st.checkbox(
                "I have reviewed all proposed values."
            )

            approve = st.form_submit_button(
                "Approve submission"
            )

        if approve:

            try:

                if not confirmed:
                    raise ValueError(
                        "Review confirmation is required."
                    )

                message = approve_submission(
                    outlet_id=review["outlet_id"],
                    payload=corrected,
                    reason=reason,
                    analyst=analyst,
                    expected_hash=(
                        existing["payload_hash"]
                        if existing else None
                    )
                )

                st.success(message)

                st.session_state.pop(
                    "correction_review",
                    None
                )

            except Exception as error:
                st.error(str(error))

    st.divider()

    st.subheader("Correction audit history")

    show_table(query("""
        SELECT *
        FROM correction_audit
        ORDER BY correction_id DESC
        LIMIT 100
    """))


# ==========================================
# TAB 4: MONITORING AND REFRESH
# ==========================================

with tab4:

    st.subheader("Outlet collection health")

    show_table(query("""
        SELECT *
        FROM vw_outlet_health
        ORDER BY outlet_id
    """))

    st.divider()

    st.subheader("Missing and overdue submissions")

    simulated = st.checkbox(
        "Use simulated monitoring date"
    )

    if simulated:

        simulated_date = st.date_input(
            "Simulated UTC date",
            value=date(2027, 1, 5)
        )

        simulated_time = st.time_input(
            "Simulated UTC time",
            value=time(12, 0)
        )

        now = datetime.combine(
            simulated_date,
            simulated_time,
            tzinfo=timezone.utc
        )

    else:
        now = datetime.now(timezone.utc)

    st.caption(f"Monitoring clock: {now}")

    overdue = get_overdue_submissions(
        report_start,
        report_end,
        now_utc=now
    )

    st.metric(
        "Overdue submissions",
        len(overdue)
    )

    overdue_df = pd.DataFrame(overdue)

    show_table(overdue_df)

    if not overdue_df.empty:

        st.download_button(
            "Export overdue submissions",
            overdue_df.to_csv(index=False),
            file_name="overdue_submissions.csv",
            mime="text/csv"
        )

    st.divider()

    st.subheader("Daily collection coverage")

    daily = query("""
        SELECT
            business_date,
            SUM(expected_submissions) AS expected,
            SUM(received_submissions) AS received,
            SUM(missing_submissions) AS missing,
            SUM(zero_submissions) AS confirmed_zero
        FROM vw_daily_coverage
        WHERE business_date BETWEEN %s AND %s
        GROUP BY business_date
        ORDER BY business_date
    """, (report_start, report_end))

    if not daily.empty:

        st.line_chart(
            daily.set_index("business_date")[
                ["expected", "received"]
            ]
        )

    show_table(daily)

    st.divider()

    st.subheader("Power BI refresh coordination")

    if "refresh_notice" in st.session_state:
        st.success(st.session_state.pop("refresh_notice"))

    show_table(query("SELECT * FROM vw_refresh_health"))
    st.info("Refresh Power BI Desktop manually. Record only actual results for requests included in the attempt.")

    pending = query("""
        SELECT * FROM refresh_log
        WHERE status = 'PENDING'
        ORDER BY refresh_id
    """)
    show_table(pending)

    if not pending.empty:
        all_pending = st.checkbox("Select all pending requests", key="refresh_all_pending")
        ids = [int(i) for i in pending["refresh_id"]]
        selected = ids if all_pending else st.multiselect("Pending refresh IDs", ids, key="refresh_pending_ids")
        result = st.radio("Actual refresh result", ["SUCCESS", "FAILED"], key="refresh_actual_result")
        reason = st.text_area("Actual failure reason", key="refresh_failure_reason") if result == "FAILED" else None
        confirmed = st.checkbox("I attempted the actual Power BI refresh for these requests.", key="refresh_confirm_actual")
        if st.button("Record refresh result", disabled=not confirmed):
            try:
                count = record_refresh_result(selected, result, analyst, reason)
                st.session_state["refresh_notice"] = f"Recorded {count} requests as {result}."
                st.rerun()
            except Exception as error:
                st.error(str(error))

    st.divider()
    st.subheader("Retry unresolved refresh failures")
    failed = query("""
        SELECT * FROM vw_latest_refresh_attempt
        WHERE status = 'FAILED' AND batch_id IS NOT NULL
        ORDER BY refresh_id DESC
    """)
    show_table(failed)
    if not failed.empty:
        ids = [int(i) for i in failed["refresh_id"]]
        all_failed = st.checkbox("Select all unresolved failures", key="refresh_all_failed")
        selected_failed = ids if all_failed else st.multiselect("Failed refresh IDs", ids, key="refresh_failed_ids")
        if st.button("Create refresh retry requests"):
            try:
                created = create_refresh_retries(selected_failed, analyst)
                st.session_state["refresh_notice"] = f"Created {len(created)} new pending retry requests. Original failures preserved."
                st.rerun()
            except Exception as error:
                st.error(str(error))

    st.subheader("Recent refresh history")
    show_table(query("""
        SELECT * FROM refresh_log
        ORDER BY refresh_id DESC
        LIMIT 100
    """))
