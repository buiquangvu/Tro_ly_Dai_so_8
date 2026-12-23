"""Run the fraction pilot end to end against a disposable synthetic database."""

import csv
import json
import os
from io import BytesIO, StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import streamlit as st
from openpyxl import load_workbook
from streamlit.testing.v1 import AppTest

from experiments.fraction_rollout import create_classes, require
from experiments.fraction_trials import prepare_fraction_round
from experiments.trials import publish_round
from practice.classrooms import (
    assignment_results, class_assignments, join_class, open_task, student_assignments,
)
from practice.class_reviews import class_review_results
from practice.schools import school_classes
from practice.student_accounts import authenticate, create_student

ROOT = Path(__file__).resolve().parents[1]
STUDENT_PASSWORD = "student-demo-pass"


def widget(collection, label):
    return next(item for item in collection if item.label == label)


def checked(app):
    require(not app.exception, "Giao diện phát sinh ngoại lệ.")
    require(not app.error, "Giao diện báo lỗi trong kịch bản mẫu.")


def click(app, label, fields=None):
    for name, value in (fields or {}).items():
        widget(app.text_input, name).set_value(value)
    widget(app.button, label).click().run()
    checked(app)


def choose(app, label, value):
    widget(app.selectbox, label).set_value(value).run()
    checked(app)


def capture_exports(app):
    outputs = {}

    def capture(label, data, **kwargs):
        outputs[label] = data

    with patch.object(st, "download_button", side_effect=capture):
        app.run()
        checked(app)
    return outputs


def csv_rows(payload):
    return list(csv.DictReader(StringIO(payload.decode("utf-8-sig"))))


def compare_row(app, filename, required_columns):
    outputs = capture_exports(app)
    exported = csv_rows(outputs[filename])
    table = next(frame.value for frame in app.dataframe if set(required_columns) <= set(frame.value.columns))
    screens = table.to_dict("records")
    require(len(exported) == len(screens) == 1, "Sai số dòng báo cáo lớp mẫu.")
    for column in required_columns:
        require(str(screens[0][column]) == exported[0][column], f"CSV lệch màn hình ở cột {column}.")
    return {column: exported[0][column] for column in required_columns}


def teacher_app(classroom):
    app = AppTest.from_file(ROOT / "app.py", default_timeout=30).run()
    app.sidebar.selectbox(key="workspace_role").set_value("Giáo viên").run()
    click(app, "Đăng nhập giáo viên", {
        "Tên đăng nhập giáo viên": classroom.teacher[0],
        "Mật khẩu tài khoản giáo viên": "teacher-demo-pass",
    })
    return app


def student_app(name):
    app = AppTest.from_file(ROOT / "app.py", default_timeout=30).run()
    click(app, "Đăng nhập học sinh")
    click(app, "Đăng nhập", {"Tên đăng nhập học sinh": name, "Mật khẩu học sinh": STUDENT_PASSWORD})
    app.sidebar.radio[0].set_value("Bài được giao").run()
    checked(app)
    return app


def solve_division(app, wrong, correct, reciprocal, result, *, use_hint=False):
    click(app, "Kiểm tra điều kiện", {"Các giá trị x cần loại": wrong})
    require(bool(app.warning), "Thiếu phản hồi điều kiện sai.")
    if use_hint:
        click(app, "Mở gợi ý phân thức")
    click(app, "Kiểm tra điều kiện", {"Các giá trị x cần loại": correct})
    click(app, "Kiểm tra nghịch đảo", {
        "Tử của phân thức nghịch đảo": reciprocal[0], "Mẫu của phân thức nghịch đảo": reciprocal[1],
    })
    click(app, "Kiểm tra phép tính", {"Tử của bước tiếp theo": result[0], "Mẫu của bước tiếp theo": result[1]})


def class_rehearsal(first, other):
    create_student("hs-mau", STUDENT_PASSWORD)
    student = authenticate("hs-mau", STUDENT_PASSWORD)
    teacher = teacher_app(first)
    teacher.sidebar.selectbox(key="teacher_class_section").set_value("Giao bài").run()
    choose(teacher, "Kỹ năng giao bài", "fraction.divide")
    widget(teacher.multiselect, "Bài trong ngân hàng").set_value(["P28"])
    click(teacher, "Giao bài cho lớp", {"Tên bài giao": "Diễn tập phép chia"})
    assignment = next(row["id"] for row in class_assignments(first.teacher, first.id) if row["title"] == "Diễn tập phép chia")

    learner = student_app("hs-mau")
    click(learner, "Tham gia lớp", {"Mã tham gia lớp": first.invite})
    choose(learner, "Bài được giao", assignment)
    click(learner, "Mở bài được giao")
    solve_division(learner, "2,3", "-1,2,3", ("x-3", "x+1"), ("x-3", "x-2"), use_hint=True)
    click(learner, "Nộp bài độc lập", {
        "Các giá trị x cần loại": "-2,1", "Tử của kết quả cuối": "x-1", "Mẫu của kết quả cuối": "x+2",
    })
    teacher.sidebar.selectbox(key="teacher_class_section").set_value("Tiến độ & giao ôn").run()
    choose(teacher, "Bài giao cần xem", assignment)
    assignment_data = compare_row(teacher, "Tải CSV tiến độ lớp", (
        "Tiến độ", "Sai điều kiện xác định", "Sửa phân thức sau gợi ý",
        "Độc lập · Điều kiện xác định", "Độc lập · Kết quả cuối",
    ))
    require(list(assignment_data.values()) == ["Hoàn thành", "1", "1", "Chưa đạt", "Đạt"],
            "Sai kết quả bài giao mẫu.")

    widget(teacher.multiselect, "Học sinh nhận bài ôn").set_value(["hs-mau"])
    require(widget(teacher.selectbox, "Bài ôn đề xuất").value == "P31", "Sai bài ôn đề xuất.")
    click(teacher, "Giao bài ôn cho nhóm đã chọn")
    remedial = next(row for row in student_assignments(student, first.id) if row["problem_id"] == "P31")
    choose(learner, "Loại bài cần xem", "Bài ôn")
    click(learner, "Mở bài được giao")
    solve_division(learner, "-2,1", "-2,0,1", ("2(x+2)", "x(x-1)"), ("6", "x-1"))
    choose(teacher, "Bài giao cần xem", remedial["id"])
    review_data = compare_row(teacher, "Tải CSV kết quả ôn", (
        "Tiến độ", "Gặp lại lỗi đang ôn", "Số lần lặp lại mã lỗi của bài gốc",
    ))
    require(list(review_data.values()) == ["Hoàn thành", "Có", "1"], "Sai kết quả bài ôn mẫu.")

    outsider = teacher_app(other)
    visible_class = widget(outsider.selectbox, "Lớp phụ trách")
    require(visible_class.value == other.id and len(visible_class.options) == 1,
            "Giáo viên ngoài lớp thấy lớp.")
    require(first.id not in {row["id"] for row in school_classes(other.admin)}, "Quản trị trường thấy lớp ngoài trường.")
    for operation in (
        lambda: assignment_results(other.teacher, first.id, assignment),
        lambda: class_review_results(other.teacher, first.id, remedial["id"]),
        lambda: open_task(student, other.assignment, "P20"),
    ):
        try:
            operation()
        except PermissionError:
            continue
        raise RuntimeError("Yêu cầu ngoài phạm vi không bị chặn.")
    return assignment_data, review_data


