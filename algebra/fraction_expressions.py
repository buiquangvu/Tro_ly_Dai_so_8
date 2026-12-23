"""Parse bounded one-variable fraction expressions and track each division."""

import ast
import re
from dataclasses import dataclass
from functools import lru_cache
from math import gcd
from operator import add, sub

from sympy import Poly, ZZ

from algebra.fractions import introduces_exclusion
from algebra.step_checker import MAX_DEGREE, SUPERSCRIPTS, X, needs_multiplication, to_polynomial

TOKEN = re.compile(r"[0-9]+|x|\*\*|[+*/()^-]")
ONE = Poly(1, X, domain=ZZ)
MESSAGES = {
    "expression_minus_parentheses": "Kiểm tra dấu khi bỏ ngoặc sau dấu trừ. Mỗi hạng tử trong ngoặc đều đổi dấu.",
    "expression_domain_missing": "Còn thiếu giá trị làm một mẫu hoặc số chia ban đầu bằng 0.",
    "expression_domain_extra": "Có giá trị bị loại thừa. Hãy xét từng mẫu và số chia ban đầu.",
    "expression_domain_mixed": "Có giá trị bị loại thừa và có giá trị cần loại còn thiếu.",
    "expression_zero_divisor": "Bước này chứa phép chia cho biểu thức luôn bằng 0.",
    "expression_new_exclusion": "Bước này làm mất một giá trị x hợp lệ của biểu thức ban đầu.",
    "expression_value": "Bước này làm thay đổi giá trị của biểu thức. Hãy kiểm tra dấu, dấu ngoặc và phép tính vừa làm.",
}
HINTS = {
    "expression_minus_parentheses": ("Thử áp dụng A − (B + C) = A − B − C và A − (B − C) = A − B + C.",),
    "expression_zero_divisor": ("Kiểm tra mẫu hoặc số chia sau khi thu gọn. Chúng phải khác đa thức 0.",),
    "expression_new_exclusion": ("Tìm giá trị làm mẫu hoặc số chia mới bằng 0, rồi đối chiếu với điều kiện ban đầu.",),
    "expression_value": ("Đối chiếu phần vừa đổi dấu hoặc vừa quy đồng với dòng đúng gần nhất.",
                         "Khi bỏ ngoặc sau dấu trừ, đổi dấu từng số hạng bên trong."),
    "mixed": ("Em có thể xử lý một phần trong ngoặc trước, hoặc rút gọn nhân tử chung trong từng phân thức.",
              "Nếu thực hiện phép chia, hãy viết thành phép nhân với phân thức nghịch đảo và giữ điều kiện ban đầu."),
    "quick": ("Tìm các phân thức cùng mẫu hoặc các hạng tử có thể triệt tiêu để ghép trước.",
              "Thử dùng tính chất giao hoán, kết hợp hoặc phân phối để giảm số phép tính."),
}


class ZeroDivisor(ValueError):
    pass


@dataclass(frozen=True)
class RationalStep:
    numerator: Poly
    denominator: Poly
    restrictions: tuple[Poly, ...]


def parse_expression(source):
    if len(source) > 180:
        raise ValueError("Em hãy nhập một dòng không quá 180 ký tự.")
    normalized = re.sub(r"(?<=[0-9x)])([⁰¹²³⁴⁵⁶⁷⁸⁹]+)",
                        lambda match: "^" + match[0].translate(SUPERSCRIPTS), source)
    normalized = normalized.translate(str.maketrans("−×·÷", "-**/"))
    tokens = TOKEN.findall(normalized)
    if not tokens or "".join(tokens) != re.sub(r"\s+", "", normalized):
        raise ValueError("Chỉ dùng số nguyên, x, ngoặc và các dấu +, -, *, /, ^.")
    parts = [tokens[0]]
    for left, right in zip(tokens, tokens[1:]):
        if needs_multiplication(left, right):
            parts.append("*")
        parts.append(right)
    try:
        return ast.parse(" ".join(parts).replace("^", "**"), mode="eval").body
    except SyntaxError:
        raise ValueError("Em hãy kiểm tra lại dấu ngoặc và phép toán.") from None


def contains_division(node):
    return any(isinstance(item, ast.Div) for item in ast.walk(node))


def is_reduced(numerator, denominator):
    return (numerator.gcd(denominator).degree() == 0
            and gcd(int(numerator.content()), int(denominator.content())) == 1)


