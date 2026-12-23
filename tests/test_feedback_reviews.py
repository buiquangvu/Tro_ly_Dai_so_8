import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from algebra.step_checker import parse_step
from guidance.repair_hints import SIGN_ERROR, matches_minus_group_error
from practice.classrooms import create_class, create_teacher, join_class, open_task, publish_assignment, teacher_classes, teacher_login
from practice.feedback_reviews import EXPORT_LABELS, feedback_cases, save_feedback_review
from practice.practice_summary import summary_csv
from practice.session_log import read_events, record_event
from practice.student_accounts import authenticate, create_student


class FeedbackReviewsTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        env = patch.dict(os.environ, {"ALGEBRA_PRACTICE_DB": str(Path(directory.name) / "practice.db")})
        env.start()
        self.addCleanup(env.stop)
        create_teacher("gv01", "teacher-password")
        self.teacher = teacher_login("gv01", "teacher-password")
        self.class_id = create_class(self.teacher, "8A")
        self.task = publish_assignment(self.teacher, self.class_id, "Bỏ ngoặc", ["A17"])
        create_student("hs01", "student-password")
        self.student = authenticate("hs01", "student-password")
        join_class(self.student, teacher_classes(self.teacher)[0]["join_code"])
        self.run = open_task(self.student, self.task, "A17")
        self.latest = self.write("problem_started", 0)
        self.write("hint_viewed", 0, status="Cố định", hint_level=1, display_text="Gợi ý trước khi làm")
        self.event_id = self.write(
            "submission", 1, status="incorrect", submitted_step="x^2+x-5",
            previous_step="3x^2-(2x^2-(4x-7))+5x+2",
            error_code=SIGN_ERROR, display_text="Em hãy kiểm tra lại dấu.",
        )
        self.hint_event = self.write(
            "hint_viewed", 1, status="Cố định", hint_level=1, display_text="Xét dấu ở ngoặc trong."
        )

    def write(self, event, attempt, **values):
        self.latest = record_event(
            self.student[1], self.run, "A17", event, attempt, student_revision=self.student[2],
            assigned_task=(self.task, "A17"), expected_event_id=getattr(self, "latest", None), **values,
        )
        return self.latest

    def cases(self):
        return feedback_cases(self.teacher, self.class_id, self.task)

    def test_notes_scope_revision_and_export(self):
        original = read_events(self.student[1], run_id=self.run)
        case, = self.cases()
        self.assertIn("Xét dấu ở ngoặc trong.", case["hint_text"])
        self.assertNotIn("Gợi ý trước khi làm", case["hint_text"])
        self.assertEqual(case["feedback"], "Em hãy kiểm tra lại dấu.")
        with self.assertRaises(PermissionError):
            save_feedback_review(self.teacher, self.class_id, self.task, self.hint_event, "correct")
        create_teacher("gv02", "teacher-password")
        other = teacher_login("gv02", "teacher-password")
        with self.assertRaises(PermissionError):
            save_feedback_review(other, self.class_id, self.task, self.event_id, "correct")
        another_task = publish_assignment(self.teacher, self.class_id, "Bài khác", ["A17"])
        with self.assertRaises(PermissionError):
            save_feedback_review(self.teacher, self.class_id, another_task, self.event_id, "correct")

        save_feedback_review(self.teacher, self.class_id, self.task, self.event_id, "incomplete",
                             diagnosis="Xét dấu trừ ở ngoặc trong.", hint="Kiểm tra hạng tử bậc nhất")
        case, = self.cases()
        self.assertEqual((case["stage"], case["revision"]), ("Cần xử lý", 1))
        with self.assertRaises(ValueError):
            save_feedback_review(self.teacher, self.class_id, self.task, self.event_id, "correct")
        save_feedback_review(self.teacher, self.class_id, self.task, self.event_id, "incomplete",
                             note="Đã kiểm tra lại", resolved=True, revision=1)
        case, = self.cases()
        self.assertEqual((case["stage"], case["revision"]), ("Đã xử lý", 2))
        csv = summary_csv([case], EXPORT_LABELS).decode("utf-8-sig")
        self.assertIn("Đã kiểm tra lại", csv)
        self.assertNotIn("hs01", csv)
        self.assertEqual(read_events(self.student[1], run_id=self.run), original)

    def test_teacher_screen_can_review_step(self):
        app = AppTest.from_file(Path(__file__).resolve().parents[1] / "app.py", default_timeout=20).run()
        app.sidebar.selectbox(key="workspace_role").set_value("Giáo viên").run()
        app.text_input[0].set_value("gv01")
        app.text_input[1].set_value("teacher-password")
        next(item for item in app.button if item.label == "Đăng nhập giáo viên").click().run()
        app.sidebar.selectbox(key="teacher_class_section").set_value("Tiến độ & giao ôn").run()
        next(item for item in app.checkbox if item.label == "Mở danh sách bước giải để rà soát").check().run()
        next(item for item in app.selectbox if item.label == "Đánh giá phản hồi").set_value("misdiagnosed")
        next(item for item in app.text_area if item.label == "Nhận xét").set_value("Cần thêm ví dụ ngoặc lồng.")
        next(item for item in app.button if item.label == "Lưu rà soát phản hồi").click().run()
        self.assertFalse(app.exception)
        self.assertEqual(self.cases()[0]["verdict_label"], "Nhận nhầm lỗi")

    def test_nested_minus_example_from_a17(self):
        original = parse_step("3x^2-(2x^2-(4x-7))+5x+2")
        self.assertTrue(matches_minus_group_error(original, parse_step("x^2+x-5")))
        self.assertTrue(matches_minus_group_error(original, parse_step("x^2+9x+9")))
        self.assertFalse(matches_minus_group_error(original, parse_step("x^2+9x-5")))
        self.assertFalse(matches_minus_group_error(original, parse_step("x^2+8x-5")))
