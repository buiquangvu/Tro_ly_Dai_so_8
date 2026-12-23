"""Kiểm thử ngân hàng Thử thách, bộ lọc và ngưỡng đề xuất."""

from streamlit.testing.v1 import AppTest

from tests import test_acceptance
from algebra.recommendations import CHALLENGE_LEVEL, difficulty, recommend
from algebra.problems import CHALLENGE_PROBLEMS, SKILL_NAMES, problem_skill


class ChallengeTest(test_acceptance.WorkflowTest):
    def test_every_skill_has_a_challenge(self):
        self.assertEqual({problem_skill(code) for code in CHALLENGE_PROBLEMS}, set(SKILL_NAMES))
        for code in CHALLENGE_PROBLEMS:
            self.assertEqual(difficulty(code), CHALLENGE_LEVEL)

    def test_factorisation_challenge_accepts_intermediate_step(self):
        app = AppTest.from_file(str(self.directory / "app.py")).run()
        app.selectbox(key="skill_choice").set_value("B_DSQ").run()
        app.selectbox(key="difficulty_choice").set_value(CHALLENGE_LEVEL).run()

        def click(label):
            next(button for button in app.button if button.label == label).click().run()
            self.assertFalse(app.exception)

        click("Gợi ý cố định")
        self.assertTrue(any("bình phương" in msg.value for msg in app.info))
        app.text_input[0].set_value("(x^4-9)(x^4+9)")
        click("Kiểm tra")
        self.assertEqual(app.session_state.feedback[0], "continue")
        app.text_input[0].set_value("(x^2-3)(x^2+3)(x^4+9)")
        click("Kiểm tra")
        self.assertTrue(app.session_state.complete)

    def test_recommendation_requires_same_skill_and_distinct_advanced_problems(self):
        def row(code, status):
            return {
                "problem_id": code, "skill": problem_skill(code), "status": status,
                "submissions": 1, "input_errors": 0, "incorrect_steps": 0,
            }

        first = row("A40", "Hoàn thành")
        second = row("A46", "Hoàn thành")
        passed = row("IA40", "Đạt")
        for history in (
            [first, first, passed],
            [first, second, row("IA38", "Đạt")],
            [first, second, row("IA37", "Đạt")],
            [first, row("A45", "Hoàn thành"), passed],
        ):
            with self.subTest(history=history):
                suggested = recommend(history, "A40")
                self.assertTrue(suggested is None or difficulty(suggested[0]) != CHALLENGE_LEVEL)
        self.assertEqual(recommend([passed, second, first], "A40")[:2], ("A43", CHALLENGE_LEVEL))
        self.assertEqual(difficulty("IA43"), CHALLENGE_LEVEL)
        self.assertEqual(difficulty("IA45"), "Nâng cao")

    def test_student_recommendation_and_teacher_filters(self):
        app = AppTest.from_file(str(self.directory / "app.py")).run()

        def click(label):
            next(button for button in app.button if button.label == label).click().run()
            self.assertFalse(app.exception)

        def submit(answer, label="Kiểm tra"):
            app.text_input[0].set_value(answer)
            click(label)

        app.selectbox(key="skill_choice").set_value("B_DSQ").run()
        app.selectbox(key="difficulty_choice").set_value(CHALLENGE_LEVEL).run()
        self.assertTrue(any("B39" in item.value for item in app.caption))
        app.radio(key="module_choice").set_value("A").run()
        app.selectbox(key="skill_choice").set_value("A_DIV_POLY").run()
        app.selectbox(key="difficulty_choice").set_value("Nâng cao").run()
        submit("3x^2-4x+5; 6x-7")
        click("Làm bài độc lập")
        submit("2x^2+5x-8; -9x+4", "Nộp kết quả")
        click("Bài tiếp theo")
        submit("x^2+5; -6x+2")
        click("Thử bài Thử thách")
        self.assertEqual(app.selectbox(key="difficulty_choice").value, CHALLENGE_LEVEL)
        self.assertTrue(any("A43" in caption.value for caption in app.caption))
        click("Gợi ý cố định")
        self.assertIn("dưới dạng tích", app.info[0].value)
        submit("2x^2+x-3; 2x-4")
        click("Làm bài độc lập")
        submit("3x^2-2x+5; -x+7", "Nộp kết quả")
        self.assertTrue(app.session_state.complete)

        teacher = AppTest.from_string("from ui.teacher import show_teacher\nshow_teacher()").run()
        teacher.selectbox(key="attempt_level").set_value(CHALLENGE_LEVEL).run()
        self.assertFalse(teacher.exception)
        self.assertEqual(set(teacher.dataframe[0].value["Mã bài"]), {"A43", "IA43", "B39"})
        teacher.radio[0].set_value("Ngân hàng bài").run()
        teacher.selectbox(key="bank_level").set_value(CHALLENGE_LEVEL).run()
        self.assertFalse(teacher.exception)
        self.assertEqual(set(teacher.dataframe[0].value["Mã bài luyện"]), CHALLENGE_PROBLEMS | {"P51", "P53", "P59", "P61", "P76", "P88"})
        self.assertTrue(any(item.label == "Tải CSV ngân hàng bài" for item in teacher.get("download_button")))
