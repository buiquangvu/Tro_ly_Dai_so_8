"""Compare outcomes by assigned group, including incomplete observations."""

from collections import defaultdict
from statistics import median

from experiments.transfer import TRANSFER, TRANSFER_LABEL
from reports.followup_summary import CHECK_LABELS
from reports.hint_evaluation import percent, repair_episodes

DETAIL_LABELS = {
    "participant": "Mã ẩn danh", "skill": "Kỹ năng", "group": "Nhóm phân công",
    "transfer_id": "Mã bài tương tự", "transfer": "Kết quả bài tương tự",
    "first": "Kết quả lần nộp hợp lệ đầu", "before_hint": "Bước đầu đúng trước gợi ý",
    "ai": "Lượt AI chọn ở bài tương tự", "fallback": "Lượt dự phòng ở bài tương tự",
    "repaired": "Đợt sai đã sửa ở bài tương tự", "retries": "Lượt nộp lại trong các đợt đã sửa",
}
SUMMARY_LABELS = {
    "group": "Nhóm phân công", "planned": "Cặp người–kỹ năng có trong kế hoạch",
    "checked": "Có lần nộp hợp lệ", "first_correct": "Bước đầu đúng trước gợi ý",
    "first_rate": "Bước đầu đúng trước gợi ý (%)", "finished": "Đạt bài tương tự",
    "episodes": "Đợt sai ở bài tương tự", "repaired": "Đợt sai đã sửa",
    "median_retries": "Trung vị lượt nộp lại trong đợt đã sửa",
    "fallback_practice": "Lượt dự phòng khi luyện", "ai": "Lượt AI chọn ở bài tương tự",
    "fallback": "Lượt dự phòng ở bài tương tự",
}
FRACTION_DETAILS = {
    "first_complete": "Đạt trong hai lần kiểm tra đầu, trước gợi ý",
    "repeat_errors": "Số lượt lặp mã lỗi bài luyện",
    "guided_repairs": "Đợt sai đã sửa sau gợi ý",
}
FRACTION_SUMMARY = {
    **FRACTION_DETAILS,
    "repeat_pairs": "Cặp người–kỹ năng có lặp lỗi",
}


def transfer_labels(summary, details):
    return (
        {**SUMMARY_LABELS, **FRACTION_SUMMARY}
        if any("repeat_pairs" in row for row in summary) else SUMMARY_LABELS,
        {**DETAIL_LABELS, **FRACTION_DETAILS}
        if any("repeat_errors" in row for row in details) else DETAIL_LABELS,
    )

METHOD = (
    "Nhóm căn cứ vào phân công khi vào đợt. Lượt dự phòng vẫn thuộc nhóm AI được phân công.",
    "Tỷ lệ bước đầu đúng dùng số cặp có lần nộp hợp lệ. Bước trung gian đúng được tính. "
    "Lỗi cú pháp bị loại khỏi mẫu số và lượt chưa nộp vẫn có trong cột kế hoạch.",
    "Đợt sai kết thúc khi có bước đúng, kể cả bước trung gian. Lượt nộp lại tính từ sau lượt sai đầu, "
    "gồm bước lặp và bỏ lỗi nhập liệu. Trung vị chỉ tính trên đợt đã sửa.",
    "Bài tương tự là đề mới cùng kỹ năng và mức với bài luyện. Nội dung giống nhau giữa các nhóm. "
    "Chỉ số mô tả kết quả đã ghi; cần đọc cùng số cặp chưa có lần nộp.",
)


def transfer_evaluation(manifest, outcomes, events):
    if not any(item["phase"] == TRANSFER for item in manifest["items"]):
        return [], []
    by_pair = defaultdict(list)
    practice_errors = defaultdict(set)
    fraction = "fraction_protocol" in manifest
    repairs = defaultdict(list)
    for episode in repair_episodes(events, phase=TRANSFER_LABEL, skip_action="Bỏ qua bài tương tự"):
        repairs[episode["participant"], episode["skill_code"]].append(episode)
    for event in sorted(events, key=lambda row: row["sequence"]):
        if event["phase"] == "Luyện tập" and event.get("status") == "incorrect" and event.get("error_code"):
            practice_errors[event["participant"], event["skill_code"]].add(event["error_code"])
        if event["phase"] == TRANSFER_LABEL:
            by_pair[event["participant"], event["skill_code"]].append(event)

    details = []
    for row in outcomes:
        key = row["participant"], row["skill_code"]
        trace = by_pair[key]
        first = next((event for event in trace if event["action"] == "Nộp biểu thức"), None)
        hints = [event for event in trace if event["action"] == "Mở gợi ý"]
        first_correct = bool(first and first["status"] in ("continue", "complete")
                             and (not hints or first["sequence"] < hints[0]["sequence"]))
        episodes = repairs[key]
        retries = [case["attempts_to_repair"] for case in episodes if case["attempts_to_repair"] is not None]
        fraction_metrics = {}
        if fraction:
            submissions = [event for event in trace if event["action"] == "Nộp biểu thức"]
            # A fraction item checks its domain and its result separately.
            first_complete = (len(submissions) >= 2 and submissions[0]["status"] == "continue"
                              and submissions[1]["status"] == "complete"
                              and (not hints or submissions[1]["sequence"] < hints[0]["sequence"]))
            fraction_metrics = {
                "first_complete": ("Có" if first_complete else "Không") if len(submissions) >= 2 else "Chưa đủ hai bước",
                "repeat_errors": sum(event["status"] == "incorrect"
                                     and event.get("error_code") in practice_errors[key] for event in submissions)
                if submissions else None,
                "guided_repairs": sum(case["attempts_to_repair"] is not None and case["exposure"] != "Chưa mở"
                                      for case in episodes),
            }
        details.append({
            **row,
            **fraction_metrics,
            "transfer": "Đang làm" if first and row["transfer"] == "Chưa nộp" else row["transfer"],
            "first": CHECK_LABELS[first["status"]] if first else "Chưa nộp hợp lệ",
            "before_hint": ("Có" if first_correct else "Không") if first else "Chưa nộp hợp lệ",
            "fallback_practice": row["fallback"],
            "ai": sum(event.get("source") == "AI" for event in hints),
            "fallback": sum(event.get("source") == "Dự phòng" for event in hints),
            "episodes": len(episodes), "repaired": len(retries),
            "retries": sum(retries) if retries else None, "retry_counts": retries,
        })

    summary = []
    for group in (("Cố định", "AI") if manifest.get("model") else ("Cố định",)):
        rows = [row for row in details if row["group"] == group]
        checked = sum(row["before_hint"] != "Chưa nộp hợp lệ" for row in rows)
        first_correct = sum(row["before_hint"] == "Có" for row in rows)
        retries = [count for row in rows for count in row["retry_counts"]]
        fraction_metrics = {}
        if fraction:
            fraction_metrics = {
                "first_complete": sum(row["first_complete"] == "Có" for row in rows),
                "repeat_pairs": sum(bool(row["repeat_errors"]) for row in rows),
                "repeat_errors": sum(row["repeat_errors"] or 0 for row in rows),
                "guided_repairs": sum(row["guided_repairs"] for row in rows),
            }
        summary.append({
            **fraction_metrics,
            "group": group, "planned": len(rows), "checked": checked,
            "first_correct": first_correct, "first_rate": percent(first_correct, checked),
            "finished": sum(row["transfer"] == "Đạt" for row in rows),
            "median_retries": median(retries) if retries else None,
            **{name: sum(row[name] for row in rows) for name in
               ("episodes", "repaired", "fallback_practice", "ai", "fallback")},
        })
    return summary, details
