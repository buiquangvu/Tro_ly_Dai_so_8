"""Paired exercises and separate domain/result grading."""

from algebra.fractions import FractionExpression, FractionFoundation, FractionOperation, check_common_denominator, FractionProblem, check_domain, fraction_step
from algebra import fraction_foundations as foundations
from algebra.fraction_expressions import check_expression
from algebra.step_checker import parse_step

PAIRS = {
    "P01": FractionProblem("P01-I", "x^2-9", "x-3", (3,), "factor"),
    "P16": FractionOperation("P16-I", "1", "x+2", (-2, 0), "add", "1", "x", "+"),
    "P20": FractionOperation("P20-I", "x", "x-2", (-2, 2), "subtract", "x+3", "x+2", "-"),
    "P22": FractionOperation("P22-I", "x+2", "x+1", (-1, 3), "multiply", "x+1", "x-3", "*"),
    "P28": FractionOperation("P28-I", "x-4", "x+2", (-2, 1, 4), "divide", "x-4", "x-1", "/"),
    "P51": FractionExpression("P51-I", "(1/(x-2)+1/(x+2))*((x^2-4)/2)+1", (-2, 2), "mixed"),
    "P36": FractionFoundation("P36-I", "x+2", "2x-2x", (), "recognize"),
    "P69": FractionOperation("P69-I", "5", "3(x+2)^2", (-2, 2), "common", "x", "4(x^2-4)", "+"),
    "P77": FractionFoundation("P77-I", "1", "(x^2-9)(x+3)", (-3, 3), "domain"),
    "P78": FractionFoundation("P78-I", "x^3+27", "x+3", (-3,), "equality", ("x^2-3x+9", "1")),
    "P79": FractionFoundation("P79-I", "x^3+27", "x^2-9", (-3, 3), "evaluate", point=-3),
    "P81": FractionExpression("P81-I", "((x^2-16)/(x+4)-(x-4))*(1/(x-2))+1/(x+4)", (-4, 2), "quick"),
    "P02": FractionProblem("P02-I", "14x^3", "21x^2", (0,), "monomial"),
    "P05": FractionProblem("P05-I", "x^4+4x^2+4", "x^2+2", (), "all_real"),
    "P85": FractionOperation("P85-I", "3x", "x-2", (0, 2), "divide", "9x", "x-2", "/"),
    "P86": FractionOperation("P86-I", "2", "x-4", (4,), "common", "3", "2(x-4)", "+"),
    "P87": FractionOperation("P87-I", "5", "x-3", (3,), "multiply", "x-3", "2", "*"),
    "P88": FractionProblem("P88-I", "x^3-3x+2", "x^3+3x^2-4", (-2, 1), "factor"),
    "P89": FractionOperation("P89-I", "1", "(x-3)^2", (-3, 3), "subtract", "x+3", "x^2-9", "-"),
    "P90": FractionOperation("P90-I", "1", "(x+2)^2", (-2, 2), "add", "2", "x^2-4", "+"),
    "P91": FractionProblem("P91-I", "x+4", "(x+4)(x-1)", (-4, 1), "two_roots"),
    "P92": FractionFoundation("P92-I", "x-1", "(x^2-4)^2(x-1)", (-2, 1, 2), "domain"),
}
EVENT = "fraction_independent_submitted"
STATUSES = {
    (True, True): "both",
    (True, False): "domain_only",
    (False, True): "result_only",
    (False, False): "neither",
    (True, None): "domain_pass",
    (False, None): "domain_fail",
    (None, True): "result_pass",
    (None, False): "result_fail",
}


def grade_pair(problem, domain, numerator, denominator):
    domain_status = check_domain(problem, domain)
    if isinstance(problem, FractionExpression):
        parse_step(numerator)
        parse_step(denominator)
        result_status = check_expression(problem, problem.expression, f"({numerator})/({denominator})")
    else:
        result_status = fraction_step(problem, None, numerator, denominator)
    return domain_status, result_status

def grade_independent(problem, domain, *answers):
    if problem.skill == "recognize":
        return None, completed(foundations.recognize(problem, answers[0]))
    if problem.skill == "domain":
        return check_domain(problem, domain), None
    if problem.skill == "equality":
        return check_domain(problem, domain), completed(foundations.check_conclusion(problem, answers[0]))
    if problem.skill == "evaluate":
        return check_domain(problem, domain), completed(foundations.check_value(problem, answers[0]))
    if problem.skill == "common":
        return check_domain(problem, domain), completed(check_common_denominator(problem, *answers))
    return grade_pair(problem, domain, *answers)


def completed(status):
    return "complete" if status == "correct" else status


def display_grade(status, correct):
    return "Không áp dụng" if status is None else "Đạt" if status == correct else "Chưa đạt"
