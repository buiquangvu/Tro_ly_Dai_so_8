"""Class membership, scoped assignments, and reporting."""

import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from contextlib import closing, contextmanager
from uuid import uuid4

from algebra.fraction_independent import EVENT as FRACTION_INDEPENDENT_EVENT
from algebra.fractions import BY_CODE as FRACTION_CODES
from algebra.problems import PROBLEMS
from practice.audit import record_audit
from practice.classroom_schema import ASSIGNMENT_AUDIENCE, CAN_WORK, CLASS_CONTEXT, CONTEXT_FIELDS, SCHEDULE_PHASE, TEACHER_INVITE_SCHEMA, ensure_class_tables
from practice.session_log import ERROR_SCHEMA, REPAIR_SCHEMA, ACCOUNTS_SCHEMA, SCHEMA, connect
from practice.student_accounts import (
    PROFILE_SCHEMA, clean_username, clear_attempts, dummy_hash, hash_password, insert_student,
    reserve_attempt, verify_password,
)

PRACTICE_CODES = {item[0] for item in PROBLEMS} | FRACTION_CODES.keys()
RESULT_LABELS = {
    "username": "Học sinh", "problem_id": "Mã bài", "status": "Tiến độ",
    "submissions": "Lượt kiểm tra", "errors": "Bước sai toán", "hints": "Lượt gợi ý",
}


@contextmanager
def classroom_db(*, write=False):
    with closing(connect()) as db, db:
        db.row_factory = sqlite3.Row
        db.execute(ACCOUNTS_SCHEMA)
        db.execute(SCHEMA)
        ensure_class_tables(db)
        db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
        yield db


def teacher_valid(identity, db=None):
    if not identity:
        return False
    if db is None:
        with classroom_db() as connection:
            return teacher_valid(identity, connection)
    return db.execute(
        "SELECT 1 FROM teacher_accounts WHERE username = ? AND revision = ? AND active = 1", identity,
    ).fetchone() is not None


def teacher_login(username, password):
    try:
        name = clean_username(username)
    except ValueError:
        name = ""
    with classroom_db() as db:
        row = db.execute("SELECT * FROM teacher_accounts WHERE username = ?", (name,)).fetchone()
    bucket = f"teacher:{name}" if row else "teacher:unknown"
    if not reserve_attempt(bucket):
        return None
    if not verify_password(row["password_hash"] if row else dummy_hash(), password) or not row:
        return None
    identity = name, row["revision"]
    if teacher_valid(identity):
        clear_attempts(bucket)
        return identity
    return None


def create_teacher(username, password):
    create_teacher_account(clean_username(username), hash_password(password))


def register_independent_teacher(username, display_name, password):
    name = " ".join(display_name.split())
    if not 1 <= len(name) <= 60 or not name.isprintable():
        raise ValueError("Tên hiển thị cần 1–60 ký tự có thể đọc được.")
    return create_teacher_account(clean_username(username), hash_password(password), display_name=name)


def create_teacher_account(username, encoded, *, display_name=None):
    with classroom_db(write=True) as db:
        if display_name is not None:
            db.execute(TEACHER_INVITE_SCHEMA)
            if db.execute(
                """SELECT 1 FROM teacher_invitations WHERE username = ?
                   AND consumed_at IS NULL AND revoked_at IS NULL
                   AND expires_at > CAST(strftime('%s', 'now') AS INTEGER)""", (username,),
            ).fetchone():
                raise ValueError("Tên đăng nhập này đã được dành cho lời mời của trường. Hãy chọn tên khác.")
        inserted = db.execute(
            """INSERT INTO teacher_accounts(username, password_hash) VALUES (?, ?)
               ON CONFLICT(username) DO NOTHING""", (username, encoded),
        )
        if inserted.rowcount != 1:
            raise ValueError("Tên đăng nhập giáo viên đã được sử dụng.")
        if display_name is None:
            record_audit(db, "Tạo tài khoản giáo viên", username)
        else:
            db.execute("INSERT INTO teacher_profiles VALUES (?, ?)", (username, display_name))
            record_audit(db, "Giáo viên độc lập tự đăng ký", username, role="Giáo viên", actor=username)
    return username, 1


def teacher_display_name(identity):
    with classroom_db() as db:
        if not teacher_valid(identity, db):
            return None
        row = db.execute("SELECT display_name FROM teacher_profiles WHERE username = ?", (identity[0],)).fetchone()
        return row["display_name"] if row else None


