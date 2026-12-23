"""Hiển thị và kiểm tra trạng thái thương, dư của phép chia đa thức."""

from guidance.challenge_hints import CHALLENGE_GUIDANCE
from algebra.problems import problem_skill
from algebra.step_checker import REPEATED_STEP, parse_step

FORMAT_HELP = "Nhập thương và phần dư theo mẫu `thương; dư`. Ví dụ `x+1; 0` nghĩa là thương x+1 và chia hết."
INSTRUCTION = "Tìm thương và số dư. Trong bài luyện, em có thể nộp thương tạm và phần còn lại sau mỗi lượt chia."
ERROR_LABELS = {
    "A_DIV_BALANCE": "Sai đẳng thức giữa số bị chia, thương và phần còn lại",
    "A_DIV_SWAP": "Đảo vị trí thương và phần còn lại",
    "A_DIV_REMAINDER_SIGN": "Đổi dấu phần còn lại",
}


CHALLENGE_HINTS = {
    "A41": (
        {"A": "Quan sát các hạng tử bậc nhất ở hai nhóm. Điều gì xảy ra khi trừ cả nhóm thứ hai?",
         "B": "Kiểm tra dấu trước nhóm thứ hai. Những hạng tử bậc thấp nào có thể triệt tiêu?"},
        {"A": "Bỏ ngoặc, đổi dấu cả nhóm sau dấu trừ rồi gộp các hạng tử đồng dạng.",
         "B": "Sau khi gộp, kiểm tra từng hạng tử còn lại có chia hết cho số chia không."},
    ),
    "A42": (
        {"A": "Nhận diện hằng đẳng thức trong số bị chia. Hạng tử bậc nhất và hằng số có thể triệt tiêu không?",
         "B": "Trước khi chia, hãy xem cần khai triển phần nào để gộp các hạng tử đồng dạng."},
        {"A": "Khai triển đủ bốn hạng tử của lập phương, rồi thu gọn trước khi chia.",
         "B": "Kiểm tra hệ số của hai hạng tử giữa và dấu của từng hạng tử trước khi gộp."},
    ),
    "A43": (
        {"A": "Em có thấy số chia xuất hiện trong số bị chia dưới dạng tích hai nhân tử không?",
         "B": "Tìm cặp nhân tử có tích là một hiệu hai bình phương và so với số chia."},
        {"A": "Viết phần tích dưới dạng số chia nhân với một đa thức, rồi đối chiếu với P = DQ + R.",
         "B": "Khi đã nhận ra số chia trong phần tích, hãy xem phần nào đi vào thương và phần nào còn lại."},
    ),
    "A44": (
        {"A": "Xem hai tích lớn có chung số chia sau khi dùng hiệu hai bình phương không.",
         "B": "Nhân hai nhân tử bậc nhất trong tích đầu và so kết quả với số chia."},
        {"A": "Đặt số chia làm nhân tử chung. Giữ dấu trừ giữa hai biểu thức còn lại trong ngoặc.",
         "B": "Tách phần chứa nhân tử chung và phần dư. Thu gọn phần thương sau khi xử lý dấu."},
    ),
}


def division_expression(dividend, divisor):
    return f"({dividend}) : ({divisor})" if divisor else dividend


