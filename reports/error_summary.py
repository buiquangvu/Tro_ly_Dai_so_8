"""Đối chiếu lần xuất hiện mẫu lỗi với gợi ý và lần nộp hợp lệ kế tiếp."""

import sqlite3
from collections import Counter
from contextlib import closing

from guidance.hints import ERROR_LABELS
from guidance.repair_hints import REPAIR_ERROR_LABELS
from algebra.polynomial_division import ERROR_LABELS as DIVISION_ERROR_LABELS
from algebra.problems import problem_module
from practice.session_log import ACCOUNTS_SCHEMA, GUEST_SCOPE, ERROR_SCHEMA, SCHEMA, connect

DETAIL_LABELS = {
    "session_id": "Mã phiên", "run_id": "Mã lượt",
    "problem_id": "Mã bài", "attempt_no": "Lần nộp sai",
    "error_code": "Mã mẫu lỗi", "hint_level": "Mức gợi ý đã xem",
    "next_attempt": "Lần nộp hợp lệ kế tiếp", "next_result": "Kết quả bước kế tiếp",
}
TOTAL_LABELS = {
    "error_code": "Mã mẫu lỗi", "label": "Mẫu lỗi",
    "occurrences": "Số lần ghi nhận",
    "viewed": "Số lần có xem gợi ý",
    "followed": "Đã xem gợi ý và có bước kế tiếp",
    "correct": "Bước kế tiếp đúng sau khi xem",
    "rate": "Tỷ lệ bước đúng sau khi xem (%)",
}
DETAIL_QUERY = """
WITH submissions AS (
    SELECT *,
        LEAD(attempt_no) OVER run_steps AS next_attempt,
        LEAD(status) OVER run_steps AS next_status
    FROM events
    WHERE event_type = 'submission' AND status NOT IN ('input', 'repeat')
    WINDOW run_steps AS (PARTITION BY session_id, run_id ORDER BY event_id)
), hint_views AS (
    SELECT session_id, run_id, attempt_no, error_code, MAX(hint_level) AS hint_level
    FROM events JOIN event_errors USING (event_id)
    WHERE event_type = 'hint_viewed'
    GROUP BY session_id, run_id, attempt_no, error_code
)
SELECT s.session_id, s.run_id, s.problem_id, s.attempt_no, m.error_code,
       COALESCE(h.hint_level, 0) AS hint_level, s.next_attempt, s.next_status
FROM submissions s
JOIN event_errors m ON m.event_id = s.event_id
LEFT JOIN hint_views h
    ON h.session_id = s.session_id AND h.run_id = s.run_id
    AND h.attempt_no = s.attempt_no AND h.error_code = m.error_code
WHERE s.status = 'incorrect'
ORDER BY s.event_id DESC
"""


def load_error_rows(module: str | None = None, *, guest_only: bool = False) -> list[dict]:
    with closing(connect()) as db, db:
        db.row_factory = sqlite3.Row
        db.execute(SCHEMA)
        db.execute(ERROR_SCHEMA)
        query = DETAIL_QUERY
        if guest_only:
            db.execute(ACCOUNTS_SCHEMA)
            query = query.replace("FROM events\n    WHERE", f"FROM events\n    WHERE {GUEST_SCOPE} AND")
        rows = [dict(row) for row in db.execute(query)]
    if module is not None:
        rows = [row for row in rows if problem_module(row["problem_id"]) == module]
    for row in rows:
        status = row["next_status"]
        if status in ("continue", "complete"):
            row["next_result"] = "Đúng"
        elif status == "incorrect":
            row["next_result"] = "Sai"
        else:
            row["next_result"] = "Chưa có"
    return rows


def error_totals(rows: list[dict]) -> list[dict]:
    groups: dict[str, Counter] = {}
    for row in rows:
        counts = groups.setdefault(row["error_code"], Counter())
        counts["occurrences"] += 1
        if row["hint_level"] > 0:
            counts["viewed"] += 1
            if row["next_attempt"] is not None:
                counts["followed"] += 1
                counts["correct"] += int(row["next_result"] == "Đúng")
    return [
        {
            "error_code": code,
            "label": DIVISION_ERROR_LABELS.get(code, ERROR_LABELS.get(code, REPAIR_ERROR_LABELS.get(code, code))),
            **{key: counts[key] for key in ("occurrences", "viewed", "followed", "correct")},
            "rate": round(100 * counts["correct"] / counts["followed"], 1)
            if counts["followed"] else None,
        }
        for code, counts in sorted(groups.items())
    ]
