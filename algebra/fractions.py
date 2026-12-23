"""Exact checks for single-variable algebraic fractions over the reals."""

import ast
import re
from dataclasses import dataclass
from math import gcd

from sympy import oo

from algebra.step_checker import parse_step, to_polynomial


@dataclass(frozen=True)
class FractionProblem:
    code: str
    numerator: str
    denominator: str
    excluded: tuple[int, ...]
    skill: str


@dataclass(frozen=True)
class FractionOperation(FractionProblem):
    right_numerator: str
    right_denominator: str
    sign: str

    @property
    def denominators(self):
        return self.denominator, self.right_denominator

    @property
    def needs_common(self):
        return self.sign in ("+", "-")

    def reference(self, sign):
        left, right = self.denominators
        if sign == "*":
            return f"({self.numerator})*({self.right_numerator})", f"({left})*({right})"
        if sign == "/":
            return f"({self.numerator})*({right})", f"({left})*({self.right_numerator})"
        return (
            f"({self.numerator})*({right}){sign}({self.right_numerator})*({left})",
            f"({left})*({right})",
        )


@dataclass(frozen=True)
class FractionFoundation(FractionProblem):
    comparison: tuple[str, str] | None = None
    point: int | None = None


@dataclass(frozen=True)
class FractionExpression:
    code: str
    expression: str
    excluded: tuple[int, ...]
    skill: str


