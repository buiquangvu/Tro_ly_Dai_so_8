"""Rehearse the three school roles in isolated Streamlit sessions."""

import json
import os
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
from unittest.mock import patch

from openpyxl import load_workbook
from streamlit.testing.v1 import AppTest

from experiments.fraction_pilot import capture_exports, checked, choose, click, compare_row, csv_rows, widget
from experiments.fraction_rollout import require
from experiments.trials import class_rounds, participant_states
from practice.schools import create_school, create_year, provision_school_admin, school_login, school_teachers

APP = Path(__file__).resolve().parents[1] / "app.py"
ADMIN_NAME = "admin-dien-tap"
ADMIN_PASSWORD = "admin-synthetic-78"
TEACHER_NAME = "gv-dien-tap"
TEACHER_PASSWORD = "teacher-demo-78"
STUDENT_NAME = "hs-dien-tap"
STUDENT_PASSWORD = "student-demo-78"


def open_workspace(role):
    app = AppTest.from_file(APP, default_timeout=30).run()
    app.sidebar.selectbox(key="workspace_role").set_value(role).run()
    checked(app)
    return app


def setup_teacher():
    school = create_school("Trường diễn tập")
    provision_school_admin(school, ADMIN_NAME, ADMIN_PASSWORD)
    identity = school_login(ADMIN_NAME, ADMIN_PASSWORD)
    create_year(identity, 2026)
    admin = open_workspace("Quản trị trường")
    click(admin, "Đăng nhập quản trị trường", {
        "Tên đăng nhập quản trị trường": ADMIN_NAME, "Mật khẩu tài khoản trường": ADMIN_PASSWORD,
    })
    widget(admin.radio, "Quản lý trường").set_value("Giáo viên").run()
    click(admin, "Tạo lời mời", {"Tên đăng nhập ghi trên lời mời": TEACHER_NAME})
    invite = admin.code[0].value

    teacher = open_workspace("Giáo viên")
    click(teacher, "Kích hoạt bằng mã mời")
    click(teacher, "Xác nhận kích hoạt", {
        "Mã mời giáo viên": invite, "Tên đăng nhập ghi trên lời mời": TEACHER_NAME,
        "Đặt mật khẩu giáo viên": TEACHER_PASSWORD, "Nhập lại mật khẩu giáo viên": TEACHER_PASSWORD,
    })
    require(school_teachers(identity) == {TEACHER_NAME: True}, "Tài khoản chưa gắn đúng trường.")
    click(teacher, "Tạo lớp", {"Tên lớp mới": "8A diễn tập"})
    class_invite = teacher.code[0].value
    click(teacher, "Giao bài")
    choose(teacher, "Kỹ năng giao bài", "A_COLLECT")
    widget(teacher.multiselect, "Bài trong ngân hàng").set_value(["A16"])
    click(teacher, "Giao bài cho lớp", {"Tên bài giao": "Thu gọn đa thức · diễn tập"})
    return teacher, class_invite


def signup_and_practice(class_invite):
    learner = open_workspace("Học sinh")
    click(learner, "Tạo tài khoản")
    click(learner, "Đăng ký học sinh", {
        "Tên hiển thị": "Học sinh diễn tập", "Tên đăng nhập mới": STUDENT_NAME,
        "Mật khẩu mới": STUDENT_PASSWORD, "Nhập lại mật khẩu mới": STUDENT_PASSWORD,
        "Mã mời vào lớp (không bắt buộc)": class_invite,
    })
    require(learner.radio(key="student_mode").value == "Học hôm nay", "Đăng ký chưa mở Học hôm nay.")
    click(learner, "Mở bài được giao · A16")
    click(learner, "Kiểm tra", {"Nhập một dòng biến đổi": "3x^2+7x-8"})
    require(learner.session_state.complete, "Bài giao chưa hoàn thành.")
    return learner


def open_class_trial(teacher):
    teacher.sidebar.selectbox(key="teacher_class_section").set_value("Đợt thử nghiệm").run()
    widget(teacher.multiselect, "Kỹ năng thử nghiệm").set_value(["A_DIST"])
    click(teacher, "Xem trước bộ đề", {"Tên đợt mới": "Phân phối · diễn tập"})
    click(teacher, "Xác nhận và mở đợt")
    report_choice = widget(teacher.selectbox, "Đợt đang xem")
    code = report_choice.value
    require(any(item.value == code for item in teacher.code), "Không tìm thấy mã đợt có thể sao chép.")
    class_id = teacher.selectbox(key="teacher_class_picker").value
    require(class_rounds(teacher.session_state.class_teacher, class_id)[0][0] == code, "Sai phạm vi đợt.")
    return code


