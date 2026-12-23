import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from practice.classrooms import (
    archive_class, class_roster, create_class, create_teacher, join_class, register_student,
    student_classes, teacher_classes, teacher_login,
)
from practice.student_accounts import authenticate, create_student, student_display_name, students

APP = Path(__file__).resolve().parents[1] / "app.py"
PASSWORD = "student-password"


class StudentRegistrationTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        env = patch.dict(os.environ, {"ALGEBRA_PRACTICE_DB": str(Path(folder.name) / "registration.sqlite3")})
        env.start()
        self.addCleanup(env.stop)
        create_teacher("gv-76", "teacher-password")
        self.teacher = teacher_login("gv-76", "teacher-password")
        self.class_id = create_class(self.teacher, "8A")
        self.invite = teacher_classes(self.teacher)[0]["join_code"]

    def test_invalid_invite_rolls_back_and_retry_joins_once(self):
        with self.assertRaisesRegex(ValueError, "Không tìm thấy lớp"):
            register_student("hs-76", "Nguyễn An", PASSWORD, "KHOANG")
        self.assertEqual(students(), [])
        archive_class(self.class_id, True)
        with self.assertRaisesRegex(ValueError, "Không tìm thấy lớp"):
            register_student("hs-76", "Nguyễn An", PASSWORD, self.invite)
        self.assertEqual(students(), [])
        archive_class(self.class_id, False)
        identity, classroom = register_student(" HS-76 ", "  Nguyễn   An ", PASSWORD, self.invite.lower())
        self.assertEqual(classroom, "8A")
        self.assertEqual(authenticate("hs-76", PASSWORD), identity)
        self.assertEqual(student_display_name(identity), "Nguyễn An")
        with self.assertRaisesRegex(ValueError, "đã được sử dụng"):
            register_student("HS-76", "Tên khác", "other-password", self.invite)
        self.assertEqual(student_display_name(identity), "Nguyễn An")
        self.assertEqual(class_roster(self.teacher, self.class_id), [{"username": "hs-76", "active": 1}])

    def test_register_without_invite_then_join_and_existing_account(self):
        create_student("old-76", PASSWORD)
        old = authenticate("old-76", PASSWORD)
        self.assertIsNone(student_display_name(old))
        new, classroom = register_student("new-76", "Học sinh mới", PASSWORD, "   ")
        self.assertIsNone(classroom)
        self.assertEqual(student_classes(new), [])
        self.assertEqual(join_class(new, self.invite), "8A")
        self.assertEqual(student_classes(new)[0]["id"], self.class_id)

    def test_signup_form_opens_student_home_and_existing_login_still_works(self):
        app = AppTest.from_file(APP, default_timeout=30).run()

        def click(label):
            next(button for button in app.button if button.label == label).click().run()
            self.assertFalse(app.exception)

        def fill(values):
            for label, value in values.items():
                next(field for field in app.text_input if field.label == label).set_value(value)

        click("Tạo tài khoản")
        fill({
            "Tên hiển thị": "Hà Linh",
            "Tên đăng nhập mới": "hs-form",
            "Mật khẩu mới": PASSWORD,
            "Nhập lại mật khẩu mới": "not-the-same",
            "Mã mời vào lớp (không bắt buộc)": self.invite,
        })
        click("Đăng ký học sinh")
        self.assertTrue(any("chưa khớp" in item.value for item in app.error))
        self.assertEqual(students(), [])
        fill({"Nhập lại mật khẩu mới": PASSWORD})
        click("Đăng ký học sinh")
        self.assertEqual(app.radio(key="student_mode").value, "Học hôm nay")
        self.assertTrue(any("tham gia lớp 8A" in item.value for item in app.info))
        click("Đăng xuất học sinh")
        click("Đăng nhập học sinh")
        fill({"Tên đăng nhập học sinh": "hs-form", "Mật khẩu học sinh": PASSWORD})
        click("Đăng nhập")
        self.assertEqual(app.radio(key="student_mode").value, "Học hôm nay")
