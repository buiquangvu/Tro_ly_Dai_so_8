import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from practice.classrooms import archive_class, create_class, create_teacher, publish_assignment, teacher_login

ROOT = Path(__file__).resolve().parents[1]


class WorkspaceRolesTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        env = patch.dict(os.environ, {
            "ALGEBRA_PRACTICE_DB": str(Path(folder.name) / "test.sqlite3"),
            "ADMIN_PASSWORD": "test-admin-pass",
        })
        env.start()
        self.addCleanup(env.stop)

    def button(self, app, label):
        return next(item for item in app.button if item.label == label)

    def test_reports_require_system_access_in_both_entry_points(self):
        app = AppTest.from_file(ROOT / "app.py", default_timeout=30).run()
        app.sidebar.selectbox(key="workspace_role").set_value("Giáo viên").run()
        self.assertTrue(self.button(app, "Đăng nhập giáo viên"))
        self.assertFalse(any(item.label == "Báo cáo" for item in app.radio))
        app.sidebar.selectbox(key="workspace_role").set_value("Quản trị").run()
        self.assertFalse(any(item.label == "Báo cáo" for item in app.radio))
        app.text_input[0].set_value("test-admin-pass")
        self.button(app, "Mở trang quản trị").click().run()
        next(item for item in app.radio if item.label == "Quản trị").set_value("Báo cáo lượt khách").run()
        self.assertFalse(app.exception)
        report = next(item for item in app.radio if item.label == "Báo cáo")
        self.assertIn("Từng lượt làm bài", report.options)
        self.assertNotIn("Đợt thử nghiệm", report.options)

        direct = AppTest.from_file(ROOT / "ui/teacher.py", default_timeout=30).run()
        self.assertTrue(self.button(direct, "Mở trang quản trị"))
        self.assertFalse(any(item.label == "Báo cáo" for item in direct.radio))

    def test_teacher_default_and_selected_class_across_sections(self):
        create_teacher("gv-khu", "teacher-password")
        identity = teacher_login("gv-khu", "teacher-password")
        first = create_class(identity, "8A")
        second = create_class(identity, "8B")
        app = AppTest.from_file(ROOT / "app.py", default_timeout=30).run()
        app.sidebar.selectbox(key="workspace_role").set_value("Giáo viên").run()
        app.text_input[0].set_value("gv-khu")
        app.text_input[1].set_value("teacher-password")
        self.button(app, "Đăng nhập giáo viên").click().run()
        self.assertEqual(app.sidebar.selectbox(key="teacher_class_section").value, "Lớp của tôi")
        self.assertIn(app.selectbox(key="teacher_class_picker").value, (first, second))
        app.selectbox(key="teacher_class_picker").set_value(second).run()
        for section in ("Giao bài", "Tiến độ & giao ôn", "Lớp của tôi"):
            app.sidebar.selectbox(key="teacher_class_section").set_value(section).run()
            self.assertFalse(app.exception)
            self.assertEqual(app.selectbox(key="teacher_class_picker").value, second)
        self.assertFalse(any(item.label == "Báo cáo" for item in app.radio))

        publish_assignment(identity, first, "Bài lớp trước", ["P28"])
        archive_class(first, True)
        app.selectbox(key="teacher_class_picker").set_value(first).run()
        app.sidebar.selectbox(key="teacher_class_section").set_value("Giao bài").run()
        self.assertFalse(app.exception)
        self.assertTrue(any(item.label == "Sao chép bộ bài" for item in app.button))
        self.assertFalse(any(item.label == "Giao bài cho lớp" for item in app.button))
