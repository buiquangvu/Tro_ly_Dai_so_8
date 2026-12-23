"""Local SQLite backup, verification and recovery into a new database file."""

import argparse
import json
import os
import sqlite3
import tempfile
from contextlib import closing
from pathlib import Path
from time import monotonic

from practice.session_log import database_path

APP_TABLES = (
    "student_accounts", "student_profiles", "teacher_accounts", "teacher_profiles", "teacher_invitations",
    "school_admins", "schools", "school_teachers", "school_years",
    "classrooms", "class_members", "assignments", "assignment_problems", "class_runs",
    "events", "event_errors", "event_messages", "class_feedback_reviews",
    "fraction_progress", "class_fraction_progress", "class_fraction_hints",
    "trial_rounds", "trial_participants", "trial_classes", "trial_class_participants",
    "trial_events", "admin_audit",
)
EXPECTED = {
    "events": {"event_id", "session_id", "run_id", "problem_id", "event_type"},
    "student_accounts": {"username", "history_id", "password_hash", "revision"},
    "student_profiles": {"username", "display_name"},
    "teacher_profiles": {"username", "display_name"},
    "teacher_invitations": {"id", "school_id", "username", "code_digest", "expires_at", "consumed_at", "revoked_at"},
    "trial_classes": {"round_code", "class_id"},
    "trial_class_participants": {"token", "round_code", "history_id"},
    "assignments": {"id", "class_id", "title"},
    "trial_rounds": {"code", "manifest"},
    "fraction_progress": {"history_id", "problem_id", "revision", "state"},
    "class_fraction_progress": {"run_id", "event_id", "state"},
    "class_fraction_hints": {"class_id", "error_code", "event_id", "hint"},
}


def open_readonly(path):
    return sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro", uri=True, timeout=5)


def verify_fraction_data(db, tables):
    for table in ("fraction_progress", "class_fraction_progress"):
        if table in tables:
            for (state,) in db.execute(f"SELECT state FROM {table}"):
                try:
                    valid = isinstance(json.loads(state), dict)
                except (TypeError, ValueError):
                    valid = False
                if not valid:
                    raise ValueError(f"Dữ liệu tiến độ phân thức không hợp lệ trong bảng {table}.")

    relations = (
        ("fraction_progress", {"student_accounts"},
         """SELECT 1 FROM fraction_progress p LEFT JOIN student_accounts s USING(history_id)
            WHERE s.history_id IS NULL LIMIT 1"""),
        ("class_fraction_progress", {"events", "class_runs"},
         """SELECT 1 FROM class_fraction_progress p LEFT JOIN class_runs r USING(run_id)
            LEFT JOIN events e ON e.event_id = p.event_id AND e.run_id = r.run_id
                AND e.session_id = r.history_id AND e.problem_id = r.problem_id
            WHERE e.event_id IS NULL LIMIT 1"""),
        ("class_fraction_hints", {"events", "class_runs", "assignments", "event_errors"},
         """SELECT 1 FROM class_fraction_hints h LEFT JOIN events e
                ON e.event_id = h.event_id AND e.event_type = 'submission' AND e.status = 'incorrect'
            LEFT JOIN class_runs r ON r.run_id = e.run_id AND r.history_id = e.session_id
                AND r.problem_id = e.problem_id
            LEFT JOIN assignments a ON a.id = r.assignment_id AND a.class_id = h.class_id
            LEFT JOIN event_errors x ON x.event_id = e.event_id AND x.error_code = h.error_code
            WHERE a.id IS NULL OR x.event_id IS NULL OR TRIM(h.hint) = '' LIMIT 1"""),
    )
    verify_relations(db, tables, relations, " phân thức")


def verify_relations(db, tables, relations, subject=""):
    for table, related, query in relations:
        if table not in tables:
            continue
        # An empty table can predate lazy creation of its related tables.
        if not related <= tables:
            if db.execute(f"SELECT 1 FROM {table} LIMIT 1").fetchone():
                raise ValueError(f"Thiếu bảng liên quan đến {table}.")
        elif db.execute(query).fetchone():
            raise ValueError(f"Liên kết dữ liệu{subject} không hợp lệ trong {table}.")


