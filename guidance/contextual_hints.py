"""Gợi ý theo cấu trúc của bước đúng gần nhất trong mô đun B."""

import ast
from functools import reduce

from algebra.problems import problem_skill
from algebra.step_checker import Step, additive_terms, to_polynomial, unsigned


def levels(*pairs):
    return tuple({"A": fixed, "B": alternative} for fixed, alternative in pairs)


GCF_START = levels(
    ("Các hạng tử có cùng chia hết cho số nào và cùng chứa lũy thừa nào của x?",
     "Em hãy xét riêng hệ số số học và số mũ của x trong từng hạng tử."),
    ("Tìm ước chung lớn nhất của các hệ số và lấy số mũ nhỏ nhất của x.",
     "Thử tìm một đơn thức chia hết được vào mọi hạng tử."),
    ("Chia từng hạng tử cho nhân tử chung rồi viết các thương vào ngoặc.",
     "Đưa đơn thức chung ra ngoài và nhân trở lại để kiểm tra các thương."),
)
GCF_CONTINUE = levels(
    ("Em đã viết thành tích. Xem phần còn lại có nhân tử chung nào chưa đưa ra ngoài.",
     "Kiểm tra các hạng tử trong ngoặc: chúng còn cùng chia hết cho số nào hoặc cùng chứa x không?"),
    ("Tìm phần chung còn lại trong ngoặc, rồi ghép với nhân tử đã đặt ngoài.",
     "Nếu các hệ số trong ngoặc còn ước chung, hãy thử rút tiếp ước chung đó."),
    ("Chia từng hạng tử trong ngoặc cho phần chung còn lại và nhân phần đó với nhân tử ngoài.",
     "Nhân lại kết quả để kiểm tra dấu và hệ số của từng hạng tử."),
)
GROUP_START = levels(
    ("Em thử chia bốn hạng tử thành hai nhóm. Mỗi nhóm đặt được nhân tử nào?",
     "Ghép các hạng tử sao cho sau khi đặt nhân tử chung ở từng nhóm, hai ngoặc có thể giống nhau."),
    ("Thử nhóm hai hạng tử bậc cao với nhau và hai hạng tử còn lại với nhau.",
     "Đặt nhân tử chung ở từng nhóm rồi đối chiếu hai biểu thức còn trong ngoặc."),
    ("Nếu hai ngoặc chỉ khác dấu, thử đổi dấu của một nhân tử ngoài để đưa về cùng ngoặc.",
     "Khi hai nhóm có chung một biểu thức trong ngoặc, đưa biểu thức ấy ra ngoài."),
)
GROUP_FACTOR_EACH = levels(
    ("Em đã chia nhóm. Hãy đặt nhân tử chung trong từng nhóm để làm hiện hai ngoặc giống nhau.",
     "Tìm một nhân tử chung trong mỗi nhóm đã viết, rồi đối chiếu các ngoặc còn lại."),
    ("Chia từng hạng tử cho nhân tử chung của nhóm mình rồi viết lại hai nhóm.",
     "Đặt nhân tử ở từng nhóm và kiểm tra dấu trước khi gộp."),
    ("Khi hai ngoặc đã giống nhau, đưa ngoặc chung ra ngoài để được một tích.",
     "Nếu hai ngoặc đối nhau, chuyển dấu ra ngoài một ngoặc rồi đặt thừa số chung."),
)
GROUP_CONTINUE = levels(
    ("Hai nhóm có một thừa số chung. Em hãy tìm thừa số đó và đưa ra ngoài.",
     "Đối chiếu hai nhóm ở bước đúng gần nhất để tìm phần giống nhau."),
    ("Sau khi đưa thừa số chung ra ngoài, viết phần còn lại của hai nhóm thành một tổng.",
     "Chia mỗi nhóm cho cùng thừa số, rồi cộng hai thương với đúng dấu."),
    ("Dùng quy tắc AB + AC = A(B+C) và nhân trở lại để kiểm tra.",
     "Đặt phần xuất hiện trong cả hai nhóm ra ngoài. Trong ngoặc là tổng các phần còn lại."),
)
GCF_REPAIR = levels(
    ("Nhân trở lại biểu thức vừa viết. Hạng tử nào khác bước đúng gần nhất?",
     "Em hãy so hệ số và số mũ của từng hạng tử sau khi nhân lại."),
    ("Kiểm tra xem mọi hạng tử đã được chia cho cùng nhân tử chưa.",
     "Đối chiếu các thương và dấu trong ngoặc với từng hạng tử ban đầu."),
    ("Viết lại từng thương khi chia cho nhân tử chung, rồi nhân trở lại để thử.",
     "Giữ đúng nhân tử ngoài ngoặc và tính lại từng hạng tử ở trong ngoặc."),
)
GROUP_REPAIR = levels(
    ("Khai triển dòng vừa nộp và đối chiếu với bước đúng gần nhất. Dấu hay hạng tử nào thay đổi?",
     "Em hãy kiểm tra từng nhóm sau khi nhân trở lại để tìm chỗ khác."),
    ("Giữ nguyên các nhóm đúng. Kiểm tra dấu của từng phần khi đặt thừa số chung.",
     "Nếu đưa thừa số chung ra ngoài, hãy chia từng nhóm cho cùng thừa số và giữ đúng dấu."),
    ("Viết lại tổng các thương sau khi chia từng nhóm cho thừa số chung. Kiểm tra bằng phép nhân.",
     "Nếu hai ngoặc khác dấu, hãy điều chỉnh dấu ở ngoài ngoặc trước khi gộp."),
)


def has_group_factor(step: Step) -> bool:
    terms = [to_polynomial(node) for node in additive_terms(unsigned(step.structure))]
    return len(terms) > 1 and reduce(lambda left, right: left.gcd(right), terms).degree() > 0


def contextual_hints(problem_id: str, previous: Step, status: str):
    skill = problem_skill(problem_id)
    if skill == "B_GCF":
        if status == "incorrect":
            return "gcf_repair", GCF_REPAIR
        node = unsigned(previous.structure)
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Mult):
            return "gcf_continue", GCF_CONTINUE
        return "gcf_start", GCF_START
    if skill == "B_GROUP":
        if status == "incorrect":
            return "group_repair", GROUP_REPAIR
        if has_group_factor(previous):
            return "group_continue", GROUP_CONTINUE
        node = unsigned(previous.structure)
        if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Add, ast.Sub)):
            left = to_polynomial(node.left)
            right = to_polynomial(node.right)
            if not left.is_zero and not right.is_zero and left.gcd(right).degree() > 0:
                return "group_factor_each", GROUP_FACTOR_EACH
        return "group_start", GROUP_START
    return "", ()
