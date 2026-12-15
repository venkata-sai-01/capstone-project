import csv
import io
import json
import math
import sqlite3
import sys
from collections import deque
from contextlib import closing
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlparse
from urllib.request import Request, urlopen

import pg8000.dbapi
import streamlit as st


PROJECT_DIR = Path(__file__).resolve().parents[1]
DATA_DIR = PROJECT_DIR / "data"
TABLES = {
    "challan_blockchain.db": "blockchain_blocks",
    "citizen_safety.db": "citizen_reports",
    "traffic_registry.db": "vahan_registry",
    "traffic_timeseries.db": "highway_telemetry",
}
CSV_FILE = DATA_DIR / "traffic_violations_log.csv"
MAX_ROWS = 1000

if str(PROJECT_DIR) not in sys.path:
    sys.path.insert(0, str(PROJECT_DIR))
from src.config import DATABASE_URL, DASHBOARD_API_URL, SQLITE_DATABASE_DIR
from src.auth import AuthenticationConfigurationError, OPERATOR, authenticate_token
from src.services.advanced_features import advanced_features
from src.services.accounts import identity


def dashboard_role(token):
    user = identity(token)
    if user:
        return OPERATOR if user[1] == "admin" else user[1]
    return authenticate_token(token)


def postgres_connection_options() -> dict[str, Any]:
    parsed_url = urlparse(DATABASE_URL)
    return {
        "host": parsed_url.hostname or "localhost",
        "port": parsed_url.port or 5432,
        "database": unquote(parsed_url.path.lstrip("/")),
        "user": unquote(parsed_url.username or ""),
        "password": unquote(parsed_url.password or ""),
        "timeout": 10,
    }


@st.cache_data(ttl=30, max_entries=16)
def read_table(database: str, table: str) -> tuple[list[str], list[dict], int]:
    if DATABASE_URL:
        if TABLES.get(database) != table:
            raise ValueError(f"Unsupported database table: {database}/{table}")
        try:
            with closing(pg8000.dbapi.connect(**postgres_connection_options())) as connection:
                cursor = connection.cursor()
                try:
                    cursor.execute(
                        f'SELECT * FROM "{table}" LIMIT %s', (MAX_ROWS,)
                    )
                    raw_rows = cursor.fetchall()
                    columns = (
                        [description[0] for description in cursor.description]
                        if cursor.description
                        else []
                    )
                    cursor.execute(f'SELECT COUNT(*) FROM "{table}"')
                    count_row = cursor.fetchone()
                    total = int(count_row[0]) if count_row else 0
                finally:
                    cursor.close()
        except pg8000.dbapi.DatabaseError as exc:
            raise RuntimeError(
                f"Could not read {table} from PostgreSQL: {exc}"
            ) from exc
        return columns, [dict(zip(columns, row)) for row in raw_rows], total

    path = Path(SQLITE_DATABASE_DIR) / database
    if not path.is_file():
        raise FileNotFoundError(f"Database file not found: {path}")

    try:
        with closing(sqlite3.connect(path)) as connection:
            connection.row_factory = sqlite3.Row
            with connection:
                cursor = connection.execute(
                    f'SELECT * FROM "{table}" LIMIT ?', (MAX_ROWS,)
                )
                columns = [description[0] for description in cursor.description or []]
                rows = cursor.fetchall()
                total = connection.execute(
                    f'SELECT COUNT(*) FROM "{table}"'
                ).fetchone()[0]
    except sqlite3.Error as exc:
        raise RuntimeError(f"Could not read {table} from {database}: {exc}") from exc

    return columns, [dict(row) for row in rows], total


@st.cache_data(ttl=30, max_entries=4)
def read_violations() -> tuple[list[str], list[dict], int]:
    if DATABASE_URL:
        try:
            with closing(pg8000.dbapi.connect(**postgres_connection_options())) as connection:
                cursor = connection.cursor()
                try:
                    cursor.execute(
                        "SELECT * FROM traffic_violations "
                        "ORDER BY timestamp DESC LIMIT %s",
                        (MAX_ROWS,),
                    )
                    raw_rows = cursor.fetchall()
                    columns = (
                        [description[0] for description in cursor.description]
                        if cursor.description
                        else []
                    )
                    cursor.execute("SELECT COUNT(*) FROM traffic_violations")
                    count_row = cursor.fetchone()
                    total = int(count_row[0]) if count_row else 0
                finally:
                    cursor.close()
        except pg8000.dbapi.DatabaseError as exc:
            raise RuntimeError(
                f"Could not read traffic violations from PostgreSQL: {exc}"
            ) from exc
        return columns, [dict(zip(columns, row)) for row in raw_rows], total

    if not CSV_FILE.is_file():
        raise FileNotFoundError(f"Violation log not found: {CSV_FILE}")
    try:
        with CSV_FILE.open("r", newline="", encoding="utf-8-sig") as source:
            reader = csv.DictReader(source)
            columns = list(reader.fieldnames or [])
            rows = deque(maxlen=MAX_ROWS)
            total = 0
            for row in reader:
                total += 1
                rows.append(row)
            return columns, list(rows), total
    except (OSError, UnicodeError, csv.Error) as exc:
        raise RuntimeError(f"Could not read the violation log: {exc}") from exc


