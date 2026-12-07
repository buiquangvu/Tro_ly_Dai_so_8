"""Đọc bước nhập và kiểm tra đa thức một biến, hệ số nguyên."""

import ast
import re
from dataclasses import dataclass

import sympy as sp

X = sp.Symbol("x")
TOKEN = re.compile(r"[0-9]+|x|\*\*|[+*()^-]")
MAX_DEGREE = 12
SUPERSCRIPTS = str.maketrans("⁰¹²³⁴⁵⁶⁷⁸⁹", "0123456789")
REPEATED_STEP = "Em vừa nộp lại bước đúng gần nhất. Hãy thực hiện thêm một phép biến đổi."


@dataclass(frozen=True)
class Step:
    source: str
    structure: ast.expr
    polynomial: sp.Poly


def needs_multiplication(left: str, right: str) -> bool:
    return (
        (left.isdecimal() and right in ("x", "("))
        or (left == "x" and right == "(")
        or (left == ")" and right in ("x", "("))
    )


def parse_step(source: str) -> Step:
    if len(source) > 100:
        raise ValueError("Em hãy nhập một dòng ngắn hơn.")
    source = source.strip()
    normalized = re.sub(
        r"(?<=[0-9x)])([⁰¹²³⁴⁵⁶⁷⁸⁹]+)",
        lambda match: "^" + match[0].translate(SUPERSCRIPTS),
        source,
    )
    normalized = normalized.replace("−", "-").replace("×", "*").replace("·", "*")
    compact = re.sub(r"\s+", "", normalized)
    tokens = TOKEN.findall(normalized)
    if not tokens or "".join(tokens) != compact:
        raise ValueError("Chỉ dùng số nguyên, x, ngoặc và các dấu +, -, *, ^.")

    parts = [tokens[0]]
    for left, right in zip(tokens, tokens[1:]):
        if needs_multiplication(left, right):
            parts.append("*")
        parts.append(right)
    try:
        structure = ast.parse(" ".join(parts).replace("^", "**"), mode="eval").body
    except SyntaxError:
        raise ValueError("Em hãy kiểm tra dấu ngoặc và phép toán.") from None

    return Step(source, structure, to_polynomial(structure))


def integer_literal(node: ast.expr) -> bool:
    return isinstance(node, ast.Constant) and type(node.value) is int


def to_polynomial(node: ast.expr) -> sp.Poly:
    if integer_literal(node):
        result = sp.Poly(node.value, X, domain=sp.ZZ)
    elif isinstance(node, ast.Name) and node.id == "x":
        result = sp.Poly(X, X, domain=sp.ZZ)
    elif isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
        value = to_polynomial(node.operand)
        result = -value if isinstance(node.op, ast.USub) else value
    elif isinstance(node, ast.BinOp):
        result = operation(node)
    else:
        raise ValueError("Biểu thức này nằm ngoài phạm vi bài luyện.")

    if result.degree() > MAX_DEGREE or any(abs(c) > 10**30 for c in result.coeffs()):
        raise ValueError("Biểu thức vượt quá giới hạn của bài luyện.")
    return result


def operation(node: ast.BinOp) -> sp.Poly:
    left = to_polynomial(node.left)
    if isinstance(node.op, ast.Pow):
        exponent = node.right
        if not integer_literal(exponent) or not 0 <= exponent.value <= 8:
            raise ValueError("Số mũ phải là số nguyên từ 0 đến 8.")
        if left.is_zero and exponent.value == 0:
            raise ValueError("Biểu thức 0^0 không xác định trong bài luyện.")
        if exponent.value and left.degree() * exponent.value > MAX_DEGREE:
            raise ValueError("Bậc của đa thức vượt quá giới hạn.")
        return left ** exponent.value

    right = to_polynomial(node.right)
    if isinstance(node.op, ast.Add):
        return left + right
    if isinstance(node.op, ast.Sub):
        return left - right
    if isinstance(node.op, ast.Mult):
        return left * right
    raise ValueError("Phép toán này nằm ngoài phạm vi bài luyện.")


