"""Tạo bảng rà soát các sự kiện luyện tập đã lọc."""

from collections import defaultdict
from io import BytesIO

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

from algebra.polynomial_division import division_expression
from algebra.problems import DIVISORS, INDEPENDENT_PROBLEMS, PROBLEMS

PROMPTS = {code: formula for code, formula, *_ in PROBLEMS}
PROMPTS.update(dict(INDEPENDENT_PROBLEMS.values()))
PROMPTS = {code: division_expression(formula, DIVISORS.get(code)) for code, formula in PROMPTS.items()}
STATUS_LABELS = {
    "input": "Lỗi nhập liệu",
    "incorrect": "Sai toán",
    "repeat": "Bước lặp",
    "continue": "Đúng, còn làm tiếp",
    "complete": "Đạt yêu cầu",
}
COMMON = {
    "event_id": "Mã sự kiện", "timestamp_utc": "Thời điểm UTC",
    "session_id": "Mã phiên", "run_id": "Mã lượt", "activity": "Chế độ",
    "problem_id": "Mã bài", "prompt": "Đề bài", "attempt_no": "Lần nộp",
}
SUBMISSIONS = {
    **COMMON,
    "previous_step": "Bước đúng gần nhất", "submitted_step": "Dòng nộp",
    "verdict": "Kết quả phần mềm", "display_text": "Phản hồi đã lưu",
    "error_code": "Mã lỗi", "sources": "Nguồn gợi ý của dòng này",
}
HINTS = {
    **COMMON, "hint_level": "Mức gợi ý", "status": "Nguồn gợi ý",
    "display_text": "Nội dung đã lưu", "error_code": "Mã lỗi",
}
REVIEW = {
    "rule": "Quy tắc mong đợi", "expected": "Kết quả mong đợi",
    "proposed": "Phản hồi hoặc gợi ý đề xuất", "reason": "Lý do cần chỉnh",
    "decision": "Quyết định", "review_status": "Trạng thái duyệt", "reviewer": "Người duyệt",
}


def collect_review(events, runs):
    activities = {(row["session_id"], row["run_id"]): row["activity"] for row in runs}
    submissions, hints = [], []
    sources = defaultdict(list)
    for event in events:
        run_key = (event["session_id"], event["run_id"])
        activity = activities.get(run_key)
        if activity is None:
            continue
        row = {**event, "activity": activity, "prompt": PROMPTS.get(event["problem_id"], "")}
        attempt_key = (*run_key, event["attempt_no"])
        if event["event_type"] == "hint_viewed":
            hints.append(row)
            if event["status"] and event["status"] not in sources[attempt_key]:
                sources[attempt_key].append(event["status"])
        elif event["event_type"] == "submission":
            row["verdict"] = STATUS_LABELS.get(event["status"], event["status"])
            if activity == "Làm độc lập" and event["status"] != "input":
                row["verdict"] = "Đạt" if event["status"] == "complete" else "Chưa đạt"
            submissions.append((row, attempt_key))
    for row, key in submissions:
        row["sources"] = ", ".join(sources[key])
    return [row for row, _ in submissions], hints


def add_sheet(book, title, labels, rows, editable=False):
    sheet = book.create_sheet(title)
    columns = {**labels, **REVIEW} if editable else labels
    sheet.append(list(columns.values()))
    for row in rows:
        sheet.append([row.get(key) for key in columns])
        for cell in sheet[sheet.max_row]:
            if isinstance(cell.value, str):
                cell.data_type = "s"
                cell.alignment = Alignment(wrap_text=True, vertical="top")
    for index, (key, _) in enumerate(columns.items(), 1):
        cell = sheet.cell(1, index)
        cell.fill = PatternFill("solid", fgColor="146258" if key in REVIEW else "263D61")
        cell.font = Font(color="FFFFFF", bold=True)
        cell.alignment = Alignment(wrap_text=True, vertical="center")
        sheet.column_dimensions[get_column_letter(index)].width = (
            40 if key in ("prompt", "previous_step", "submitted_step", "display_text", "proposed", "reason") else 24
        )
    sheet.row_dimensions[1].height = 34
    sheet.freeze_panes = "B2"
    sheet.auto_filter.ref = sheet.dimensions
    if editable and rows:
        for key, options in (
            ("rule", "R01,R02,R03,R04,R05"),
            ("decision", "Giữ nguyên,Chỉnh cách chấm,Chỉnh phản hồi,Chỉnh gợi ý"),
            ("review_status", "Cần xem,Đã duyệt,Cần kiểm thử lại"),
        ):
            letter = get_column_letter(list(columns).index(key) + 1)
            dropdown = DataValidation(type="list", formula1=f'"{options}"', allow_blank=True)
            sheet.add_data_validation(dropdown)
            dropdown.add(f"{letter}2:{letter}{sheet.max_row}")


def review_workbook(submissions, hints):
    book = Workbook()
    guide = book.active
    guide.title = "Hướng dẫn"
    for line in (
        "RÀ SOÁT CHẤM · TRỢ LÝ ĐẠI SỐ LỚP 8",
        "Hai bảng lấy theo bộ lọc trang giáo viên tại thời điểm xuất.",
        "Mỗi dòng bảng Rà soát là một lần nộp. Cột xanh lá dành cho giáo viên điền.",
        "Ghép gợi ý với dòng nộp bằng Mã phiên, Mã lượt và Lần nộp. Lần 0 là trước khi nộp.",
        "Dòng lỗi cú pháp không lưu biểu thức thô. Phiên bản cũ có thể thiếu nội dung phản hồi hoặc gợi ý.",
        "R01: lỗi nhập liệu. R02: chưa tương đương. R03: đúng, còn làm tiếp. R04: đạt yêu cầu. R05: bước lặp.",
        "Tệp là phiếu rà soát. Quyết định cần được duyệt và đưa vào ca kiểm thử trước khi sửa quy tắc.",
    ):
        guide.append([line])
    guide.column_dimensions["A"].width = 105
    guide["A1"].font = Font(size=15, bold=True, color="263D61")
    add_sheet(book, "Rà soát", SUBMISSIONS, submissions, editable=True)
    add_sheet(book, "Gợi ý", HINTS, hints)
    output = BytesIO()
    book.save(output)
    return output.getvalue()
