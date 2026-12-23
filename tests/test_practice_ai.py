"""Kiểm tra hai cách mở gợi ý trong luyện tập thường."""

from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from tests import test_acceptance
from practice.session_log import read_events


class PracticeAiTest(test_acceptance.WorkflowTest):
    def test_mixed_hints_and_fallback(self):
        app = AppTest.from_file(str(self.directory / "app.py")).run()
        self.assertFalse(app.exception)

        def click(label):
            next(button for button in app.button if button.label == label).click().run()
            self.assertFalse(app.exception)

        def submit(source):
            app.text_input[0].set_value(source)
            click("Kiểm tra")

        submit("2(x-2)^2")
        with patch.dict("os.environ", {"OPENAI_API_KEY": "fake", "OPENAI_HINT_MODEL": "test"}):
            with patch("guidance.ai_hints.request_choice", return_value="B") as request:
                click("Gợi ý cố định")
                request.assert_not_called()
                click("Gợi ý AI")
                request.assert_called_once()
                context = request.call_args.args[1]
                self.assertEqual(set(context), {"problem", "previous", "submitted", "error", "level"})
                self.assertEqual(context["level"], 2)
        with patch("app.configured_model", return_value=""):
            click("Gợi ý AI")

        sources = ["Cố định", "AI", "Dự phòng"]
        self.assertEqual([item.value.split(" · ")[1] for item in app.info], sources)
        self.assertTrue(all(button.disabled for button in app.button if button.label.startswith("Gợi ý")))
        state = app.session_state
        hints = [
            row for row in read_events(state.session_id, state.run_id)
            if row["event_type"] == "hint_viewed"
        ]
        self.assertEqual([(row["hint_level"], row["status"]) for row in hints], list(enumerate(sources, 1)))
        submit("2(x-2)(x+2)")
        self.assertFalse(app.info)
        click("Làm bài độc lập")
        self.assertFalse(any(button.label.startswith("Gợi ý") for button in app.button))

        teacher = AppTest.from_string("from ui.teacher import show_teacher\nshow_teacher()").run()
        teacher.radio[0].set_value("Diễn biến tự sửa").run()
        self.assertFalse(teacher.exception)
        self.assertTrue(set(sources).issubset(set(teacher.dataframe[0].value["Nguồn gợi ý"])))

    def test_visible_from_start_and_after_unmatched_steps(self):
        app = AppTest.from_file(str(self.directory / "app.py")).run()
        self.assertFalse(app.exception)

        def click(label):
            next(button for button in app.button if button.label == label).click().run()
            self.assertFalse(app.exception)

        def submit(source):
            app.text_input[0].set_value(source)
            click("Kiểm tra")

        self.assertTrue({"Gợi ý cố định", "Gợi ý AI"}.issubset({b.label for b in app.button}))
        with patch.dict("os.environ", {"OPENAI_API_KEY": "fake", "OPENAI_HINT_MODEL": "test"}):
            with patch("guidance.ai_hints.request_choice", return_value="B") as request:
                click("Gợi ý AI")
                self.assertEqual(request.call_args.args[1]["submitted"], "")
        self.assertIn("AI", app.info[0].value)
        self.assertEqual(app.session_state.repair_hint_level, 0)

        submit("2x^2-7")
        self.assertFalse(app.session_state.error_code)
        click("Gợi ý cố định")
        self.assertIn("Cố định", app.info[0].value)

        submit("2(x^2-4)")
        self.assertEqual(app.session_state.last_repair_result, 1)
        self.assertTrue(any(b.label == "Gợi ý AI" for b in app.button))
        submit("2(x-2")
        with patch.dict("os.environ", {"OPENAI_API_KEY": "fake", "OPENAI_HINT_MODEL": "test"}):
            with patch("guidance.ai_hints.request_choice", return_value="B") as request:
                click("Gợi ý AI")
                self.assertEqual(request.call_args.args[1]["submitted"], "")