def show_records(
    columns: list[str], rows: list[dict], empty_message: str, alt_text: str
) -> None:
    if not rows:
        st.info(empty_message)
        return
    st.dataframe(
        rows,
        column_order=columns,
        hide_index=True,
        width="stretch",
        alt=alt_text,
    )


def violations_csv(columns: list[str], rows: list[dict]) -> bytes:
    output = io.StringIO(newline="")
    writer = csv.DictWriter(output, fieldnames=columns)
    writer.writeheader()
    writer.writerows(rows)
    return output.getvalue().encode("utf-8-sig")


def show_database_table(
    database: str, table: str, empty_message: str, alt_text: str
) -> None:
    try:
        columns, rows, _ = read_table(database, table)
    except (FileNotFoundError, RuntimeError) as exc:
        st.error(str(exc))
        return
    show_records(columns, rows, empty_message, alt_text)


def load_counts() -> dict[str, int]:
    counts = {}
    for database, table in TABLES.items():
        try:
            _, _, total = read_table(database, table)
        except (FileNotFoundError, RuntimeError) as exc:
            st.error(str(exc))
            counts[table] = 0
        else:
            counts[table] = total
    try:
        _, _, total = read_violations()
    except (FileNotFoundError, RuntimeError) as exc:
        st.error(str(exc))
        counts["violations"] = 0
    else:
        counts["violations"] = total
    return counts


def render_overview() -> None:
    st.header("System overview")
    backend = "PostgreSQL" if DATABASE_URL else "local SQLite"
    st.caption(
        f"A read-only view of local demo traffic and citizen-safety records in {backend}; "
        "external services are not connected."
    )
    counts = load_counts()

    first_row = st.columns(3)
    first_row[0].metric("Violation log entries", counts["violations"])
    first_row[1].metric("Registered vehicles", counts["vahan_registry"])
    first_row[2].metric("Citizen reports", counts["citizen_reports"])

    second_row = st.columns(2)
    second_row[0].metric("Highway telemetry records", counts["highway_telemetry"])
    second_row[1].metric("Local hash-linked records", counts["blockchain_blocks"])

    st.subheader("Recent violation log")
    try:
        columns, rows, _ = read_violations()
    except (FileNotFoundError, RuntimeError) as exc:
        st.error(str(exc))
    else:
        show_records(
            columns,
            sorted(rows, key=lambda row: row.get("timestamp", row.get("Timestamp", "")), reverse=True)[:10],
            "No violation records are available yet.",
            "Recent traffic violation records",
        )


def render_violations() -> None:
    st.header("Traffic violations")
    st.caption(
        f"Showing up to {MAX_ROWS:,} records from "
        f"{'PostgreSQL' if DATABASE_URL else 'the local CSV log'}."
    )
    try:
        columns, rows, _ = read_violations()
    except (FileNotFoundError, RuntimeError) as exc:
        st.error(str(exc))
        return

    search = st.text_input(
        "Filter violation records",
        type="search",
        placeholder="Search any displayed field",
    ).casefold()
    if search:
        rows = [
            row
            for row in rows
            if search in " ".join(str(value) for value in row.values()).casefold()
        ]
    if rows and "Timestamp" in columns:
        rows = sorted(rows, key=lambda row: row.get("Timestamp", ""), reverse=True)
    show_records(columns, rows, "The violation log is empty.", "Traffic violation log")
    if rows:
        st.download_button(
            "Download displayed violation records as CSV",
            data=violations_csv(columns, rows),
            file_name="traffic_violations.csv",
            mime="text/csv",
        )


