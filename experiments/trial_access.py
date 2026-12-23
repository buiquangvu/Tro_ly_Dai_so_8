"""Phạm vi lớp và quyền tiếp tục lượt thử nghiệm."""

from practice.classrooms import require_student

TABLES = (
    """CREATE TABLE IF NOT EXISTS trial_classes (
        round_code TEXT PRIMARY KEY REFERENCES trial_rounds(code), class_id TEXT NOT NULL REFERENCES classrooms(id)
    )""",
    """CREATE TABLE IF NOT EXISTS trial_class_participants (
        token TEXT PRIMARY KEY REFERENCES trial_participants(token),
        round_code TEXT NOT NULL REFERENCES trial_classes(round_code),
        history_id TEXT NOT NULL,
        UNIQUE(round_code, history_id)
    )""",
)


def ensure_trial_access(db):
    for table in TABLES:
        db.execute(table)


def round_class(db, code):
    row = db.execute("SELECT class_id FROM trial_classes WHERE round_code = ?", (code,)).fetchone()
    return row["class_id"] if row else None


def eligible_history(db, identity, class_id):
    if not identity:
        return None
    try:
        history = require_student(db, identity)
    except PermissionError:
        return None
    eligible = db.execute(
        """SELECT 1 FROM class_members m JOIN classrooms c ON c.id = m.class_id
           WHERE m.class_id = ? AND m.history_id = ? AND m.active = 1 AND c.archived = 0""",
        (class_id, history),
    ).fetchone()
    return history if eligible else None


def participant_allowed(db, token, code, identity):
    class_id = round_class(db, code)
    if class_id is None:
        return True
    history = eligible_history(db, identity, class_id)
    return bool(history and db.execute(
        "SELECT 1 FROM trial_class_participants WHERE token = ? AND round_code = ? AND history_id = ?",
        (token, code, history),
    ).fetchone())