def verify_account_and_trial_relations(db, tables):
    relations = (
        ("student_profiles", {"student_accounts"},
         """SELECT 1 FROM student_profiles p LEFT JOIN student_accounts s USING(username)
            WHERE s.username IS NULL LIMIT 1"""),
        ("teacher_profiles", {"teacher_accounts"},
         """SELECT 1 FROM teacher_profiles p LEFT JOIN teacher_accounts t USING(username)
            WHERE t.username IS NULL LIMIT 1"""),
        ("teacher_invitations", {"schools"},
         """SELECT 1 FROM teacher_invitations i LEFT JOIN schools s ON i.school_id = s.id
            WHERE s.id IS NULL LIMIT 1"""),
        ("trial_classes", {"trial_rounds", "classrooms"},
         """SELECT 1 FROM trial_classes t LEFT JOIN trial_rounds r ON t.round_code = r.code
            LEFT JOIN classrooms c ON t.class_id = c.id
            WHERE c.id IS NULL OR r.code IS NULL LIMIT 1"""),
        ("trial_class_participants", {"trial_classes", "trial_participants", "student_accounts"},
         """SELECT 1 FROM trial_class_participants t LEFT JOIN trial_classes c USING(round_code)
            LEFT JOIN trial_participants p ON t.token = p.token AND t.round_code = p.round_code
            LEFT JOIN student_accounts s ON t.history_id = s.history_id
            WHERE c.round_code IS NULL OR p.token IS NULL OR s.history_id IS NULL LIMIT 1"""),
    )
    verify_relations(db, tables, relations)
    if {"trial_classes", "trial_participants"} <= tables:
        query = "SELECT 1 FROM trial_participants p JOIN trial_classes c USING(round_code)"
        if "trial_class_participants" in tables:
            query += """ LEFT JOIN trial_class_participants t
                         ON t.token = p.token AND t.round_code = p.round_code WHERE t.token IS NULL"""
        if db.execute(query + " LIMIT 1").fetchone():
            raise ValueError("Thiếu liên kết tài khoản của lượt thử nghiệm theo lớp.")


def verify_database(path):
    with closing(open_readonly(path)) as db:
        db.execute("PRAGMA trusted_schema=OFF")
        db.execute("BEGIN")
        if [row[0] for row in db.execute("PRAGMA integrity_check")] != ["ok"]:
            raise ValueError("SQLite không qua kiểm tra toàn vẹn.")
        tables = {row[0] for row in db.execute("SELECT name FROM sqlite_schema WHERE type = 'table'")}
        known = tables.intersection(EXPECTED)
        if not known.intersection(("events", "student_accounts", "assignments", "trial_rounds")):
            raise ValueError("Tệp không có cấu trúc dữ liệu Lily phù hợp.")
        if any(
            not EXPECTED[name].issubset({row[1] for row in db.execute(f"PRAGMA table_info({name})")})
            for name in known
        ):
            raise ValueError("Tệp không có cấu trúc dữ liệu Lily phù hợp.")
        verify_fraction_data(db, tables)
        verify_account_and_trial_relations(db, tables)
        return {name: db.execute(f"SELECT COUNT(*) FROM {name}").fetchone()[0]
                for name in APP_TABLES if name in tables}


def snapshot(source, destination):
    source, destination = Path(source), Path(destination)
    if destination.exists() or destination.is_symlink() or source.resolve() == destination.resolve():
        raise FileExistsError("Chọn đường dẫn đích mới. Công cụ không ghi đè SQLite hiện có.")
    deadline = monotonic() + 30

    def progress(status, remaining, total):
        if monotonic() > deadline:
            raise TimeoutError("Hết thời gian sao chép SQLite. Hãy thử lại khi ít người dùng hơn.")

    fd, temporary = tempfile.mkstemp(prefix=".lily-snapshot-", suffix=".sqlite3", dir=destination.parent)
    os.close(fd)
    staged = Path(temporary)
    try:
        with closing(open_readonly(source)) as incoming, closing(sqlite3.connect(staged)) as outgoing:
            incoming.backup(outgoing, pages=128, progress=progress, sleep=0.05)
            outgoing.execute("PRAGMA journal_mode=DELETE")
        counts = verify_database(staged)
        os.link(staged, destination)
        return counts
    finally:
        staged.unlink(missing_ok=True)


def restore(source, destination):
    if Path(destination).resolve() == database_path().resolve():
        raise ValueError("Chọn tệp phục hồi riêng với cơ sở dữ liệu đang cấu hình.")
    return snapshot(source, destination)


def main():
    parser = argparse.ArgumentParser(description="Sao lưu và diễn tập phục hồi dữ liệu Lily.")
    commands = parser.add_subparsers(dest="command", required=True)
    backup = commands.add_parser("backup")
    backup.add_argument("--source", type=Path, default=database_path())
    backup.add_argument("--output", type=Path, required=True)
    verify = commands.add_parser("verify")
    verify.add_argument("--source", type=Path, required=True)
    recovery = commands.add_parser("restore")
    recovery.add_argument("--source", type=Path, required=True)
    recovery.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        if args.command == "verify":
            counts = verify_database(args.source)
        else:
            operation = snapshot if args.command == "backup" else restore
            counts = operation(args.source, args.output)
            print(f"Đã tạo {args.output}")
        print("SQLite hợp lệ. Số dòng theo bảng:")
        for table, count in counts.items():
            print(f"  {table}: {count}")
    except (OSError, sqlite3.Error, ValueError) as error:
        parser.exit(1, f"Lỗi: {error}\n")


if __name__ == "__main__":
    main()