def trial_rehearsal():
    title, manifest = prepare_fraction_round("Đối chiếu thử nghiệm mẫu", ["P_divide"], include_transfer=True)
    code = publish_round(title, manifest)
    learner = AppTest.from_file(ROOT / "app.py", default_timeout=30).run()
    learner.sidebar.radio[0].set_value("Thử nghiệm").run()
    click(learner, "Vào đợt", {"Mã đợt": code})
    click(learner, "Nộp đáp án", {
        "Các giá trị x cần loại": "-3,2", "Tử của kết quả cuối": "x-2", "Mẫu của kết quả cuối": "x+3",
    })
    click(learner, "Kiểm tra điều kiện", {"Các giá trị x cần loại": "-1,2,3"})
    click(learner, "Kiểm tra bước", {"Dòng biến đổi": "(x-3)/(x-2)"})
    click(learner, "Kiểm tra điều kiện", {"Các giá trị x cần loại": "-4,3,6"})
    click(learner, "Kiểm tra bước", {"Dòng biến đổi": "(x-3)/(x+4)"})
    click(learner, "Nộp đáp án", {
        "Các giá trị x cần loại": "-2,1,4", "Tử của kết quả cuối": "x-1", "Mẫu của kết quả cuối": "x+2",
    })

    report = AppTest.from_string("from ui.teacher import show_teacher\nshow_teacher()", default_timeout=30).run()
    report.radio[0].set_value("Đợt thử nghiệm").run()
    outputs = capture_exports(report)
    exported = csv_rows(outputs["Tải CSV thử nghiệm"])
    workbook = load_workbook(BytesIO(outputs["Tải Excel dữ liệu thử nghiệm"]), read_only=True)
    try:
        header, *values = list(workbook["Kết quả theo kỹ năng"].values)
        workbook_rows = [dict(zip(header, row)) for row in values]
        table = next(frame.value for frame in report.dataframe if "ĐKXĐ trước" in frame.value.columns)
        screen = table.to_dict("records")
        columns = ("Mã ẩn danh", "Kết quả trước", "ĐKXĐ trước", "Kết quả cuối trước",
                   "Kết quả sau", "ĐKXĐ sau", "Kết quả cuối sau")
        require(len(exported) == len(workbook_rows) == len(screen) == 1, "Sai số cặp thử nghiệm.")
        require(all(exported[0][key] == workbook_rows[0][key] == screen[0][key] for key in columns),
                "Kết quả thử nghiệm lệch giữa màn hình, CSV và Excel.")
        require(bool(exported[0]["Mã ẩn danh"]) and len(exported[0]["Mã ẩn danh"]) == 12,
                "Sai định dạng mã ẩn danh.")
        require(exported[0]["ĐKXĐ trước"] == "Chưa đạt" and exported[0]["Kết quả cuối trước"] == "Đạt"
                and exported[0]["Kết quả sau"] == "Đạt", "Sai kết quả trước–sau dự kiến.")
        require("Chi tiết bài tương tự" in workbook.sheetnames, "Thiếu trang bài tương tự.")
        return {key: exported[0][key] for key in columns if key != "Mã ẩn danh"}
    finally:
        workbook.close()


def run_pilot():
    with TemporaryDirectory(prefix="lily-fraction-pilot-") as folder, patch.dict(os.environ, {
        "ALGEBRA_PRACTICE_DB": str(Path(folder) / "pilot.sqlite3"),
    }):
        first, other = create_classes(1)
        assignment, review = class_rehearsal(first, other)
        return {
            "du_lieu": "Giả lập", "truong_gia_lap": 2, "lop_gia_lap": 2,
            "kiem_tra_phan_quyen": 5,
            "bai_giao_p28": assignment, "bai_on_p31": review, "thu_nghiem_truoc_sau": trial_rehearsal(),
        }


if __name__ == "__main__":
    print(json.dumps(run_pilot(), ensure_ascii=False, indent=2))