def check_division(dividend, divisor, answer, *, previous=None):
    parts = answer.split(";")
    if len(parts) != 2 or any(not part.strip() for part in parts):
        raise ValueError("Nhập đủ hai phần, cách nhau bằng dấu ;. Nếu chia hết, nhập phần dư là 0.")
    quotient, remainder = (parse_step(part) for part in parts)
    dividend_poly = parse_step(dividend).polynomial
    divisor_poly = parse_step(divisor).polynomial
    submitted = f"{quotient.source}; {remainder.source}"
    q, r = quotient.polynomial, remainder.polynomial
    product = divisor_poly * q
    if product + r != dividend_poly:
        if divisor_poly * r + q == dividend_poly:
            return submitted, "incorrect", "Em hãy kiểm tra thứ tự nhập: thương trước, phần còn lại sau.", "A_DIV_SWAP"
        if product - r == dividend_poly:
            return submitted, "incorrect", "Em hãy kiểm tra dấu của phần còn lại khi lấy số bị chia trừ tích.", "A_DIV_REMAINDER_SIGN"
        return submitted, "incorrect", (
            "Hãy kiểm tra lại. Số chia nhân với thương rồi cộng phần còn lại phải bằng số bị chia."
        ), "A_DIV_BALANCE"
    if r.degree() >= divisor_poly.degree():
        if previous is not None:
            old_q, old_r = (
                (parse_step(part).polynomial for part in previous.split(";"))
                if ";" in previous else (q - q, dividend_poly)
            )
            if (q, r) == (old_q, old_r):
                return submitted, "repeat", REPEATED_STEP, ""
        return submitted, "continue", (
            "Đẳng thức đúng. Phần còn lại vẫn có bậc lớn hơn hoặc bằng bậc số chia. Em hãy chia tiếp."
        ), ""
    return submitted, "complete", "Đúng thương và số dư. Em đã hoàn thành phép chia.", ""


def division_hints(code, error="", continuing=False):
    if problem_skill(code) == "A_DIV_MONO":
        first = {"A": "Chia từng hạng tử của số bị chia cho cùng một đơn thức.",
                 "B": "Với mỗi hạng tử, chia hệ số và trừ số mũ của x cho số mũ trong số chia."}
    else:
        first = {"A": "Sắp xếp theo số mũ giảm dần. Chia hạng tử bậc cao nhất cho hạng tử bậc cao nhất của số chia.",
                 "B": "Tìm một hạng tử của thương sao cho khi nhân với hạng tử đầu của số chia, hạng tử đầu của số bị chia được triệt tiêu."}
    verify = {"A": "Nhân số chia với thương em đã nhập, rồi cộng phần còn lại. So sánh từng hệ số với số bị chia.",
              "B": "Lấy số bị chia trừ tích của số chia và thương tạm. So sánh kết quả với phần còn lại em đã nhập."}
    next_step = {"A": "Nhân hạng tử thương mới với số chia, rồi trừ cả tích khỏi phần đang chia.",
                 "B": "Cộng hạng tử mới vào thương tạm. Khi thực hiện phép trừ, đổi dấu từng hạng tử của tích."}
    stop = {"A": "Dừng khi phần còn lại bằng 0 hoặc có bậc nhỏ hơn bậc số chia.",
            "B": "Nếu phần còn lại có bậc bằng hoặc lớn hơn bậc số chia, hãy chia tiếp hạng tử bậc cao nhất."}
    if error == "A_DIV_SWAP":
        return (
            {"A": "Ô trước dấu ; là thương. Ô sau dấu ; là phần còn lại.",
             "B": "Xem biểu thức nào cần nhân với số chia để kiểm tra đẳng thức."},
            verify, stop,
        )
    if error == "A_DIV_REMAINDER_SIGN":
        return (
            {"A": "Hãy lấy số bị chia trừ tích của số chia với thương em vừa nhập.",
             "B": "Khi trừ tích, kiểm tra dấu trừ tác động lên từng hạng tử trong tích."},
            verify, stop,
        )
    if code in CHALLENGE_GUIDANCE:
        first_text, next_text = CHALLENGE_GUIDANCE[code]
        identify = {"A": first_text, "B": "Tìm phép biến đổi có thể giúp rút gọn số bị chia trước khi chia."}
        transform = {"A": next_text, "B": first_text + " Hãy viết phép biến đổi rồi đối chiếu lại."}
        if error:
            return verify, transform, stop
        if continuing:
            return next_step, stop, verify
        return identify, transform, stop
    if code in CHALLENGE_HINTS:
        identify, transform = CHALLENGE_HINTS[code]
        if error:
            return verify, transform, stop
        if continuing:
            return next_step, stop, verify
        return identify, transform, stop
    if error:
        return verify, next_step, stop
    if continuing:
        return next_step, stop, verify
    return first, next_step, stop