def list_teachers():
    with classroom_db() as db:
        return {row["username"]: bool(row["active"]) for row in db.execute(
            "SELECT username, active FROM teacher_accounts ORDER BY username"
        )}


def update_teacher(username, *, password=None, active=None):
    encoded = hash_password(password) if password is not None else None
    with classroom_db(write=True) as db:
        if encoded is not None:
            changed = db.execute(
                "UPDATE teacher_accounts SET password_hash = ?, revision = revision + 1 WHERE username = ?",
                (encoded, username),
            )
            if changed.rowcount:
                record_audit(db, "Đặt lại mật khẩu giáo viên", username)
        if active is not None:
            changed = db.execute(
                "UPDATE teacher_accounts SET active = ?, revision = revision + 1 WHERE username = ? AND active <> ?",
                (int(active), username, int(active)),
            )
            if changed.rowcount:
                record_audit(db, "Mở khóa giáo viên" if active else "Khóa giáo viên", username)
    if password is not None or active:
        clear_attempts(f"teacher:{username}")


def require_student(db, identity):
    username, history_id, revision = identity
    if not db.execute(
        "SELECT 1 FROM student_accounts WHERE username = ? AND history_id = ? AND revision = ? AND active = 1",
        (username, history_id, revision),
    ).fetchone():
        raise PermissionError("Phiên học sinh đã hết hiệu lực.")
    return history_id


def require_class(db, teacher, class_id, *, editable=False):
    if not teacher_valid(teacher, db):
        raise PermissionError("Phiên giáo viên đã hết hiệu lực.")
    row = db.execute("SELECT * FROM classrooms WHERE id = ? AND teacher = ?", (class_id, teacher[0])).fetchone()
    if not row or (editable and row["archived"]):
        raise PermissionError("Lớp không thuộc quyền quản lý hoặc đã lưu trữ.")
    return row


def title_value(value):
    clean = value.strip()
    if not clean or len(clean) > 80:
        raise ValueError("Tên cần từ 1 đến 80 ký tự.")
    return clean


def insert_class(db, teacher_name, name, year_id=None):
    label = title_value(name)
    class_id, code = uuid4().hex, uuid4().hex[:10].upper()
    affiliation = db.execute("SELECT school_id FROM school_teachers WHERE username = ?", (teacher_name,)).fetchone()
    if affiliation or year_id:
        if not affiliation or not db.execute(
            "SELECT 1 FROM school_years WHERE id = ? AND school_id = ?", (year_id, affiliation["school_id"]),
        ).fetchone():
            raise ValueError("Chọn năm học của trường phụ trách.")
    db.execute("INSERT INTO classrooms(id, name, teacher, join_code) VALUES (?, ?, ?, ?)",
               (class_id, label, teacher_name, code))
    if year_id:
        db.execute("INSERT INTO school_classes VALUES (?, ?)", (class_id, year_id))
    return class_id


def create_class(teacher, name, year_id=None):
    with classroom_db(write=True) as db:
        if not teacher_valid(teacher, db):
            raise PermissionError("Phiên giáo viên đã hết hiệu lực.")
        class_id = insert_class(db, teacher[0], name, year_id)
        record_audit(db, "Tạo lớp", class_id, role="Giáo viên", actor=teacher[0], scope=class_id)
        return class_id


def teacher_school_years(teacher):
    with classroom_db() as db:
        if not teacher_valid(teacher, db):
            return None, []
        school = db.execute(
            "SELECT s.* FROM school_teachers t JOIN schools s ON s.id = t.school_id WHERE t.username = ?",
            (teacher[0],),
        ).fetchone()
        years = db.execute(
            "SELECT * FROM school_years WHERE school_id = ? ORDER BY start_year DESC",
            (school["id"],),
        ).fetchall() if school else []
        return dict(school) if school else None, [dict(row) for row in years]


def teacher_classes(teacher):
    with classroom_db() as db:
        if not teacher_valid(teacher, db):
            return []
        return [dict(row) for row in db.execute(
            f"SELECT c.*, {CONTEXT_FIELDS} FROM classrooms c {CLASS_CONTEXT}"
            " WHERE c.teacher = ? ORDER BY c.archived, y.start_year DESC, c.name, c.id", (teacher[0],)
        )]


