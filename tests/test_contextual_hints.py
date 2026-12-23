"""Kiểm tra gợi ý theo cấu trúc và luồng mở gợi ý."""

from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from tests import test_acceptance
from guidance.contextual_hints import contextual_hints
from algebra.step_checker import parse_step


class ContextualHintTest(test_acceptance.WorkflowTest):
    def test_stage_changes(self):
        cases = (
            ("B09", "6x^2+9x", "", "gcf_start"),
            ("B09", "x(6x+9)", "continue", "gcf_continue"),
            ("B09", "x(6x+9)", "incorrect", "gcf_repair"),
            ("B12", "x^3+2x^2+3x+6", "", "group_start"),
            ("B12", "(x^3+2x^2)+(3x+6)", "continue", "group_factor_each"),
            ("B12", "x^2(x+2)+3(x+2)", "continue", "group_continue"),
            ("B12", "3(x+2)+x^2(x+2)", "continue", "group_continue"),
            ("B12", "3(x+2)+x^2(x+2)", "incorrect", "group_repair"),
        )
        for code, source, status, expected in cases:
            with self.subTest(source=source, status=status):
                stage, hints = contextual_hints(code, parse_step(source), status)
                self.assertEqual(stage, expected)
                self.assertEqual(len(hints), 3)
                self.assertTrue(all(set(pair) == {"A", "B"} for pair in hints))

    def test_grouping_in_student_view(self):
        app = AppTest.from_file(str(self.directory / "app.py")).run()
        app.selectbox(key="skill_choice").set_value("B_GROUP").run()
        self.assertFalse(app.exception)

        def click(label):
            next(button for button in app.button if button.label == label).click().run()
            self.assertFalse(app.exception)

        def submit(value):
            app.text_input[0].set_value(value)
            click("Kiểm tra")

        click("Gợi ý cố định")
        self.assertIn("chia bốn hạng tử", app.info[0].value)
        submit("x^2(x+2)+3(x+2)")
        with patch.dict("os.environ", {"OPENAI_API_KEY": "fake", "OPENAI_HINT_MODEL": "test"}):
            with patch("guidance.ai_hints.request_choice", return_value="B") as call:
                click("Gợi ý AI")
                self.assertEqual(call.call_args.args[1]["stage"], "group_continue")
                self.assertEqual(call.call_args.args[1]["previous"], "x^2(x+2)+3(x+2)")
        self.assertIn("tìm phần giống nhau", app.info[0].value)
        submit("(x+2)(x^2-3)")
        click("Gợi ý cố định")
        self.assertIn("Khai triển dòng vừa nộp", app.info[0].value)
        submit("(x+2)(x^2+3)")
        self.assertTrue(app.session_state.complete)
