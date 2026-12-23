"""Gợi ý theo mẫu biểu thức sai thường gặp."""

import ast
from math import isqrt

from sympy import Poly, ZZ

from algebra.problems import problem_skill
from algebra.step_checker import Step, X, integer_literal, to_polynomial, unsigned

DIFFERENCE_SQUARE_HINTS = (
    "Em hãy khai triển bình phương trong dòng vừa nhập. "
    "Hệ số của x có giống hệ số của x trong bước đúng gần nhất không?",
    "Xét phần đa thức còn lại sau khi đưa hệ số chung ra ngoài, nếu có. "
    "Em có thể viết phần đó dưới dạng hiệu của hai bình phương không?",
    "Dùng công thức a² − b² = (a − b)(a + b). "
    "Em hãy tự chọn a, b phù hợp và giữ hệ số ngoài ngoặc nếu có.",
)


def matches_difference_square_error(candidate: Step, scale: int, root: int, leading: int = 1) -> bool:
    """Nhận mẫu k(ax−r)², kể cả dạng đã khai triển."""
    wrong_polynomial = Poly(scale * (leading * X - root) ** 2, X, domain=ZZ)
    return candidate.polynomial == wrong_polynomial

DISTRIBUTION_HINTS = (
    "Trong ngoặc có mấy hạng tử? Em hãy kiểm tra mỗi hạng tử đã được nhân "
    "với đơn thức ngoài ngoặc chưa.",
    "Tách phép nhân thành hai tích, mỗi tích ứng với một hạng tử trong ngoặc. "
    "Giữ dấu của từng hạng tử.",
    "Dùng quy tắc m(u + v) = mu + mv. Em hãy tự tính từng tích rồi thu gọn.",
)

MISSING_MIDDLE_HINTS = (
    "Thử viết bình phương thành tích của hai ngoặc giống nhau. "
    "Khi nhân hai ngoặc, có những tích nào chứa x bậc nhất?",
    "Hai tích chéo là các hạng tử đồng dạng. Em hãy cộng chúng lại "
    "và kiểm tra dấu của số hạng giữa.",
    "Dùng (u + v)² = u² + 2uv + v², với v mang dấu của hạng tử "
    "thứ hai trong ngoặc. Em hãy tự tính 2uv.",
)


PRODUCT_CROSS_HINTS = (
    "Em hãy kiểm tra các tích giữa một hạng tử chứa x ở ngoặc này "
    "và hạng tử không chứa x ở ngoặc kia.",
    "Khi cả hai ngoặc đều có hai hạng tử, em hãy liệt kê đủ bốn tích, "
    "rồi gộp hai tích chứa x bậc nhất.",
    "Với (ax + b)(cx + d), hai tích bậc nhất là (ax)d và b(cx). "
    "Em hãy tự tính hai tích với đúng dấu rồi cộng chúng.",
)


def expansion_hints(problem_id: str, previous: Step, candidate: Step) -> tuple[str, ...]:
    expected = previous.polynomial
    submitted = candidate.polynomial

    skill = problem_skill(problem_id)
    if skill == "A_DIST":
        for (power,), coefficient in expected.terms():
            omitted = coefficient * X**power
            if submitted == expected - Poly(omitted, X, domain=ZZ):
                return DISTRIBUTION_HINTS
    elif skill in ("A_SUM", "A_DIFF", "A_PRODUCT"):
        middle = expected.nth(1) * X
        if middle != 0 and submitted == expected - Poly(middle, X, domain=ZZ):
            return PRODUCT_CROSS_HINTS if skill == "A_PRODUCT" else MISSING_MIDDLE_HINTS
    return ()


CUBIC_MISSING_MIXED = (
    "Kiểm tra hai hạng tử giữa của lập phương. Em đã tính đủ hai tích có hệ số 3 chưa?",
    "Viết lập phương dưới dạng tích của ba ngoặc giống nhau rồi xét các tích chứa cả hai phần.",
    "Đối chiếu với a³ + 3a²b + 3ab² + b³, trong đó b mang dấu của phần thứ hai.",
)

