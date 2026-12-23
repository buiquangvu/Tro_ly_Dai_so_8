"""Đối chiếu bài luyện và bài độc lập theo mã lượt trong cùng phiên."""

from collections import Counter

PAIR_LABELS = {
    "session_id": "Mã phiên",
    "practice_run": "Mã lượt luyện",
    "module": "Mô đun",
    "skill": "Mã kỹ năng",
    "practice_problem": "Mã bài luyện",
    "practice_status": "Kết quả luyện",
    "practice_hints": "Mức gợi ý cao nhất khi luyện",
    "independent_run": "Mã lượt độc lập",
    "independent_problem": "Mã bài độc lập",
    "independent_status": "Kết quả độc lập",
}
TOTAL_LABELS = {
    "problem": "Mã bài luyện",
    "practice_completed": "Lượt luyện hoàn thành",
    "opened": "Độc lập đã mở",
    "submitted": "Độc lập đã nộp hợp lệ",
    "passed": "Độc lập đạt",
    "submission_rate": "Tỷ lệ nộp trong số đã mở (%)",
    "pass_rate": "Tỷ lệ đạt trong số đã nộp hợp lệ (%)",
}


def pair_rows(rows: list[dict]) -> list[dict]:
    independent_by_practice = {
        (row["session_id"], row["practice_run_id"]): row
        for row in rows if row["practice_run_id"] is not None
    }
    pairs = []
    for practice in rows:
        if practice["practice_run_id"] is not None:
            continue
        key = (practice["session_id"], practice["run_id"])
        independent = independent_by_practice.get(key, {})
        pairs.append({
            "session_id": practice["session_id"],
            "practice_run": practice["run_id"],
            "module": practice["module"],
            "skill": practice["skill"],
            "practice_problem": practice["problem_id"],
            "practice_status": practice["status"],
            "practice_hints": practice["max_hint_level"],
            "independent_run": independent.get("run_id"),
            "independent_problem": independent.get("problem_id"),
            "independent_status": independent.get("status", "Chưa mở"),
            "valid_submissions": independent.get("valid_submissions", 0),
        })
    return pairs


def percentage(numerator: int, denominator: int) -> float | None:
    return round(100 * numerator / denominator, 1) if denominator else None


def totals_by_problem(pairs: list[dict]) -> list[dict]:
    groups: dict[str, Counter] = {}
    overall = Counter()
    for pair in pairs:
        counts = groups.setdefault(pair["practice_problem"], Counter())
        increments = {
            "practice_completed": int(pair["practice_status"] == "Hoàn thành"),
            "opened": int(pair["independent_run"] is not None),
            "submitted": int(pair["valid_submissions"] > 0),
            "passed": int(pair["independent_status"] == "Đạt"),
        }
        counts.update(increments)
        overall.update(increments)

    return [
        {
            "problem": problem,
            **{key: counts[key] for key in ("practice_completed", "opened", "submitted", "passed")},
            "submission_rate": percentage(counts["submitted"], counts["opened"]),
            "pass_rate": percentage(counts["passed"], counts["submitted"]),
        }
        for problem, counts in [("Tất cả", overall), *sorted(groups.items())]
    ]
