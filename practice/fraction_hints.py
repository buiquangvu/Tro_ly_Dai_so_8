"""Teacher-approved fraction hints, scoped to the class and error code."""

from algebra.fractions import BY_CODE, COMBINE_ERROR_CODES, COMMON_ERROR_CODES, PRODUCT_ERROR_CODES
from practice.audit import record_audit
from practice.class_reviews import require_assignment
from practice.classroom_schema import CAN_WORK
from practice.classrooms import classroom_db, require_class, require_student
from practice.session_log import ERROR_SCHEMA

CODES = set(COMMON_ERROR_CODES.values()) | set(COMBINE_ERROR_CODES.values()) | set(PRODUCT_ERROR_CODES.values())
FIXED = "Cố định (M55)"
AI = "AI (M55)"
FALLBACK = "Dự phòng (M55)"


def publish_hint(teacher, class_id, assignment_id, event_id, revision):
    with classroom_db(write=True) as db:
        require_class(db, teacher, class_id, editable=True)
        require_assignment(db, class_id, assignment_id)
        db.execute(ERROR_SCHEMA)
        row = db.execute(
            """SELECT e.problem_id, x.error_code, v.hint, v.verdict, v.revision
               FROM class_runs r JOIN events e ON e.run_id = r.run_id AND e.session_id = r.history_id
               JOIN event_errors x USING(event_id)
               JOIN class_feedback_reviews v USING(event_id)
               WHERE r.assignment_id = ? AND e.event_id = ? AND e.event_type = 'submission'
                   AND e.status = 'incorrect'""", (assignment_id, event_id),
        ).fetchone()
        if (not row or row["problem_id"] not in BY_CODE or row["error_code"] not in CODES
                or row["verdict"] != "incomplete" or not row["hint"]):
            raise ValueError("Cần một ca phân thức đã lưu với đánh giá Chưa đủ cụ thể và có gợi ý đề xuất.")
        if row["revision"] != revision:
            raise ValueError("Rà soát đã thay đổi. Hãy mở lại ca trước khi duyệt gợi ý.")
        db.execute(
            """INSERT INTO class_fraction_hints VALUES (?, ?, ?, ?)
               ON CONFLICT(class_id, error_code) DO UPDATE SET event_id = excluded.event_id, hint = excluded.hint""",
            (class_id, row["error_code"], event_id, row["hint"]),
        )
        record_audit(db, "Duyệt gợi ý phân thức", str(event_id), role="Giáo viên", actor=teacher[0], scope=class_id)


def published_hints(teacher, class_id):
    with classroom_db() as db:
        require_class(db, teacher, class_id)
        return {row["error_code"]: dict(row) for row in db.execute(
            "SELECT error_code, event_id, hint FROM class_fraction_hints WHERE class_id = ? ORDER BY error_code",
            (class_id,),
        )}


def withdraw_hint(teacher, class_id, error_code, event_id, hint):
    with classroom_db(write=True) as db:
        require_class(db, teacher, class_id, editable=True)
        removed = db.execute(
            "DELETE FROM class_fraction_hints WHERE class_id = ? AND error_code = ? AND event_id = ? AND hint = ?",
            (class_id, error_code, event_id, hint),
        )
        if not removed.rowcount:
            raise ValueError("Gợi ý đã thay đổi. Hãy mở lại danh sách đang dùng.")
        record_audit(db, "Thu hồi gợi ý phân thức", str(event_id), role="Giáo viên", actor=teacher[0], scope=class_id)


def approved_hint(student, assignment_id, problem_id, error_code):
    if error_code not in CODES:
        return None
    with classroom_db() as db:
        owner = require_student(db, student)
        if not db.execute(CAN_WORK, (assignment_id, problem_id, owner)).fetchone():
            raise PermissionError("Bài phân thức hiện không mở cho tài khoản của em.")
        row = db.execute(
            """SELECT h.hint FROM assignments a JOIN class_fraction_hints h ON h.class_id = a.class_id
               WHERE a.id = ? AND h.error_code = ?""", (assignment_id, error_code),
        ).fetchone()
        return row["hint"] if row else None
