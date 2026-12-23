import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from guidance.repair_hints import SIGN_ERROR
from practice.class_reviews import class_error_review, class_review_results, publish_review
from practice.classrooms import (
    assignment_results, class_assignments, copy_assignment, create_class, create_teacher, join_class,
    open_task, publish_assignment, set_membership, student_assignments, teacher_classes, teacher_login,
)
from practice.session_log import record_event
from practice.student_accounts import authenticate, create_student


class ClassReviewsTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        env = patch.dict(os.environ, {"ALGEBRA_PRACTICE_DB": str(Path(folder.name) / "practice.db")})
        env.start()
        self.addCleanup(env.stop)
        create_teacher("gv01", "teacher-password")
        self.teacher = teacher_login("gv01", "teacher-password")
        self.class_id = create_class(self.teacher, "8A")
        self.source = publish_assignment(self.teacher, self.class_id, "Kiểm tra", ["A16", "A17"])
        invite = teacher_classes(self.teacher)[0]["join_code"]
        self.students = {}
        for name in ("hs01", "hs02", "hs03", "hs04"):
            create_student(name, "student-password")
            identity = authenticate(name, "student-password")
            self.students[name] = identity
            join_class(identity, invite)

    def write_steps(self, name, assignment, code, entries):
        student = self.students[name]
        run = open_task(student, assignment, code)
        common = {"student_revision": student[2], "assigned_task": (assignment, code)}
        head = record_event(student[1], run, code, "problem_started", 0, **common)
        attempt = 0
        for kind, status, error in entries:
            attempt += kind == "submission"
            head = record_event(student[1], run, code, kind, attempt, **common,
                                status=status, error_code=error, expected_event_id=head)
        return run, attempt, head

    def seed_errors(self):
        wrong = ("submission", "incorrect", SIGN_ERROR)
        self.write_steps("hs01", self.source, "A16", [wrong, wrong, ("submission", "continue", "")])
        self.write_steps("hs01", self.source, "A17", [wrong])
        self.write_steps("hs02", self.source, "A16", [wrong])
        self.write_steps("hs03", self.source, "A16", [wrong, ("submission", "complete", "")])
        student = self.students["hs04"]
        record_event(student[1], "personal", "A16", "submission", 1, status="incorrect",
                     error_code=SIGN_ERROR, student_revision=student[2])

    def test_group_traces_recipient_scope_and_transfer_outcomes(self):
        self.seed_errors()
        view = class_error_review(self.teacher, self.class_id, self.source)["minus_group"]
        self.assertEqual(len(view["evidence"]), 5)
        by_name = {row["username"]: row for row in view["students"]}
        self.assertEqual(set(by_name), {"hs01", "hs02", "hs03"})
        self.assertEqual(by_name["hs01"]["codes"], {"A16", "A17"})
        self.assertEqual(len(by_name["hs01"]["open_runs"]), 1)
        self.assertFalse(by_name["hs03"]["open_runs"])
        self.assertNotIn("A17", view["candidates"])
        code = view["suggested"]
        with self.assertRaises(ValueError):
            publish_review(self.teacher, self.class_id, self.source, "minus_group", ["hs04"], code, None)
        review_id = publish_review(self.teacher, self.class_id, self.source, "minus_group",
                                   ["hs01", "hs02", "hs03"], code, None)
        with self.assertRaises(ValueError):
            publish_review(self.teacher, self.class_id, self.source, "minus_group", ["hs01"], code, None)
        with self.assertRaises(PermissionError):
            open_task(self.students["hs04"], review_id, code)
        self.assertNotIn(review_id, {row["id"] for row in student_assignments(self.students["hs04"], self.class_id)})
        self.assertIn(review_id, {row["id"] for row in student_assignments(self.students["hs01"], self.class_id)})
        with self.assertRaises(ValueError):
            copy_assignment(self.teacher, review_id, create_class(self.teacher, "8B"), "Sao chép")
        self.write_steps("hs01", review_id, code, [("submission", "complete", "")])
        self.write_steps("hs02", review_id, code, [("hint_viewed", "Cố định", ""),
                                                  ("submission", "incorrect", SIGN_ERROR),
                                                  ("submission", "complete", "")])
        set_membership(self.teacher, self.class_id, "hs03", False)
        results = class_review_results(self.teacher, self.class_id, review_id)["rows"]
        self.assertEqual([row["before_hint"] for row in results], ["Có", "Không", "Chưa kiểm tra"])
        self.assertEqual([row["repeated"] for row in results], ["Chưa ghi nhận", "Có", "Chưa kiểm tra"])
        self.assertEqual({row["username"] for row in assignment_results(self.teacher, self.class_id, review_id)},
                         {"hs01", "hs02"})

        create_teacher("gv02", "teacher-password")
        other = teacher_login("gv02", "teacher-password")
        with self.assertRaises(PermissionError):
            class_error_review(other, self.class_id, self.source)
        with self.assertRaises(PermissionError):
            class_review_results(other, self.class_id, review_id)

    def test_second_pilot_and_teacher_ui_publish(self):
        source = publish_assignment(self.teacher, self.class_id, "Hiệu hai bình phương", ["B01"])
        self.write_steps("hs01", source, "B01", [("submission", "incorrect", "B_DSQ_01")])
        self.write_steps("hs02", source, "B01", [
            ("submission", "incorrect", "B_DSQ_01"), ("submission", "complete", ""),
        ])
        app = AppTest.from_file(Path(__file__).resolve().parents[1] / "app.py", default_timeout=20).run()
        app.sidebar.selectbox(key="workspace_role").set_value("Giáo viên").run()
        app.text_input[0].set_value("gv01")
        app.text_input[1].set_value("teacher-password")
        next(item for item in app.button if item.label == "Đăng nhập giáo viên").click().run()
        app.sidebar.selectbox(key="teacher_class_section").set_value("Tiến độ & giao ôn").run()
        next(item for item in app.selectbox if item.label == "Bài giao cần xem").set_value(source).run()
        self.assertFalse(app.exception)
        next(item for item in app.checkbox if item.label == "Xem các bước sai").check().run()
        self.assertTrue(any("Dòng đã nộp" in table.value.columns for table in app.dataframe))
        learners = next(item for item in app.multiselect if item.label == "Học sinh nhận bài ôn")
        self.assertEqual(learners.value, ["hs01"])
        next(item for item in app.button if item.label == "Giao bài ôn cho nhóm đã chọn").click().run()
        review = next(item for item in class_assignments(self.teacher, self.class_id) if item["review_tag"])
        self.assertEqual(review["review_tag"], "conjugate_signs")
        next(item for item in app.selectbox if item.label == "Bài giao cần xem").set_value(review["id"]).run()
        self.assertFalse(app.exception)
        self.assertTrue(any("Gặp lại lỗi đang ôn" in table.value.columns for table in app.dataframe))
        self.assertEqual(class_review_results(self.teacher, self.class_id, review["id"])["rows"][0]["username"], "hs01")
