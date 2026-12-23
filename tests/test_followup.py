import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from practice.followup import FALLBACK_REASON, SKILL_REASON, similar_practice
from guidance.repair_hints import SIGN_ERROR
from practice.practice_summary import load_summary
from practice.session_log import read_events, record_event
from reports.followup_summary import followup_rows


class FollowupTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        env = patch.dict(os.environ, {"ALGEBRA_PRACTICE_DB": str(Path(directory.name) / "practice.db")})
        env.start()
        self.addCleanup(env.stop)
        self.root = Path(__file__).resolve().parents[1]
        self.app = AppTest.from_file(str(self.root / "app.py")).run()

    def click(self, label):
        next(button for button in self.app.button if button.label == label).click().run()
        self.assertFalse(self.app.exception)

    def submit(self, value):
        self.app.text_input[0].set_value(value)
        self.click("Kiểm tra")

    def open(self, code):
        self.app.sidebar.selectbox(key="quick_problem").set_value(code).run()
        self.click("Mở bài theo mã")

    def report(self):
        session = self.app.session_state.session_id
        return followup_rows(
            read_events(session),
            {(session, row["run_id"]) for row in load_summary(session)},
        )[0]

    def test_minus_group_ai_choice_and_first_step_before_hint(self):
        self.open("A16")
        self.submit("5x^2-2x^2-3x+4x-8")
        self.assertEqual(self.app.session_state.error_code, "A_COLLECT_MINUS_GROUP")
        with patch.dict(os.environ, {"OPENAI_API_KEY": "test-key", "OPENAI_HINT_MODEL": "test-model"}):
            with patch("guidance.ai_hints.request_choice", return_value="B") as request:
                self.click("Gợi ý AI")
                self.assertEqual(request.call_args.args[1]["stage"], "minus_group")
        self.click("Tự sửa")
        self.assertEqual(self.app.text_input[0].value, "5x^2-2x^2-3x+4x-8")
        self.submit("5x^2-2x^2+3x+4x-8")
        self.assertFalse(self.app.session_state.complete)
        self.submit("3x^2+7x-8")
        self.click("Luyện bài tương tự")
        self.assertEqual(self.app.text_input[0].value, "")
        self.assertEqual(self.app.selectbox(key="difficulty_choice").value, "Nâng cao")
        self.submit("x^2+9x-5")
        self.assertEqual(self.report()["before_hint"], "Có")
        self.assertEqual(self.report()["focus_error_code"], SIGN_ERROR)
        self.assertEqual(self.report()["selection_kind"], "Theo lỗi")
        self.assertIn("đổi dấu", self.report()["selection_reason"])
        self.assertIn("1 lần nộp lại (AI)", self.report()["repairs"])
        teacher = AppTest.from_string("from ui.teacher import show_teacher\nshow_teacher()").run()
        teacher.radio[0].set_value("Luyện bài tương tự").run()
        self.assertFalse(teacher.exception)
        self.assertEqual(teacher.dataframe[0].value["Lần đầu đúng trước gợi ý"].tolist(), ["Có"])

    def test_square_resume_and_hint_before_first_check(self):
        self.open("B01")
        self.submit("(x+3)(x+3)")
        self.assertEqual(self.app.session_state.error_code, "B_DSQ_POSITIVE_SQUARE")
        self.click("Gợi ý cố định")
        self.submit("(x-3)(x+3)")
        self.click("Luyện bài tương tự")
        followup = self.app.session_state.run_id
        self.open("B03")
        self.app.sidebar.selectbox(key="pending_practice").set_value(followup).run()
        self.click("Tiếp tục lượt đã lưu")
        self.assertTrue(self.app.session_state.followup_parent_id)
        self.assertIn("hai nhân tử", self.app.session_state.followup_reason)
        self.click("Gợi ý cố định")
        self.submit("(x-4)(x+4)")
        self.assertEqual(self.report()["before_hint"], "Không")
        self.assertEqual(self.report()["finished"], "Có")
        self.assertIn("Cố định", self.report()["first_hint"])


class FollowupSelectionTest(unittest.TestCase):
    def test_selection_prefers_tag_before_level_and_unused_at_same_level(self):
        suggestion = similar_practice([], "A15", SIGN_ERROR)
        self.assertEqual(suggestion.problem_id, "A59")
        self.assertTrue(suggestion.matched_error)
        used = [{"problem_id": "A17", "submissions": 1}]
        self.assertEqual(similar_practice(used, "A16", SIGN_ERROR).problem_id, "A60")
        self.assertEqual(similar_practice([], "A15").reason, SKILL_REASON)

    def test_fallback_when_only_tagged_problem_is_current(self):
        with patch("practice.followup.EXERCISE_TAGS", {"minus_group": {"A16"}}):
            suggestion = similar_practice([], "A16", SIGN_ERROR)
        self.assertEqual(suggestion.problem_id, "A17")
        self.assertFalse(suggestion.matched_error)
        self.assertEqual(suggestion.reason, FALLBACK_REASON)

    def test_negative_square_routes_to_conjugates(self):
        suggestion = similar_practice([], "B01", "B_DSQ_01")
        self.assertEqual(suggestion.problem_id, "B02")
        self.assertTrue(suggestion.matched_error)

    def test_legacy_link_has_no_fabricated_reason(self):
        with tempfile.TemporaryDirectory() as directory:
            with patch.dict(os.environ, {"ALGEBRA_PRACTICE_DB": str(Path(directory) / "old.db")}):
                record_event("session", "old", "A16", "problem_started", 0)
                record_event("session", "similar", "A17", "problem_started", 0, followup_parent_id="old")
                row = followup_rows(read_events("session"), {("session", "similar")})[0]
        self.assertEqual(row["selection_kind"], "Lượt cũ")
        self.assertEqual(row["focus_error_code"], "")
