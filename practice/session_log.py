"""Lưu sự kiện trong SQLite và xuất CSV cho giáo viên."""

import argparse
import json
from algebra.fractions import BY_CODE as FRACTION_CODES
from algebra.fraction_independent import EVENT as FRACTION_INDEPENDENT_EVENT, PAIRS
import csv
import io
import os
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

from practice.classroom_schema import CAN_WORK, ensure_class_tables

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


ACCOUNTS_SCHEMA = """
CREATE TABLE IF NOT EXISTS student_accounts (
    username TEXT PRIMARY KEY,
    history_id TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    revision INTEGER NOT NULL DEFAULT 1,
    active INTEGER NOT NULL DEFAULT 1
)
"""
PERSONAL_SCOPE = "NOT EXISTS (SELECT 1 FROM class_runs WHERE run_id = events.run_id)"
GUEST_SCOPE = "NOT EXISTS (SELECT 1 FROM student_accounts WHERE history_id = events.session_id)"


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


FOLLOWUP_SCHEMA = """
CREATE TABLE IF NOT EXISTS followup_runs (
    event_id INTEGER PRIMARY KEY REFERENCES events(event_id),
    parent_run_id TEXT NOT NULL
)
"""


FOLLOWUP_SELECTION_SCHEMA = """
CREATE TABLE IF NOT EXISTS followup_selections (
    event_id INTEGER PRIMARY KEY REFERENCES followup_runs(event_id),
    focus_error_code TEXT NOT NULL,
    selection_reason TEXT NOT NULL,
    matched_error INTEGER NOT NULL
)
"""


EVIDENCE_SCHEMA = """
CREATE TABLE IF NOT EXISTS event_messages (
    event_id INTEGER PRIMARY KEY REFERENCES events(event_id),
    display_text TEXT NOT NULL
)
"""


def database_path() -> Path:
    default_path = Path(__file__).resolve().parents[1] / "data" / "practice.sqlite3"
    return Path(os.environ.get("ALGEBRA_PRACTICE_DB", str(default_path)))


def connect() -> sqlite3.Connection:
    db_path = database_path()
    db_path.parent.mkdir(parents=True, exist_ok=True)
    return sqlite3.connect(db_path, timeout=10)


