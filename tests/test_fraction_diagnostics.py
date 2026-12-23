import unittest

from algebra.fraction_expressions import check_expression
from algebra.fraction_practice import next_fraction
from algebra.fractions import BY_CODE, check_common_denominator, check_reciprocal, fraction_step
from practice.class_reviews import review_tag


class FractionDiagnosticsTest(unittest.TestCase):
    def test_cancel_additive_term_and_valid_factorizations(self):
        problem = BY_CODE["P82"]
        previous = (problem.numerator, problem.denominator)
        self.assertEqual(fraction_step(problem, previous, "2x^2", "x^2"), "cancel_terms")
        self.assertEqual(fraction_step(problem, previous, "x(2x+1)", "x(x+1)"), "continue")
        self.assertEqual(fraction_step(problem, previous, "2x+1", "x+1"), "complete")
        other = BY_CODE["P83"]
        self.assertEqual(fraction_step(other, (other.numerator, other.denominator), "3x^2", "x^2"), "cancel_terms")
        self.assertEqual(fraction_step(other, None, "3x+2", "x+2"), "complete")
        self.assertEqual(next_fraction(problem, "", "F_STEP_CANCEL_TERMS").code, "P83")

    def test_common_repeated_factor_and_valid_nonminimal_denominator(self):
        problem = BY_CODE["P69"]
        self.assertEqual(check_common_denominator(problem, "3", "x", "6(x^2-1)"), "missing_power")
        self.assertEqual(check_common_denominator(problem, "18(x+1)", "4x(x-1)", "12(x-1)^2(x+1)"), "correct")
        self.assertEqual(check_common_denominator(problem, "3", "x", "3(x-1)^2(x+1)"), "missing_factor")
        other = BY_CODE["P84"]
        self.assertEqual(check_common_denominator(other, "9(x-2)", "2x(x+2)", "6(x+2)^2(x-2)"), "correct")
        self.assertEqual(next_fraction(problem, "", "F_COMMON_MISSING_POWER").code, "P84")

    def test_wrong_minus_and_two_working_paths(self):
        problem = BY_CODE["P54"]
        self.assertEqual(check_expression(problem, problem.expression, "1/(x-2)-1/(x-2)-1/(x+2)"),
                         "expression_minus_parentheses")
        self.assertEqual(check_expression(problem, problem.expression, "1/(x-2)-1/(x-2)+1/(x+2)"),
                         "continue")
        self.assertEqual(check_expression(problem, problem.expression, "1/(x+2)"), "complete")
        self.assertEqual(next_fraction(problem, "", "F_EXPR_MINUS_PARENTHESES").code, "P60")

    def test_reciprocal_and_original_domain(self):
        problem = BY_CODE["P28"]
        self.assertEqual(check_reciprocal(problem, "x-2", "x+1"), "inverted_wrong_fraction")
        self.assertEqual(check_reciprocal(problem, "-x+3", "-x-1"), "correct")
        self.assertEqual(check_reciprocal(problem, "x(x-3)", "x(x+1)"), "reciprocal_new_exclusion")
        self.assertEqual(check_reciprocal(problem, "(x-2)(x-3)", "(x-2)(x+1)"), "correct")
        self.assertEqual(fraction_step(problem, None, "x(x-3)", "x(x-2)"), "new_exclusion")
        self.assertEqual(review_tag("F_COMBINE_INVERTED_FIRST"), "fraction_reciprocal")