def evaluate(node):
    if not contains_division(node):
        return RationalStep(to_polynomial(node), ONE, ())
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
        value = evaluate(node.operand)
        numerator = -value.numerator if isinstance(node.op, ast.USub) else value.numerator
        return RationalStep(numerator, value.denominator, value.restrictions)
    if not isinstance(node, ast.BinOp) or not isinstance(node.op, (ast.Add, ast.Sub, ast.Mult, ast.Div)):
        raise ValueError("Trong bài luyện này, chỉ dùng lũy thừa cho đa thức.")

    left, right = evaluate(node.left), evaluate(node.right)
    p, q = left.numerator, left.denominator
    r, s = right.numerator, right.denominator
    restrictions = left.restrictions + right.restrictions
    if isinstance(node.op, ast.Div):
        if r.is_zero:
            raise ZeroDivisor()
        numerator, denominator = p * s, q * r
        if r.degree() > 0:
            restrictions += (r.sqf_part(),)
    elif isinstance(node.op, ast.Mult):
        numerator, denominator = p * r, q * s
    else:
        combine = add if isinstance(node.op, ast.Add) else sub
        numerator, denominator = combine(p * s, r * q), q * s

    factor = numerator.gcd(denominator)
    numerator, denominator = numerator.exquo(factor), denominator.exquo(factor)
    if any(poly.degree() > MAX_DEGREE or any(abs(c) > 10**30 for c in poly.coeffs())
           for poly in (numerator, denominator)):
        raise ValueError("Biểu thức vượt quá giới hạn của bài luyện.")
    return RationalStep(numerator, denominator, restrictions)


@lru_cache(maxsize=32)
def original_expression(problem):
    result = evaluate(parse_expression(problem.expression))
    original_domain = ONE
    for restriction in result.restrictions:
        original_domain = original_domain.lcm(restriction)
    return result, original_domain


def unchanged_second_sign(previous, candidate):
    if not isinstance(previous, ast.BinOp) or not isinstance(previous.op, ast.Sub):
        return False
    inner = previous.right
    if not isinstance(inner, ast.BinOp) or not isinstance(inner.op, (ast.Add, ast.Sub)):
        return False
    faulty = ast.BinOp(left=ast.BinOp(left=previous.left, op=ast.Sub(), right=inner.left),
                       op=inner.op, right=inner.right)
    try:
        wrong = evaluate(faulty)
    except ValueError:
        return False
    return candidate.numerator * wrong.denominator == wrong.numerator * candidate.denominator


def check_expression(problem, previous, source):
    node = parse_expression(source)
    try:
        candidate = evaluate(node)
    except ZeroDivisor:
        return "expression_zero_divisor"
    original, original_domain = original_expression(problem)
    if any(introduces_exclusion(item, original_domain) for item in candidate.restrictions):
        return "expression_new_exclusion"
    previous_node = parse_expression(previous)
    if candidate.numerator * original.denominator != original.numerator * candidate.denominator:
        if unchanged_second_sign(previous_node, candidate):
            return "expression_minus_parentheses"
        return "expression_value"
    if ast.dump(node) == ast.dump(previous_node):
        return "repeat"
    if not contains_division(node):
        return "complete"
    # A final result is a single reduced fraction of two polynomials.
    quotient = node.operand if isinstance(node, ast.UnaryOp) else node
    if isinstance(quotient, ast.BinOp) and isinstance(quotient.op, ast.Div):
        if not (contains_division(quotient.left) or contains_division(quotient.right)):
            if is_reduced(to_polynomial(quotient.left), to_polynomial(quotient.right)):
                return "complete"
    return "continue"


def latex_expression(node):
    """Render the trusted bank expressions preserving the operation tree."""
    if isinstance(node, ast.Constant):
        return str(node.value)
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.UnaryOp):
        sign = "-" if isinstance(node.op, ast.USub) else "+"
        return sign + grouped(node.operand)
    left, right = latex_expression(node.left), latex_expression(node.right)
    if isinstance(node.op, ast.Div):
        return rf"\frac{{{left}}}{{{right}}}"
    if isinstance(node.op, ast.Pow):
        return grouped(node.left) + rf"^{{{right}}}"
    if isinstance(node.op, ast.Mult):
        return grouped(node.left) + r"\cdot " + grouped(node.right)
    sign = "+" if isinstance(node.op, ast.Add) else "-"
    return left + sign + grouped(node.right)


def grouped(node):
    text = latex_expression(node)
    if isinstance(node, ast.UnaryOp) or (isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Add, ast.Sub))):
        return rf"\left({text}\right)"
    return text
