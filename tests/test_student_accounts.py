import os
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from practice.practice_summary import load_summary
from practice.session_log import connect, read_events, record_event
from practice.student_accounts import (
    authenticate, change_student_password, create_student, reset_student_password,
    set_student_active, student_valid,
)
from reports.error_summary import load_error_rows


class StudentAccountsTest(unittest.TestCase):
    def setUp(self):
        workspace = tempfile.TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        env = patch.dict(os.environ, {
            "ALGEBRA_PRACTICE_DB": str(Path(workspace.name) / "practice.db"),
            "ADMIN_PASSWORD": "test-administrator",
            "TEACHER_PASSWORD": "test-teacher",
        })
        env.start()
        self.addCleanup(env.stop)
        self.app = Path(__file__).resolve().parents[1] / "app.py"

    def click(self, app, label):
        next(button for button in app.button if button.label == label).click().run()
        self.assertFalse(app.exception)

    def fill(self, app, label, value):
        next(field for field in app.text_input if field.label == label).set_value(value)

    def sign_in(self, app, username, password):
        self.click(app, "Đăng nhập học sinh")
        self.fill(app, "Tên đăng nhập học sinh", username)
        self.fill(app, "Mật khẩu học sinh", password)
        self.click(app, "Đăng nhập")

    def test_admin_creates_student_and_teacher_password_does_not_open_admin(self):
        app = AppTest.from_file(self.app, default_timeout=20).run()
        app.sidebar.selectbox(key="workspace_role").set_value("Quản trị").run()
        self.fill(app, "Mật khẩu quản trị", "test-teacher")
        self.click(app, "Mở trang quản trị")
        self.assertTrue(app.error)
        self.fill(app, "Mật khẩu quản trị", "test-administrator")
        self.click(app, "Mở trang quản trị")
        self.fill(app, "Tên đăng nhập mới", "hs01")
        self.fill(app, "Mật khẩu ban đầu", "initial-password")
        self.click(app, "Tạo tài khoản")
        self.assertTrue(authenticate("HS01", "initial-password"))
        next(field for field in app.text_input if field.label == "Mật khẩu thay thế").set_value("replacement-pass")
        self.click(app, "Đặt lại mật khẩu")
        self.assertIsNone(authenticate("hs01", "initial-password"))
        self.assertTrue(authenticate("hs01", "replacement-pass"))
        self.click(app, "Khóa tài khoản")
        self.assertIsNone(authenticate("hs01", "replacement-pass"))
        self.click(app, "Mở khóa tài khoản")
        self.assertTrue(authenticate("hs01", "replacement-pass"))

    def test_two_accounts_guest_restore_and_private_teacher_reports(self):
        create_student("hs01", "first-passphrase")
        create_student("hs02", "second-passphrase")
        app = AppTest.from_file(self.app, default_timeout=20).run()
        original_guest = app.session_state.session_id
        self.sign_in(app, "hs01", "first-passphrase")
        self.click(app, "Vào luyện tự do")
        history = app.session_state.session_id
        self.assertNotEqual(history, original_guest)
        run = app.session_state.run_id
        self.fill(app, "Nhập một dòng biến đổi", "2(x-2)^2")
        self.click(app, "Kiểm tra")
        self.assertTrue(load_error_rows())
        self.assertFalse(load_error_rows(guest_only=True))
        self.assertFalse(load_summary(history, guest_only=True))
        self.assertFalse(read_events(history, guest_only=True))

        fresh = AppTest.from_file(self.app, default_timeout=20).run()
        self.sign_in(fresh, "hs01", "first-passphrase")
        self.click(fresh, "Tiếp tục bài đa thức · B04")
        self.assertEqual(fresh.session_state.run_id, run)
        self.assertEqual(fresh.text_input[0].value, "2(x-2)^2")
        self.click(fresh, "Gợi ý cố định")
        self.fill(app, "Nhập một dòng biến đổi", "2(x-2)(x+2)")
        self.click(app, "Kiểm tra")
        self.assertTrue(any("phiên khác" in warning.value for warning in app.warning))
        self.assertEqual(app.session_state.run_id, run)
        self.assertFalse(any(event["event_type"] == "completed" for event in read_events(history, run_id=run)))

        self.click(app, "Đăng xuất học sinh")
        self.assertNotEqual(app.session_state.session_id, history)
        self.assertEqual(app.text_input[0].value, "")
        self.fill(app, "Mã lịch sử đã lưu", history)
        self.click(app, "Nạp lịch sử")
        self.assertTrue(app.error)
        self.sign_in(app, "hs02", "second-passphrase")
        self.assertNotEqual(app.session_state.student_identity[1], history)
        self.assertFalse(any(item.label.startswith("Tiếp tục bài đa thức") for item in app.button))

        self.click(app, "Đăng xuất học sinh")
        self.fill(app, "Mã lịch sử đã lưu", original_guest)
        self.click(app, "Nạp lịch sử")
        self.assertEqual(app.session_state.session_id, original_guest)

    def test_password_change_and_reset_invalidate_other_session(self):
        create_student("hs01", "first-passphrase")
        identity = authenticate("hs01", "first-passphrase")
        with closing(connect()) as db:
            stored, = db.execute("SELECT password_hash FROM student_accounts").fetchone()
        self.assertTrue(stored.startswith("$argon2id$"))
        self.assertTrue(change_student_password(identity, "first-passphrase", "changed-passphrase"))
        self.assertFalse(student_valid(identity))
        with self.assertRaises(PermissionError):
            record_event(identity[1], "run", "B04", "problem_started", 0, student_revision=identity[2])
        self.assertIsNone(authenticate("hs01", "first-passphrase"))
        updated = authenticate("hs01", "changed-passphrase")
        self.assertEqual(updated[1], identity[1])
        reset_student_password("hs01", "reset-passphrase")
        self.assertFalse(student_valid(updated))
        new = authenticate("hs01", "reset-passphrase")
        set_student_active("hs01", False)
        self.assertFalse(student_valid(new))

    def test_login_attempt_limit_survives_new_browser_sessions(self):
        create_student("hs01", "first-passphrase")
        with patch("practice.student_accounts.time.time", return_value=1000):
            for _ in range(5):
                self.assertIsNone(authenticate("hs01", "wrong-password"))
            self.assertIsNone(authenticate("HS01", "first-passphrase"))
        with patch("practice.student_accounts.time.time", return_value=1061):
            self.assertTrue(authenticate("hs01", "first-passphrase"))
