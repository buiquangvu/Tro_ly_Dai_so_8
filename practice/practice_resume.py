"""Khôi phục một lượt làm bài từ nhật ký đã ghi."""

from practice.session_log import read_events


def resumable(row):
    if row["activity"] == "Làm độc lập":
        return row["valid_submissions"] == 0
    return row["status"] != "Hoàn thành" and (
        row["submissions"] + row["hint_views"] > 0 or bool(row.get("followup_parent_id"))
    )


def practice_progress(rows):
    progress = {}
    for row in rows:
        if row["activity"] != "Luyện tập":
            continue
        code = row["problem_id"]
        if row["status"] == "Hoàn thành":
            progress[code] = "Hoàn thành"
        elif resumable(row):
            progress.setdefault(code, "Đang làm")
    return progress


def restore_practice(row, initial_expression):
    """Dựng lại trạng thái mà không tạo lượt hay sự kiện mới."""
    run_id = row["run_id"]
    events = read_events(row["session_id"], run_id=run_id)
    state = {
        "run_id": run_id, "last_practice_event_id": events[-1]["event_id"] if events else None, "accepted_steps": [initial_expression], "feedback": None,
        "first_wrong_attempt": None, "repair_hint_level": 0, "last_repair_result": None,
        "complete": False, "independent_submitted": False, "attempts": 0,
        "input_errors": 0, "error_code": "", "hint_level": 0, "shown_hints": [],
        "max_hint_level": 0, "followup_parent_id": None, "followup_reason": "",
    }
    draft = ""
    for event in events:
        event_type, status = event["event_type"], event["status"]
        if event_type == "completed":
            state["complete"] = True
        elif event_type == "problem_started":
            state["followup_parent_id"] = event["parent_run_id"]
            state["followup_reason"] = event["selection_reason"] or ""
        elif event_type == "hint_viewed":
            level = event["hint_level"]
            state["hint_level"] = level
            state["max_hint_level"] = max(state["max_hint_level"], level)
            if state["first_wrong_attempt"] is not None:
                state["repair_hint_level"] = max(state["repair_hint_level"], level)
            if event["display_text"]:
                state["shown_hints"].append((event["display_text"], status))
        elif event_type == "submission":
            number = event["attempt_no"]
            draft = event["submitted_step"]
            state.update(
                attempts=number, hint_level=0, shown_hints=[], last_repair_result=None,
                error_code=event["error_code"] or "",
                feedback=(status, event["display_text"] or "Lượt nộp đã lưu.", draft),
            )
            if status == "input":
                state["input_errors"] += 1
            elif status == "incorrect" and state["first_wrong_attempt"] is None:
                state["first_wrong_attempt"] = number
            elif status in ("continue", "complete") and draft:
                state["accepted_steps"].append(draft)
                state["last_repair_result"] = event["repair_hint_level"]
                state["first_wrong_attempt"] = None
                state["repair_hint_level"] = 0
    return state, draft
