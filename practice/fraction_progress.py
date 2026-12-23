"""Persist the latest fraction practice attempt for each signed-in student."""

import json
from contextlib import closing

from practice.session_log import connect

SCHEMA = """
CREATE TABLE IF NOT EXISTS fraction_progress (
    history_id TEXT NOT NULL,
    problem_id TEXT NOT NULL,
    revision INTEGER NOT NULL,
    state TEXT NOT NULL,
    PRIMARY KEY(history_id, problem_id)
)
"""


class ProgressChanged(Exception):
    pass


def account_matches(db, identity):
    username, history_id, revision = identity
    return db.execute(
        """SELECT 1 FROM student_accounts WHERE username = ? AND history_id = ?
           AND revision = ? AND active = 1""", (username, history_id, revision),
    ).fetchone() is not None


def read_progress(identity, problem_id):
    with closing(connect()) as db:
        db.execute(SCHEMA)
        db.execute("BEGIN")
        if not account_matches(db, identity):
            raise PermissionError("Phiên học sinh đã hết hiệu lực.")
        row = db.execute(
            "SELECT revision, state FROM fraction_progress WHERE history_id = ? AND problem_id = ?",
            (identity[1], problem_id),
        ).fetchone()
    return (row[0], json.loads(row[1])) if row else (0, None)


def save_progress(identity, problem_id, expected_revision, state):
    with closing(connect()) as db, db:
        db.execute(SCHEMA)
        db.execute("BEGIN IMMEDIATE")
        if not account_matches(db, identity):
            raise PermissionError("Phiên học sinh đã hết hiệu lực.")
        latest = db.execute(
            "SELECT revision FROM fraction_progress WHERE history_id = ? AND problem_id = ?",
            (identity[1], problem_id),
        ).fetchone()
        if (latest[0] if latest else 0) != expected_revision:
            raise ProgressChanged("Bài vừa được cập nhật ở phiên khác. Hãy xem tiến độ mới.")
        cursor = db.execute(
            """INSERT INTO fraction_progress VALUES (?, ?, ?, ?)
               ON CONFLICT(history_id, problem_id)
               DO UPDATE SET revision = excluded.revision, state = excluded.state""",
            (identity[1], problem_id, expected_revision + 1, json.dumps(state, ensure_ascii=False)),
        )
        return cursor.rowcount


def read_assigned_progress(identity, assignment, problem_id, run_id):
    from practice.classrooms import classroom_db, require_student
    from practice.classroom_schema import CAN_WORK

    with classroom_db() as db:
        owner = require_student(db, identity)
        if not db.execute(CAN_WORK, (assignment, problem_id, owner)).fetchone():
            raise PermissionError("Bài phân thức hiện không mở cho tài khoản của em.")
        row = db.execute(
            """SELECT f.event_id, f.state FROM class_runs r
               LEFT JOIN class_fraction_progress f USING(run_id)
               WHERE r.run_id = ? AND r.assignment_id = ? AND r.problem_id = ? AND r.history_id = ?""",
            (run_id, assignment, problem_id, owner),
        ).fetchone()
        if not row:
            raise PermissionError("Lượt làm không thuộc bài được giao.")
        return (row["event_id"], json.loads(row["state"])) if row["state"] else (0, None)


def read_personal_progress(identity):
    """Load only the signed-in learner's self-practice states in one read."""
    with closing(connect()) as db:
        db.execute(SCHEMA)
        db.execute("BEGIN")
        if not account_matches(db, identity):
            raise PermissionError("Phiên học sinh đã hết hiệu lực.")
        return {code: (revision, json.loads(state)) for code, revision, state in db.execute(
            "SELECT problem_id, revision, state FROM fraction_progress WHERE history_id = ?", (identity[1],),
        )}
