from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from experiments.fraction_pilot import choose, click, compare_row, widget
from practice.classrooms import (
    assignment_results, class_assignments, create_class, register_independent_teacher,
    teacher_classes, teacher_display_name, teacher_login, teacher_school_years,
)
from practice.schools import (
    activate_teacher_invitation, create_school, issue_teacher_invitation,
    provision_school_admin, school_classes, school_login,
)

APP = Path(__file__).resolve().parents[1] / "app.py"
PASSWORD = "synthetic-pass-81"


class IndependentTeacherTest(TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        env = patch.dict("os.environ", {"ALGEBRA_PRACTICE_DB": str(Path(folder.name) / "test.sqlite3")})
        env.start()
        self.addCleanup(env.stop)

    def test_register_create_assign_and_report_in_app(self):
        teacher = AppTest.from_file(APP, default_timeout=30).run()
        teacher.sidebar.selectbox(key="workspace_role").set_value("Giáo viên").run()
        click(teacher, "Đăng ký giáo viên độc lập")
        click(teacher, "Tạo tài khoản giáo viên độc lập", {
            "Tên hiển thị giáo viên": "Giáo viên mẫu", "Tên đăng nhập mới của giáo viên": "gv-81",
            "Đặt mật khẩu giáo viên": PASSWORD, "Nhập lại mật khẩu giáo viên": PASSWORD,
        })
        identity = teacher_login("gv-81", PASSWORD)
        self.assertEqual(teacher_display_name(identity), "Giáo viên mẫu")
        self.assertIsNone(teacher_school_years(identity)[0])
        click(teacher, "Tạo lớp", {"Tên lớp mới": "8A tự do"})
        classroom = teacher_classes(identity)[0]
        click(teacher, "Giao bài")
        choose(teacher, "Kỹ năng giao bài", "A_COLLECT")
        widget(teacher.multiselect, "Bài trong ngân hàng").set_value(["A16"])
        click(teacher, "Giao bài cho lớp", {"Tên bài giao": "Ôn tập"})
        student = AppTest.from_file(APP, default_timeout=30).run()
        click(student, "Tạo tài khoản")
        click(student, "Đăng ký học sinh", {
            "Tên hiển thị": "Học sinh mẫu", "Tên đăng nhập mới": "hs-81",
            "Mật khẩu mới": PASSWORD, "Nhập lại mật khẩu mới": PASSWORD,
            "Mã mời vào lớp (không bắt buộc)": classroom["join_code"],
        })
        self.assertEqual(student.sidebar.selectbox(key="workspace_role").value, "Học sinh")
        click(student, "Mở bài được giao · A16")
        click(student, "Kiểm tra", {"Nhập một dòng biến đổi": "3x^2+7x-8"})
        click(student, "Đăng xuất học sinh")
        click(student, "Đăng nhập học sinh")
        click(student, "Đăng nhập", {"Tên đăng nhập học sinh": "hs-81", "Mật khẩu học sinh": PASSWORD})
        self.assertEqual(student.radio(key="student_mode").value, "Học hôm nay")
        teacher.sidebar.selectbox(key="teacher_class_section").set_value("Lớp của tôi").run()
        click(teacher, "Mở báo cáo bài giao")
        self.assertEqual(compare_row(teacher, "Tải CSV tiến độ lớp", ("Mã bài", "Tiến độ")),
                         {"Mã bài": "A16", "Tiến độ": "Hoàn thành"})
        outsider = register_independent_teacher("gv-ngoai", "Giáo viên khác", PASSWORD)
        assignment = class_assignments(identity, classroom["id"])[0]["id"]
        with self.assertRaises(PermissionError):
            assignment_results(outsider, classroom["id"], assignment)

    def test_school_invitation_separate_and_duplicate_protected(self):
        school = create_school("Trường mẫu")
        provision_school_admin(school, "admin-81", PASSWORD)
        admin = school_login("admin-81", PASSWORD)
        invite, _ = issue_teacher_invitation(admin, "gv-truong")
        with self.assertRaisesRegex(ValueError, "lời mời"):
            register_independent_teacher("gv-truong", "Trùng mã mời", PASSWORD)
        school_teacher, _ = activate_teacher_invitation(invite, "gv-truong", PASSWORD)
        self.assertEqual(teacher_school_years(school_teacher)[0]["id"], school)
        outsider = register_independent_teacher("GV-TU-DO", "Giáo viên độc lập", PASSWORD)
        with self.assertRaisesRegex(ValueError, "đã được sử dụng"):
            register_independent_teacher("gv-tu-do", "Trùng tên", PASSWORD)
        class_id = create_class(outsider, "Lớp ngoài trường")
        self.assertNotIn(class_id, [item["id"] for item in school_classes(admin)])
