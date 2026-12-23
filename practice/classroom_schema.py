"""SQLite tables and write boundary shared with the practice event log."""

TEACHER_INVITE_SCHEMA = """
CREATE TABLE IF NOT EXISTS teacher_invitations (
    id TEXT PRIMARY KEY,
    code_digest TEXT NOT NULL UNIQUE,
    school_id TEXT NOT NULL REFERENCES schools(id),
    username TEXT NOT NULL,
    expires_at INTEGER NOT NULL,
    consumed_at INTEGER,
    revoked_at INTEGER
)
"""


TEACHER_PROFILE_SCHEMA = """
CREATE TABLE IF NOT EXISTS teacher_profiles (
    username TEXT PRIMARY KEY REFERENCES teacher_accounts(username),
    display_name TEXT NOT NULL
)
"""

CLASS_TABLES = (
    """CREATE TABLE IF NOT EXISTS teacher_accounts (
        username TEXT PRIMARY KEY, password_hash TEXT NOT NULL,
        revision INTEGER NOT NULL DEFAULT 1, active INTEGER NOT NULL DEFAULT 1
    )""",
    TEACHER_PROFILE_SCHEMA,
    """CREATE TABLE IF NOT EXISTS classrooms (
        id TEXT PRIMARY KEY, name TEXT NOT NULL, teacher TEXT NOT NULL,
        join_code TEXT UNIQUE NOT NULL, archived INTEGER NOT NULL DEFAULT 0
    )""",
    """CREATE TABLE IF NOT EXISTS class_members (
        class_id TEXT NOT NULL, history_id TEXT NOT NULL, active INTEGER NOT NULL DEFAULT 1,
        PRIMARY KEY(class_id, history_id)
    )""",
    """CREATE TABLE IF NOT EXISTS assignments (
        id TEXT PRIMARY KEY, class_id TEXT NOT NULL, title TEXT NOT NULL,
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
    )""",
    """CREATE TABLE IF NOT EXISTS assignment_problems (
        assignment_id TEXT NOT NULL, problem_id TEXT NOT NULL, position INTEGER NOT NULL,
        PRIMARY KEY(assignment_id, problem_id)
    )""",
    """CREATE TABLE IF NOT EXISTS class_runs (
        run_id TEXT PRIMARY KEY, assignment_id TEXT NOT NULL, problem_id TEXT NOT NULL,
        history_id TEXT NOT NULL, UNIQUE(assignment_id, problem_id, history_id)
    )""",
)


def ensure_class_tables(db):
    for schema in (FRACTION_RUN_SCHEMA, *CLASS_TABLES, *SCHOOL_TABLES, *REVIEW_TABLES, *SCHEDULE_TABLES, *FEEDBACK_TABLES, FRACTION_HINT_SCHEMA):
        db.execute(schema)


ASSIGNMENT_AUDIENCE = """
(NOT EXISTS (SELECT 1 FROM class_reviews v WHERE v.assignment_id = a.id)
 OR EXISTS (SELECT 1 FROM class_review_recipients v
            WHERE v.assignment_id = a.id AND v.history_id = m.history_id))
"""

SCHEDULE_PHASE = """
CASE WHEN q.draft = 1 THEN 'Bản nháp'
     WHEN julianday(q.opens_at) > julianday('now') THEN 'Sắp mở'
     WHEN julianday(q.due_at) <= julianday('now') THEN 'Quá hạn'
     ELSE 'Đang mở' END
"""

CAN_WORK = f"""
SELECT 1 FROM assignments a
JOIN classrooms c ON c.id = a.class_id
JOIN assignment_problems p ON p.assignment_id = a.id
JOIN class_members m ON m.class_id = c.id
LEFT JOIN assignment_schedule q ON q.assignment_id = a.id
WHERE a.id = ? AND p.problem_id = ? AND m.history_id = ?
  AND m.active = 1 AND c.archived = 0 AND {ASSIGNMENT_AUDIENCE}
  AND ({SCHEDULE_PHASE}) = 'Đang mở'
"""