PROBLEMS = (
    FractionProblem("P01", "x^2-1", "x-1", (1,), "factor"),
    FractionProblem("P02", "6x^2", "9x", (0,), "monomial"),
    FractionProblem("P03", "x^2-4", "x^2-x-2", (-1, 2), "two_roots"),
    FractionProblem("P04", "(x-3)^2", "x^2-9", (-3, 3), "two_roots"),
    FractionProblem("P05", "x^3+x", "x^2+1", (), "all_real"),
    FractionProblem("P06", "x^2+4x+4", "x^2+2x", (-2, 0), "two_roots"),
    FractionProblem("P07", "2x^2-18", "4x-12", (3,), "factor"),
    FractionProblem("P08", "x^2-9", "x^2+6x+9", (-3,), "factor"),
    FractionProblem("P09", "x^2-x^2", "x-4", (4,), "factor"),
    FractionProblem("P10", "x^3-x", "x^2-1", (-1, 1), "two_roots"),
    FractionProblem("P11", "12x^3", "8x^2", (0,), "monomial"),
    FractionProblem("P12", "x^4-1", "x^2+1", (), "all_real"),
    FractionOperation("P13", "1", "x", (0, 1), "common", "2", "x-1", "+"),
    FractionOperation("P14", "2", "x", (-1, 0), "common", "3", "x(x+1)", "+"),
    FractionOperation("P15", "1", "x-2", (-2, 2), "common", "x", "x^2-4", "+"),
    FractionOperation("P16", "1", "x", (0, 1), "add", "1", "x-1", "+"),
    FractionOperation("P17", "2", "x-1", (-1, 1), "add", "x", "x^2-1", "+"),
    FractionOperation("P18", "x", "x+1", (-1,), "add", "1", "x+1", "+"),
    FractionOperation("P19", "1", "x", (0, 1), "subtract", "1", "x-1", "-"),
    FractionOperation("P20", "x", "x-1", (-1, 1), "subtract", "x+2", "x+1", "-"),
    FractionOperation("P21", "x+2", "x-2", (2,), "subtract", "4", "x-2", "-"),
    FractionOperation("P22", "x+1", "x", (0, 1), "multiply", "x", "x-1", "*"),
    FractionOperation("P23", "x^2-4", "x+3", (-3, 2), "multiply", "2", "x-2", "*"),
    FractionOperation("P24", "3x", "4(x-1)", (0, 1), "multiply", "8(x-1)", "9x", "*"),
    FractionOperation("P25", "(x-2)^2", "x+2", (-2, 2), "multiply", "x+2", "x^2-4", "*"),
    FractionOperation("P26", "x^2-1", "x^2+1", (-1,), "multiply", "x^2+1", "x+1", "*"),
    FractionOperation("P27", "x^2+x", "x-1", (-1, 1), "multiply", "x-1", "(x+1)^2", "*"),
    FractionOperation("P28", "x+1", "x-2", (-1, 2, 3), "divide", "x+1", "x-3", "/"),
    FractionOperation("P29", "x", "x-1", (0, 1), "divide", "2x", "x-1", "/"),
    FractionOperation("P30", "x^2-4", "x+1", (-1, 2), "divide", "x-2", "x+1", "/"),
    FractionOperation("P31", "3x", "x+2", (-2, 0, 1), "divide", "x(x-1)", "2(x+2)", "/"),
    FractionOperation("P32", "x-1", "x", (-1, 0, 1), "divide", "x^2-1", "x^2", "/"),
    FractionOperation("P33", "x+2", "x^2+1", (-2,), "divide", "x^2+1", "x+2", "/"),
    FractionFoundation("P34", "x+2", "x-1", (1,), "recognize"),
    FractionFoundation("P35", "3x-1", "1", (), "recognize"),
    FractionFoundation("P36", "x", "x-x", (), "recognize"),
    FractionFoundation("P37", "0", "x^2+1", (), "recognize"),
    FractionFoundation("P38", "x+1", "x-2", (2,), "domain"),
    FractionFoundation("P39", "1", "(x+2)^2", (-2,), "domain"),
    FractionFoundation("P40", "x", "x(x-3)", (0, 3), "domain"),
    FractionFoundation("P41", "x-1", "x^2+4", (), "domain"),
    FractionFoundation("P42", "x^2-1", "x-1", (1,), "equality", ("x+1", "1")),
    FractionFoundation("P43", "2x", "2(x-1)", (1,), "equality", ("x", "x-1")),
    FractionFoundation("P44", "x+1", "x-1", (-1, 1), "equality", ("x-1", "x+1")),
    FractionFoundation("P45", "x", "x-2", (2,), "equality", ("x+1", "x-2")),
    FractionFoundation("P46", "x^2-1", "x-1", (1,), "evaluate", point=1),
    FractionFoundation("P47", "x+1", "x-2", (2,), "evaluate", point=0),
    FractionFoundation("P48", "x^2-4", "x+2", (-2,), "evaluate", point=2),
    FractionFoundation("P49", "2x+1", "x^2+1", (), "evaluate", point=-2),
    FractionExpression("P50", "1/x+1/(x+1)-1/x", (-1, 0), "mixed"),
    FractionExpression("P51", "(1/(x-1)+1/(x+1))*((x^2-1)/2)", (-1, 1), "mixed"),
    FractionExpression("P52", "(x/(x-1)-1)/(1/(x-1))", (1,), "mixed"),
    FractionExpression("P53", "(1/x-1/(x+1))/(1/(x*(x+1)))", (-1, 0), "mixed"),
    FractionExpression("P54", "1/(x-2)-(1/(x-2)-1/(x+2))", (-2, 2), "mixed"),
    FractionExpression("P55", "(x/(x-1)+1)/(x+1)", (-1, 1), "mixed"),
    FractionExpression("P56", "x/(x+2)+2/(x+2)+1/(x-1)", (-2, 1), "quick"),
    FractionExpression("P57", "(x-1)/(x+1)*(1/(x-1)+2/(x-1))", (-1, 1), "quick"),
    FractionExpression("P58", "((x+1)/(x-2))*((x-2)/(x+1))+2/(x-2)", (-1, 2), "quick"),
    FractionExpression("P59", "(x-1)/(x+1)+(x+1)/(x-1)-4/(x^2-1)", (-1, 1), "quick"),
    FractionExpression("P60", "(1/x+1/(x+1))-(1/(x+1)+1/x)", (-1, 0), "quick"),
    FractionExpression("P61", "(x/(x+1)+1/(x+1))/(x/(x-1))", (-1, 0, 1), "quick"),
    FractionFoundation("P62", "x^2-9", "x-3", (3,), "evaluate", point=3),
    FractionFoundation("P63", "x^2-4", "x-2", (2,), "equality", ("x+2", "1")),
    FractionProblem("P64", "12x^3", "18x", (0,), "monomial"),
    FractionProblem("P65", "18x^4", "24x^3", (0,), "monomial"),
    FractionProblem("P66", "x^3-8", "x^2-4", (-2, 2), "factor"),
    FractionProblem("P67", "(x-1)^2*(x+3)", "x^3+x^2-5x+3", (-3, 1), "two_roots"),
    FractionOperation("P68", "x", "x-2", (-2, 2), "common", "1", "x^2-4", "+"),
    FractionOperation("P69", "3", "2(x-1)^2", (-1, 1), "common", "x", "3(x^2-1)", "+"),
    FractionOperation("P70", "1", "x+2", (-2, 2), "add", "2", "x-2", "+"),
    FractionOperation("P71", "x+1", "x^2-4", (-2, 2), "add", "x-1", "x^2+4x+4", "+"),
    FractionOperation("P72", "1", "x-3", (-3, 3), "subtract", "x+1", "x+3", "-"),
    FractionOperation("P73", "x", "x^2-1", (-1, 1), "subtract", "x+2", "(x+1)^2", "-"),
    FractionOperation("P74", "x^3-8", "x^2-4", (-2, 2), "multiply", "x+2", "x^2+2x+4", "*"),
    FractionOperation("P75", "x-3", "x+1", (-1, 3), "divide", "2(x-3)", "x+1", "/"),
    FractionOperation("P76", "x^3-8", "x^2-4", (-2, -1, 1, 2), "divide", "x^2+2x+4", "x^2-1", "/"),
    FractionFoundation("P77", "1", "(x^2-4)(x-2)", (-2, 2), "domain"),
    FractionFoundation("P78", "x^3-8", "x-2", (2,), "equality", ("x^2+2x+4", "1")),
    FractionFoundation("P79", "x^3-8", "x^2-4", (-2, 2), "evaluate", point=2),
    FractionExpression("P80", "(1/(x-2)+1/(x+2))/(x/(x^2-4))", (-2, 0, 2), "mixed"),
    FractionExpression("P81", "((x^2-9)/(x-3)-(x+3))*(1/(x+1))+1/(x-3)", (-1, 3), "quick"),
    FractionProblem("P82", "2x^2+x", "x^2+x", (-1, 0), "factor"),
    FractionProblem("P83", "3x^2+2x", "x^2+2x", (-2, 0), "factor"),
    FractionOperation("P84", "3", "2(x+2)^2", (-2, 2), "common", "x", "3(x^2-4)", "+"),
    FractionOperation("P85", "2x", "x+1", (-1, 0), "divide", "4x", "x+1", "/"),
    FractionOperation("P86", "1", "x+3", (-3,), "common", "2", "x+3", "+"),
    FractionOperation("P87", "2", "x", (0,), "multiply", "x", "3", "*"),
    FractionProblem("P88", "x^3-x^2-8x+12", "x^3+4x^2-3x-18", (-3, 2), "factor"),
    FractionOperation("P89", "1", "(x-2)^2", (-2, 2), "subtract", "x+2", "x^2-4", "-"),
    FractionOperation("P90", "1", "(x-1)^2", (-1, 1), "add", "2", "x^2-1", "+"),
    FractionProblem("P91", "x-3", "(x-3)(x+2)", (-2, 3), "two_roots"),
    FractionFoundation("P92", "x+4", "(x^2-9)^2(x+4)", (-4, -3, 3), "domain"),
)
BY_CODE = {problem.code: problem for problem in PROBLEMS}
SKILL_NAMES = {
    "factor": "Phân tích thành nhân tử",
    "monomial": "Rút gọn nhân tử đơn thức",
    "two_roots": "Mẫu có hai nghiệm thực",
    "all_real": "Mẫu không có nghiệm thực",
    "common": "Quy đồng hai phân thức",
    "add": "Cộng hai phân thức",
    "subtract": "Trừ hai phân thức",
    "multiply": "Nhân hai phân thức",
    "divide": "Chia hai phân thức",
    "recognize": "Nhận biết phân thức, tử thức và mẫu thức",
    "domain": "Tìm điều kiện xác định",
    "equality": "Xét hai phân thức bằng nhau",
    "evaluate": "Tính giá trị tại một điểm",
    "mixed": "Biểu thức phân thức tổng hợp",
    "quick": "Tính nhanh với phân thức",
}

