import unittest

from algebra.fraction_expressions import check_expression, original_expression
from algebra.fraction_foundations import check_conclusion, check_substitution, check_value
from algebra.fraction_practice import DIFFICULTY, LEVEL_CODES
from algebra.fractions import (
    BY_CODE, FractionExpression, FractionFoundation, FractionOperation, check_common_denominator,
    check_domain, check_reciprocal, fraction_step,
)
from algebra.step_checker import parse_step

ANSWERS = {
    "P64": ("2x^2", "3"), "P65": ("3x", "4"),
    "P66": ("x^2+2x+4", "x+2"), "P67": ("1", "1"),
    "P70": ("3x+2", "x^2-4"), "P71": ("2x^2+4", "(x-2)(x+2)^2"),
    "P72": ("-x^2+3x+6", "x^2-9"), "P73": ("2", "(x-1)(x+1)^2"),
    "P74": ("1", "1"), "P75": ("1", "2"), "P76": ("x^2-1", "x+2"),
}
COMMON = {
    "P68": ("x(x+2)", "1", "x^2-4"),
    "P69": ("9(x+1)", "2x(x-1)", "6(x-1)^2(x+1)"),
    "P70": ("x-2", "2(x+2)", "x^2-4"),
    "P71": ("(x+1)(x+2)", "(x-1)(x-2)", "(x-2)(x+2)^2"),
    "P72": ("x+3", "(x+1)(x-3)", "x^2-9"),
    "P73": ("x(x+1)", "(x+2)(x-1)", "(x-1)(x+1)^2"),
}


class FractionExpansionTest(unittest.TestCase):
    def test_catalog_and_domains(self):
        self.assertEqual(list(BY_CODE)[:81], [f"P{number:02}" for number in range(1, 82)])
        self.assertEqual(set(DIFFICULTY), set(BY_CODE))
        self.assertEqual([len(group) for group in LEVEL_CODES.values()], [26, 37, 23, 6])
        for code in list(BY_CODE)[63:81]:
            with self.subTest(code=code):
                problem = BY_CODE[code]
                if isinstance(problem, FractionExpression):
                    _, restriction = original_expression(problem)
                    roots = set(restriction.real_roots())
                else:
                    constraints = [problem.denominator]
                    if isinstance(problem, FractionOperation):
                        constraints.append(problem.right_denominator)
                        if problem.sign == "/":
                            constraints.append(problem.right_numerator)
                            self.assertEqual(check_reciprocal(
                                problem, problem.right_denominator, problem.right_numerator), "correct")
                    if isinstance(problem, FractionFoundation) and problem.comparison:
                        constraints.append(problem.comparison[1])
                    roots = {root for source in constraints for root in parse_step(source).polynomial.real_roots()}
                self.assertEqual(roots, set(problem.excluded))
                self.assertEqual(check_domain(problem, ", ".join(map(str, sorted(roots))) or "R"), "correct")

    def test_answers_and_target_errors(self):
        for code, answer in COMMON.items():
            with self.subTest(code=code):
                self.assertEqual(check_common_denominator(BY_CODE[code], *answer), "correct")
        for code, answer in ANSWERS.items():
            with self.subTest(code=code):
                self.assertEqual(fraction_step(BY_CODE[code], None, *answer, common=COMMON.get(code)), "complete")
        self.assertEqual(check_common_denominator(BY_CODE["P69"], "3", "x", "6(x^2-1)"), "missing_power")
        self.assertEqual(check_common_denominator(BY_CODE["P69"], "3", "x", COMMON["P69"][2]), "unscaled_numerator")
        self.assertEqual(check_domain(BY_CODE["P75"], "-1"), "missing_divisor_domain")
        self.assertEqual(check_conclusion(BY_CODE["P78"], "equal_different"), "correct")
        self.assertEqual(check_substitution(BY_CODE["P79"], "0", "0"), "correct")
        self.assertEqual(check_value(BY_CODE["P79"], "KXĐ"), "correct")
        for code, answer in (("P80", "2"), ("P81", "1/(x-3)")):
            problem = BY_CODE[code]
            self.assertEqual(check_expression(problem, problem.expression, answer), "complete")
