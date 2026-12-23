"""Chỉ số quan sát về gợi ý trong chế độ luyện tập thông thường."""

from collections import defaultdict
from statistics import median

from practice.followup import ERROR_TAGS
from reports.followup_summary import CHECK_LABELS
from reports.hint_evaluation import percent

SOURCE_KEYS = {"Cố định": "fixed", "AI": "ai", "Dự phòng": "fallback"}
GROUPS = (
    "Chỉ gợi ý cố định", "Chỉ AI chọn", "AI chọn và dự phòng",
    "Chỉ dự phòng", "Kết hợp cố định với nút AI", "Chưa mở gợi ý",
)
SUMMARY_LABELS = {
    "group": "Nguồn gợi ý trong lần sửa", "sessions": "Số mã phiên",
    "episodes": "Đợt sai", "repaired": "Đã sửa đúng",
    "repair_rate": "Sửa đúng (%)", "median_retries": "Trung vị lần nộp lại khi đã sửa",
    "opened": "Đã mở bài tương tự đúng lỗi", "checked": "Có lần kiểm tra đầu",
    "correct": "Lần đầu đúng trước gợi ý", "correct_rate": "Lần đầu đúng trước gợi ý (%)",
    "fixed": "Lượt gợi ý cố định", "ai": "Lượt AI thực sự chọn", "fallback": "Lượt dự phòng",
    "ai_rate": "AI thực sự chọn trên số lượt bấm nút AI (%)",
}
DETAIL_LABELS = {
    "session": "Mã phiên", "run": "Mã lượt bài gốc", "problem": "Mã bài gốc",
    "first_wrong": "Lần nộp sai đầu", "initial_error": "Mã lỗi ban đầu",
    "group": "Nguồn gợi ý trong lần sửa", "fixed": "Lượt gợi ý cố định",
    "ai": "Lượt AI thực sự chọn", "fallback": "Lượt dự phòng",
    "repair_attempt": "Lần nộp đã sửa đúng", "retries": "Số lần nộp lại để sửa đúng",
    "followup_run": "Mã lượt bài tương tự", "followup_problem": "Mã bài tương tự",
    "focus_error": "Mã lỗi dùng để chọn bài", "first_check": "Kết quả lần kiểm tra đầu",
    "before_hint": "Lần đầu đúng trước gợi ý",
}
METHOD_NOTES = (
    "Một đợt sai bắt đầu ở lần nộp sai toán đầu và kết thúc ở bước đúng tiếp theo. "
    "Chỉ tính các gợi ý được mở trong khoảng đó.",
    "Tỷ lệ sửa đúng dùng mọi đợt sai trong nhóm nguồn, gồm đợt còn mở. Trung vị tính trên đợt đã sửa "
    "và đếm tất cả lần bấm kiểm tra sau lần sai đầu, kể cả lỗi nhập liệu và bước lặp.",
    "Mỗi đợt sửa dùng tối đa một bài tương tự: lượt mở sớm nhất được ghi nhận chọn theo đúng nhóm lỗi, "
    "sau khi đợt sửa hoàn tất. Tỷ lệ lần đầu đúng dùng số lượt đã kiểm tra "
    "trên các bài tương tự đó. Lỗi nhập liệu ở lần đầu và mở gợi ý trước khi kiểm tra đều được tính là chưa đạt chỉ báo.",
    "Các nhóm phản ánh nút học sinh đã tự chọn và nguồn gợi ý thực tế. Kết quả là số liệu quan sát, "
    "có thể chịu ảnh hưởng của độ khó, khả năng ban đầu và lựa chọn có mở bài tương tự.",
)


def exposure_group(episode):
    fixed, ai, fallback = (episode[key] for key in ("fixed", "ai", "fallback"))
    if fixed:
        return GROUPS[4] if ai or fallback else GROUPS[0]
    if ai:
        return GROUPS[2] if fallback else GROUPS[1]
    return GROUPS[3] if fallback else GROUPS[5]


