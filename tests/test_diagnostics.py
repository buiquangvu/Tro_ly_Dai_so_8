from pathlib import Path

from streamlit.testing.v1 import AppTest

from tests import test_acceptance
from reports.error_summary import load_error_rows
from guidance.hints import match_error
from algebra.polynomial_division import check_division
from practice.practice_summary import load_summary
from algebra.step_checker import check_step, parse_step


class DiagnosticTest(test_acceptance.WorkflowTest):
    def test_parse_repeat_partial_and_completed(self):
        previous = parse_step("(x+2)^4")
        self.assertEqual(check_step(previous, parse_step("(x + 2)⁴"), "A")[0], "repeat")
        with self.assertRaises(ValueError):
            parse_step("x⁹")
        with self.assertRaises(ValueError):
            parse_step("x^4 + (")
        expected = parse_step("x²+6x+9")
        status, feedback = check_step(expected, parse_step("x²+3x+3x+9"), "A")
        self.assertEqual(status, "continue")
        self.assertIn("đồng dạng", feedback)
        self.assertEqual(check_step(expected, parse_step("x^2+6x+9"), "A")[0], "complete")
        self.assertEqual(check_step(parse_step("x²-9"), parse_step("(x-3)(x+3)"), "B")[0], "complete")
        status, feedback = check_step(parse_step("6x²+9x"), parse_step("x(6x+9)"), "B")
        self.assertEqual(status, "continue")
        self.assertIn("nhân tử số chung", feedback)

    def test_patterns_use_exact_polynomial_comparison(self):
        cases = [
            ("A23", "(x+9)^3", "x^3+729", "A_CUBE_MIXED"),
            ("A26", "(x-9)^3", "x^3+27x^2+243x-729", "A_CUBE_SIGN"),
            ("B01", "x^2-9", "(x-3)^2", "B_DSQ_01"),
            ("B01", "x^2-9", "(x-3)(x+3)+x+18", ""),
            ("B47", "x^2-4", "x^2+4", "B_FACTOR_SIGN"),
        ]
        for code, previous, answer, expected in cases:
            with self.subTest(code=code):
                args = (1, 3) if code == "B01" else (None, None)
                self.assertEqual(match_error(code, parse_step(previous), parse_step(answer), *args), expected)

    def test_division_reports_swap_sign_repeat_and_other_errors(self):
        for answer, progress, status, code in (
            ("2; x+2", None, "incorrect", "A_DIV_SWAP"),
            ("x+2; -2", None, "incorrect", "A_DIV_REMAINDER_SIGN"),
            ("x+2; 0", None, "incorrect", "A_DIV_BALANCE"),
            ("x; 2x", None, "continue", ""),
            ("x ; x+x", "x; 2x", "repeat", ""),
            ("0; x^2+x", "đề bài", "repeat", ""),
            ("x+2; 2", None, "complete", ""),
        ):
            with self.subTest(answer=answer):
                _, result, _, error = check_division(
                    "x^2+x", "x-1", answer, previous=progress,
                )
                self.assertEqual((result, error), (status, code))

    def test_repeat_does_not_count_as_repair_in_practice(self):
        app = AppTest.from_file(str(Path(self.directory) / "app.py")).run()
        app.radio(key="module_choice").set_value("A").run()

        def submit(answer):
            app.text_input[0].set_value(answer)
            next(b for b in app.button if b.label == "Kiểm tra").click().run()
            self.assertFalse(app.exception)

        submit("6x^2")
        self.assertEqual(app.session_state.feedback[0], "incorrect")
        submit("3x(2x-5)")
        self.assertEqual(app.session_state.feedback[0], "repeat")
        self.assertIsNotNone(app.session_state.first_wrong_attempt)
        submit("sin(x)")
        self.assertEqual(app.session_state.feedback[0], "input")
        submit("6x²-15x")
        self.assertTrue(app.session_state.complete)
        row = next(row for row in load_summary() if row["status"] == "Hoàn thành")
        self.assertEqual((row["incorrect_steps"], row["repeated_steps"], row["input_errors"]), (1, 1, 1))
        self.assertEqual(load_error_rows()[0]["next_result"], "Đúng")

    def test_repeat_is_separate_in_trial_export(self):
        from experiments.trials import create_round, list_rounds, trial_event_rows, trial_rows

        code = create_round("Bước lặp", ["A_DIST"])
        app = AppTest.from_file(str(self.directory / "app.py")).run()
        app.radio(key="student_mode").set_value("Thử nghiệm").run()

        def submit(answer, label):
            app.text_input[0].set_value(answer)
            next(b for b in app.button if b.label == label).click().run()
            self.assertFalse(app.exception)

        submit(code, "Vào đợt")
        submit("6x²-15x", "Nộp đáp án")
        submit("-6x²", "Kiểm tra bước")
        submit("-2x(3x+4)", "Kiểm tra bước")
        self.assertTrue(any("nộp lại" in item.value for item in app.warning))
        submit("-6x²-8x", "Kiểm tra bước")
        manifest = list_rounds()[0][2]
        report = trial_rows(code, manifest)[0]
        self.assertEqual((report["practice_repeats"], report["self_repairs"]), (1, 1))
        self.assertIn("repeat", [event.get("status") for event in trial_event_rows(code, manifest)])
