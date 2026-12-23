"""Tổng hợp bảng sự kiện thành một dòng cho mỗi lượt mở bài."""

import csv
import io
import sqlite3
from contextlib import closing

from algebra.problems import problem_module, problem_skill
from algebra.recommendations import difficulty
from practice.classroom_schema import ensure_class_tables
from practice.session_log import PERSONAL_SCOPE, ACCOUNTS_SCHEMA, FOLLOWUP_SCHEMA, GUEST_SCOPE, LINK_SCHEMA, SCHEMA, connect, spreadsheet_value

LABELS = {
    "session_id": "Mã phiên",
    "run_id": "Mã lượt",
    "problem_id": "Mã bài",
    "module": "Mô đun",
    "skill": "Mã kỹ năng",
    "difficulty": "Mức độ",
    "activity": "Loại lượt",
    "practice_run_id": "Mã lượt luyện liên kết",
    "started_at": "Bắt đầu (UTC)",
    "completed_at": "Hoàn thành (UTC)",
    "status": "Trạng thái",
    "submissions": "Lượt nộp",
    "input_errors": "Lỗi nhập liệu",
    "repeated_steps": "Bước lặp",
    "incorrect_steps": "Bước sai toán",
    "hint_views": "Lần xem gợi ý",
    "max_hint_level": "Mức gợi ý cao nhất",
}
QUERY = """
SELECT
    session_id,
    run_id,
    problem_id,
    MAX(independent_runs.practice_run_id) AS practice_run_id,
    MAX(followup_runs.parent_run_id) AS followup_parent_id,
    MIN(CASE WHEN event_type = 'problem_started' THEN timestamp_utc END) AS started_at,
    MAX(CASE WHEN event_type = 'completed' THEN timestamp_utc END) AS completed_at,
    SUM(CASE WHEN event_type = 'submission' THEN 1 ELSE 0 END) AS submissions,
    SUM(CASE WHEN event_type = 'submission' AND status <> 'input'
        THEN 1 ELSE 0 END) AS valid_submissions,
    SUM(CASE WHEN event_type = 'submission' AND status = 'input'
        THEN 1 ELSE 0 END) AS input_errors,
    SUM(CASE WHEN event_type = 'submission' AND status = 'repeat'
        THEN 1 ELSE 0 END) AS repeated_steps,
    SUM(CASE WHEN event_type = 'submission' AND status = 'incorrect'
        THEN 1 ELSE 0 END) AS incorrect_steps,
    SUM(CASE WHEN event_type = 'hint_viewed' THEN 1 ELSE 0 END) AS hint_views,
    MAX(CASE WHEN event_type = 'hint_viewed' THEN hint_level ELSE 0 END) AS max_hint_level
FROM events LEFT JOIN independent_runs USING (session_id, run_id)
LEFT JOIN followup_runs USING (event_id)
GROUP BY session_id, run_id, problem_id
ORDER BY MIN(event_id) DESC
"""


def load_summary(session_id: str | None = None, *, guest_only: bool = False, personal_only: bool = False) -> list[dict]:
    with closing(connect()) as db, db:
        db.row_factory = sqlite3.Row
        db.execute(SCHEMA)
        db.execute(LINK_SCHEMA)
        db.execute(FOLLOWUP_SCHEMA)
        query = QUERY
        parameters = ()
        conditions = []
        if session_id is not None:
            conditions.append("session_id = ?")
            parameters = (session_id,)
        if guest_only:
            db.execute(ACCOUNTS_SCHEMA)
            conditions.append(GUEST_SCOPE)
        if personal_only:
            ensure_class_tables(db)
            conditions.append(PERSONAL_SCOPE)
        if conditions:
            query = query.replace("GROUP BY session_id", "WHERE " + " AND ".join(conditions) + "\nGROUP BY session_id")
        rows = [dict(row) for row in db.execute(query, parameters)]

    for row in rows:
        row["difficulty"] = difficulty(row["problem_id"])
        row["module"] = problem_module(row["problem_id"])
        row["skill"] = problem_skill(row["problem_id"])
        independent = row["practice_run_id"] is not None
        row["activity"] = "Làm độc lập" if independent else "Luyện tập"
        if independent:
            if row["completed_at"]:
                row["status"] = "Đạt"
            elif row["valid_submissions"]:
                row["status"] = "Chưa đạt"
            else:
                row["status"] = "Chưa nộp"
        elif row["completed_at"]:
            row["status"] = "Hoàn thành"
        elif row["submissions"]:
            row["status"] = "Chưa hoàn thành"
        else:
            row["status"] = "Chưa nộp"
    return rows


def display_rows(rows: list[dict], labels=LABELS) -> list[dict]:
    return [
        {label: row[key] for key, label in labels.items()}
        for row in rows
    ]


def summary_csv(rows: list[dict], labels=LABELS) -> bytes:
    output = io.StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(labels.values())
    for row in rows:
        writer.writerow(spreadsheet_value(row[key]) for key in labels)
    return output.getvalue().encode("utf-8-sig")
