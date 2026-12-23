import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from algebra.polynomial_division import check_division
from algebra.problems import DIVISORS, PAIR_METADATA, PROBLEMS, problem_skill
from algebra.step_checker import check_step, parse_step
from guidance.hints import match_error
from guidance.repair_hints import GCF_TERM_ERROR, matches_undivided_term
from practice.followup import ERROR_TAGS, EXERCISE_TAGS, targeted_practice
from practice.practice_summary import load_summary
from practice.review import REVIEW_NAMES, review_cards
from practice.session_log import read_events, record_event
from reports.error_summary import error_totals, load_error_rows


class ReviewExpansionTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        env = patch.dict(os.environ, {"ALGEBRA_PRACTICE_DB": str(Path(directory.name) / "practice.db")})
        env.start()
        self.addCleanup(env.stop)

    def test_recognized_expansions_and_division_separate_correct_answers(self):
        for code, original, wrong, correct, error in (
            ("A02", "(x+4)^2", "x^2+16", "x^2+8x+16", "A_SQ_01"),
            ("A23", "(x+9)^3", "x^3+729", "x^3+27x^2+243x+729", "A_CUBE_MIXED"),
            ("A26", "(x-9)^3", "x^3+27x^2+243x-729", "x^3-27x^2+243x-729", "A_CUBE_SIGN"),
        ):
            with self.subTest(code=code):
                previous = parse_step(original)
                self.assertEqual(check_step(previous, parse_step(wrong), "A")[0], "incorrect")
                self.assertEqual(match_error(code, previous, parse_step(wrong), None, None), error)
                self.assertEqual(check_step(previous, parse_step(correct), "A")[0], "complete")
                target = targeted_practice([], code, error)
                self.assertNotEqual(code, target.problem_id)
                self.assertIn(target.problem_id, EXERCISE_TAGS[ERROR_TAGS[error]])

        for wrong, error in (("5; x^2+2x-3", "A_DIV_SWAP"),
                             ("x^2+2x-3; -5", "A_DIV_REMAINDER_SIGN")):
            with self.subTest(error=error):
                self.assertEqual(check_division("x^3-7x+11", "x-2", wrong)[1::2],
                                 ("incorrect", error))
                target = targeted_practice([], "A39", error)
                self.assertEqual(problem_skill(target.problem_id), "A_DIV_POLY")
        self.assertEqual(check_division("x^3-7x+11", "x-2", "x^2+2x-3; 5")[1], "complete")

    def test_gcf_detector_rejects_valid_partial_correct_and_other_errors(self):
        previous = parse_step("6x^2+9x")
        for answer in ("3x(2x+9x)", "(6x^2+3)*3x"):
            self.assertTrue(matches_undivided_term(previous, parse_step(answer)), answer)
        for answer, status in (
            ("x(6x+9)", "continue"), ("3x(2x+3)", "complete"),
            ("3x(2x+4)", "incorrect"), ("4x(2x+9x)", "incorrect"),
        ):
            candidate = parse_step(answer)
            self.assertFalse(matches_undivided_term(previous, candidate), answer)
            self.assertEqual(check_step(previous, candidate, "B")[0], status)

    def test_tagged_exercises_have_valid_answers_and_nonzero_remainders(self):
        originals = {code: expression for code, expression, *_ in PROBLEMS}
        for code in EXERCISE_TAGS["division_remainder"]:
            answer = PAIR_METADATA[code].practice_answer
            with self.subTest(code=code):
                self.assertEqual(check_division(originals[code], DIVISORS[code], answer)[1], "complete")
                self.assertFalse(parse_step(answer.split(";")[1]).polynomial.is_zero)
        for tag in ("square_middle", "cube_middle", "common_factor"):
            for code in EXERCISE_TAGS[tag]:
                with self.subTest(code=code):
                    answer = parse_step(PAIR_METADATA[code].practice_answer)
                    self.assertEqual(check_step(parse_step(originals[code]), answer, code[0])[0], "complete")

    def test_review_caps_cards_at_three_and_prefers_unrepaired(self):
        for code, error in (
            ("A02", "A_SQ_01"), ("A23", "A_CUBE_MIXED"),
            ("B09", GCF_TERM_ERROR), ("A39", "A_DIV_REMAINDER_SIGN"),
        ):
            record_event("student", code, code, "problem_started", 0)
            record_event("student", code, code, "submission", 1, status="incorrect", error_code=error)
        cards = review_cards(load_summary("student"), read_events("student"))
        self.assertEqual(len(cards), 3)
        self.assertEqual(cards[0]["name"], REVIEW_NAMES["division_remainder"])
        self.assertTrue(all(card["suggestion"].matched_error for card in cards))

    def test_gcf_in_student_interface_and_teacher_log(self):
        root = Path(__file__).resolve().parents[1]
        app = AppTest.from_file(str(root / "app.py"), default_timeout=20).run()

        def click(label):
            next(button for button in app.button if button.label == label).click().run()
            self.assertFalse(app.exception)

        def submit(answer):
            app.text_input[0].set_value(answer)
            click("Kiểm tra")

        app.sidebar.selectbox(key="quick_problem").set_value("B09").run()
        click("Mở bài theo mã")
        submit("3x(2x+9x)")
        self.assertEqual(app.session_state.error_code, GCF_TERM_ERROR)
        click("Gợi ý cố định")
        self.assertTrue(any("hạng tử trong ngoặc" in row.value for row in app.info))
        submit("x(6x+9)")
        self.assertFalse(app.session_state.complete)
        submit("3x(2x+3)")
        self.assertTrue(app.session_state.complete)
        self.assertTrue(any("quên chia" in row["label"] for row in error_totals(load_error_rows("B"))))
        click("Luyện bài tương tự")
        linked = read_events(app.session_state.session_id, run_id=app.session_state.run_id)[0]
        self.assertEqual(linked["focus_error_code"], GCF_TERM_ERROR)
        self.assertEqual(linked["problem_id"], "B77")
