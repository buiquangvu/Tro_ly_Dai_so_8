"""Exact checks for recognition, comparison and evaluation exercises."""

import re
from fractions import Fraction

from algebra.step_checker import parse_step

MESSAGES = {
    "recognition": "Hãy thu gọn mẫu và kiểm tra mẫu có phải đa thức 0 hay không.",
    "parts": "Hãy xác định riêng tử thức và mẫu thức của biểu thức đã cho.",
    "cross_products": "Kiểm tra lại hai tích chéo. Mỗi tích gồm tử của một vế nhân với mẫu của vế kia.",
    "equal_value": "Kết luận về giá trị cần dựa trên việc hai tích chéo có bằng nhau như đa thức hay không.",
    "equal_domain": "Hãy so riêng các giá trị cần loại của từng mẫu ban đầu.",
    "substitution": "Hãy thay giá trị của x vào từng đa thức tử và mẫu, rồi tính lại.",
    "undefined_value": "Mẫu ban đầu bằng 0 tại điểm đã cho nên phân thức không xác định tại đó.",
    "computed_value": "Kiểm tra lại thương của giá trị tử và giá trị mẫu.",
}
HINTS = {
    "recognition": ("Một đa thức có thể viết với mẫu 1. Với biểu thức dạng thương, mẫu phải khác đa thức 0.",),
    "parts": ("Trong thương A/B, phần trên là tử và phần dưới là mẫu. Viết đa thức dưới dạng phân thức với mẫu 1.",),
    "cross_products": ("Với A/B và C/D, hãy tính lần lượt A·D và C·B.",),
    "equal_value": ("Đối chiếu từng hệ số của hai tích chéo. Trùng giá trị tại một điểm chưa đủ để kết luận.",),
    "equal_domain": ("Giải B = 0 và D = 0 riêng. Đối chiếu hai tập nghiệm trước khi kết luận về điều kiện.",),
    "substitution": ("Thay x bằng điểm đã cho ở cả tử và mẫu. Đặt số âm trong ngoặc trước khi tính lũy thừa.",),
    "undefined_value": ("Kiểm tra mẫu của biểu thức ban đầu ngay tại điểm đã cho trước khi rút gọn.",),
    "computed_value": ("Chia giá trị tử cho giá trị mẫu. Em có thể nhập kết quả dưới dạng phân số.",),
}
CONCLUSIONS = {
    "equal_same": (True, True),
    "equal_different": (True, False),
    "unequal_same": (False, True),
    "unequal_different": (False, False),
}


def parts(problem):
    return polynomial_pair(problem.numerator, problem.denominator)


def polynomial_pair(left, right):
    return tuple(parse_step(item).polynomial for item in (left, right))


def recognize(problem, answer):
    valid = not parts(problem)[1].is_zero
    return "correct" if answer == ("fraction" if valid else "invalid") else "recognition"


def check_parts(problem, numerator, denominator):
    return "correct" if polynomial_pair(numerator, denominator) == parts(problem) else "parts"


def cross_products(problem):
    left_top, left_bottom = parts(problem)
    right_top, right_bottom = polynomial_pair(*problem.comparison)
    return left_top * right_bottom, right_top * left_bottom


def check_products(problem, left, right):
    return "correct" if polynomial_pair(left, right) == cross_products(problem) else "cross_products"


def check_conclusion(problem, answer):
    left, right = cross_products(problem)
    same_value, same_domain = CONCLUSIONS[answer]
    if same_value != (left == right):
        return "equal_value"
    left_bottom = parts(problem)[1]
    right_bottom = polynomial_pair(*problem.comparison)[1]
    if same_domain != (set(left_bottom.real_roots()) == set(right_bottom.real_roots())):
        return "equal_domain"
    return "correct"


def substituted_values(problem):
    return tuple(int(poly.eval(problem.point)) for poly in parts(problem))


def check_substitution(problem, numerator, denominator):
    return "correct" if (parse_integer(numerator), parse_integer(denominator)) == substituted_values(problem) else "substitution"


def parse_integer(source):
    cleaned = source.strip().replace("−", "-")
    if not re.fullmatch(r"[+-]?[0-9]{1,30}", cleaned):
        raise ValueError("Nhập một số nguyên cho mỗi ô.")
    return int(cleaned)


def check_value(problem, source):
    cleaned = source.strip().casefold().replace("−", "-")
    numerator, denominator = substituted_values(problem)
    if cleaned in ("kxđ", "không xác định"):
        return "correct" if denominator == 0 else "computed_value"
    if not re.fullmatch(r"[+-]?[0-9]{1,30}(?:\s*/\s*[+-]?[0-9]{1,30})?", cleaned):
        raise ValueError("Nhập số nguyên, phân số như -1/2 hoặc KXĐ.")
    top, *bottom = [int(item) for item in cleaned.split("/")]
    submitted_bottom = bottom[0] if bottom else 1
    if not submitted_bottom:
        return "undefined_value" if not denominator else "computed_value"
    if not denominator:
        return "undefined_value"
    return "correct" if Fraction(top, submitted_bottom) == Fraction(numerator, denominator) else "computed_value"
