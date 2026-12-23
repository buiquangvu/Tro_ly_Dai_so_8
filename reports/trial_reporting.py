"""Bảng tiến độ và dữ liệu truy vết của đợt thử nghiệm."""

from io import BytesIO

from openpyxl import Workbook

from reports.grading_review import add_sheet
from reports.hint_evaluation import COMPARISON_LABELS, EPISODE_LABELS, EXPOSURE_LABELS, METHOD_NOTES, hint_evaluation
from experiments.trials import REPORT_LABELS
from reports.transfer_evaluation import transfer_labels

TRACE_LABELS = {
    "participant": "Mã ẩn danh", "group": "Nhóm gợi ý",
    "sequence": "Thứ tự sự kiện", "timestamp": "Thời điểm UTC",
    "module": "Mô đun", "skill_code": "Mã kỹ năng", "difficulty": "Mức độ",
    "skill": "Kỹ năng", "phase": "Giai đoạn", "problem_id": "Mã bài",
    "problem": "Đề bài", "action": "Hoạt động", "attempt": "Lượt nộp hợp lệ",
    "previous": "Bước đúng gần nhất", "submitted": "Biểu thức đã nộp",
    "status": "Mã kết quả", "error_code": "Mã lỗi", "repair": "Cách sửa đúng",
    "level": "Mức gợi ý", "source": "Nguồn gợi ý", "choice": "Mã phương án",
    "hint_kind": "Loại gợi ý", "feedback": "Phản hồi hoặc gợi ý đã lưu",
}
PROGRESS_LABELS = {
    "group": "Nhóm gợi ý", "joined": "Người tham gia", "finished": "Người hoàn thành",
    "paired_people": "Người có ít nhất một cặp đủ",
    "paired": "Cặp trước–sau đủ", "pre": "Đạt trước trong cặp đủ",
    "post": "Đạt sau trong cặp đủ", "ai": "Lượt AI chọn", "fixed": "Lượt cố định",
    "fallback": "Lượt dự phòng",
}


def progress_rows(participants, rows, manifest):
    groups = ("Cố định", "AI") if manifest.get("model") else ("Cố định",)
    result = []
    for group in groups:
        states = [state for _, state in participants if state.get("group", "Cố định") == group]
        outcomes = [row for row in rows if row["group"] == group]
        paired = [row for row in outcomes if row["pre"] != "Chưa nộp" and row["post"] != "Chưa nộp"]
        result.append({
            "group": group, "joined": len(states),
            "finished": sum(state["index"] >= len(manifest["items"]) for state in states),
            "paired_people": len({row["participant"] for row in paired}),
            "paired": len(paired), "pre": sum(row["pre"] == "Đạt" for row in paired),
            "post": sum(row["post"] == "Đạt" for row in paired),
            **{key: sum(row[key] for row in outcomes) for key in ("ai", "fixed", "fallback")},
        })
    return result


def experiment_workbook(progress, outcomes, events, *, evaluation=None, transfer=None, outcome_labels=REPORT_LABELS):
    workbook = Workbook()
    workbook.remove(workbook.active)
    add_sheet(workbook, "Tiến độ theo nhóm", PROGRESS_LABELS, progress)
    add_sheet(workbook, "Kết quả theo kỹ năng", outcome_labels, outcomes)
    add_sheet(workbook, "Nhật ký từng bước", TRACE_LABELS, events)
    comparison, exposure, episodes = evaluation if evaluation is not None else hint_evaluation(progress, outcomes, events)
    add_sheet(workbook, "So sánh gợi ý", COMPARISON_LABELS, comparison)
    add_sheet(workbook, "Nguồn gợi ý khi sửa", EXPOSURE_LABELS, exposure)
    add_sheet(workbook, "Từng đợt sai", EPISODE_LABELS, episodes)
    add_sheet(workbook, "Cách tính chỉ số", {"note": "Cách đọc báo cáo"}, [{"note": note} for note in METHOD_NOTES])
    method = workbook["Cách tính chỉ số"]
    method.column_dimensions["A"].width = 110
    for row in method.iter_rows(min_row=2):
        method.row_dimensions[row[0].row].height = 32
    if transfer and transfer[0]:
        summary_labels, detail_labels = transfer_labels(*transfer)
        add_sheet(workbook, "Bài tương tự theo nhóm", summary_labels, transfer[0])
        add_sheet(workbook, "Chi tiết bài tương tự", detail_labels, transfer[1])
    output = BytesIO()
    workbook.save(output)
    return output.getvalue()
