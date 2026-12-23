import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from guidance.repair_hints import SAME_SIGN_ERROR, SIGN_ERROR
from practice.practice_summary import load_summary
from practice.review import review_cards
from practice.session_log import read_events, record_event


class ReviewTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        env = patch.dict(os.environ, {"ALGEBRA_PRACTICE_DB": str(Path(directory.name) / "review.db")})
        env.start()
        self.addCleanup(env.stop)

    def cards(self, session):
        return review_cards(load_summary(session), read_events(session))

    def test_repair_review_and_resume_from_student_panel(self):
        root = Path(__file__).resolve().parents[1]
        app = AppTest.from_file(str(root / "app.py")).run()

        def click(label, key=None):
            next(button for button in app.button
                 if button.label == label and (key is None or button.key == key)).click().run()
            self.assertFalse(app.exception)

        def submit(expression):
            app.text_input[0].set_value(expression)
            click("Kiểm tra")

        app.sidebar.selectbox(key="quick_problem").set_value("A16").run()
        click("Mở bài theo mã")
        session = app.session_state.session_id
        source = app.session_state.run_id
        submit("5x^2-2x^2-3x+4x-8")
        self.assertFalse(self.cards(session)[0]["repaired"])
        submit("3x^2+7x-8")
        self.assertTrue(self.cards(session)[0]["repaired"])
        app.sidebar.selectbox(key="quick_problem").set_value("B01").run()
        click("Mở bài theo mã")
        click("Mở bài ôn theo lỗi", "review_practice_minus_group")
        pending = app.session_state.run_id
        self.assertEqual(app.session_state.followup_parent_id, source)
        self.assertEqual(app.text_input[0].value, "")
        self.assertEqual(self.cards(session)[0]["pending"], pending)
        app.sidebar.selectbox(key="quick_problem").set_value("B01").run()
        click("Mở bài theo mã")
        click("Tiếp tục bài ôn", "review_resume_minus_group")
        self.assertEqual(app.session_state.run_id, pending)
        submit("x^2+9x-5")
        self.assertEqual(self.cards(session)[0]["practice_status"], "Đã hoàn thành mà chưa dùng gợi ý")
        self.assertEqual(self.cards("other-session"), [])

    def test_groups_codes_counts_episodes_and_reopens_after_recurrence(self):
        def log(run, code, event, attempt=0, **details):
            record_event("student", run, code, event, attempt, **details)

        log("source", "B01", "problem_started")
        log("source", "B01", "submission", 1, status="incorrect", error_code="B_DSQ_01")
        log("source", "B01", "submission", 2, status="incorrect", error_code=SAME_SIGN_ERROR)
        log("source", "B01", "submission", 3, status="complete", repair=(1, 0))
        self.assertEqual(self.cards("student")[0]["count"], 1)
        log("child", "B02", "problem_started", followup_parent_id="source",
            followup_selection=("B_DSQ_01", "Chọn dấu", True))
        log("child", "B02", "hint_viewed", hint_level=1)
        log("child", "B02", "submission", 1, status="complete")
        self.assertEqual(self.cards("student")[0]["practice_status"], "Đã hoàn thành sau khi dùng gợi ý")
        log("new", "B03", "problem_started")
        log("new", "B03", "submission", 1, status="incorrect", error_code=SAME_SIGN_ERROR)
        card, = self.cards("student")
        self.assertTrue(card["recurred"])
        self.assertFalse(card["repaired"])
        self.assertEqual(card["practice_status"], "Chưa làm bài tương tự")

    def test_old_unlabelled_link_is_not_counted_as_targeted_completion(self):
        record_event("student", "source", "A16", "problem_started", 0)
        record_event("student", "source", "A16", "submission", 1, status="incorrect", error_code=SIGN_ERROR)
        record_event("student", "source", "A16", "submission", 2, status="complete", repair=(1, 0))
        record_event("student", "child", "A17", "problem_started", 0, followup_parent_id="source")
        record_event("student", "child", "A17", "submission", 1, status="complete")
        self.assertEqual(self.cards("student")[0]["practice_status"], "Chưa làm bài tương tự")
