"""Chọn bài luyện tiếp nối theo thao tác cần củng cố."""

from dataclasses import dataclass

from algebra.problems import PROBLEMS, problem_skill
from algebra.recommendations import LEVELS, difficulty
from guidance.repair_hints import GCF_TERM_ERROR, SAME_SIGN_ERROR, SIGN_ERROR

# Chỉ gắn nhãn cho bài đã đối chiếu đề và đáp án mẫu.
EXERCISE_TAGS = {
    "square_middle": frozenset({"A02", "A03", "A05", "A06", "A08", "A09"}),
    "cube_middle": frozenset({
        "A23", "A24", "A25", "A26", "A27", "A28", "A78", "A79",
        "A80", "A81", "A82", "A83", "A84", "A85",
    }),
    "common_factor": frozenset({"B09", "B10", "B11", "B17", "B21", "B46", "B77", "B78", "B79", "B80"}),
    "division_remainder": frozenset({"A39", "A40", "A43", "A44", "A46", "A57", "A99", "A100", "A101"}),
    "minus_group": frozenset({"A16", "A17", "A47", "A59", "A60", "A61"}),
    "conjugate_signs": frozenset({
        "B01", "B02", "B03", "B05", "B07", "B15", "B20", "B23", "B37",
        "B38", "B39", "B49", "B50", "B51", "B52",
    }),
}
ERROR_TAGS = {
    "A_SQ_01": "square_middle",
    "A_CUBE_MIXED": "cube_middle",
    "A_CUBE_SIGN": "cube_middle",
    GCF_TERM_ERROR: "common_factor",
    "A_DIV_SWAP": "division_remainder",
    "A_DIV_REMAINDER_SIGN": "division_remainder",
    SIGN_ERROR: "minus_group",
    SAME_SIGN_ERROR: "conjugate_signs",
    "B_DSQ_01": "conjugate_signs",
}
TAG_REASONS = {
    "square_middle": "Bài này giúp em luyện viết đủ hạng tử giữa khi khai triển bình phương.",
    "cube_middle": "Bài này giúp em luyện viết đủ hai hạng tử giữa và kiểm tra dấu khi khai triển lập phương.",
    "common_factor": "Bài này giúp em luyện chia từng hạng tử cho nhân tử chung.",
    "division_remainder": "Bài này giúp em luyện phân biệt thương với số dư và kiểm tra dấu của số dư.",
    "minus_group": "Bài này giúp em luyện đổi dấu khi có dấu trừ trước ngoặc.",
    "conjugate_signs": "Bài này giúp em luyện chọn dấu cho hai nhân tử.",
}
SKILL_REASON = "Bài này giúp em luyện thêm kỹ năng vừa học."
FALLBACK_REASON = "Chưa có bài khác được gắn nhãn cho lỗi này. Em luyện thêm một bài cùng kỹ năng."


@dataclass(frozen=True)
class Followup:
    problem_id: str
    error_code: str
    reason: str
    matched_error: bool


def last_repaired_error(events):
    """Lấy mẫu lỗi thí điểm gần nhất trong lần tự sửa hoàn tất gần nhất."""
    active_code = ""
    repaired_code = ""
    for event in events:
        if event["event_type"] != "submission":
            continue
        if event["status"] == "incorrect" and event["error_code"] in ERROR_TAGS:
            active_code = event["error_code"]
        if event["first_wrong_attempt"] is not None:
            repaired_code = active_code
            active_code = ""
    return repaired_code


def closest_practice(history, current_id, candidates):
    used = {row["problem_id"] for row in history if row["submissions"]}
    level = LEVELS.index(difficulty(current_id))
    return min(
        candidates,
        key=lambda code: (abs(LEVELS.index(difficulty(code)) - level), code in used),
        default=None,
    )


def targeted_practice(history, current_id, error_code):
    tag = ERROR_TAGS.get(error_code)
    candidates = sorted(EXERCISE_TAGS[tag] - {current_id}) if tag else ()
    same_skill = [code for code in candidates if problem_skill(code) == problem_skill(current_id)]
    chosen = closest_practice(history, current_id, same_skill or candidates)
    if chosen:
        return Followup(chosen, error_code, TAG_REASONS[tag], True)
    return None


def similar_practice(history, current_id, error_code=""):
    skill = problem_skill(current_id)
    if skill not in ("A_COLLECT", "B_DSQ"):
        return None
    candidates = [
        code for code, *_ in PROBLEMS
        if code != current_id and problem_skill(code) == skill
    ]
    tag = ERROR_TAGS.get(error_code)
    matching = [code for code in candidates if code in EXERCISE_TAGS.get(tag, ())]
    chosen = closest_practice(history, current_id, matching or candidates)
    if chosen is None:
        return None
    reason = TAG_REASONS[tag] if matching else FALLBACK_REASON if tag else SKILL_REASON
    return Followup(chosen, error_code, reason, bool(matching))