MESSAGES = {
    "cancel_terms": "Bước này giống việc bỏ cùng một hạng tử ở tử và mẫu. Chỉ khử được nhân tử chung sau khi viết thành tích.",
    "missing_power": "Mẫu chung đã chứa các nhân tử cần có nhưng còn thiếu số mũ của một nhân tử lặp.",
    "inverted_wrong_fraction": "Có vẻ em đã đảo phân thức thứ nhất. Hãy giữ phân thức thứ nhất và đảo số chia.",
    "reciprocal_new_exclusion": "Phân thức nghịch đảo vừa viết có mẫu bằng 0 tại một giá trị được phép ban đầu.",
    "missing_divisor_domain": "Còn thiếu giá trị làm phân thức đứng sau dấu chia bằng 0.",
    "missing_division_domain": "Còn thiếu điều kiện. Hãy xét cả hai mẫu ban đầu và tử của số chia.",
    "extra_division_domain": "Có giá trị bị loại dù cả hai mẫu và tử của số chia đều khác 0 tại đó.",
    "wrong_division_domain": "Có giá trị bị loại thừa hoặc thiếu. Hãy kiểm tra hai mẫu và tử của số chia.",
    "wrong_reciprocal": "Hãy đổi chỗ tử và mẫu của phân thức đứng sau dấu chia.",

    "missing_domain": "Còn thiếu giá trị làm ít nhất một mẫu ban đầu bằng 0.",
    "extra_domain": "Có giá trị được loại nhưng không làm mẫu ban đầu bằng 0.",
    "wrong_domain": "Có giá trị cần loại còn thiếu và có giá trị bị loại thừa.",
    "zero_denominator": "Mẫu bằng đa thức 0, nên phân thức không xác định.",
    "new_exclusion": "Mẫu mới bằng 0 ở một giá trị vẫn hợp lệ trong đề bài.",
    "not_equivalent": "Bước này làm thay đổi giá trị phân thức. Hãy đối chiếu tích chéo.",
    "missing_factor": "Mẫu chung còn thiếu nhân tử hoặc hệ số để chia hết cho cả hai mẫu ban đầu.",
    "unscaled_numerator": "Khi nhân mẫu với một nhân tử, em cần nhân cả tử tương ứng với nhân tử đó.",
    "wrong_common_numerator": "Có tử sau quy đồng làm thay đổi giá trị của phân thức ban đầu.",
    "subtraction_sign": "Hãy trừ toàn bộ tử của phân thức thứ hai. Nếu tử có nhiều hạng tử, đổi dấu từng hạng tử.",
    "common_complete": "Hai phân thức đã được quy đồng và giữ nguyên điều kiện xác định.",
    "repeat": "Em vừa nộp lại bước đúng gần nhất.",
    "continue": "Bước biến đổi đúng. Em hãy rút gọn tiếp.",
    "complete": "Phân thức đã tối giản và giữ nguyên điều kiện xác định ban đầu.",
}
HINTS = {
    "cancel_terms": ("Nếu tử hoặc mẫu đang là tổng, hãy đặt nhân tử chung trước. Sau đó đối chiếu hai tích chéo.",),
    "missing_power": ("Viết mỗi mẫu dưới dạng tích lũy thừa và lấy số mũ lớn nhất của từng nhân tử.",),
    "inverted_wrong_fraction": ("Xác định phân thức nằm sau dấu chia. Chỉ đổi chỗ tử và mẫu ở phân thức này.",),
    "reciprocal_new_exclusion": ("So nghiệm của mẫu mới với các nghiệm của hai mẫu cũ và tử của số chia.",),
    "missing_divisor_domain": ("Ngoài hai mẫu, hãy tìm nghiệm của tử của số chia để loại trường hợp chia cho 0.",),
    "missing_division_domain": ("Lập ba điều kiện: hai mẫu khác 0 và tử của số chia khác 0.",),
    "extra_division_domain": ("Thế từng giá trị đã loại vào hai mẫu và tử của số chia, rồi giữ lại những giá trị làm ít nhất một biểu thức bằng 0.",),
    "wrong_division_domain": ("Tìm riêng nghiệm của hai mẫu và của tử số chia, sau đó gộp chúng.",),
    "division_condition": ("Số chia phải xác định và khác 0. Hãy xét hai mẫu ban đầu và tử của số chia.",),
    "reciprocal": ("Giữ phân thức thứ nhất và đổi chỗ tử, mẫu của phân thức thứ hai.",),
    "wrong_reciprocal": ("Mẫu cũ của số chia trở thành tử mới, còn tử cũ trở thành mẫu mới.",),
    "combine_product": ("Nhân tử với tử, mẫu với mẫu. Phân tích thành nhân tử rồi chỉ khử nhân tử chung của cả tử và mẫu.",),

    "operation_condition": ("Tìm nghiệm của từng mẫu ban đầu rồi gộp các giá trị cần loại.",),
    "common": ("Chọn một mẫu chia hết cho cả hai mẫu. Chia mẫu chung cho từng mẫu để tìm nhân tử phụ.",),
    "missing_factor": ("Phân tích hai mẫu thành nhân tử. Với mỗi nhân tử, lấy số mũ lớn nhất xuất hiện ở hai mẫu.",),
    "unscaled_numerator": ("Chia mẫu chung cho mẫu cũ. Nhân tử cũ với thương vừa tìm.",),
    "wrong_common_numerator": ("Tính riêng từng tử mới bằng tử cũ nhân với thương của mẫu chung và mẫu cũ.",),
    "subtraction_sign": ("Giữ mẫu chung và đặt tử thứ hai trong ngoặc sau dấu trừ.",),
    "combine_add": ("Giữ mẫu chung rồi cộng hai tử đã quy đồng.",),
    "combine_subtract": ("Giữ mẫu chung rồi trừ hai tử đã quy đồng. Chú ý dấu trước ngoặc.",),
    "condition": (
        "Tìm các giá trị thực làm mẫu ban đầu bằng 0.",
        "Hãy đặt mẫu ban đầu bằng 0. Nếu mẫu là tích, xét khi từng nhân tử bằng 0.",
    ),
    "missing_domain": ("Thử kiểm tra từng nhân tử của mẫu ban đầu. Một mẫu có thể có nhiều nghiệm.",),
    "extra_domain": ("Thế từng giá trị em loại vào mẫu ban đầu. Chỉ loại khi mẫu bằng 0.",),
    "wrong_domain": ("Tìm nghiệm của mẫu ban đầu rồi đối chiếu từng giá trị trong câu trả lời.",),
    "new_exclusion": ("So các nghiệm thực của mẫu mới với các giá trị đã loại từ đầu.",),
    "zero_denominator": ("Kiểm tra lại phép khử để mẫu mới là một đa thức khác 0.",),
    "not_equivalent": (
        "Chỉ khử nhân tử chung của cả tử và mẫu.",
        "Nhân chéo tử cũ với mẫu mới và tử mới với mẫu cũ, rồi so sánh hai tích.",
    ),
    "simplify": (
        "Tìm nhân tử chung giữa tử và mẫu.",
        "Thử đặt nhân tử chung hoặc dùng hằng đẳng thức rồi rút gọn hệ số còn chung.",
    ),
}


