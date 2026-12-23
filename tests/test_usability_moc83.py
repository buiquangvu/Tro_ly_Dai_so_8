from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from experiments.fraction_pilot import choose, click, widget
from practice.classrooms import (
    create_class, create_teacher, publish_assignment, register_student, teacher_classes, teacher_login,
)

APP = Path(__file__).resolve().parents[1] / "app.py"
PASSWORD = "synthetic-pass-83"


class UsabilityMoc83Test(TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        env = patch.dict("os.environ", {"ALGEBRA_PRACTICE_DB": str(Path(folder.name) / "test.sqlite3")})
        env.start()
        self.addCleanup(env.stop)

    def test_student_keeps_wrong_expression_and_can_self_correct(self):
        app = AppTest.from_file(APP, default_timeout=30).run()
        click(app, "Kiểm tra", {"Nhập một dòng biến đổi": "2(x-2)^2"})
        self.assertTrue(app.warning)
        self.assertEqual(widget(app.text_input, "Nhập một dòng biến đổi").value, "2(x-2)^2")
        click(app, "Gợi ý cố định")
        self.assertTrue(app.info)
        click(app, "Kiểm tra", {"Nhập một dòng biến đổi": "2(x-2)(x+2)"})
        self.assertTrue(app.session_state.complete)
        self.assertTrue(any("Đã hoàn thành bài luyện" in line.value for line in app.caption))

    def test_teacher_opens_exact_new_assignment_from_confirmation(self):
        create_teacher("gv-demo83", PASSWORD)
        teacher = teacher_login("gv-demo83", PASSWORD)
        create_class(teacher, "8A mẫu")
        app = AppTest.from_file(APP, default_timeout=30).run()
        app.sidebar.selectbox(key="workspace_role").set_value("Giáo viên").run()
        click(app, "Đăng nhập giáo viên", {
            "Tên đăng nhập giáo viên": teacher[0], "Mật khẩu tài khoản giáo viên": PASSWORD,
        })
        app.sidebar.selectbox(key="teacher_class_section").set_value("Danh sách bài").run()
        app.text_input(key="bank_search").set_value("A16").run()
        choose(app, "Bài cần chọn để giao", "A16")
        click(app, "Chọn bài để giao")
        click(app, "Giao bài cho lớp", {"Tên bài giao": "Bài vừa mở"})
        self.assertTrue(any("8A mẫu · Bài vừa mở · A16" in item.value for item in app.text))
        click(app, "Xem bài vừa giao")
        report = widget(app.selectbox, "Bài giao cần xem")
        self.assertTrue(any("Bài vừa mở" in option for option in report.options))
        self.assertEqual(app.sidebar.selectbox(key="teacher_class_section").value, "Tiến độ & giao ôn")

    def test_fraction_keeps_domain_answer_after_feedback(self):
        app = AppTest.from_file(APP, default_timeout=30).run()
        app.radio(key="module_choice").set_value("P").run()
        choose(app, "Chọn bài phân thức", "P01")
        click(app, "Kiểm tra điều kiện", {"Các giá trị x cần loại": "R"})
        self.assertTrue(app.warning)
        self.assertEqual(widget(app.text_input, "Các giá trị x cần loại").value, "R")
        click(app, "Kiểm tra điều kiện", {"Các giá trị x cần loại": "1"})
        self.assertFalse(app.warning)
        self.assertIsNotNone(widget(app.text_input, "Tử của bước tiếp theo"))

    def test_assigned_division_keeps_picker_options_and_split_values(self):
        create_teacher("gv-chia83", PASSWORD)
        teacher = teacher_login("gv-chia83", PASSWORD)
        classroom = create_class(teacher, "8B mẫu")
        publish_assignment(teacher, classroom, "Hai bài luyện", ["P01", "A38"])
        register_student("hs-chia83", "Học sinh mẫu", PASSWORD, teacher_classes(teacher)[0]["join_code"])
        app = AppTest.from_file(APP, default_timeout=30).run()
        click(app, "Đăng nhập học sinh")
        click(app, "Đăng nhập", {"Tên đăng nhập học sinh": "hs-chia83", "Mật khẩu học sinh": PASSWORD})
        app.radio(key="student_mode").set_value("Bài được giao").run()
        options = app.selectbox(key="student_task").options
        app.radio(key="student_mode").set_value("Học hôm nay").run()
        click(app, "Mở bài được giao · A38")
        click(app, "Tách ô thương và phần dư")
        click(app, "Kiểm tra", {"Thương": "x", "Phần dư": "0"})
        self.assertTrue(app.warning)
        self.assertEqual(app.selectbox(key="student_task").value, "A38")
        self.assertEqual(app.selectbox(key="student_task").options, options)
        self.assertEqual(widget(app.text_input, "Thương").value, "x")
        self.assertEqual(widget(app.text_input, "Phần dư").value, "0")
