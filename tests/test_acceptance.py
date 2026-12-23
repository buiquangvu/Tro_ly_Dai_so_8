"""Kiểm thử chấm bước, nhật ký và báo cáo trước khi dùng thử."""

import csv
import io
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from reports.error_summary import error_totals, load_error_rows
from guidance.hints import match_error
from practice.practice_summary import load_summary
from algebra.problems import INDEPENDENT_PROBLEMS, PROBLEMS, problem_module
from practice.session_log import export_csv
from algebra.step_checker import check_step, parse_step


class GradingTest(unittest.TestCase):
    def test_step_results(self):
        cases = [
            ("A", "3x(2x-5)", "3x*2x-15x", "continue"),
            ("A", "3x(2x-5)", "6x^2-15x", "complete"),
            ("A", "3x(2x-5)", "6x^2-5", "incorrect"),
            ("A", "(x+4)^2", "x^2+4x+4x+16", "continue"),
            ("A", "(x+4)^2", "16+8x+x^2", "complete"),
            ("A", "(2x-3)^2", "4x^2+12x+9", "incorrect"),
            ("B", "2x^2-8", "2(x^2-4)", "continue"),
            ("B", "2x^2-8", "(2x-4)(x+2)", "continue"),
            ("B", "2x^2-8", "2(x+2)(x-2)", "complete"),
            ("B", "2x^2-8", "2(x-2)^2", "incorrect"),
        ]
        for module, source, answer, expected in cases:
            with self.subTest(answer=answer):
                result, _ = check_step(parse_step(source), parse_step(answer), module)
                self.assertEqual(result, expected)

    def test_input_errors(self):
        for answer in ("", "2(x^2-4", "x/2", "x^-2", "y+1", "0^0"):
            with self.subTest(answer=answer), self.assertRaises(ValueError):
                parse_step(answer)

    def test_error_codes(self):
        cases = [
            ("A01", "6x^2", "A_DIST_01"),
            ("A01", "-15x", "A_DIST_01"),
            ("A01", "6x^2-5", ""),
            ("A02", "x^2+16", "A_SQ_01"),
            ("A03", "9+4x^2", "A_SQ_01"),
            ("A03", "4x^2+12x+9", ""),
            ("B04", "2(x-2)^2", "B_DSQ_01"),
        ]
        problems = {code: (source, scale, root) for code, source, scale, root in PROBLEMS}
        for code, answer, expected in cases:
            with self.subTest(code=code, answer=answer):
                source, scale, root = problems[code]
                self.assertEqual(
                    match_error(code, parse_step(source), parse_step(answer), scale, root),
                    expected,
                )

    def test_independent_bank(self):
        answers = {
            "I04": "3(x-3)(x+3)", "I01": "(x-6)(x+6)", "I02": "(x-7)(x+7)",
            "I03": "(x-8)(x+8)", "IA01": "8x^2-6x",
            "IA02": "x^2+12x+36", "IA03": "9x^2-24x+16",
        }
        self.assertTrue(set(answers) <= {item[0] for item in INDEPENDENT_PROBLEMS.values()})
        for code, source in INDEPENDENT_PROBLEMS.values():
            if code not in answers:
                continue
            with self.subTest(code=code):
                result, _ = check_step(parse_step(source), parse_step(answers[code]), problem_module(code))
                self.assertEqual(result, "complete")


class WorkflowTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        database = Path(directory.name) / "acceptance.sqlite3"
        env = patch.dict(os.environ, {"ALGEBRA_PRACTICE_DB": str(database)})
        env.start()
        self.addCleanup(env.stop)
        self.directory = Path(__file__).resolve().parents[1]

    def test_from_error_to_teacher_report(self):
        pupil = AppTest.from_file(str(self.directory / "app.py")).run()
        self.assertFalse(pupil.exception)

        def click(label):
            next(button for button in pupil.button if button.label == label).click().run()
            self.assertFalse(pupil.exception)

        def submit(value, label="Kiểm tra"):
            pupil.text_input[0].set_value(value)
            click(label)

        pupil.radio(key="module_choice").set_value("A").run()
        submit("6x^2")
        for level in range(1, 4):
            click("Gợi ý cố định")
            self.assertEqual(len(pupil.info), level)
        submit("6x^2-15x")
        click("Làm bài độc lập")
        submit("2(x", "Nộp kết quả")
        self.assertFalse(pupil.text_input[0].disabled)
        submit("8x^2-6x", "Nộp kết quả")
        self.assertTrue(pupil.text_input[0].disabled)
        self.assertFalse(pupil.info)

        errors = load_error_rows("A")
        self.assertEqual(len(errors), 1)
        self.assertEqual((errors[0]["error_code"], errors[0]["hint_level"]), ("A_DIST_01", 3))
        self.assertEqual(error_totals(errors)[0]["correct"], 1)
        attempts = load_summary()
        independent = next(row for row in attempts if row["status"] == "Đạt")
        self.assertTrue(any(row["run_id"] == independent["practice_run_id"] for row in attempts))
        raw_csv = export_csv(independent["session_id"]).decode("utf-8-sig")
        events = list(csv.DictReader(io.StringIO(raw_csv)))
        self.assertEqual(sum(row["error_code"] == "A_DIST_01" for row in events), 4)

        teacher = AppTest.from_string("from ui.teacher import show_teacher\nshow_teacher()").run()
        teacher.radio[0].set_value("Mẫu lỗi và gợi ý").run()
        self.assertFalse(teacher.exception)
        self.assertEqual(len(teacher.dataframe[0].value), 1)
        teacher.radio[0].set_value("Cặp luyện tập và độc lập").run()
        self.assertFalse(teacher.exception)
        self.assertEqual([metric.value for metric in teacher.metric], ["1", "1", "1", "100%"])

    def test_empty_teacher_report(self):
        teacher = AppTest.from_string("from ui.teacher import show_teacher\nshow_teacher()").run()
        self.assertFalse(teacher.exception)
        self.assertTrue(teacher.info)
        self.assertFalse(teacher.dataframe)


if __name__ == "__main__":
    unittest.main()
