"""Kiểm thử phép chia ở luồng luyện, thử nghiệm và rà soát của giáo viên."""

from tests import test_acceptance
from algebra.polynomial_division import check_division
from streamlit.testing.v1 import AppTest
from experiments.trials import create_round, list_rounds, trial_event_rows


class DivisionTest(test_acceptance.WorkflowTest):
    def test_check_division(self):
        dividend, divisor = "x^3-7*x+11", "x-2"
        self.assertEqual(check_division(dividend, divisor, "x^2; 2x^2-7x+11")[1], "continue")
        self.assertEqual(check_division(dividend, divisor, "x^2+2x-3; 5")[1], "complete")
        self.assertEqual(check_division(dividend, divisor, "x^2+2x-3; 0")[3], "A_DIV_BALANCE")
        for malformed in ("x^2", "x^2; ", "x^2; 1/2", "x; 0; 1"):
            with self.subTest(malformed=malformed), self.assertRaises(ValueError):
                check_division(dividend, divisor, malformed)

    def test_student_and_teacher_division(self):
        app = AppTest.from_file(str(self.directory / "app.py")).run()
        app.radio(key="module_choice").set_value("A").run()
        app.selectbox(key="skill_choice").set_value("A_DIV_POLY").run()
        app.selectbox(key="difficulty_choice").set_value("Vận dụng").run()
        self.assertIn("(x-2)", app.latex[0].value)

        def click(label):
            next(button for button in app.button if button.label == label).click().run()
            self.assertFalse(app.exception)

        app.text_input[0].set_value("x^2+2x-3; 0")
        click("Kiểm tra")
        click("Gợi ý cố định")
        self.assertIn("Nhân số chia", app.info[0].value)
        app.text_input[0].set_value("x^2; 2x^2-7x+11")
        click("Kiểm tra")
        self.assertFalse(app.session_state.complete)
        self.assertEqual(app.session_state.feedback[0], "continue")
        app.text_input[0].set_value("x^2+2x-3; 5")
        click("Kiểm tra")
        self.assertTrue(app.session_state.complete)
        click("Làm bài độc lập")
        self.assertIn("(x+3)", app.latex[0].value)
        self.assertFalse(any(button.label == "Gợi ý AI" for button in app.button))
        app.text_input[0].set_value("x^2-3x+10; -7")
        click("Nộp kết quả")
        self.assertTrue(app.session_state.complete)

        teacher = AppTest.from_string("from ui.teacher import show_teacher\nshow_teacher()").run()
        teacher.selectbox[0].set_value("A").run()
        teacher.selectbox[1].set_value("A_DIV_POLY").run()
        teacher.radio[0].set_value("Ngân hàng bài").run()
        self.assertFalse(teacher.exception)
        self.assertEqual(set(teacher.dataframe[0].value["Mã bài luyện"]), {"A38", "A39", "A40", "A43", "A44", "A46", "A57", "A98", "A99", "A100", "A101"})
        self.assertTrue(all(" : " in item for item in teacher.dataframe[0].value["Đề luyện"]))

    def test_trial_division(self):
        code = create_round("Thử phép chia", ["A_DIV_POLY"])
        _, _, manifest = list_rounds()[0]
        self.assertEqual([item["divisor"] for item in manifest["items"]], ["x+4", "x-2", "x-6"])
        app = AppTest.from_file(str(self.directory / "app.py")).run()
        app.radio(key="student_mode").set_value("Thử nghiệm").run()

        def click(label):
            next(button for button in app.button if button.label == label).click().run()
            self.assertFalse(app.exception)

        def submit(value, label):
            app.text_input[0].set_value(value)
            click(label)

        submit(code, "Vào đợt")
        submit("x+8; 0", "Nộp đáp án")
        click("Mở gợi ý tiếp theo")
        self.assertTrue(app.info)
        submit("x^2; 2x^2-7x+11", "Kiểm tra bước")
        submit("x^2+2x-3; 5", "Kiểm tra bước")
        submit("x+9; 0", "Nộp đáp án")
        self.assertTrue(any("hoàn thành" in message.value for message in app.success))
        rows = trial_event_rows(code, manifest)
        self.assertTrue(all(" : " in row["problem"] for row in rows))
        self.assertEqual([row["status"] for row in rows if row["action"] == "Nộp biểu thức"],
                         ["complete", "continue", "complete", "complete"])
