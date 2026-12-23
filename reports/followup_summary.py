"""Đối chiếu lượt tự sửa và lượt luyện bài tương tự được mở từ đó."""

from collections import defaultdict

FOLLOWUP_LABELS = {
    "session": "Mã phiên",
    "parent": "Mã lượt gốc",
    "problem": "Bài gốc",
    "followup": "Mã lượt luyện tương tự",
    "similar_problem": "Bài tương tự",
    "focus_error_code": "Mã lỗi dùng để chọn bài",
    "selection_reason": "Lý do đề xuất",
    "selection_kind": "Cách chọn bài",
    "repairs": "Diễn biến mỗi lần sửa",
    "first_check": "Kết quả lần kiểm tra đầu",
    "before_hint": "Lần đầu đúng trước gợi ý",
    "first_hint": "Gợi ý đầu của bài tương tự (UTC)",
    "finished": "Hoàn thành bài tương tự",
}

CHECK_LABELS = {
    "input": "Lỗi nhập liệu",
    "incorrect": "Sai toán",
    "repeat": "Bước lặp",
    "continue": "Bước đúng",
    "complete": "Hoàn thành",
}


def followup_rows(events, allowed_runs):
    by_run = defaultdict(list)
    for event in events:
        by_run[event["session_id"], event["run_id"]].append(event)
    rows = []
    for key, followup in by_run.items():
        start = followup[0]
        parent_id = start["parent_run_id"]
        if not parent_id or key not in allowed_runs:
            continue
        parent = by_run.get((key[0], parent_id))
        if not parent:
            continue
        first = next((event for event in followup if event["event_type"] == "submission"), None)
        hint = next((event for event in followup if event["event_type"] == "hint_viewed"), None)
        repairs = []
        sources = []
        active = False
        for event in parent:
            if event["event_type"] == "submission" and event["status"] == "incorrect":
                active = True
            if active and event["event_type"] == "hint_viewed" and event["status"] not in sources:
                sources.append(event["status"])
            if event["first_wrong_attempt"] is not None:
                first_wrong = event["first_wrong_attempt"]
                retries = event["attempt_no"] - first_wrong
                used = ", ".join(sources) or "Chưa xem gợi ý trong lần sửa"
                repairs.append(f"Lỗi ở lần {first_wrong}: sửa đúng sau {retries} lần nộp lại ({used})")
                sources.clear()
                active = False
        correct = first is not None and first["status"] in ("continue", "complete")
        rows.append({
            "session": key[0],
            "parent": parent_id,
            "problem": parent[0]["problem_id"],
            "followup": key[1],
            "similar_problem": start["problem_id"],
            "focus_error_code": start["focus_error_code"] or "",
            "selection_reason": start["selection_reason"] or "Lượt cũ chưa ghi lý do",
            "selection_kind": {
                1: "Theo lỗi", 0: "Cùng kỹ năng", None: "Lượt cũ",
            }[start["matched_error"]],
            "repairs": " | ".join(repairs) or "Không có bước sai đã sửa",
            "first_check": CHECK_LABELS[first["status"]] if first else "Chưa kiểm tra",
            "before_hint": (
                "Chưa kiểm tra" if first is None
                else "Có" if correct and (hint is None or first["event_id"] < hint["event_id"])
                else "Không"
            ),
            "first_hint": f'{hint["timestamp_utc"]} · {hint["status"]}' if hint else "Chưa xem",
            "finished": "Có" if any(event["event_type"] == "completed" for event in followup) else "Chưa",
        })
    return rows
