"""Difficulty and follow-up selection for the fraction bank."""

from algebra.fraction_foundations import cross_products
from algebra.fractions import BY_CODE, FractionFoundation, FractionOperation, next_problem
from algebra.recommendations import LEVELS
from algebra.step_checker import parse_step

# Classify by the required transformations and domain checks for each problem.
LEVEL_CODES = dict(zip(LEVELS, (
    (1, 2, 7, 9, 11, 13, 16, 18, 19, 21, 22, 34, 35, 36, 37, 38, 39, 41, 43, 45, 47, 48, 85, 86, 87, 91),
    (3, 4, 5, 6, 8, 10, 12, 14, 15, 17, 20, 23, 24, 25, 26, 27, 29, 40, 42, 44, 46, 49, 50, 54,
     56, 58, 60, 62, 63, 64, 65, 68, 70, 72, 75, 82, 83),
    (28, 30, 31, 32, 33, 52, 55, 57, 66, 67, 69, 71, 73, 74, 77, 78, 79, 80, 81, 84, 89, 90, 92),
    (51, 53, 59, 61, 76, 88),
), strict=True))
DIFFICULTY = {
    f"P{number:02}": level
    for level, numbers in LEVEL_CODES.items()
    for number in numbers
}


def similar_error_case(problem, code, source):
    if code == "F_STEP_CANCEL_TERMS":
        return problem.code in ("P82", "P83")
    if code == "F_COMMON_MISSING_POWER":
        return problem.code in ("P69", "P84", "P89", "P90")
    if code == "F_EXPR_MINUS_PARENTHESES":
        return problem.code in ("P54", "P60")
    if code == "F_FOUND_UNDEFINED":
        return isinstance(problem, FractionFoundation) and problem.point in problem.excluded
    if code == "F_FOUND_EQUAL_DOMAIN":
        if not isinstance(problem, FractionFoundation) or not problem.comparison:
            return False
        left = parse_step(problem.denominator).polynomial
        right = parse_step(problem.comparison[1]).polynomial
        candidate_products = cross_products(problem)
        source_products = cross_products(source)
        return (set(left.real_roots()) != set(right.real_roots())
                and (candidate_products[0] == candidate_products[1]) == (source_products[0] == source_products[1]))
    if code == "F_DOMAIN_DIVISOR_ZERO":
        if not isinstance(problem, FractionOperation) or problem.sign != "/":
            return False
        roots = set(parse_step(problem.right_numerator).polynomial.real_roots())
        for source in problem.denominators:
            roots.difference_update(parse_step(source).polynomial.real_roots())
        return bool(roots)
    return True


def targeted_fraction(problem, error_code, candidates):
    def rank(code):
        candidate = BY_CODE[code]
        return (
            not similar_error_case(candidate, error_code, problem),
            candidate.skill != problem.skill,
            abs(LEVELS.index(DIFFICULTY[code]) - LEVELS.index(DIFFICULTY[problem.code])),
            abs(len(candidate.excluded) - len(problem.excluded)) if error_code.startswith("F_DOMAIN_") else 0,
            code,
        )

    return min(candidates, key=rank, default=None)


def next_fraction(problem, error, repaired_code):
    if repaired_code:
        candidates = [code for code, candidate in BY_CODE.items()
                      if code != problem.code and (candidate.skill == problem.skill
                           or (repaired_code == "F_EXPR_MINUS_PARENTHESES" and code in ("P54", "P60")))]
        if code := targeted_fraction(problem, repaired_code, candidates):
            return BY_CODE[code]
    return next_problem(problem, error)
