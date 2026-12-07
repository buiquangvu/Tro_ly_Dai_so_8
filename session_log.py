"""Lưu sự kiện trong SQLite và xuất CSV cho giáo viên."""

import argparse
import csv
import io
import os
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

COLUMNS = (
    "event_id", "timestamp_utc", "session_id", "run_id", "problem_id",
    "event_type", "attempt_no", "status", "hint_level", "max_hint_level",
    "previous_step", "submitted_step",
)
SCHEMA = """
CREATE TABLE IF NOT EXISTS events (
    event_id INTEGER PRIMARY KEY,
    timestamp_utc TEXT NOT NULL,
    session_id TEXT NOT NULL,
    run_id TEXT NOT NULL,
    problem_id TEXT NOT NULL,
    event_type TEXT NOT NULL,
    attempt_no INTEGER NOT NULL,
    status TEXT NOT NULL,
    hint_level INTEGER NOT NULL,
    max_hint_level INTEGER NOT NULL,
    previous_step TEXT NOT NULL,
    submitted_step TEXT NOT NULL
)
"""


LINK_SCHEMA = """
CREATE TABLE IF NOT EXISTS independent_runs (
    session_id TEXT NOT NULL,
    run_id TEXT NOT NULL,
    practice_run_id TEXT NOT NULL,
    PRIMARY KEY (session_id, run_id),
    UNIQUE (session_id, practice_run_id)
)
"""


ERROR_SCHEMA = """
CREATE TABLE IF NOT EXISTS event_errors (
    event_id INTEGER PRIMARY KEY REFERENCES events(event_id),
    error_code TEXT NOT NULL
)
"""


REPAIR_SCHEMA = """
CREATE TABLE IF NOT EXISTS event_repairs (
    event_id INTEGER PRIMARY KEY REFERENCES events(event_id),
    first_wrong_attempt INTEGER NOT NULL,
    repair_hint_level INTEGER NOT NULL
)
"""


EVIDENCE_SCHEMA = """
CREATE TABLE IF NOT EXISTS event_messages (
    event_id INTEGER PRIMARY KEY REFERENCES events(event_id),
    display_text TEXT NOT NULL
)
"""


def connect() -> sqlite3.Connection:
    default_path = Path(__file__).resolve().parent / "data" / "practice.sqlite3"
    db_path = Path(os.environ.get("ALGEBRA_PRACTICE_DB", str(default_path)))
    db_path.parent.mkdir(parents=True, exist_ok=True)
    return sqlite3.connect(db_path, timeout=10)


def record_event(
    session_id: str,
    run_id: str,
    problem_id: str,
    event_type: str,
    attempt_no: int,
    *,
    status: str = "",
    hint_level: int = 0,
    max_hint_level: int = 0,
    previous_step: str = "",
    submitted_step: str = "",
    practice_run_id: str | None = None,
    error_code: str = "",
    repair: tuple[int, int] | None = None,
    display_text: str = "",
):
    timestamp = datetime.now(timezone.utc).isoformat(timespec="milliseconds")
    row = (
        timestamp, session_id, run_id, problem_id, event_type, attempt_no,
        status, hint_level, max_hint_level, previous_step, submitted_step,
    )
    columns = ", ".join(COLUMNS[1:])
    placeholders = ", ".join("?" for _ in row)
    with closing(connect()) as db, db:
        db.execute(SCHEMA)
        if event_type == "problem_started" and practice_run_id is not None:
            db.execute(LINK_SCHEMA)
            db.execute(
                "INSERT INTO independent_runs VALUES (?, ?, ?)",
                (session_id, run_id, practice_run_id),
            )
        event = db.execute(f"INSERT INTO events ({columns}) VALUES ({placeholders})", row)
        if display_text:
            db.execute(EVIDENCE_SCHEMA)
            db.execute("INSERT INTO event_messages VALUES (?, ?)", (event.lastrowid, display_text))
        if error_code:
            db.execute(ERROR_SCHEMA)
            db.execute(
                "INSERT INTO event_errors VALUES (?, ?)", (event.lastrowid, error_code)
            )
        if repair is not None:
            db.execute(REPAIR_SCHEMA)
            db.execute(
                "INSERT INTO event_repairs VALUES (?, ?, ?)",
                (event.lastrowid, *repair),
            )
        if event_type == "submission" and status == "complete":
            completion = (*row[:4], "completed", *row[5:])
            db.execute(f"INSERT INTO events ({columns}) VALUES ({placeholders})", completion)


def spreadsheet_value(value):
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


EVENT_COLUMNS = (*COLUMNS, "error_code", "first_wrong_attempt", "repair_hint_level", "display_text")


def read_events(session_id: str | None = None, practice_run_id: str | None = None, *, run_id: str | None = None) -> list[dict]:
    query = (
        f"SELECT {', '.join(EVENT_COLUMNS)} FROM events "
        "LEFT JOIN event_errors USING (event_id) "
        "LEFT JOIN event_repairs USING (event_id) "
        "LEFT JOIN event_messages USING (event_id)"
    )
    clauses, arguments = [], []
    if session_id is not None:
        clauses.append("session_id = ?")
        arguments.append(session_id)
    if run_id is not None:
        clauses.append("run_id = ?")
        arguments.append(run_id)
    if practice_run_id is not None:
        clauses.append(
            "(run_id = ? OR run_id IN (SELECT run_id FROM independent_runs "
            "WHERE independent_runs.session_id = events.session_id AND practice_run_id = ?))"
        )
        arguments.extend((practice_run_id, practice_run_id))
    if clauses:
        query += " WHERE " + " AND ".join(clauses)
    with closing(connect()) as db, db:
        db.row_factory = sqlite3.Row
        for schema in (SCHEMA, ERROR_SCHEMA, REPAIR_SCHEMA, LINK_SCHEMA, EVIDENCE_SCHEMA):
            db.execute(schema)
        return [dict(row) for row in db.execute(query + " ORDER BY event_id", arguments)]


def export_csv(session_id: str | None = None) -> bytes:
    output = io.StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(EVENT_COLUMNS)
    for row in read_events(session_id):
        writer.writerow(spreadsheet_value(row[key]) for key in EVENT_COLUMNS)
    return output.getvalue().encode("utf-8-sig")


def main():
    parser = argparse.ArgumentParser(description="Xuất CSV từ nhật ký Đại số lớp 8.")
    parser.add_argument("output", type=Path, help="Tên tệp CSV cần tạo.")
    args = parser.parse_args()
    with args.output.open("xb") as output:
        output.write(export_csv())
    print(f"Đã tạo {args.output}")


if __name__ == "__main__":
    main()