def parse_excluded(text):
    if len(text) > 100:
        raise ValueError("Nhập điều kiện ngắn hơn.")
    cleaned = text.strip().casefold().replace("−", "-").replace("≠", "!=")
    if cleaned in ("r", "ℝ", "mọi x"):
        return frozenset()
    groups = re.split(r"[,;]", cleaned)
    values = [re.fullmatch(r"(?:x\s*!=\s*)?([+-]?[0-9]{1,8})", item.strip()) for item in groups]
    if not all(values):
        raise ValueError("Nhập các số nguyên, ví dụ -1, 2 hoặc x != -1; x != 2. Nhập R nếu mọi x đều hợp lệ.")
    return frozenset(int(item[1]) for item in values)


def check_domain(problem, answer):
    expected, actual = set(problem.excluded), parse_excluded(answer)
    if actual == expected:
        return "correct"
    if isinstance(problem, FractionOperation) and problem.sign == "/":
        if actual < expected:
            denominators = [parse_step(item).polynomial for item in problem.denominators]
            if all(all(poly.eval(value) != 0 for poly in denominators) for value in expected - actual):
                return "missing_divisor_domain"
            return "missing_division_domain"
        return "extra_division_domain" if actual > expected else "wrong_division_domain"
    if isinstance(problem, FractionExpression):
        if actual < expected:
            return "expression_domain_missing"
        return "expression_domain_extra" if actual > expected else "expression_domain_mixed"
    if actual < expected:
        return "missing_domain"
    if actual > expected:
        return "extra_domain"
    return "wrong_domain"


