"""Ôn công thức và gợi ý phân tích đa thức theo từng hằng đẳng thức."""

import ast

from guidance.contextual_hints import levels

FORMULAS = {
    "B_ID_SUM2": "(a+b)² = a² + 2ab + b²",
    "B_ID_DIFF2": "(a−b)² = a² − 2ab + b²",
    "B_DSQ": "a² − b² = (a−b)(a+b)",
    "B_ID_SUM3": "(a+b)³ = a³ + 3a²b + 3ab² + b³",
    "B_ID_DIFF3": "(a−b)³ = a³ − 3a²b + 3ab² − b³",
    "B_ID_CUBE_SUM": "a³ + b³ = (a+b)(a²−ab+b²)",
    "B_ID_CUBE_DIFF": "a³ − b³ = (a−b)(a²+ab+b²)",
}

STEPS = {
    "B_ID_SUM2": (
        "Tìm hai biểu thức mà bình phương của chúng là hai số hạng ngoài.",
        "Kiểm tra số hạng giữa có bằng hai lần tích của hai biểu thức đó và mang dấu cộng không.",
    ),
    "B_ID_DIFF2": (
        "Tìm hai bình phương ở hai đầu và chú ý dấu của số hạng giữa.",
        "Kiểm tra số hạng giữa có bằng số đối của hai lần tích của hai biểu thức đã tìm không.",
    ),
    "B_DSQ": (
        "Xem phần còn cần phân tích có dạng hiệu của hai bình phương không.",
        "Xác định hai biểu thức được bình phương rồi lập hai nhân tử liên hợp.",
    ),
    "B_ID_SUM3": (
        "Tìm hai biểu thức mà lập phương của chúng là hai số hạng ngoài.",
        "Đối chiếu hai số hạng giữa với ba lần bình phương của một biểu thức nhân với biểu thức kia.",
    ),
    "B_ID_DIFF3": (
        "Tìm hai lập phương ở hai đầu và quan sát dấu của các số hạng.",
        "Kiểm tra thứ tự dấu cộng, trừ, cộng, trừ sau khi chọn a và b thích hợp.",
    ),
    "B_ID_CUBE_SUM": (
        "Viết hai số hạng dưới dạng lập phương rồi xác định a và b.",
        "Nhân tử bậc nhất là tổng của a và b. Kiểm tra dấu của tích ab trong nhân tử còn lại.",
    ),
    "B_ID_CUBE_DIFF": (
        "Viết số hạng đứng trước và sau dấu trừ dưới dạng lập phương.",
        "Nhân tử thứ nhất là hiệu của a và b. Ba số hạng của nhân tử còn lại có dấu nào?",
    ),
}


def identity_hints(skill, status):
    first, second = STEPS[skill]
    repair = "Khai triển dòng vừa nộp rồi so hệ số với bước đúng gần nhất."
    return levels(
        (repair if status == "incorrect" else first, first),
        (second, "Thử khai triển dạng vừa chọn và đối chiếu từng hệ số. " + second),
        ("Dùng " + FORMULAS[skill] + " và tự thay a, b.", "Áp dụng " + FORMULAS[skill] + " rồi kiểm tra bằng cách nhân lại."),
    )


CUBIC_EXPANSION = {
    "A_CUBE_SUM": (
        "Xác định hai biểu thức a, b trong ngoặc. Thu gọn từng phần nếu cần.",
        "Lập phương của một tổng có bốn hạng tử. Hai hạng tử giữa đều mang dấu cộng khi viết theo a và b.",
        "(a+b)³ = a³ + 3a²b + 3ab² + b³",
    ),
    "A_CUBE_DIFF": (
        "Xác định biểu thức bị trừ a và biểu thức trừ b. Chú ý dấu trước ngoặc lồng.",
        "Kiểm tra dấu của 3a²b, 3ab² và b³ khi viết lập phương của hiệu.",
        "(a−b)³ = a³ − 3a²b + 3ab² − b³",
    ),
    "A_SUM_CUBES": (
        "Tìm a và b sao cho nhân tử thứ nhất là a+b. Đối chiếu với nhân tử thứ hai.",
        "Kiểm tra nhân tử thứ hai có dạng a²−ab+b². Sau đó viết lại tích bằng hai lập phương.",
        "(a+b)(a²−ab+b²) = a³+b³",
    ),
    "A_DIFF_CUBES": (
        "Tìm a và b sao cho nhân tử thứ nhất là a−b. Đối chiếu với nhân tử thứ hai.",
        "Kiểm tra nhân tử thứ hai có dạng a²+ab+b². Sau đó viết lại tích bằng hiệu hai lập phương.",
        "(a−b)(a²+ab+b²) = a³−b³",
    ),
}


def cubic_expansion_hints(skill, status, structure):
    first, second, formula = CUBIC_EXPANSION[skill]
    if skill in ("A_SUM_CUBES", "A_DIFF_CUBES") and (
        isinstance(structure, ast.BinOp) and isinstance(structure.op, (ast.Add, ast.Sub))
    ):
        first = "Em đã viết được tổng hoặc hiệu. Tính các lũy thừa còn lại và gộp hạng tử đồng dạng."
        second = "Khai triển riêng từng lập phương, giữ dấu giữa hai biểu thức rồi thu gọn."
    repair = "So lại dòng vừa nộp với bước đúng gần nhất, chú ý dấu và số hạng bị bỏ sót."
    return levels(
        (repair if status == "incorrect" else first, first),
        (second, "Viết từng phép tính trước khi gộp hạng tử. " + second),
        ("Dùng " + formula + " rồi thu gọn các hạng tử.", "Đối chiếu với " + formula + " và kiểm tra các dấu."),
    )