SCHOOL_TABLES = (
    """CREATE TABLE IF NOT EXISTS schools (
        id TEXT PRIMARY KEY, name TEXT NOT NULL UNIQUE
    )""",
    """CREATE TABLE IF NOT EXISTS school_years (
        id TEXT PRIMARY KEY, school_id TEXT NOT NULL REFERENCES schools(id),
        start_year INTEGER NOT NULL, UNIQUE(school_id, start_year)
    )""",
    """CREATE TABLE IF NOT EXISTS school_admins (
        username TEXT PRIMARY KEY, school_id TEXT NOT NULL REFERENCES schools(id),
        password_hash TEXT NOT NULL, revision INTEGER NOT NULL DEFAULT 1, active INTEGER NOT NULL DEFAULT 1
    )""",
    """CREATE TABLE IF NOT EXISTS school_teachers (
        username TEXT PRIMARY KEY REFERENCES teacher_accounts(username),
        school_id TEXT NOT NULL REFERENCES schools(id)
    )""",
    """CREATE TABLE IF NOT EXISTS school_classes (
        class_id TEXT PRIMARY KEY REFERENCES classrooms(id),
        year_id TEXT NOT NULL REFERENCES school_years(id)
    )""",
    """CREATE TABLE IF NOT EXISTS assignment_terms (
        assignment_id TEXT PRIMARY KEY REFERENCES assignments(id),
        term INTEGER NOT NULL CHECK(term IN (1, 2))
    )""",
)

CLASS_CONTEXT = """
LEFT JOIN school_classes sc ON sc.class_id = c.id
LEFT JOIN school_years y ON y.id = sc.year_id
LEFT JOIN schools s ON s.id = y.school_id
"""
CONTEXT_FIELDS = "s.id AS school_id, s.name AS school_name, y.id AS year_id, y.start_year"


REVIEW_TABLES = (
    """CREATE TABLE IF NOT EXISTS class_reviews (
        assignment_id TEXT PRIMARY KEY REFERENCES assignments(id),
        source_id TEXT NOT NULL REFERENCES assignments(id),
        tag TEXT NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS class_review_recipients (
        assignment_id TEXT NOT NULL REFERENCES class_reviews(assignment_id),
        history_id TEXT NOT NULL REFERENCES student_accounts(history_id),
        PRIMARY KEY(assignment_id, history_id)
    )""",
)


SCHEDULE_TABLES = (
    """CREATE TABLE IF NOT EXISTS assignment_schedule (
        assignment_id TEXT PRIMARY KEY REFERENCES assignments(id),
        draft INTEGER NOT NULL CHECK(draft IN (0, 1)),
        required INTEGER NOT NULL CHECK(required IN (0, 1)),
        opens_at TEXT,
        due_at TEXT
    )""",
)

FEEDBACK_TABLES = (
    """CREATE TABLE IF NOT EXISTS class_feedback_reviews (
        event_id INTEGER PRIMARY KEY REFERENCES events(event_id),
        verdict TEXT NOT NULL CHECK(verdict IN ('correct', 'incomplete', 'misdiagnosed')),
        note TEXT NOT NULL, diagnosis TEXT NOT NULL, hint TEXT NOT NULL, followup TEXT NOT NULL,
        resolved INTEGER NOT NULL CHECK(resolved IN (0, 1)),
        reviewer TEXT NOT NULL, updated_at TEXT NOT NULL, revision INTEGER NOT NULL
    )""",
)

FRACTION_RUN_SCHEMA = """
CREATE TABLE IF NOT EXISTS class_fraction_progress (
    run_id TEXT PRIMARY KEY REFERENCES class_runs(run_id),
    event_id INTEGER NOT NULL REFERENCES events(event_id),
    state TEXT NOT NULL
)
"""

FRACTION_HINT_SCHEMA = """
CREATE TABLE IF NOT EXISTS class_fraction_hints (
    class_id TEXT NOT NULL REFERENCES classrooms(id),
    error_code TEXT NOT NULL,
    event_id INTEGER NOT NULL REFERENCES events(event_id),
    hint TEXT NOT NULL,
    PRIMARY KEY (class_id, error_code)
)
"""