def check_reciprocal(problem, numerator, denominator):
    p, q = (parse_step(item).polynomial for item in (numerator, denominator))
    a, b, c, d = (parse_step(item).polynomial for item in (
        problem.numerator, problem.denominator, problem.right_numerator, problem.right_denominator,
    ))
    if q.is_zero:
        return "zero_denominator"
    if q.degree() > 4:
        raise ValueError("Nhập mẫu nghịch đảo có bậc tối đa 4.")
    if p * c == q * d:
        return "reciprocal_new_exclusion" if introduces_exclusion(q, b * c * d) else "correct"
    if p * a == q * b:
        return "inverted_wrong_fraction"
    return "wrong_reciprocal"


def check_common_denominator(problem, left_top, right_top, denominator):
    common = parse_step(denominator).polynomial
    if common.is_zero:
        return "zero_denominator"
    if common.degree() > 4:
        raise ValueError("Nhập mẫu chung có bậc tối đa 4.")
    original = [parse_step(item).polynomial for item in problem.denominators]
    multipliers = [common.div(item, auto=False) for item in original]
    if any(not remainder.is_zero for _, remainder in multipliers):
        distinct = common.sqf_part()
        if all(distinct.gcd(item.sqf_part()).degree() == item.sqf_part().degree() for item in original):
            if any(not common.primitive()[1].rem(item.primitive()[1]).is_zero for item in original):
                return "missing_power"
        return "missing_factor"
    if introduces_exclusion(common, original[0] * original[1]):
        return "new_exclusion"
    submitted = [parse_step(item).polynomial for item in (left_top, right_top)]
    old_tops = [parse_step(item).polynomial for item in (problem.numerator, problem.right_numerator)]
    wrong = [(actual, old) for actual, old, (factor, _) in zip(submitted, old_tops, multipliers)
             if actual != old * factor]
    if wrong:
        return "unscaled_numerator" if any(actual == old for actual, old in wrong) else "wrong_common_numerator"
    return "correct"


