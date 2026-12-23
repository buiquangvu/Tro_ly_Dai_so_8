"""Teacher annotations attached to submitted class practice steps."""

from collections import defaultdict

from practice.class_reviews import require_assignment
from practice.classrooms import classroom_db, require_class
from practice.session_log import ERROR_SCHEMA, EVIDENCE_SCHEMA
from reports.followup_summary import CHECK_LABELS

VERDICTS = {"correct": "Đúng", "incomplete": "Chưa đủ cụ thể", "misdiagnosed": "Nhận nhầm lỗi"}
MAX_TEXT = 500
EXPORT_LABELS = {
    "event_id": "Mã sự kiện", "problem_id": "Mã bài", "attempt_no": "Lần kiểm tra",
    "result": "Kết quả hệ thống", "error_code": "Mã lỗi",
    "previous_step": "Bước đúng gần nhất", "submitted_step": "Dòng đã nộp",
    "feedback": "Phản hồi đã hiển thị", "hint_text": "Gợi ý đã mở sau bước này",
    "verdict_label": "Đánh giá", "stage": "Xử lý", "note": "Nhận xét",
    "diagnosis": "Chẩn đoán đề xuất", "hint": "Gợi ý đề xuất", "followup": "Bài ôn đề xuất",
    "updated_at": "Cập nhật (UTC)",
}
EVENT_SCOPE = """
FROM class_runs r JOIN events e
ON e.session_id = r.history_id AND e.run_id = r.run_id AND e.problem_id = r.problem_id
"""


def feedback_cases(teacher, class_id, assignment_id):
    with classroom_db() as db:
        require_class(db, teacher, class_id)
        require_assignment(db, class_id, assignment_id)
        db.execute(ERROR_SCHEMA)
        db.execute(EVIDENCE_SCHEMA)
        rows = db.execute(
            f"""SELECT e.event_id, e.run_id, e.event_type, e.problem_id, e.attempt_no,
                       e.previous_step, e.submitted_step, e.status, e.hint_level, s.username,
                       COALESCE(x.error_code, '') AS error_code, COALESCE(d.display_text, '') AS feedback,
                       v.verdict, v.note, v.diagnosis, v.hint, v.followup, v.resolved, v.reviewer,
                       v.updated_at, COALESCE(v.revision, 0) AS revision
                {EVENT_SCOPE}
                JOIN student_accounts s ON s.history_id = r.history_id
                LEFT JOIN event_errors x ON x.event_id = e.event_id
                LEFT JOIN event_messages d ON d.event_id = e.event_id
                LEFT JOIN class_feedback_reviews v ON v.event_id = e.event_id
                WHERE r.assignment_id = ? AND e.event_type IN ('submission', 'hint_viewed')
                ORDER BY e.event_id""", (assignment_id,),
        ).fetchall()

    hints = defaultdict(list)
    cases = []
    for row in rows:
        key = row["run_id"], row["attempt_no"]
        if row["event_type"] == "hint_viewed":
            message = row["feedback"] or "Nhật ký cũ chưa lưu nội dung"
            hints[key].append(f'{row["status"]} · Mức {row["hint_level"]} · {message}')
        else:
            cases.append(dict(row))
    for row in cases:
        verdict = row["verdict"]
        row["result"] = CHECK_LABELS.get(row["status"], row["status"])
        row["verdict_label"] = VERDICTS.get(verdict, "Chưa rà soát")
        row["stage"] = (
            "Chưa rà soát" if verdict is None else "Đã xác nhận" if verdict == "correct"
            else "Đã xử lý" if row["resolved"] else "Cần xử lý"
        )
        row["hint_text"] = "\n".join(hints[row["run_id"], row["attempt_no"]])
    return list(reversed(cases))


def save_feedback_review(teacher, class_id, assignment_id, event_id, verdict, note="",
                         diagnosis="", hint="", followup="", *, resolved=False, revision=0):
    fields = tuple(value.strip() for value in (note, diagnosis, hint, followup))
    if verdict not in VERDICTS or any(len(value) > MAX_TEXT for value in fields):
        raise ValueError("Chọn đánh giá hợp lệ và nhập tối đa 500 ký tự mỗi ô.")
    if verdict != "correct" and not any(fields):
        raise ValueError("Ghi nhận xét hoặc đề xuất để lưu ca cần xử lý.")
    with classroom_db(write=True) as db:
        require_class(db, teacher, class_id)
        require_assignment(db, class_id, assignment_id)
        if not db.execute(
            f"""SELECT 1 {EVENT_SCOPE}
                WHERE r.assignment_id = ? AND e.event_id = ? AND e.event_type = 'submission'""",
            (assignment_id, event_id),
        ).fetchone():
            raise PermissionError("Bước giải không thuộc bài giao đang xem.")
        cursor = db.execute(
            """INSERT INTO class_feedback_reviews
               SELECT ?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP, 1
               WHERE ? = 0 OR EXISTS(SELECT 1 FROM class_feedback_reviews WHERE event_id = ?)
               ON CONFLICT(event_id) DO UPDATE SET
                 verdict = excluded.verdict, note = excluded.note, diagnosis = excluded.diagnosis,
                 hint = excluded.hint, followup = excluded.followup, resolved = excluded.resolved,
                 reviewer = excluded.reviewer, updated_at = CURRENT_TIMESTAMP,
                 revision = class_feedback_reviews.revision + 1
               WHERE class_feedback_reviews.revision = ?""",
            (event_id, verdict, *fields, int(bool(resolved) and verdict != "correct"), teacher[0],
             revision, event_id, revision),
        )
        if cursor.rowcount != 1:
            raise ValueError("Ca rà soát vừa được cập nhật ở phiên khác. Hãy tải lại trước khi lưu.")