def render_registry() -> None:
    st.header("Vehicle registry")
    search = st.text_input("Filter by license plate")
    try:
        columns, rows, _ = read_table("traffic_registry.db", "vahan_registry")
    except (FileNotFoundError, RuntimeError) as exc:
        st.error(str(exc))
        return

    if search:
        term = search.casefold()
        rows = [row for row in rows if term in str(row.get("plate", "")).casefold()]
    show_records(columns, rows, "No vehicles match this filter.", "Vehicle registry records")


def render_citizen_safety() -> None:
    st.header("Citizen safety reports")
    show_database_table(
        "citizen_safety.db",
        "citizen_reports",
        "No citizen reports are available yet.",
        "Citizen safety reports",
    )
    st.caption(
        "Citizen report attachments, if present, are stored in "
        f"{PROJECT_DIR / 'uploads' / 'citizen_uploads'}."
    )


def render_telemetry() -> None:
    st.header("Highway telemetry")
    try:
        columns, rows, _ = read_table("traffic_timeseries.db", "highway_telemetry")
    except (FileNotFoundError, RuntimeError) as exc:
        st.error(str(exc))
        return

    if rows:
        speeds = []
        for row in rows:
            try:
                speed = float(row["speed_kmh"])
            except (TypeError, ValueError):
                continue
            if math.isfinite(speed):
                speeds.append(speed)
        metrics = st.columns(3)
        metrics[0].metric("Records shown", len(rows))
        metrics[1].metric(
            "Vehicles tracked", len({row.get("plate") for row in rows if row.get("plate")})
        )
        metrics[2].metric(
            "Average speed", f"{sum(speeds) / len(speeds):.1f} km/h" if speeds else "N/A"
        )
        if speeds:
            bins: dict[str, int] = {}
            for speed in speeds:
                lower_bound = int(speed // 20) * 20
                label = f"{lower_bound}-{lower_bound + 19} km/h"
                bins[label] = bins.get(label, 0) + 1
            st.bar_chart(
                bins,
                x_label="Speed range",
                y_label="Records",
                horizontal=True,
                alt="Highway telemetry records by speed range",
            )
    show_records(
        columns, rows, "No highway telemetry is available yet.", "Highway telemetry records"
    )


def render_blockchain() -> None:
    st.header("Local hash-linked demo ledger")
    st.caption(
        "This local SHA-256 linked record chain is not a distributed blockchain; "
        "stored metadata is shown as recorded."
    )
    show_database_table(
        "challan_blockchain.db",
        "blockchain_blocks",
        "No blockchain blocks are available yet.",
        "Challan blockchain blocks",
    )


def render_advanced_features() -> None:
    st.header("Advanced traffic intelligence")
    operator = dashboard_role(st.session_state.get("access_token", "")) == OPERATOR
    tab_voice, tab_appeals, tab_queue, tab_duplicate, tab_risk, tab_quality, tab_privacy = (
        st.tabs(
            [
                "Citizen assistant",
                "Violation appeals",
                "Offline challans",
                "Duplicate prevention",
                "Risk summary",
                "Model quality",
                "Privacy audit",
            ]
        )
    )

    with tab_voice:
        question = st.text_input("Ask a local traffic safety question")
        if question:
            st.info(advanced_features.assistant_answer(question)["answer"])

        violation = st.text_input("Violation type", value="No helmet")
        plate = st.text_input("License plate", value="AP 16 BX 1234")
        confidence = st.slider("Detection confidence", 0.0, 1.0, 0.82)
        explanation = advanced_features.explain_violation(
            violation,
            plate,
            confidence,
        )
        st.subheader("Violation explanation")
        st.json(explanation)

    with tab_appeals:
        st.subheader("Submit appeal")
        challan = st.text_input("Challan number")
        appeal_plate = st.text_input("Appeal vehicle plate")
        reason = st.text_area("Appeal reason")
        evidence = st.text_input("Fresh evidence path")
        if st.button("Submit appeal", disabled=not operator) and operator:
            if challan and appeal_plate and reason:
                st.success(str(advanced_features.submit_appeal(
                    challan,
                    appeal_plate,
                    reason,
                    evidence or None,
                )))
            else:
                st.warning("Challan number, plate and reason are required.")

        appeals = advanced_features.list_appeals()
        st.subheader("Appeal review queue")
        show_records(
            ["appeal_id", "challan_no", "plate", "reason", "status", "created_at"],
            appeals,
            "No appeals have been submitted.",
            "Violation appeals",
        )

    with tab_queue:
        st.subheader("Offline challan queue")
        st.json(advanced_features.list_offline_queue())
        if st.button("Queue demo challan", disabled=not operator) and operator:
            st.success(str(advanced_features.enqueue_offline_challan({
                "challan_no": "DEMO-OFFLINE",
                "status": "pending_network",
            })))
        if st.button("Synchronize queued challans", disabled=not operator) and operator:
            st.success(str(advanced_features.sync_offline_queue()))

    with tab_duplicate:
        st.subheader("Duplicate violation check")
        duplicate_plate = st.text_input("Plate to check", value="AP16BX1234")
        duplicate_type = st.text_input("Violation", value="no helmet")
        duplicate_challan = st.text_input("Challan number", value="ECHALLAN-DEMO")
        if st.button("Check for duplicate", disabled=not operator) and operator:
            st.json(advanced_features.is_duplicate(
                duplicate_plate,
                duplicate_type,
                duplicate_challan,
            ))

    with tab_risk:
        url = (DASHBOARD_API_URL or "http://127.0.0.1:8000") + "/api/risk_summary"
        request = Request(url, headers={"Authorization": f"Bearer {st.session_state.access_token}"})
        try:
            with urlopen(request, timeout=3) as response:
                risk = json.load(response)
        except (OSError, ValueError):
            st.info("Insufficient data. The corridor risk service is unavailable.")
        else:
            score = risk["risk_score"]
            st.metric("Corridor risk score", "Insufficient data" if score is None else f"{score}/100")
            st.write(risk)

    with tab_quality:
        summary = advanced_features.model_quality_summary()
        quality_columns = st.columns(3)
        accuracy = summary["accuracy"]
        quality_columns[0].metric("Accuracy", "Awaiting review" if accuracy is None else f"{accuracy}%")
        quality_columns[1].metric("Average confidence", f"{summary['average_confidence']:.2f}")
        quality_columns[2].metric("Reviewed examples", summary["reviewed_examples"])
        with st.expander("Record model-quality result"):
            camera = st.text_input("Camera", value="Camera 1")
            lighting = st.selectbox("Lighting", ["day", "night", "rain", "fog"])
            actual = st.selectbox("Reviewed actual outcome", ["violation", "no_violation"], index=None)
            predicted = st.selectbox("Predicted outcome", ["violation", "no_violation"], index=None)
            confidence = st.slider("Model confidence", 0.0, 1.0, 0.75, key="quality_conf")
            if st.button("Record result", disabled=not (operator and actual and predicted)) and operator:
                advanced_features.record_model_quality(
                    camera,
                    lighting,
                    actual,
                    predicted,
                    confidence,
                )
                st.rerun()

    with tab_privacy:
        st.subheader("Evidence privacy")
        st.caption(
            "Evidence snapshots are returned with detected faces blurred and each access is logged."
        )
        show_records(
            ["evidence_file", "role", "action", "accessed_at"],
            advanced_features.evidence_accesses(),
            "No evidence accesses recorded.",
            "Evidence access history",
        )


def main() -> None:
    st.set_page_config(page_title="Traffic safety dashboard", layout="wide")
    st.title("Traffic safety dashboard")
    access_token = st.sidebar.text_input(
        "Viewer or operator access token",
        type="password",
        key="access_token",
        help="Generate tokens with scripts/configure_api_access.py.",
    )
    try:
        role = dashboard_role(access_token)
    except AuthenticationConfigurationError as exc:
        st.error(f"Dashboard access is unavailable: {exc}")
        st.stop()
    if role is None:
        st.info("Enter a valid viewer or operator token to access traffic and citizen records.")
        st.stop()
    st.sidebar.caption("Operator access" if role == OPERATOR else "Viewer access (read-only)")
    page = st.navigation(
        [
            st.Page(render_overview, title="Overview", icon=":material/dashboard:", default=True),
            st.Page(render_violations, title="Traffic violations", icon=":material/warning:"),
            st.Page(render_registry, title="Vehicle registry", icon=":material/directions_car:"),
            st.Page(render_citizen_safety, title="Citizen safety", icon=":material/health_and_safety:"),
            st.Page(render_telemetry, title="Highway telemetry", icon=":material/monitoring:"),
            st.Page(render_blockchain, title="Local hash-linked ledger", icon=":material/link:"),
            st.Page(render_advanced_features, title="Advanced feature suite", icon=":material/tune:"),
        ]
    )
    page.run()
    st.sidebar.caption(
        "Reads from PostgreSQL and local evidence files."
        if DATABASE_URL
        else "Reads local files from the project directory."
    )


if __name__ == "__main__":
    main()
