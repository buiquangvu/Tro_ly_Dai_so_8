import unittest

from algebra.exercise_catalog import CATALOG
from algebra.fraction_independent import PAIRS, grade_independent
from algebra.fraction_practice import DIFFICULTY
from algebra.fractions import (
    BY_CODE, ASSIGNED_ERROR_CODES, HINTS, check_common_denominator, check_domain, check_reciprocal, fraction_step,
)
from algebra.step_checker import parse_step


class BankMoc84Test(unittest.TestCase):
    def test_eight_new_practice_exercises(self):
        examples = {
            "P85": ("-1,0", "1", "2"),
            "P86": ("-3", "1", "2", "x+3"),
            "P87": ("0", "2", "3"),
            "P88": ("-3,2", "x-2", "x+3"),
            "P89": ("-2,2", "3-x", "(x-2)^2"),
            "P90": ("-1,1", "3x-1", "(x-1)^2(x+1)"),
            "P91": ("-2,3", "1", "x+2"),
            "P92": ("-4,-3,3",),
        }
        for code, (domain, *answer) in examples.items():
            with self.subTest(code=code):
                problem = BY_CODE[code]
                expected = set(parse_step(problem.denominator).polynomial.real_roots())
                if hasattr(problem, "right_denominator"):
                    expected.update(parse_step(problem.right_denominator).polynomial.real_roots())
                if code == "P85":
                    expected.update(parse_step(problem.right_numerator).polynomial.real_roots())
                self.assertEqual(expected, set(problem.excluded))
                self.assertEqual(check_domain(problem, domain), "correct")
                self.assertIn(code, DIFFICULTY)
                if code == "P86":
                    self.assertEqual(check_common_denominator(problem, *answer), "correct")
                elif answer:
                    self.assertEqual(fraction_step(problem, None, *answer), "complete")

    def test_ten_new_independent_exercises_and_skill_coverage(self):
        answers = {
            "P02": ("0", "2x", "3"),
            "P05": ("R", "x^2+2", "1"),
            "P85": ("0,2", "1", "3"),
            "P86": ("4", "4", "3", "2(x-4)"),
            "P87": ("3", "5", "2"),
            "P88": ("-2,1", "x-1", "x+2"),
            "P89": ("-3,3", "4-x", "(x-3)^2"),
            "P90": ("-2,2", "3x+2", "(x+2)^2(x-2)"),
            "P91": ("-4,1", "1", "x-1"),
            "P92": ("-2,1,2",),
        }
        for code, answer in answers.items():
            with self.subTest(code=code):
                pair = PAIRS[code]
                self.assertEqual(pair.skill, BY_CODE[code].skill)
                self.assertEqual(CATALOG[code]["independent_id"], pair.code)
                expected = None if code == "P92" else "complete"
                self.assertEqual(grade_independent(pair, *answer), ("correct", expected))
        self.assertEqual({row["skill"] for row in CATALOG.values()},
                         {row["skill"] for row in CATALOG.values() if row["independent_id"]})

    def test_existing_diagnostic_and_correction_paths(self):
        divide = BY_CODE["P85"]
        self.assertEqual(check_domain(divide, "-1"), "missing_divisor_domain")
        self.assertEqual(check_reciprocal(divide, "x+1", "4x"), "correct")
        for code, left, right, common, expected in (
            ("P89", "1", "x+2", "x^2-4", ("x+2", "(x+2)(x-2)", "(x+2)(x-2)^2")),
            ("P90", "1", "2", "x^2-1", ("x+1", "2(x-1)", "(x+1)(x-1)^2")),
        ):
            with self.subTest(code=code):
                problem = BY_CODE[code]
                result = check_common_denominator(problem, left, right, common)
                self.assertEqual(result, "missing_power")
                self.assertTrue(HINTS[result])
                self.assertEqual(ASSIGNED_ERROR_CODES[result], "F_COMMON_MISSING_POWER")
                self.assertEqual(check_common_denominator(problem, *expected), "correct")
