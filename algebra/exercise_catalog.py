"""Shared read-only index of practice exercises and their independent pairs."""

from algebra.fraction_independent import PAIRS
from algebra.fraction_practice import DIFFICULTY
from algebra.fractions import (
    PROBLEMS as FRACTIONS, SKILL_NAMES as FRACTION_SKILLS, FractionExpression, FractionFoundation, FractionOperation,
)
from algebra.polynomial_division import division_expression
from algebra.problems import DIVISORS, INDEPENDENT_PROBLEMS, MODULE_NAMES, PAIR_METADATA, PROBLEMS, SKILL_NAMES
from algebra.recommendations import difficulty

CATALOG_MODULES = {**MODULE_NAMES, "P": "Phân thức đại số"}
CATALOG_SKILLS = {**SKILL_NAMES, **{f"fraction.{key}": name for key, name in FRACTION_SKILLS.items()}}


def fraction_prompt(problem):
    if isinstance(problem, FractionExpression):
        return problem.expression
    text = f"({problem.numerator})/({problem.denominator})"
    if isinstance(problem, FractionOperation):
        sign = ";" if problem.skill == "common" else {"*": "×", "/": "÷"}.get(problem.sign, problem.sign)
        return f"{text} {sign} ({problem.right_numerator})/({problem.right_denominator})"
    if isinstance(problem, FractionFoundation):
        if problem.comparison:
            top, bottom = problem.comparison
            return f"{text} và ({top})/({bottom})"
        if problem.point is not None:
            return f"{text} tại x = {problem.point}"
    return text


def build_catalog():
    rows = {}
    for code, expression, *_ in PROBLEMS:
        metadata = PAIR_METADATA[code]
        independent, paired_expression = INDEPENDENT_PROBLEMS[code]
        rows[code] = {
            "practice_id": code, "module": CATALOG_MODULES[code[0]],
            "practice": division_expression(expression, DIVISORS.get(code)),
            "practice_answer": metadata.practice_answer,
            "independent_id": independent,
            "independent": division_expression(paired_expression, DIVISORS.get(independent)),
            "independent_answer": metadata.independent_answer,
            "skill": metadata.skill, "difficulty": difficulty(code), "level": metadata.level, "paired": "Có",
        }
    for problem in FRACTIONS:
        code = problem.code
        paired = PAIRS.get(code)
        rows[code] = {
            "practice_id": code, "module": CATALOG_MODULES["P"], "practice": fraction_prompt(problem),
            "practice_answer": "", "independent_id": paired.code if paired else "",
            "independent": fraction_prompt(paired) if paired else "", "independent_answer": "",
            "skill": f"fraction.{problem.skill}", "difficulty": DIFFICULTY[code],
            "level": FRACTION_SKILLS[problem.skill], "paired": "Có" if paired else "Chưa có",
        }
    return rows


CATALOG = build_catalog()


def catalog_filter(module=None, skill=None, level=None, query="", paired_only=False):
    query = query.strip().upper()
    return [
        code for code, row in CATALOG.items()
        if (module is None or code.startswith(module))
        and (skill is None or row["skill"] == skill)
        and (level is None or row["difficulty"] == level)
        and (not query or query in code or query in row["independent_id"])
        and (not paired_only or row["independent_id"])
    ]


def skills_for_module(module):
    return [
        key for key in CATALOG_SKILLS
        if module is None or (key.startswith("fraction.") if module == "P" else key.startswith(module + "_"))
    ]