def resume_trial(code, learner):
    learner.radio(key="student_mode").set_value("Thử nghiệm").run()
    click(learner, "Vào đợt", {"Mã đợt": code})
    click(learner, "Nộp đáp án", {"Đáp án cuối": "6x^2"})
    click(learner, "Kiểm tra bước", {"Dòng biến đổi": "-6x^2-8x"})

    resumed = open_workspace("Học sinh")
    click(resumed, "Đăng nhập học sinh")
    click(resumed, "Đăng nhập", {
        "Tên đăng nhập học sinh": STUDENT_NAME, "Mật khẩu học sinh": STUDENT_PASSWORD,
    })
    resumed.radio(key="student_mode").set_value("Thử nghiệm").run()
    click(resumed, "Vào đợt", {"Mã đợt": code})
    click(resumed, "Nộp đáp án", {"Đáp án cuối": "8x^2-6x"})
    require(len(participant_states(code)) == 1, "Mở lại đợt đã tạo lượt mới.")
    require(any("hoàn thành quy trình" in item.value for item in resumed.success), "Chưa hoàn thành đợt.")

    guest = open_workspace("Học sinh")
    guest.radio(key="student_mode").set_value("Thử nghiệm").run()
    widget(guest.text_input, "Mã đợt").set_value(code)
    widget(guest.button, "Vào đợt").click().run()
    require(bool(guest.error) and not guest.exception, "Khách đã vào được đợt của lớp.")


def check_trial_exports(teacher):
    outputs = capture_exports(teacher)
    exported = csv_rows(outputs["Tải CSV thử nghiệm"])
    workbook = load_workbook(BytesIO(outputs["Tải Excel dữ liệu thử nghiệm"]), read_only=True)
    try:
        header, *records = list(workbook["Kết quả theo kỹ năng"].values)
        values = [dict(zip(header, row)) for row in records]
        screen = next(frame.value.to_dict("records") for frame in teacher.dataframe if "Kết quả trước" in frame.value)
        keys = ("Mã ẩn danh", "Kết quả trước", "Kết quả luyện", "Kết quả sau")
        require(len(exported) == len(values) == len(screen) == 1, "Sai số kết quả thử nghiệm.")
        require(all(exported[0][key] == values[0][key] == screen[0][key] for key in keys),
                "Kết quả CSV, Excel và giao diện không khớp.")
        require(STUDENT_NAME not in outputs["Tải CSV thử nghiệm"].decode("utf-8-sig"),
                "CSV thử nghiệm có tên đăng nhập học sinh.")
        return {key: exported[0][key] for key in keys if key != "Mã ẩn danh"}
    finally:
        workbook.close()


def run_pilot():
    started = perf_counter()
    with TemporaryDirectory(prefix="lily-usability-78-") as folder, patch.dict(os.environ, {
        "ALGEBRA_PRACTICE_DB": str(Path(folder) / "pilot.sqlite3"),
    }):
        teacher, class_invite = setup_teacher()
        learner = signup_and_practice(class_invite)
        teacher.sidebar.selectbox(key="teacher_class_section").set_value("Lớp của tôi").run()
        click(teacher, "Mở báo cáo bài giao")
        assignment = compare_row(teacher, "Tải CSV tiến độ lớp", ("Mã bài", "Tiến độ"))
        require(assignment == {"Mã bài": "A16", "Tiến độ": "Hoàn thành"}, "Sai trạng thái bài giao.")
        code = open_class_trial(teacher)
        resume_trial(code, learner)
        trial = check_trial_exports(teacher)
        return {
            "du_lieu": "Giả lập · Streamlit AppTest",
            "vai_tro": ["Quản trị trường", "Giáo viên", "Học sinh"],
            "kich_hoat_gan_dung_truong": True, "dang_ky_vao_lop_va_mo_bai": True,
            "bao_cao_bai_giao": assignment, "tiep_tuc_thu_nghiem_giu_nguyen_luot": True,
            "khach_bi_chan_khoi_dot_cua_lop": True, "man_hinh_csv_excel_thu_nghiem_khop": True,
            "ket_qua_thu_nghiem": trial, "giay_chay_tu_dong": round(perf_counter() - started, 2),
        }


if __name__ == "__main__":
    print(json.dumps(run_pilot(), ensure_ascii=False, indent=2))
