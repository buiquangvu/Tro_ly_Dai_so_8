import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import URLError

from streamlit.testing.v1 import AppTest

from practice.session_log import read_events


class ClassroomReadinessTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        env = patch.dict(os.environ, {
            "ALGEBRA_PRACTICE_DB": str(Path(directory.name) / "practice.db"),
            "OPENAI_API_KEY": "test-key", "OPENAI_HINT_MODEL": "test-model",
        })
        env.start()
        self.addCleanup(env.stop)
        self.path = Path(__file__).resolve().parents[1] / "app.py"

    def click(self, app, label):
        next(button for button in app.button if button.label == label).click().run()
        self.assertFalse(app.exception)

    def test_fallback_and_resume_from_main_panel_in_new_session(self):
        app = AppTest.from_file(self.path, default_timeout=20).run()
        app.text_input[0].set_value("2(x-2)^2")
        self.click(app, "Kiểm tra")
        session = app.session_state.session_id
        run = app.session_state.run_id

        with patch("guidance.ai_hints.request_choice", side_effect=URLError("offline-test")) as request:
            self.click(app, "Gợi ý AI")
            request.assert_called_once()
        self.assertTrue(any("Dự phòng" in hint.value for hint in app.info))
        self.assertTrue(any("AI chưa trả được" in caption.value for caption in app.caption))

        fresh = AppTest.from_file(self.path, default_timeout=20).run()
        fresh.sidebar.text_input[0].set_value(session)
        self.click(fresh, "Nạp lịch sử")
        self.click(fresh, "Tiếp tục bài đã lưu · B04")
        self.assertEqual(fresh.session_state.run_id, run)
        self.assertEqual(fresh.text_input[0].value, "2(x-2)^2")
        self.assertTrue(any("Dự phòng" in hint.value for hint in fresh.info))
        fresh.text_input[0].set_value("2(x-2)(x+2)")
        self.click(fresh, "Kiểm tra")

        events = read_events(session, run_id=run)
        self.assertEqual(sum(event["event_type"] == "problem_started" for event in events), 1)
        self.assertEqual([event["status"] for event in events if event["event_type"] == "hint_viewed"],
                         ["Dự phòng"])
        self.assertTrue(any(event["event_type"] == "completed" for event in events))
        self.assertFalse(any(button.key == "resume_latest_practice" for button in fresh.button))