def factors(node: ast.expr):
    if isinstance(node, ast.UnaryOp):
        yield from factors(node.operand)
    elif isinstance(node, ast.BinOp) and isinstance(node.op, ast.Mult):
        yield from factors(node.left)
        yield from factors(node.right)
    elif isinstance(node, ast.BinOp) and isinstance(node.op, ast.Pow):
        if node.right.value > 0:
            yield from factors(node.left)
    else:
        yield to_polynomial(node)


def fully_factored(step: Step) -> bool:
    """Mỗi nhân tử chứa x phải nguyên thủy và bất khả quy trên Z."""
    return factor_work_remaining(step) is None


def factor_work_remaining(step: Step) -> str | None:
    for factor in factors(step.structure):
        if factor.degree() <= 0:
            continue
        content, irreducibles = factor.factor_list()
        if abs(content) != 1:
            return "phân tích tiếp bằng cách rút nhân tử số chung ra khỏi một nhân tử"
        if len(irreducibles) != 1 or irreducibles[0][1] != 1:
            return "phân tích tiếp một nhân tử còn tách được"
    return None


def additive_terms(node: ast.expr):
    if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Add, ast.Sub)):
        yield from additive_terms(node.left)
        yield from additive_terms(node.right)
    else:
        yield node


def unsigned(node: ast.expr) -> ast.expr:
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
        return node.operand
    return node


def variable_degree(node: ast.expr) -> int | None:
    if isinstance(node, ast.Name) and node.id == "x":
        return 1
    if (
        isinstance(node, ast.BinOp) and isinstance(node.op, ast.Pow)
        and isinstance(node.left, ast.Name) and node.left.id == "x"
        and integer_literal(node.right) and node.right.value >= 2
    ):
        return node.right.value
    return None


def reduced_term_degree(term: ast.expr) -> int | None:
    node = unsigned(term)
    if integer_literal(node) and node.value != 0:
        return 0
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Mult):
        for coefficient, variable in ((node.left, node.right), (node.right, node.left)):
            coefficient = unsigned(coefficient)
            if integer_literal(coefficient) and coefficient.value:
                return variable_degree(unsigned(variable))
        return None
    return variable_degree(node)


def fully_expanded(step: Step) -> bool:
    """Mỗi bậc xuất hiện một lần, dưới dạng đơn thức đã tính hệ số."""
    if step.polynomial.is_zero:
        return integer_literal(step.structure) and step.structure.value == 0
    degrees = [reduced_term_degree(term) for term in additive_terms(step.structure)]
    return None not in degrees and len(set(degrees)) == len(degrees)


def check_step(previous: Step, candidate: Step, module: str = "B", *, detect_repeat=True) -> tuple[str, str]:
    if candidate.polynomial != previous.polynomial:
        delta = candidate.polynomial - previous.polynomial
        degrees = ", ".join(str(power) for (power,), _ in delta.terms()[:2])
        return (
            "incorrect",
            f"Bước này chưa tương đương. Khi khai triển hai vế, hãy đối chiếu hệ số ở bậc {degrees}.",
        )

    if module == "A":
        if fully_expanded(candidate):
            return "complete", "Đúng. Em đã khai triển và thu gọn đa thức."
        terms = [reduced_term_degree(term) for term in additive_terms(candidate.structure)]
        next_step = (
            "khai triển ngoặc hoặc tính các tích và lũy thừa"
            if None in terms else "gộp các hạng tử đồng dạng"
        )
    else:
        next_step = factor_work_remaining(candidate)
        if next_step is None:
            return "complete", "Đúng. Em đã phân tích đa thức thành nhân tử."
    if detect_repeat and ast.dump(previous.structure) == ast.dump(candidate.structure):
        return "repeat", REPEATED_STEP
    return "continue", f"Bước này đúng. Em hãy {next_step}."