def episodes_for_run(timeline):
    episodes = []
    active = None
    for event in timeline:
        kind, status = event["event_type"], event["status"]
        if kind == "submission" and status == "incorrect":
            if active is None:
                active = {
                    "session": event["session_id"], "run": event["run_id"], "problem": event["problem_id"],
                    "first_wrong": event["attempt_no"], "initial_error": event["error_code"] or "",
                    "start_id": event["event_id"], "tags": set(), "end_id": None,
                    "repair_attempt": None, "retries": None, "fixed": 0, "ai": 0, "fallback": 0,
                    "followup_run": "", "followup_problem": "", "focus_error": "",
                    "first_check": "Chưa mở bài", "before_hint": None,
                }
                episodes.append(active)
            if tag := ERROR_TAGS.get(event["error_code"]):
                active["tags"].add(tag)
        elif active is not None and kind == "hint_viewed" and status in SOURCE_KEYS:
            active[SOURCE_KEYS[status]] += 1
        elif active is not None and kind == "submission" and status in ("continue", "complete"):
            active["end_id"] = event["event_id"]
            active["repair_attempt"] = event["attempt_no"]
            active["retries"] = event["attempt_no"] - active["first_wrong"]
            active = None
    for episode in episodes:
        episode["group"] = exposure_group(episode)
    return episodes


def attach_followup(episodes, timeline):
    start = timeline[0]
    tag = ERROR_TAGS.get(start["focus_error_code"])
    if not start["matched_error"] or not tag:
        return
    # A child opened before repair cannot measure transfer after that repair.
    episode = next(
        (row for row in reversed(episodes)
         if row["start_id"] < start["event_id"] and tag in row["tags"]),
        None,
    )
    if (episode is None or episode["end_id"] is None
            or episode["end_id"] >= start["event_id"] or episode["followup_run"]):
        return
    first = next((event for event in timeline if event["event_type"] == "submission"), None)
    hint = next((event for event in timeline if event["event_type"] == "hint_viewed"), None)
    episode.update(
        followup_run=start["run_id"], followup_problem=start["problem_id"],
        focus_error=start["focus_error_code"],
        first_check=CHECK_LABELS[first["status"]] if first else "Chưa kiểm tra",
        before_hint=(
            first["status"] in ("continue", "complete")
            and (hint is None or first["event_id"] < hint["event_id"])
        ) if first else None,
    )


def evaluate_practice_hints(events, allowed_runs):
    timelines = defaultdict(list)
    for event in sorted(events, key=lambda row: row["event_id"]):
        timelines[event["session_id"], event["run_id"]].append(event)

    by_run = {
        key: episodes_for_run(timeline) for key, timeline in timelines.items()
        if key in allowed_runs
    }
    for key, timeline in timelines.items():
        parent = timeline[0]["parent_run_id"]
        if parent:
            attach_followup(by_run.get((key[0], parent), []), timeline)

    details = [episode for episodes in by_run.values() for episode in episodes]
    summary = []
    for group in GROUPS:
        rows = [episode for episode in details if episode["group"] == group]
        if not rows:
            continue
        retries = [row["retries"] for row in rows if row["retries"] is not None]
        checked = sum(row["before_hint"] is not None for row in rows)
        correct = sum(row["before_hint"] is True for row in rows)
        counts = {key: sum(row[key] for row in rows) for key in SOURCE_KEYS.values()}
        summary.append({
            "group": group, "sessions": len({row["session"] for row in rows}),
            "episodes": len(rows), "repaired": len(retries),
            "repair_rate": percent(len(retries), len(rows)),
            "median_retries": median(retries) if retries else None,
            "opened": sum(bool(row["followup_run"]) for row in rows),
            "checked": checked, "correct": correct, "correct_rate": percent(correct, checked),
            **counts, "ai_rate": percent(counts["ai"], counts["ai"] + counts["fallback"]),
        })
    return summary, [
        {key: value if key != "before_hint" or value is None else "Có" if value else "Không"
         for key, value in row.items() if key in DETAIL_LABELS}
        for row in details
    ]