def admin_classes():
    with classroom_db() as db:
        return [dict(row) for row in db.execute(
            f"SELECT c.*, {CONTEXT_FIELDS} FROM classrooms c {CLASS_CONTEXT} ORDER BY c.archived, c.name, c.id"
        )]


def change_class_owner(db, class_id, username):
    target = db.execute(
        "SELECT a.active, t.school_id FROM teacher_accounts a LEFT JOIN school_teachers t USING(username)"
        " WHERE a.username = ?", (username,)
    ).fetchone()
    row = db.execute(
        f"SELECT c.id, s.id AS school_id FROM classrooms c {CLASS_CONTEXT} WHERE c.id = ?", (class_id,)
    ).fetchone()
    if not target or not target["active"]:
        raise ValueError("Chọn một giáo viên đang hoạt động.")
    if not row or row["school_id"] is not None and row["school_id"] != target["school_id"]:
        raise ValueError("Chọn giáo viên thuộc cùng trường với lớp.")
    db.execute("UPDATE classrooms SET teacher = ? WHERE id = ?", (username, class_id))


def transfer_class(class_id, username):
    with classroom_db(write=True) as db:
        change_class_owner(db, class_id, username)
        record_audit(db, "Chuyển giáo viên phụ trách", username, scope=class_id)


def archive_class(class_id, archived):
    with classroom_db(write=True) as db:
        changed = db.execute("UPDATE classrooms SET archived = ? WHERE id = ? AND archived <> ?",
                             (int(archived), class_id, int(archived)))
        if changed.rowcount:
            record_audit(db, "Lưu trữ lớp" if archived else "Mở lại lớp", class_id, scope=class_id)


def join_class(student, code):
    with classroom_db(write=True) as db:
        history_id = require_student(db, student)
        return add_class_member(db, history_id, code)["name"]


def add_class_member(db, history_id, code):
    row = db.execute(
        "SELECT id, name FROM classrooms WHERE join_code = ? AND archived = 0", (code.strip().upper(),)
    ).fetchone()
    if not row:
        raise ValueError("Không tìm thấy lớp đang mở với mã này.")
    existing = db.execute(
        "SELECT active FROM class_members WHERE class_id = ? AND history_id = ?", (row["id"], history_id)
    ).fetchone()
    if existing and not existing["active"]:
        raise ValueError("Hãy liên hệ giáo viên để được đưa trở lại lớp.")
    db.execute(
        "INSERT OR IGNORE INTO class_members(class_id, history_id) VALUES (?, ?)", (row["id"], history_id)
    )
    return row


def register_student(username, display_name, password, class_code=""):
    username = clean_username(username)
    name = " ".join(display_name.split())
    if not 1 <= len(name) <= 60 or not name.isprintable():
        raise ValueError("Tên hiển thị cần 1–60 ký tự có thể đọc được.")
    encoded = hash_password(password)
    with classroom_db(write=True) as db:
        identity = insert_student(db, username, encoded)
        db.execute(PROFILE_SCHEMA)
        db.execute("INSERT INTO student_profiles VALUES (?, ?)", (username, name))
        classroom = add_class_member(db, identity[1], class_code) if class_code.strip() else None
        record_audit(
            db, "Học sinh tự đăng ký", username, role="Học sinh", actor=username,
            scope=classroom["id"] if classroom else "",
        )
    return identity, classroom["name"] if classroom else None


def class_roster(teacher, class_id):
    with classroom_db() as db:
        require_class(db, teacher, class_id)
        return [dict(row) for row in db.execute(
            """SELECT s.username, m.active FROM class_members m JOIN student_accounts s USING(history_id)
               WHERE m.class_id = ? ORDER BY s.username""", (class_id,)
        )]


def set_membership(teacher, class_id, username, active):
    with classroom_db(write=True) as db:
        require_class(db, teacher, class_id, editable=True)
        changed = db.execute(
            """UPDATE class_members SET active = ? WHERE class_id = ? AND active <> ?
               AND history_id = (SELECT history_id FROM student_accounts WHERE username = ?)""",
            (int(active), class_id, int(active), username),
        )
        if changed.rowcount:
            record_audit(db, "Đưa học sinh trở lại lớp" if active else "Cho học sinh rời lớp",
                         username, role="Giáo viên", actor=teacher[0], scope=class_id)


