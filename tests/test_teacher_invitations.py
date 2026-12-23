import os
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from practice.classrooms import classroom_db, teacher_classes, teacher_login
from practice.schools import (
    activate_teacher_invitation, create_school, create_school_class, create_year,
    issue_teacher_invitation, list_teacher_invitations, provision_school_admin,
    revoke_teacher_invitation, school_login, school_teachers,
)

APP = Path(__file__).resolve().parents[1] / "app.py"
PASSWORD = "teacher-password"


class TeacherInvitationsTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        env = patch.dict(os.environ, {"ALGEBRA_PRACTICE_DB": str(Path(folder.name) / "invites.sqlite3")})
        env.start()
        self.addCleanup(env.stop)
        for name in ("one", "two"):
            school = create_school(f"Trường {name}")
            provision_school_admin(school, f"admin-{name}", "school-password")
        self.admin = school_login("admin-one", "school-password")
        self.other = school_login("admin-two", "school-password")

    def test_activation_is_one_use_and_binds_school_and_username(self):
        code, _ = issue_teacher_invitation(self.admin, "gv-moi")
        self.assertEqual(list_teacher_invitations(self.other), [])
        with self.assertRaises(ValueError):
            revoke_teacher_invitation(self.other, list_teacher_invitations(self.admin)[0]["id"])
        with self.assertRaises(ValueError):
            activate_teacher_invitation(code, "gv-khac", PASSWORD)
        identity, school = activate_teacher_invitation(code, "GV-MOI", PASSWORD)
        self.assertEqual(school, "Trường one")
        self.assertEqual(teacher_login("gv-moi", PASSWORD), identity)
        self.assertEqual(school_teachers(self.admin), {"gv-moi": True})
        self.assertEqual(school_teachers(self.other), {})
        self.assertEqual(teacher_classes(identity), [])
        year = create_year(self.admin, 2026)
        classroom = create_school_class(self.admin, "8A", year, "gv-moi")
        self.assertEqual([row["id"] for row in teacher_classes(identity)], [classroom])
        with self.assertRaises(ValueError):
            activate_teacher_invitation(code, "gv-moi", PASSWORD)
        with classroom_db() as db:
            invitation = db.execute("SELECT * FROM teacher_invitations").fetchone()
            self.assertNotIn(code, tuple(invitation))
            self.assertIsNotNone(invitation["consumed_at"])

    def test_expiry_revocation_reissue_and_concurrent_activation(self):
        with patch("practice.schools.time.time", return_value=100):
            expired, expires_at = issue_teacher_invitation(self.admin, "gv-het", days=1)
        with patch("practice.schools.time.time", return_value=expires_at):
            with self.assertRaises(ValueError):
                activate_teacher_invitation(expired, "gv-het", PASSWORD)
        old, _ = issue_teacher_invitation(self.admin, "gv-moi")
        replaced, _ = issue_teacher_invitation(self.admin, "gv-moi")
        with self.assertRaises(ValueError):
            activate_teacher_invitation(old, "gv-moi", PASSWORD)
        revoke_teacher_invitation(self.admin, list_teacher_invitations(self.admin)[0]["id"])
        with self.assertRaises(ValueError):
            activate_teacher_invitation(replaced, "gv-moi", PASSWORD)
        valid, _ = issue_teacher_invitation(self.admin, "gv-moi")
        with self.assertRaises(ValueError):
            activate_teacher_invitation(valid, "gv-moi", "short")
        self.assertEqual(school_teachers(self.admin), {})

        def try_activate():
            try:
                activate_teacher_invitation(valid, "gv-moi", PASSWORD)
            except ValueError:
                return False
            return True

        with ThreadPoolExecutor(max_workers=2) as workers:
            outcomes = list(workers.map(lambda _: try_activate(), range(2)))
        self.assertEqual(sorted(outcomes), [False, True])

    def test_school_issues_code_and_teacher_activates_in_app(self):
        app = AppTest.from_file(APP, default_timeout=30).run()

        def fill(label, value):
            next(field for field in app.text_input if field.label == label).set_value(value)

        def click(label):
            next(button for button in app.button if button.label == label).click().run()
            self.assertFalse(app.exception)

        role = app.sidebar.selectbox(key="workspace_role")
        role.set_value("Quản trị trường").run()
        fill("Tên đăng nhập quản trị trường", "admin-one")
        fill("Mật khẩu tài khoản trường", "school-password")
        click("Đăng nhập quản trị trường")
        next(item for item in app.radio if item.label == "Quản lý trường").set_value("Giáo viên").run()
        fill("Tên đăng nhập ghi trên lời mời", "gv-ui")
        click("Tạo lời mời")
        code = app.code[0].value
        app.sidebar.selectbox(key="workspace_role").set_value("Giáo viên").run()
        click("Kích hoạt bằng mã mời")
        fill("Mã mời giáo viên", code)
        fill("Tên đăng nhập ghi trên lời mời", "gv-ui")
        fill("Đặt mật khẩu giáo viên", PASSWORD)
        fill("Nhập lại mật khẩu giáo viên", PASSWORD)
        click("Xác nhận kích hoạt")
        self.assertTrue(any("Trường one" in item.value for item in app.success))
        self.assertEqual(app.sidebar.selectbox(key="teacher_class_section").value, "Lớp của tôi")
