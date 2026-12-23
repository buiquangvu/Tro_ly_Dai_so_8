"""Dựng tiến độ ôn từng thao tác từ nhật ký luyện tập của học sinh."""

from collections import defaultdict
from dataclasses import dataclass

from practice.followup import ERROR_TAGS, targeted_practice

REVIEW_NAMES = {
    "square_middle": "Hạng tử giữa khi khai triển bình phương",
    "cube_middle": "Hạng tử giữa và dấu khi khai triển lập phương",
    "common_factor": "Chia từng hạng tử khi đặt nhân tử chung",
    "division_remainder": "Phân biệt thương và số dư",
    "minus_group": "Đổi dấu khi bỏ ngoặc có dấu trừ",
    "conjugate_signs": "Chọn dấu trong hiệu hai bình phương",
}


@dataclass
class Occurrence:
    event: dict
    repaired: bool = False


def review_cards(history, events):
    runs = {row["run_id"]: row for row in history if row["activity"] == "Luyện tập"}
    by_run = defaultdict(list)
    for event in events:
        if event["run_id"] in runs:
            by_run[event["run_id"]].append(event)

    occurrences = defaultdict(list)
    linked = defaultdict(list)
    for run_id, timeline in by_run.items():
        active = {}
        start = timeline[0]
        tag = ERROR_TAGS.get(start["focus_error_code"])
        if start["matched_error"] and tag:
            linked[start["parent_run_id"], tag].append(start)

        for event in timeline:
            if event["event_type"] != "submission":
                continue
            tag = ERROR_TAGS.get(event["error_code"])
            if event["status"] == "incorrect" and tag and tag not in active:
                current = Occurrence(event)
                active[tag] = current
                occurrences[tag].append(current)
            if event["first_wrong_attempt"] is not None:
                for current in active.values():
                    current.repaired = True
                active.clear()

    cards = []
    for tag, items in occurrences.items():
        latest = max(items, key=lambda item: item.event["event_id"])
        event = latest.event
        source = runs[event["run_id"]]
        candidates = [
            child for child in linked[event["run_id"], tag]
            if child["event_id"] > event["event_id"]
        ]
        finished = [runs[child["run_id"]] for child in candidates
                    if runs[child["run_id"]]["status"] == "Hoàn thành"]
        pending = next(
            (child["run_id"] for child in reversed(candidates)
             if runs[child["run_id"]]["status"] != "Hoàn thành"),
            None,
        )
        unaided = any(row["hint_views"] == 0 for row in finished)
        cards.append({
            "tag": tag,
            "name": REVIEW_NAMES[tag],
            "source": source,
            "count": len(items),
            "repaired": latest.repaired,
            "recurred": len(items) > 1,
            "practice_status": (
                "Đã hoàn thành mà chưa dùng gợi ý" if unaided
                else "Đã hoàn thành sau khi dùng gợi ý" if finished
                else "Đang ôn" if pending else "Chưa làm bài tương tự"
            ),
            "pending": pending,
            "suggestion": targeted_practice(history, source["problem_id"], event["error_code"]),
            "priority": (unaided, latest.repaired, -len(items), -event["event_id"]),
        })
    return sorted(cards, key=lambda card: card["priority"])[:3]