@dataclass(frozen=True)
class AssignmentSchedule:
    required: bool = True
    opens_at: datetime | None = None
    due_at: datetime | None = None

    def storage(self):
        def to_utc(value):
            if value is None:
                return None
            if value.utcoffset() is None:
                raise ValueError("Thời điểm cần có múi giờ.")
            return value.astimezone(timezone.utc)

        opens_at, due_at = to_utc(self.opens_at), to_utc(self.due_at)
        if opens_at is not None and due_at is not None and opens_at >= due_at:
            raise ValueError("Hạn nộp phải sau thời điểm mở.")
        return (int(self.required), opens_at.isoformat() if opens_at else None,
                due_at.isoformat() if due_at else None)


def assignment_content(db, class_id, title, problem_ids, term):
    name = title_value(title)
    codes = list(dict.fromkeys(problem_ids))
    if not codes or any(code not in PRACTICE_CODES for code in codes):
        raise ValueError("Chọn ít nhất một bài có trong ngân hàng.")
    scoped = db.execute("SELECT 1 FROM school_classes WHERE class_id = ?", (class_id,)).fetchone()
    if (scoped or term is not None) and term not in (1, 2):
        raise ValueError("Chọn học kỳ 1 hoặc 2.")
    return name, codes


def write_assignment_parts(db, assignment_id, codes, term, schedule, draft):
    db.executemany("INSERT INTO assignment_problems VALUES (?, ?, ?)",
                   [(assignment_id, code, index) for index, code in enumerate(codes)])
    if term:
        db.execute("INSERT INTO assignment_terms VALUES (?, ?)", (assignment_id, term))
    if schedule is not None or draft:
        schedule = schedule or AssignmentSchedule()
        db.execute("INSERT INTO assignment_schedule VALUES (?, ?, ?, ?, ?)",
                   (assignment_id, int(draft), *schedule.storage()))


def insert_assignment(db, class_id, title, problem_ids, term=None, *, schedule=None, draft=False):
    name, codes = assignment_content(db, class_id, title, problem_ids, term)
    assignment_id = uuid4().hex
    db.execute("INSERT INTO assignments(id, class_id, title) VALUES (?, ?, ?)", (assignment_id, class_id, name))
    write_assignment_parts(db, assignment_id, codes, term, schedule, draft)
    return assignment_id


def publish_assignment(teacher, class_id, title, problem_ids, term=None, *, schedule=None, draft=False):
    with classroom_db(write=True) as db:
        require_class(db, teacher, class_id, editable=True)
        assignment_id = insert_assignment(db, class_id, title, problem_ids, term, schedule=schedule, draft=draft)
        record_audit(db, "Lưu bản nháp" if draft else "Giao bài", assignment_id,
                     role="Giáo viên", actor=teacher[0], scope=class_id)
        return assignment_id


def assignment_drafts(teacher, class_id):
    with classroom_db() as db:
        require_class(db, teacher, class_id)
        drafts = [dict(row) for row in db.execute(
            """SELECT a.id, a.title, t.term, q.required, q.opens_at, q.due_at
               FROM assignments a JOIN assignment_schedule q ON q.assignment_id = a.id
               LEFT JOIN assignment_terms t ON t.assignment_id = a.id
               WHERE a.class_id = ? AND q.draft = 1 ORDER BY a.rowid DESC""", (class_id,),
        )]
        for row in drafts:
            row["codes"] = [item["problem_id"] for item in db.execute(
                "SELECT problem_id FROM assignment_problems WHERE assignment_id = ? ORDER BY position",
                (row["id"],),
            )]
        return drafts


def update_assignment_draft(teacher, class_id, assignment_id, title, problem_ids, term, schedule, *, publish=False):
    with classroom_db(write=True) as db:
        require_class(db, teacher, class_id, editable=True)
        if not db.execute(
            """SELECT 1 FROM assignments a JOIN assignment_schedule q ON q.assignment_id = a.id
               WHERE a.id = ? AND a.class_id = ? AND q.draft = 1""", (assignment_id, class_id),
        ).fetchone():
            raise ValueError("Bản nháp không còn khả dụng. Hãy cập nhật danh sách.")
        name, codes = assignment_content(db, class_id, title, problem_ids, term)
        db.execute("UPDATE assignments SET title = ? WHERE id = ?", (name, assignment_id))
        db.execute("DELETE FROM assignment_problems WHERE assignment_id = ?", (assignment_id,))
        db.execute("DELETE FROM assignment_terms WHERE assignment_id = ?", (assignment_id,))
        db.execute("DELETE FROM assignment_schedule WHERE assignment_id = ?", (assignment_id,))
        write_assignment_parts(db, assignment_id, codes, term, schedule or AssignmentSchedule(), not publish)
        record_audit(db, "Xuất bản bài giao" if publish else "Sửa bản nháp", assignment_id,
                     role="Giáo viên", actor=teacher[0], scope=class_id)