class PracticeChangedError(Exception):
    """Một phiên trình duyệt khác vừa cập nhật lượt làm này."""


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
    followup_parent_id: str | None = None,
    followup_selection: tuple[str, str, bool] | None = None,
    error_code: str = "",
    repair: tuple[int, int] | None = None,
    display_text: str = "",
    student_revision: int | None = None,
    expected_event_id: int | None = None,
    assigned_task: tuple[str, str] | None = None,
    fraction_state: dict | None = None,
) -> int:
    if (fraction_state is not None) != (assigned_task is not None and problem_id in FRACTION_CODES):
        raise ValueError("Lượt phân thức phải lưu tiến độ cùng bước kiểm tra.")
    independent = event_type == FRACTION_INDEPENDENT_EVENT
    if independent and (not assigned_task or problem_id not in PAIRS):
        raise ValueError("Bài giao này chưa có bài độc lập.")
    timestamp = datetime.now(timezone.utc).isoformat(timespec="milliseconds")
    row = (
        timestamp, session_id, run_id, problem_id, event_type, attempt_no,
        status, hint_level, max_hint_level, previous_step, submitted_step,
    )
    columns = ", ".join(COLUMNS[1:])
    placeholders = ", ".join("?" for _ in row)
    with closing(connect()) as db, db:
        db.execute(SCHEMA)
        if assigned_task is not None and student_revision is None:
            raise PermissionError("Bài được giao cần tài khoản học sinh.")
        if student_revision is not None:
            ensure_class_tables(db)
            db.execute("BEGIN IMMEDIATE")
            account = db.execute(
                "SELECT revision, active FROM student_accounts WHERE history_id = ?", (session_id,),
            ).fetchone()
            if account != (student_revision, 1):
                raise PermissionError("Phiên học sinh đã hết hiệu lực.")
            mapped = db.execute(
                "SELECT assignment_id, problem_id, history_id FROM class_runs WHERE run_id = ?", (run_id,),
            ).fetchone()
            if assigned_task is not None or mapped is not None:
                if (assigned_task is None or mapped != (*assigned_task, session_id)
                        or assigned_task[1] != problem_id
                        or not db.execute(CAN_WORK, (*assigned_task, session_id)).fetchone()):
                    raise PermissionError("Bài được giao đã đóng hoặc em không còn trong lớp.")
                if independent:
                    completed, submitted = db.execute(
                        """SELECT MAX(event_type = 'completed'), MAX(event_type = ?)
                           FROM events WHERE session_id = ? AND run_id = ?""",
                        (FRACTION_INDEPENDENT_EVENT, session_id, run_id),
                    ).fetchone()
                    if not completed or submitted:
                        raise PracticeChangedError
                elif db.execute(
                    """SELECT 1 FROM events WHERE session_id = ? AND run_id = ?
                       AND (? = 'problem_started' OR event_type = 'completed')""",
                    (session_id, run_id, event_type),
                ).fetchone():
                    raise PracticeChangedError
            if event_type != "problem_started":
                db.execute("CREATE INDEX IF NOT EXISTS practice_run_events ON events(session_id, run_id, event_id)")
                latest, = db.execute(
                    "SELECT MAX(event_id) FROM events WHERE session_id = ? AND run_id = ?",
                    (session_id, run_id),
                ).fetchone()
                if latest != expected_event_id:
                    raise PracticeChangedError
        if event_type == "problem_started" and practice_run_id is not None:
            db.execute(LINK_SCHEMA)
            db.execute(
                "INSERT INTO independent_runs VALUES (?, ?, ?)",
                (session_id, run_id, practice_run_id),
            )
        event = db.execute(f"INSERT INTO events ({columns}) VALUES ({placeholders})", row)
        if followup_parent_id is not None:
            db.execute(FOLLOWUP_SCHEMA)
            db.execute(
                "INSERT INTO followup_runs VALUES (?, ?)", (event.lastrowid, followup_parent_id)
            )
            if followup_selection is not None:
                db.execute(FOLLOWUP_SELECTION_SCHEMA)
                db.execute(
                    "INSERT INTO followup_selections VALUES (?, ?, ?, ?)",
                    (event.lastrowid, *followup_selection),
                )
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
            event = db.execute(f"INSERT INTO events ({columns}) VALUES ({placeholders})", completion)
        if fraction_state is not None:
            db.execute(
                """INSERT INTO class_fraction_progress VALUES (?, ?, ?)
                   ON CONFLICT(run_id) DO UPDATE SET event_id = excluded.event_id, state = excluded.state""",
                (run_id, event.lastrowid, json.dumps(fraction_state, ensure_ascii=False)),
            )
        return event.lastrowid


def spreadsheet_value(value):
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


EVENT_COLUMNS = (
    *COLUMNS, "error_code", "first_wrong_attempt", "repair_hint_level", "display_text", "parent_run_id",
    "focus_error_code", "selection_reason", "matched_error",
)


def read_events(session_id: str | None = None, practice_run_id: str | None = None, *, run_id: str | None = None, guest_only: bool = False, personal_only: bool = False) -> list[dict]:
    query = (
        f"SELECT {', '.join(EVENT_COLUMNS)} FROM events "
        "LEFT JOIN event_errors USING (event_id) "
        "LEFT JOIN event_repairs USING (event_id) "
        "LEFT JOIN event_messages USING (event_id) "
        "LEFT JOIN followup_runs USING (event_id) "
        "LEFT JOIN followup_selections USING (event_id)"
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
    if guest_only:
        clauses.append(GUEST_SCOPE)
    if personal_only:
        clauses.append(PERSONAL_SCOPE)
    if clauses:
        query += " WHERE " + " AND ".join(clauses)
    with closing(connect()) as db, db:
        db.row_factory = sqlite3.Row
        for schema in (SCHEMA, ERROR_SCHEMA, REPAIR_SCHEMA, LINK_SCHEMA, EVIDENCE_SCHEMA, FOLLOWUP_SCHEMA, FOLLOWUP_SELECTION_SCHEMA):
            db.execute(schema)
        if personal_only:
            ensure_class_tables(db)
        if guest_only:
            db.execute(ACCOUNTS_SCHEMA)
        return [dict(row) for row in db.execute(query + " ORDER BY event_id", arguments)]


def export_csv(session_id: str | None = None, *, personal_only: bool = False) -> bytes:
    output = io.StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(EVENT_COLUMNS)
    for row in read_events(session_id, personal_only=personal_only):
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
