import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from experiments import LEGACY_ENGINE_REVISION
from experiments.trials import (
    class_rounds, create_round, engine_matches, join_round, list_rounds, load_participant,
    participant_states, prepare_round, publish_round, save_progress,
)
from practice.classrooms import (
    archive_class, create_class, create_teacher, join_class, set_membership, teacher_classes,
    teacher_login, transfer_class,
)
from practice.student_accounts import authenticate, create_student

APP = Path(__file__).resolve().parents[1] / "app.py"


class TrialAccessTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        env = patch.dict(os.environ, {"ALGEBRA_PRACTICE_DB": str(Path(folder.name) / "trials.sqlite3")})
        env.start()
        self.addCleanup(env.stop)
        for name in ("gv-74", "gv-khac"):
            create_teacher(name, "teacher-password")
        self.teacher = teacher_login("gv-74", "teacher-password")
        self.other_teacher = teacher_login("gv-khac", "teacher-password")
        self.class_id = create_class(self.teacher, "8A")
        self.other_class = create_class(self.other_teacher, "8B")
        for name in ("hs-74", "hs-khac", "hs-cung-lop"):
            create_student(name, "student-password")
        self.student = authenticate("hs-74", "student-password")
        self.outsider = authenticate("hs-khac", "student-password")
        self.peer = authenticate("hs-cung-lop", "student-password")
        invite = teacher_classes(self.teacher)[0]["join_code"]
        join_class(self.student, invite)
        join_class(self.peer, invite)

    def publish(self):
        return publish_round(
            *prepare_round("Đợt lớp 8A", ["A_DIST"]), teacher=self.teacher, class_id=self.class_id,
        )

    def test_scope_resume_and_revocation(self):
        code = self.publish()
        self.assertEqual([row[0] for row in class_rounds(self.teacher, self.class_id)], [code])
        self.assertEqual(class_rounds(self.other_teacher, self.other_class), [])
        with self.assertRaises(PermissionError):
            class_rounds(self.other_teacher, self.class_id)
        with self.assertRaises(PermissionError):
            publish_round(*prepare_round("Bộ khác", ["A_DIST"]), teacher=self.other_teacher, class_id=self.class_id)
        self.assertIsNone(join_round(code))
        self.assertIsNone(join_round(code, self.outsider))
        token = join_round(code, self.student)
        self.assertIsNotNone(token)
        self.assertEqual(join_round(code, self.student), token)
        self.assertEqual(len(participant_states(code)), 1)
        self.assertIsNone(load_participant(token))
        self.assertIsNone(load_participant(token, self.peer))
        revision, state, _, manifest = load_participant(token, self.student)
        self.assertNotEqual(manifest["engine"], LEGACY_ENGINE_REVISION)
        self.assertFalse(save_progress(token, revision, state, identity=self.peer))
        self.assertTrue(save_progress(token, revision, state, identity=self.student))
        set_membership(self.teacher, self.class_id, self.student[0], False)
        self.assertIsNone(load_participant(token, self.student))
        self.assertFalse(save_progress(token, revision + 1, state, identity=self.student))
        transfer_class(self.class_id, self.other_teacher[0])
        with self.assertRaises(PermissionError):
            class_rounds(self.teacher, self.class_id)
        self.assertEqual(class_rounds(self.other_teacher, self.class_id)[0][0], code)
        archive_class(self.class_id, True)
        self.assertIsNone(join_round(code, self.peer))
        self.assertEqual(class_rounds(self.other_teacher, self.class_id)[0][0], code)

    def test_unscoped_and_legacy_rounds(self):
        code = create_round("Đợt mở bằng mã", ["A_DIST"])
        self.assertTrue(engine_matches({"engine": LEGACY_ENGINE_REVISION}))
        self.assertEqual(list_rounds()[0][0], code)
        self.assertEqual(class_rounds(self.teacher, self.class_id), [])
        token = join_round(code)
        self.assertIsNotNone(load_participant(token))

    def test_teacher_scoped_report_and_student_join_from_app(self):
        code = self.publish()
        app = AppTest.from_file(APP, default_timeout=30).run()

        def fill(label, value):
            next(field for field in app.text_input if field.label == label).set_value(value)

        def click(label):
            next(button for button in app.button if button.label == label).click().run()
            self.assertFalse(app.exception)

        app.sidebar.selectbox(key="workspace_role").set_value("Giáo viên").run()
        fill("Tên đăng nhập giáo viên", self.teacher[0])
        fill("Mật khẩu tài khoản giáo viên", "teacher-password")
        click("Đăng nhập giáo viên")
        app.sidebar.selectbox(key="teacher_class_section").set_value("Đợt thử nghiệm").run()
        report = next(field for field in app.selectbox if field.label == "Đợt đang xem")
        self.assertEqual(report.value, code)

        app.sidebar.selectbox(key="workspace_role").set_value("Học sinh").run()
        click("Đăng nhập học sinh")
        fill("Tên đăng nhập học sinh", self.student[0])
        fill("Mật khẩu học sinh", "student-password")
        click("Đăng nhập")
        app.sidebar.radio(key="student_mode").set_value("Thử nghiệm").run()
        fill("Mã đợt", code)
        click("Vào đợt")
        self.assertTrue(any(item.value == "Đợt lớp 8A" for item in app.subheader))