def copy_assignment(teacher, source_id, target_id, title, term=None, *, schedule=None):
    with classroom_db(write=True) as db:
        source = db.execute(
            """SELECT a.class_id, q.required FROM assignments a LEFT JOIN assignment_schedule q ON q.assignment_id = a.id
               WHERE a.id = ? AND COALESCE(q.draft, 0) = 0""", (source_id,),
        ).fetchone()
        if not source:
            raise PermissionError("Bài giao không còn trong phạm vi phụ trách.")
        require_class(db, teacher, source["class_id"])
        if db.execute("SELECT 1 FROM class_reviews WHERE assignment_id = ?", (source_id,)).fetchone():
            raise ValueError("Bài ôn theo nhóm được giao từ báo cáo lỗi của lớp.")
        require_class(db, teacher, target_id, editable=True)
        if source["class_id"] == target_id:
            raise ValueError("Chọn một lớp đích khác lớp gốc.")
        scopes = {
            row["id"]: row["school_id"] for row in db.execute(
                f"SELECT c.id, s.id AS school_id FROM classrooms c {CLASS_CONTEXT} WHERE c.id IN (?, ?)",
                (source["class_id"], target_id),
            )
        }
        if scopes[source["class_id"]] != scopes[target_id]:
            raise PermissionError("Chỉ sao chép giữa các lớp cùng phạm vi trường.")
        problems = [
            row["problem_id"] for row in db.execute(
                "SELECT problem_id FROM assignment_problems WHERE assignment_id = ? ORDER BY position", (source_id,)
            )
        ]
        if schedule is None and source["required"] is not None:
            schedule = AssignmentSchedule(required=bool(source["required"]))
        assignment_id = insert_assignment(db, target_id, title, problems, term, schedule=schedule)
        record_audit(db, "Sao chép bộ bài", assignment_id, role="Giáo viên", actor=teacher[0], scope=target_id)
        return assignment_id


def class_assignments(teacher, class_id, term=None):
    with classroom_db() as db:
        require_class(db, teacher, class_id)
        return [dict(row) for row in db.execute(
            f"""SELECT a.id, a.title, t.term, v.tag AS review_tag, q.opens_at, q.due_at,
                      COALESCE(q.required, CASE WHEN v.tag IS NULL THEN 1 ELSE 0 END) AS required,
                      {SCHEDULE_PHASE} AS phase FROM assignments a
               LEFT JOIN assignment_terms t ON t.assignment_id = a.id
               LEFT JOIN class_reviews v ON v.assignment_id = a.id
               LEFT JOIN assignment_schedule q ON q.assignment_id = a.id
               WHERE a.class_id = ? AND COALESCE(q.draft, 0) = 0 AND (? IS NULL OR t.term = ?) ORDER BY a.rowid DESC""",
            (class_id, term, term),
        )]


def published_assignment_rows(db, *, class_id=None, school_id=None, year_id=None, teacher=None):
    """Summarize published work within a previously authorized scope."""
    return [dict(row) for row in db.execute(
        f"""SELECT a.id, a.title, c.name AS classroom, c.teacher, y.start_year, q.due_at,
                   t.term, {SCHEDULE_PHASE} AS phase,
                   (SELECT GROUP_CONCAT(problem_id, ', ') FROM (
                        SELECT problem_id FROM assignment_problems WHERE assignment_id = a.id ORDER BY position
                   )) AS problem_codes,
                   (SELECT COUNT(*) FROM class_runs r
                    JOIN class_members m ON m.class_id = c.id AND m.history_id = r.history_id
                    JOIN student_accounts u ON u.history_id = m.history_id
                    JOIN assignment_problems p ON p.assignment_id = a.id AND p.problem_id = r.problem_id
                    WHERE r.assignment_id = a.id AND {ASSIGNMENT_AUDIENCE}
                    AND EXISTS (SELECT 1 FROM events e WHERE e.event_type = 'completed'
                                AND e.run_id = r.run_id AND e.session_id = r.history_id
                                AND e.problem_id = r.problem_id)) AS completed
            FROM assignments a JOIN classrooms c ON c.id = a.class_id {CLASS_CONTEXT}
            LEFT JOIN assignment_schedule q ON q.assignment_id = a.id
            LEFT JOIN assignment_terms t ON t.assignment_id = a.id
            WHERE (:class_id IS NOT NULL OR :school_id IS NOT NULL)
              AND (:class_id IS NULL OR c.id = :class_id)
              AND (:school_id IS NULL OR s.id = :school_id)
              AND (:year_id IS NULL OR y.id = :year_id)
              AND (:teacher IS NULL OR c.teacher = :teacher)
              AND COALESCE(q.draft, 0) = 0 ORDER BY a.rowid DESC""",
        {"class_id": class_id, "school_id": school_id, "year_id": year_id, "teacher": teacher},
    )]


