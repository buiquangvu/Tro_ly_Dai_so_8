import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from practice.class_reviews import publish_review
from practice.classrooms import (
    create_class, create_teacher, join_class, open_task, publish_assignment, teacher_classes, teacher_login,
)
from practice.feedback_reviews import feedback_cases, save_feedback_review
from practice.fraction_hints import AI, FALLBACK, FIXED, approved_hint, publish_hint, withdraw_hint
from practice.session_log import record_event
from practice.student_accounts import authenticate, create_student
from reports.fraction_hint_comparison import fraction_hint_comparison

ERROR_CODE = "F_COMMON_UNSCALED_NUMERATOR"
TIP = "Em hãy tính riêng nhân tử phụ cho từng mẫu, sau đó kiểm tra tử tương ứng."
APP = Path(__file__).resolve().parents[1] / "app.py"


class FractionHintsTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        env = patch.dict(os.environ, {
            "ALGEBRA_PRACTICE_DB": str(Path(directory.name) / "practice.db"),
            "OPENAI_API_KEY": "mock-key", "OPENAI_HINT_MODEL": "mock-model",
        })
        env.start()
        self.addCleanup(env.stop)
        create_teacher("gv01", "teacher-password")
        self.teacher = teacher_login("gv01", "teacher-password")
        self.class_id = create_class(self.teacher, "8A")
        self.invite = teacher_classes(self.teacher)[0]["join_code"]
        self.assignment = publish_assignment(self.teacher, self.class_id, "Ôn phép trừ", ["P20"])
        self.student = self.add_student("hs01")

    def add_student(self, username):
        create_student(username, "student-password")
        identity = authenticate(username, "student-password")
        join_class(identity, self.invite)
        return identity

    def login(self, username):
        app = AppTest.from_file(APP, default_timeout=20).run()
        self.perform(app, "Đăng nhập học sinh")
        self.perform(app, "Đăng nhập", {"Tên đăng nhập học sinh": username, "Mật khẩu học sinh": "student-password"})
        app.sidebar.radio[0].set_value("Bài được giao").run()
        self.perform(app, "Mở bài được giao")
        return app

    def perform(self, app, label, fields=None):
        for name, value in (fields or {}).items():
            next(item for item in app.text_input if item.label == name).set_value(value)
        next(item for item in app.button if item.label == label).click().run()
        self.assertFalse(app.exception)

    def make_error(self, app):
        self.perform(app, "Kiểm tra điều kiện", {"Các giá trị x cần loại": "-1, 1"})
        self.perform(app, "Kiểm tra quy đồng", {
            "Mẫu chung": "x^2-1", "Tử thứ nhất sau quy đồng": "x", "Tử thứ hai sau quy đồng": "x+2",
        })

    def test_review_approval_comparison_and_linked_review(self):
        app = self.login("hs01")
        self.make_error(app)
        row = feedback_cases(self.teacher, self.class_id, self.assignment)[0]
        self.assertEqual(row["error_code"], ERROR_CODE)
        event = row["event_id"]
        save_feedback_review(self.teacher, self.class_id, self.assignment, event, "misdiagnosed", diagnosis="Kiểm tra lại ca này.", hint=TIP)
        with self.assertRaises(ValueError):
            publish_hint(self.teacher, self.class_id, self.assignment, event, 1)
        save_feedback_review(self.teacher, self.class_id, self.assignment, event, "incomplete", hint=TIP, revision=1)
        with self.assertRaises(ValueError):
            publish_hint(self.teacher, self.class_id, self.assignment, event, 1)
        publish_hint(self.teacher, self.class_id, self.assignment, event, 2)
        self.assertEqual(approved_hint(self.student, self.assignment, "P20", ERROR_CODE), TIP)
        other_class = create_class(self.teacher, "8B")
        invite = next(row["join_code"] for row in teacher_classes(self.teacher) if row["id"] == other_class)
        join_class(self.student, invite)
        other_assignment = publish_assignment(self.teacher, other_class, "Bài khác lớp", ["P20"])
        self.assertIsNone(approved_hint(self.student, other_assignment, "P20", ERROR_CODE))
        app.run()
        with patch("guidance.ai_hints.request_choice", return_value="B") as request:
            self.perform(app, "Gợi ý AI phân thức")
        context = request.call_args.args[1]
        self.assertEqual(set(context), {"problem", "skill", "stage", "error_code", "attempt"})
        self.assertTrue(any(item.value == TIP for item in app.info))
        self.perform(app, "Kiểm tra quy đồng", {
            "Tử thứ nhất sau quy đồng": "x(x+1)", "Tử thứ hai sau quy đồng": "(x+2)(x-1)",
        })

        self.perform(app, "Kiểm tra phép tính", {"Tử của bước tiếp theo": "2x^2+2x-2"})
        self.perform(app, "Kiểm tra phép tính", {"Tử của bước tiếp theo": "2"})
        from practice.classrooms import assignment_results
        row = assignment_results(self.teacher, self.class_id, self.assignment)[0]
        self.assertEqual((row["repaired_alone"], row["repaired_after_hint"]), (1, 1))

        review = publish_review(self.teacher, self.class_id, self.assignment, "fraction_common", ["hs01"], "P19", 1)
        run = open_task(self.student, review, "P19")
        record_event(self.student[1], run, "P19", "submission", 1, status="complete",
                     student_revision=self.student[2], assigned_task=(review, "P19"), fraction_state={})

        self.add_student("hs02")
        fixed_app = self.login("hs02")
        self.make_error(fixed_app)
        self.perform(fixed_app, "Mở gợi ý phân thức")

        self.add_student("hs03")
        fallback_app = self.login("hs03")
        self.make_error(fallback_app)
        with patch("guidance.ai_hints.request_choice", return_value="Lời giải ngoài danh sách"):
            self.perform(fallback_app, "Gợi ý AI phân thức")
        self.assertFalse(any(item.value == "Lời giải ngoài danh sách" for item in fallback_app.info))

        result = {row["source"]: row for row in fraction_hint_comparison(self.teacher, self.class_id, self.assignment)}
        self.assertEqual([result[key]["episodes"] for key in (AI, FIXED, FALLBACK)], [1, 1, 1])
        self.assertEqual(result[AI]["repaired"], 1)
        self.assertEqual(result[AI]["review_completed"], 1)
        self.assertEqual(result[FIXED]["checked"], 0)
        withdraw_hint(self.teacher, self.class_id, ERROR_CODE, event, TIP)
        self.assertIsNone(approved_hint(self.student, self.assignment, "P20", ERROR_CODE))
