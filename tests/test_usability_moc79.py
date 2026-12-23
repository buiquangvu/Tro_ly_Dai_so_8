from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from experiments.fraction_pilot import click, widget
from experiments.trials import class_rounds, prepare_round, publish_round
from practice.classrooms import create_class, create_teacher, student_classes, teacher_classes, teacher_login

APP = Path(__file__).resolve().parents[1] / "app.py"
TEACHER = "gv-79"
PASSWORD = "synthetic-pass-79"


class UsabilityMoc79Test(TestCase):
    def setUp(self):
        workspace = TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        env = patch.dict("os.environ", {"ALGEBRA_PRACTICE_DB": str(Path(workspace.name) / "moc79.sqlite3")})
        env.start()
        self.addCleanup(env.stop)
        create_teacher(TEACHER, PASSWORD)
        self.teacher = teacher_login(TEACHER, PASSWORD)
        self.class_id = create_class(self.teacher, "8A mẫu")

    def test_from_login_to_signup_and_join_class_from_home(self):
        app = AppTest.from_file(APP, default_timeout=30).run()
        click(app, "Đăng nhập học sinh")
        click(app, "Tạo tài khoản")
        click(app, "Đăng ký học sinh", {
            "Tên hiển thị": "Học sinh mẫu", "Tên đăng nhập mới": "hs-79",
            "Mật khẩu mới": PASSWORD, "Nhập lại mật khẩu mới": PASSWORD,
        })
        self.assertEqual(app.radio(key="student_mode").value, "Học hôm nay")
        click(app, "Nhập mã tham gia lớp")
        invite = teacher_classes(self.teacher)[0]["join_code"]
        click(app, "Tham gia lớp", {"Mã tham gia lớp": invite})
        self.assertEqual([row["id"] for row in student_classes(app.session_state.student_identity)], [self.class_id])

    def test_publishing_selects_new_trial_and_displays_its_code(self):
        old = publish_round(*prepare_round("Đợt cũ", ["A_DIST"]), teacher=self.teacher, class_id=self.class_id)
        app = AppTest.from_file(APP, default_timeout=30).run()
        app.sidebar.selectbox(key="workspace_role").set_value("Giáo viên").run()
        click(app, "Đăng nhập giáo viên", {
            "Tên đăng nhập giáo viên": TEACHER, "Mật khẩu tài khoản giáo viên": PASSWORD,
        })
        click(app, "Đợt thử nghiệm")
        self.assertEqual(widget(app.selectbox, "Đợt đang xem").value, old)
        app.radio(key="trial_section").set_value("Đánh giá gợi ý AI").run()
        widget(app.multiselect, "Kỹ năng thử nghiệm").set_value(["A_DIST"])
        click(app, "Xem trước bộ đề", {"Tên đợt mới": "Đợt mới"})
        click(app, "Xác nhận và mở đợt")
        new, _, _ = class_rounds(self.teacher, self.class_id)[0]
        self.assertNotEqual(new, old)
        self.assertEqual(widget(app.selectbox, "Đợt đang xem").value, new)
        self.assertEqual(app.radio(key="trial_section").value, "Dữ liệu thử nghiệm")
        self.assertIn(new, [item.value for item in app.code])
        self.assertNotIn(old, [item.value for item in app.code])