def teacher_published_assignments(identity, class_id):
    with classroom_db() as db:
        require_class(db, identity, class_id)
        return published_assignment_rows(db, class_id=class_id)


def student_classes(student):
    with classroom_db() as db:
        history_id = require_student(db, student)
        return [dict(row) for row in db.execute(
            f"""SELECT c.id, c.name, c.archived, {CONTEXT_FIELDS}
                FROM class_members m JOIN classrooms c ON c.id = m.class_id {CLASS_CONTEXT}
                WHERE m.history_id = ? AND m.active = 1 ORDER BY c.archived, y.start_year DESC, c.name""", (history_id,)
        )]


def student_assignments(student, class_id):
    with classroom_db() as db:
        history_id = require_student(db, student)
        return [dict(row) for row in db.execute(
            f"""SELECT a.id, a.title, p.problem_id, r.run_id, q.opens_at, q.due_at,
                      COALESCE(q.required, CASE WHEN v.tag IS NULL THEN 1 ELSE 0 END) AS required,
                      {SCHEDULE_PHASE} AS phase,
                      CASE WHEN EXISTS(SELECT 1 FROM events e WHERE e.run_id = r.run_id
                          AND e.session_id = r.history_id AND e.event_type = 'completed') THEN 'Hoàn thành'
                           WHEN ({SCHEDULE_PHASE}) = 'Quá hạn' THEN 'Quá hạn'
                           WHEN ({SCHEDULE_PHASE}) = 'Sắp mở' THEN 'Sắp mở'
                           WHEN r.run_id IS NOT NULL THEN 'Đang làm' ELSE 'Chưa mở' END AS status
               FROM class_members m JOIN assignments a ON a.class_id = m.class_id
               LEFT JOIN class_reviews v ON v.assignment_id = a.id
               LEFT JOIN assignment_schedule q ON q.assignment_id = a.id
               JOIN assignment_problems p ON p.assignment_id = a.id
               LEFT JOIN class_runs r ON r.assignment_id = a.id AND r.problem_id = p.problem_id
                    AND r.history_id = m.history_id
               WHERE m.class_id = ? AND m.history_id = ? AND m.active = 1 AND COALESCE(q.draft, 0) = 0 AND {ASSIGNMENT_AUDIENCE}
               ORDER BY a.rowid DESC, p.position""", (class_id, history_id)
        )]


def open_task(student, assignment_id, problem_id):
    with classroom_db(write=True) as db:
        history_id = require_student(db, student)
        if not db.execute(CAN_WORK, (assignment_id, problem_id, history_id)).fetchone():
            raise PermissionError("Bài này hiện không mở cho tài khoản của em.")
        db.execute(
            """INSERT OR IGNORE INTO class_runs(run_id, assignment_id, problem_id, history_id)
               VALUES (?, ?, ?, ?)""", (uuid4().hex, assignment_id, problem_id, history_id),
        )
        return db.execute(
            "SELECT run_id FROM class_runs WHERE assignment_id = ? AND problem_id = ? AND history_id = ?",
            (assignment_id, problem_id, history_id),
        ).fetchone()["run_id"]