CUBIC_SIGN = (
    "Kiểm tra lại dấu của hai hạng tử giữa. Dấu của b ảnh hưởng khác nhau đến b và b².",
    "Xét riêng 3a²b và 3ab² với b có dấu rồi đối chiếu hệ số ở từng bậc.",
    "Viết từng hạng tử của khai triển, giữ dấu trong ngoặc khi nâng lũy thừa.",
)

FACTOR_SIGN = (
    "Nhân ngược các nhân tử và so dấu của hạng tử lệch với biểu thức gốc.",
    "Kiểm tra tích nào tạo ra hạng tử lệch dấu. Chú ý dấu của từng hạng tử trong ngoặc.",
    "Đối chiếu theo bậc sau khi nhân lại để thử cách chọn dấu đã sửa.",
)


def cubic_error(previous, candidate):
    node = unsigned(previous.structure)
    if not isinstance(node, ast.BinOp) or not isinstance(node.op, ast.Pow):
        return ""
    if not integer_literal(node.right) or node.right.value != 3:
        return ""
    base = node.left
    if not isinstance(base, ast.BinOp) or not isinstance(base.op, (ast.Add, ast.Sub)):
        return ""

    a, b = to_polynomial(base.left), to_polynomial(base.right)
    if isinstance(base.op, ast.Sub):
        b = -b
    if a.is_zero or b.is_zero or len(a.terms()) != 1 or len(b.terms()) != 1 or a.degree() == b.degree():
        return ""
    sign = -1 if isinstance(previous.structure, ast.UnaryOp) and isinstance(previous.structure.op, ast.USub) else 1
    first, second = 3 * sign * a**2 * b, 3 * sign * a * b**2
    delta = previous.polynomial - candidate.polynomial
    if delta in (first, second, first + second):
        return "A_CUBE_MIXED"
    if delta in (2 * first, 2 * second, 2 * (first + second)):
        return "A_CUBE_SIGN"
    return ""


ERROR_LABELS = {
    "A_CUBE_MIXED": "Thiếu hạng tử giữa khi khai triển lập phương",
    "A_CUBE_SIGN": "Sai dấu hạng tử giữa khi khai triển lập phương",
    "B_FACTOR_SIGN": "Lệch dấu một hệ số sau khi nhân lại các nhân tử",
    "A_DIST_01": "Nhân phân phối thiếu hạng tử",
    "A_SQ_01": "Bỏ số hạng giữa khi khai triển bình phương",
    "A_PRODUCT_01": "Bỏ cả hai tích chéo khi nhân hai đa thức",
    "B_DSQ_01": "Nhầm hiệu hai bình phương với bình phương của hiệu",
}

ERROR_HINTS = {
    "A_CUBE_MIXED": CUBIC_MISSING_MIXED,
    "A_CUBE_SIGN": CUBIC_SIGN,
    "B_FACTOR_SIGN": FACTOR_SIGN,
    "A_DIST_01": DISTRIBUTION_HINTS,
    "A_SQ_01": MISSING_MIDDLE_HINTS,
    "A_PRODUCT_01": PRODUCT_CROSS_HINTS,
    "B_DSQ_01": DIFFERENCE_SQUARE_HINTS,
}


def match_error(
    problem_id: str, previous: Step, candidate: Step,
    scale: int | None, root: int | None,
) -> str:
    if scale is not None and root is not None:
        leading = isqrt(int(previous.polynomial.nth(2)) // scale)
        if matches_difference_square_error(candidate, scale, root, leading):
            return "B_DSQ_01"

    skill = problem_skill(problem_id)
    if skill in ("A_CUBE_SUM", "A_CUBE_DIFF"):
        return cubic_error(previous, candidate)
    if skill.startswith("B_"):
        expected, actual = previous.polynomial, candidate.polynomial
        delta = expected - actual
        if not delta.is_zero and len(delta.terms()) == 1:
            degree = delta.degree()
            if actual.nth(degree) == -expected.nth(degree):
                return "B_FACTOR_SIGN"

    hints = expansion_hints(problem_id, previous, candidate)
    if hints == DISTRIBUTION_HINTS:
        return "A_DIST_01"
    if hints == MISSING_MIDDLE_HINTS:
        return "A_SQ_01"
    if hints == PRODUCT_CROSS_HINTS:
        return "A_PRODUCT_01"
    return ""
