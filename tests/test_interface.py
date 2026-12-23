from streamlit.testing.v1 import AppTest

from tests import test_acceptance
from practice.session_log import read_events


class InterfaceTest(test_acceptance.WorkflowTest):
    def test_preview_preserves_input_and_does_not_create_submission(self):
        app = AppTest.from_file(str(self.directory / "app.py")).run()

        def click(label):
            next(b for b in app.button if b.label == label).click().run()
            self.assertFalse(app.exception)

        app.text_input[0].set_value("2(x²-4)")
        click("Xem trước biểu thức")
        self.assertEqual(app.text_input[0].value, "2(x²-4)")
        self.assertEqual(app.session_state.attempts, 0)
        self.assertTrue(any("Chưa nộp" in caption.value for caption in app.caption))
        self.assertIn("x^{2}", app.latex[-1].value)
        self.assertEqual([event["event_type"] for event in read_events(app.session_state.session_id)], ["problem_started"])
        click("Kiểm tra")
        self.assertEqual(app.session_state.attempts, 1)
        self.assertEqual(app.session_state.feedback[0], "continue")

    def test_division_preview_keeps_quotient_and_remainder_separate(self):
        app = AppTest.from_file(str(self.directory / "app.py")).run()
        app.radio(key="module_choice").set_value("A").run()
        app.selectbox(key="skill_choice").set_value("A_DIV_POLY").run()
        button = lambda: next(b for b in app.button if b.label == "Xem trước biểu thức")
        app.text_input[0].set_value("x+2")
        button().click().run()
        self.assertTrue(any("phân cách" in item.value for item in app.warning))
        self.assertEqual(app.session_state.attempts, 0)
        app.text_input[0].set_value("x+2; 3")
        button().click().run()
        self.assertFalse(app.exception)
        self.assertIn("Thương", {item.value for item in app.caption})
        self.assertIn("Phần dư", {item.value for item in app.caption})
        self.assertEqual(app.session_state.attempts, 0)