def assignment_results(teacher, class_id, assignment_id):
    with classroom_db() as db:
        require_class(db, teacher, class_id)
        if not db.execute("""SELECT 1 FROM assignments a LEFT JOIN assignment_schedule q ON q.assignment_id = a.id
                             WHERE a.id = ? AND a.class_id = ? AND COALESCE(q.draft, 0) = 0""",
                          (assignment_id, class_id)).fetchone():
            raise PermissionError("Bài giao không thuộc lớp này.")
        db.execute(ERROR_SCHEMA)
        db.execute(REPAIR_SCHEMA)
        return [dict(row) for row in db.execute(
            f"""SELECT s.username, p.problem_id,
                      CASE WHEN MAX(e.event_type = 'completed') THEN 'Hoàn thành'
                           WHEN ({SCHEDULE_PHASE}) = 'Quá hạn' THEN 'Quá hạn'
                           WHEN ({SCHEDULE_PHASE}) = 'Sắp mở' THEN 'Sắp mở'
                           WHEN r.run_id IS NOT NULL THEN 'Đang làm' ELSE 'Chưa mở' END AS status,
                      SUM(CASE WHEN e.event_type = 'submission' THEN 1 ELSE 0 END) AS submissions,
                      SUM(CASE WHEN e.event_type = 'submission' AND e.status = 'incorrect'
                               THEN 1 ELSE 0 END) AS errors,
                      SUM(CASE WHEN e.event_type = 'hint_viewed' THEN 1 ELSE 0 END) AS hints,
                      SUM(CASE WHEN e.event_type = 'submission' AND e.status = 'incorrect'
                               AND x.error_code GLOB 'F_DOMAIN_*' THEN 1 ELSE 0 END) AS domain_errors,
                      SUM(CASE WHEN e.event_type = 'submission' AND e.status = 'incorrect'
                               AND x.error_code GLOB 'F_STEP_*' THEN 1 ELSE 0 END) AS simplify_errors,
                      SUM(CASE WHEN e.event_type = 'submission' AND e.status = 'incorrect'
                               AND x.error_code GLOB 'F_COMMON_*' THEN 1 ELSE 0 END) AS common_errors,
                      SUM(CASE WHEN e.event_type = 'submission' AND e.status = 'incorrect'
                               AND x.error_code GLOB 'F_COMBINE_*' THEN 1 ELSE 0 END) AS combine_errors,
                      SUM(CASE WHEN e.event_type = 'submission' AND e.status = 'incorrect'
                               AND x.error_code GLOB 'F_FOUND_*' THEN 1 ELSE 0 END) AS foundation_errors,
                      SUM(CASE WHEN e.event_type = 'submission' AND e.status = 'incorrect'
                               AND x.error_code GLOB 'F_EXPR_*' THEN 1 ELSE 0 END) AS expression_errors,
                      SUM(CASE WHEN e.event_type = 'submission' AND repairs.repair_hint_level = 0
                               THEN 1 ELSE 0 END) AS repaired_alone,
                      SUM(CASE WHEN e.event_type = 'submission' AND repairs.repair_hint_level > 0
                               THEN 1 ELSE 0 END) AS repaired_after_hint,
                      MAX(CASE WHEN e.event_type = '{FRACTION_INDEPENDENT_EVENT}' THEN
                               CASE WHEN e.status IN ('result_pass', 'result_fail') THEN 'Không áp dụng'
                                    WHEN e.status IN ('both', 'domain_only', 'domain_pass') THEN 'Đạt' ELSE 'Chưa đạt' END END) AS independent_domain,
                      MAX(CASE WHEN e.event_type = '{FRACTION_INDEPENDENT_EVENT}' THEN
                               CASE WHEN e.status IN ('domain_pass', 'domain_fail') THEN 'Không áp dụng'
                                    WHEN e.status IN ('both', 'result_only', 'result_pass') THEN 'Đạt' ELSE 'Chưa đạt' END END) AS independent_result
               FROM class_members m JOIN student_accounts s USING(history_id)
               JOIN assignment_problems p ON p.assignment_id = ?
               JOIN assignments a ON a.id = p.assignment_id
               LEFT JOIN assignment_schedule q ON q.assignment_id = a.id
               LEFT JOIN class_runs r ON r.assignment_id = p.assignment_id AND r.problem_id = p.problem_id
                    AND r.history_id = m.history_id
               LEFT JOIN events e ON e.session_id = r.history_id AND e.run_id = r.run_id
                    AND e.problem_id = p.problem_id
               LEFT JOIN event_errors x ON x.event_id = e.event_id
               LEFT JOIN event_repairs repairs ON repairs.event_id = e.event_id
               WHERE m.class_id = ? AND (m.active = 1 OR r.run_id IS NOT NULL) AND {ASSIGNMENT_AUDIENCE}
               GROUP BY s.username, p.problem_id, p.position ORDER BY s.username, p.position""",
            (assignment_id, class_id),
        )]