def introduces_exclusion(denominator, original):
    unique = denominator.sqf_part()
    outside = unique.exquo(unique.gcd(original))
    return outside.degree() > 0 and outside.count_roots(-oo, oo) > 0


def additive_terms(node, sign=1):
    if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Add, ast.Sub)):
        yield from additive_terms(node.left, sign)
        yield from additive_terms(node.right, -sign if isinstance(node.op, ast.Sub) else sign)
    else:
        yield sign * to_polynomial(node)


def cancels_additive_term(previous, top, bottom):
    old_top, old_bottom = (parse_step(part) for part in previous)
    removed = old_top.polynomial - top
    if removed.is_zero or old_bottom.polynomial - bottom != removed:
        return False
    numerator_terms = list(additive_terms(old_top.structure))
    denominator_terms = list(additive_terms(old_bottom.structure))
    return (len(numerator_terms) > 1 and len(denominator_terms) > 1
            and removed in numerator_terms and removed in denominator_terms)


def fraction_step(problem, previous, numerator, denominator, *, common=None):
    """Check value and domain independently before testing reduced form."""
    top, bottom = parse_step(numerator), parse_step(denominator)
    p, q = top.polynomial, bottom.polynomial
    if q.is_zero:
        return "zero_denominator"
    if q.degree() > 4:
        raise ValueError("Bài thí điểm hỗ trợ mẫu bậc tối đa 4.")
    original = (problem.reference(problem.sign) if isinstance(problem, FractionOperation)
                else (problem.numerator, problem.denominator))
    original_p, original_q = (parse_step(item).polynomial for item in original)
    original_domain = original_q
    if isinstance(problem, FractionOperation) and problem.sign == "/":
        original_domain *= parse_step(problem.right_denominator).polynomial
    if introduces_exclusion(q, original_domain):
        return "new_exclusion"
    if p * original_q != original_p * q:
        if previous is None and isinstance(problem, FractionOperation) and problem.sign == "-":
            if common:
                left, right, bottom = (parse_step(item).polynomial for item in common)
                difference = p * bottom - (left - right) * q
            else:
                right = (parse_step(problem.right_numerator).polynomial
                         * parse_step(problem.denominator).polynomial)
                difference = p * original_q - original_p * q
            changed_signs, remainder = difference.div(q.mul_ground(2), auto=False)
            if remainder.is_zero and not changed_signs.is_zero and all(
                coefficient == right.coeff_monomial(monomial)
                for monomial, coefficient in changed_signs.terms()
            ):
                return "subtraction_sign"
        if previous is not None and cancels_additive_term(previous, p, q):
            return "cancel_terms"
        return "not_equivalent"
    if previous is not None and (numerator.strip(), denominator.strip()) == tuple(previous):
        return "repeat"
    common = p.gcd(q)
    if common.degree() == 0 and gcd(int(p.content()), int(q.content())) == 1:
        return "complete"
    return "continue"


