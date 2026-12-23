"""Chọn bài luyện dựa trên lịch sử của riêng mã phiên."""

from collections import defaultdict

from algebra.problems import CHALLENGE_PROBLEMS, INDEPENDENT_TO_PRACTICE, NEW_PAIR_LEVELS, PAIR_METADATA, problem_skill

CORE_LEVELS = ("Cơ bản", "Vận dụng", "Nâng cao")
CHALLENGE_LEVEL = "Thử thách"
LEVELS = (*CORE_LEVELS, CHALLENGE_LEVEL)
ADVANCED = {
    "A12", "A13", "A16", "A17", "A18", "A19", "A20", "A21", "A22", "A25", "A28", "A31", "A34", "A37", "A40", "A45", "A46",
    "B11", "B14", "B16", "B17", "B18", "B19", "B20", "B21", "B22", "B23", "B24",
    "B26", "B28", "B30", "B32", "B34", "B36", "B38",
}


def difficulty(problem_id):
    problem_id = INDEPENDENT_TO_PRACTICE.get(problem_id, problem_id)
    if problem_id in NEW_PAIR_LEVELS:
        return NEW_PAIR_LEVELS[problem_id]
    if problem_id in CHALLENGE_PROBLEMS:
        return CHALLENGE_LEVEL
    if problem_id not in PAIR_METADATA:
        return ""
    if problem_id in ADVANCED:
        return LEVELS[2]
    return LEVELS[0] if PAIR_METADATA[problem_id].level in (
        "Cơ bản", "Gộp hạng tử đồng dạng"
    ) else LEVELS[1]


def recommend(history, current_id):
    """Một bài cho kỹ năng gần nhất cần củng cố hoặc đủ dữ kiện để nâng mức."""
    if not history:
        return None
    by_skill = defaultdict(list)
    for row in history:
        if row["skill"] and row["submissions"] > row["input_errors"]:
            by_skill[row["skill"]].append(row)

    for skill, rows in by_skill.items():
        advanced = [row for row in rows if difficulty(row["problem_id"]) == CORE_LEVELS[2]]
        completed_advanced = {row["problem_id"] for row in advanced if row["status"] == "Hoàn thành"}
        if len(completed_advanced) >= 2 and any(row["status"] == "Đạt" for row in advanced):
            code = pick_problem(skill, rows, current_id, (CHALLENGE_LEVEL,), unseen_only=True)
            if code:
                return code, CHALLENGE_LEVEL, (
                    "Em đã hoàn thành hai bài luyện Nâng cao khác nhau trở lên "
                    "và đạt ít nhất một bài độc lập Nâng cao ở kỹ năng này."
                )
    for skill, rows in by_skill.items():
        latest = rows[0]
        needs_repair = (
            latest["status"] == "Chưa đạt"
            or (latest["incorrect_steps"] > 0 and latest["status"] != "Đạt")
        )
        if needs_repair:
            code = pick_problem(skill, rows, current_id, LEVELS[:2])
            if code:
                return code, "Củng cố", "Lượt gần nhất ở kỹ năng này có bước sai hoặc bài độc lập chưa đạt."
    for skill, rows in by_skill.items():
        completed = {r["problem_id"] for r in rows if r["status"] == "Hoàn thành"}
        if len(completed) >= 2 and any(r["status"] == "Đạt" for r in rows):
            code = pick_problem(skill, rows, current_id, CORE_LEVELS[1:], unseen_only=True)
            if code:
                return code, "Nâng mức", "Em đã hoàn thành ít nhất hai bài luyện khác nhau và đạt một bài độc lập ở kỹ năng này."
    for skill, rows in by_skill.items():
        code = pick_problem(skill, rows, current_id, CORE_LEVELS)
        if code:
            return code, "Luyện tiếp", "Thử một bài khác cùng kỹ năng để củng cố cách làm."
    return None


def pick_problem(skill, rows, current_id, levels, unseen_only=False):
    seen = {row["problem_id"] for row in rows}
    candidates = [
        code for code in PAIR_METADATA
        if code != current_id and problem_skill(code) == skill and difficulty(code) in levels
        and (not unseen_only or code not in seen)
    ]
    candidates.sort(key=lambda code: (code in seen, LEVELS.index(difficulty(code))))
    return candidates[0] if candidates else None
