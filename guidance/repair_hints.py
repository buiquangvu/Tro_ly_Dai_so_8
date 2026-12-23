"""Chẩn đoán bổ sung cho luồng luyện tập Mốc 38."""

import ast
from math import isqrt, prod

from algebra.step_checker import X, to_polynomial

GCF_TERM_ERROR = "B_GCF_UNDIVIDED_TERM"
SIGN_ERROR = "A_COLLECT_MINUS_GROUP"
SAME_SIGN_ERROR = "B_DSQ_POSITIVE_SQUARE"
REPAIR_ERROR_LABELS = {
    GCF_TERM_ERROR: "Có thể quên chia một hạng tử cho nhân tử chung",
    SIGN_ERROR: "Mẫu có thể quên đổi dấu khi bỏ ngoặc",
    SAME_SIGN_ERROR: "Hai nhân tử cùng dấu trong hiệu hai bình phương",
}
SIGN_HINTS = (
    {
        "A": "Dấu trừ trước ngoặc tác động lên những hạng tử nào trong ngoặc?",
        "B": "Em hãy so dấu của từng hạng tử trong ngoặc với dòng vừa viết.",
    },
    {
        "A": "Xem dấu trừ trước ngoặc như phép nhân với −1, rồi xét từng hạng tử.",
        "B": "Nếu có ngoặc lồng, xét từng dấu trừ và dấu của hạng tử sau mỗi lần bỏ ngoặc.",
    },
    {
        "A": "Dùng −(u − v) = −u + v và −(u + v) = −u − v, rồi tự bỏ ngoặc.",
        "B": "Hạng tử dương đổi thành âm và hạng tử âm đổi thành dương. Sau đó gộp hạng tử đồng dạng.",
    },
)


def grouped_subtractions(node, sign=1):
    """Tìm nhóm bị trừ, giữ dấu của biểu thức bao quanh nhóm."""
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
        group = node.operand
        if isinstance(group, ast.BinOp) and isinstance(group.op, (ast.Add, ast.Sub)):
            yield group, sign
        yield from grouped_subtractions(group, -sign)
    elif isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Add, ast.Sub)):
        yield from grouped_subtractions(node.left, sign)
        right = node.right
        if isinstance(node.op, ast.Sub):
            if isinstance(right, ast.BinOp) and isinstance(right.op, (ast.Add, ast.Sub)):
                yield right, sign
            yield from grouped_subtractions(right, -sign)
        else:
            yield from grouped_subtractions(right, sign)


def matches_minus_group_error(previous, candidate):
    difference = candidate.polynomial - previous.polynomial
    if difference.is_zero:
        return False
    for group, sign in grouped_subtractions(previous.structure):
        left = to_polynomial(group.left)
        right = to_polynomial(group.right)
        if isinstance(group.op, ast.Sub):
            right = -right
        factor = 2 * sign
        if difference in (factor * left, factor * right, factor * (left + right)):
            return True
    return False


def matches_positive_square_error(previous, candidate, scale, root):
    if scale is None or root is None:
        return False
    leading = isqrt(int(previous.polynomial.nth(2)) // scale)
    return candidate.polynomial.as_expr() == (scale * (leading * X + root)**2).expand()


GCF_TERM_HINTS = (
    {
        "A": "Em hãy đối chiếu từng hạng tử trong ngoặc với hạng tử gốc sau khi chia cho nhân tử ngoài ngoặc.",
        "B": "Nhân trở lại từng hạng tử trong ngoặc. Hệ số hoặc số mũ nào chưa khớp với đề?",
    },
    {
        "A": "Chia riêng từng hạng tử cho nhân tử chung, rồi mới ghép các thương vào ngoặc.",
        "B": "Với mỗi phép chia đơn thức, chia hai hệ số và trừ số mũ của x.",
    },
    {
        "A": "Sau khi sửa, nhân phân phối để kiểm tra lại từng bậc của đa thức.",
        "B": "Đối chiếu cả dấu, hệ số và số mũ sau khi nhân lại.",
    },
)


def product_parts(node):
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Mult):
        yield from product_parts(node.left)
        yield from product_parts(node.right)
    else:
        yield node


def matches_undivided_term(previous, candidate):
    """Nhận mẫu đã đặt nhân tử chung nhưng giữ nguyên đúng một hạng tử."""
    parts = list(product_parts(candidate.structure))
    terms = previous.polynomial.terms()
    if len(parts) < 2 or len(terms) < 2 or candidate.polynomial == previous.polynomial:
        return False

    inside = [
        part for part in parts
        if isinstance(part, ast.BinOp) and isinstance(part.op, (ast.Add, ast.Sub))
    ]
    if len(inside) != 1:
        return False
    factor = prod(to_polynomial(part) for part in parts if part is not inside[0])
    if factor.is_zero or len(factor.terms()) != 1:
        return False
    ((power,), coefficient), = factor.terms()
    if (power == 0 and abs(coefficient) == 1) or any(
        exponent < power or value % coefficient for (exponent,), value in terms
    ):
        return False

    # Giữ nguyên t trong ngoặc làm tăng đa thức thêm (factor - 1) * t.
    return any(
        candidate.polynomial == previous.polynomial + (factor - 1) * value * X**exponent
        for (exponent,), value in terms
    )