def next_problem(problem, error):
    same_skill = [item for item in PROBLEMS if item != problem and item.skill == problem.skill]
    if ASSIGNED_ERROR_CODES.get(error, "").startswith("F_DOMAIN_") or error == "new_exclusion":
        matching = [item for item in same_skill if len(item.excluded) == len(problem.excluded)]
        if matching:
            return matching[0]
    return same_skill[0]

FOUNDATION_ERROR_CODES = {
    "recognition": "F_FOUND_RECOGNITION",
    "parts": "F_FOUND_PARTS",
    "cross_products": "F_FOUND_CROSS_PRODUCTS",
    "equal_value": "F_FOUND_EQUAL_VALUE",
    "equal_domain": "F_FOUND_EQUAL_DOMAIN",
    "substitution": "F_FOUND_SUBSTITUTION",
    "undefined_value": "F_FOUND_UNDEFINED",
    "computed_value": "F_FOUND_VALUE",
}


EXPRESSION_ERROR_CODES = {
    "expression_domain_missing": "F_DOMAIN_EXPR_MISSING",
    "expression_domain_extra": "F_DOMAIN_EXPR_EXTRA",
    "expression_domain_mixed": "F_DOMAIN_EXPR_MIXED",
    "expression_zero_divisor": "F_EXPR_ZERO_DIVISOR",
    "expression_new_exclusion": "F_EXPR_NEW_EXCLUSION",
    "expression_value": "F_EXPR_VALUE",
    "expression_minus_parentheses": "F_EXPR_MINUS_PARENTHESES",
}

ASSIGNED_ERROR_CODES = {
    "cancel_terms": "F_STEP_CANCEL_TERMS",
    "missing_power": "F_COMMON_MISSING_POWER",
    "inverted_wrong_fraction": "F_COMBINE_INVERTED_FIRST",
    "reciprocal_new_exclusion": "F_COMBINE_RECIPROCAL_EXCLUSION",
    **EXPRESSION_ERROR_CODES,
    **FOUNDATION_ERROR_CODES,
    "missing_divisor_domain": "F_DOMAIN_DIVISOR_ZERO",
    "missing_division_domain": "F_DOMAIN_DIVISION_MISSING",
    "extra_division_domain": "F_DOMAIN_DIVISION_EXTRA",
    "wrong_division_domain": "F_DOMAIN_DIVISION_MIXED",
    "wrong_reciprocal": "F_COMBINE_RECIPROCAL",

    "missing_domain": "F_DOMAIN_MISSING",
    "extra_domain": "F_DOMAIN_EXTRA",
    "wrong_domain": "F_DOMAIN_MIXED",
    "zero_denominator": "F_STEP_ZERO_DENOMINATOR",
    "not_equivalent": "F_STEP_VALUE",
    "new_exclusion": "F_STEP_NEW_EXCLUSION",
    "missing_factor": "F_COMMON_MISSING_FACTOR",
    "unscaled_numerator": "F_COMMON_UNSCALED_NUMERATOR",
    "wrong_common_numerator": "F_COMMON_COMMON_NUMERATOR",
    "subtraction_sign": "F_COMBINE_SUBTRACTION_SIGN",
}


COMMON_ERROR_CODES = {
    **ASSIGNED_ERROR_CODES,
    "new_exclusion": "F_COMMON_NEW_EXCLUSION",
    "zero_denominator": "F_COMMON_ZERO_DENOMINATOR",
}
COMBINE_ERROR_CODES = {
    **ASSIGNED_ERROR_CODES,
    "new_exclusion": "F_COMBINE_NEW_EXCLUSION",
    "zero_denominator": "F_COMBINE_ZERO_DENOMINATOR",
    "not_equivalent": "F_COMBINE_VALUE",
}


PRODUCT_ERROR_CODES = {
    **COMBINE_ERROR_CODES,
    "not_equivalent": "F_COMBINE_PRODUCT_VALUE",
    "new_exclusion": "F_COMBINE_PRODUCT_NEW_EXCLUSION",
    "zero_denominator": "F_COMBINE_PRODUCT_ZERO_DENOMINATOR",
}
