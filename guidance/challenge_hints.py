"""Gợi ý theo cấu trúc đề cho các bài Thử thách ở Mốc 29."""

from algebra.bank_moc30 import NEW_PAIRS
from algebra.problems import problem_module

CHALLENGE_GUIDANCE = {
    'A47': (
        'Theo dấu trừ trước ngoặc giữa. Những bậc nào có thể biến mất?',
        'Đổi dấu cả nhóm giữa rồi cộng hệ số theo từng bậc.',
    ),
    'A48': (
        'So sánh bậc của các tích sinh ra từ hai nhóm.',
        'Nhân từng đơn thức với toàn bộ hạng tử trong ngoặc rồi gộp các tích đồng dạng.',
    ),
    'A49': (
        'Tìm hai biểu thức đóng vai trò a và b trong bình phương tổng.',
        'Giữ đủ số hạng 2ab. Đối chiếu a² với số hạng bị trừ.',
    ),
    'A50': (
        'Số hạng giữa của bình phương hiệu mang dấu gì?',
        'Khai triển đủ ba số hạng rồi triệt tiêu bình phương của biểu thức thứ nhất.',
    ),
    'A51': (
        'Hai tích có thừa số nào giống nhau?',
        'Gom phần chung trước, rồi phân phối để viết kết quả dưới dạng thu gọn.',
    ),
    'A52': (
        'So sánh số hạng bậc cao nhất của lập phương với phần bị trừ.',
        'Viết bốn số hạng, chú ý hai hệ số 3 và cộng số mũ khi nhân.',
    ),
    'A53': (
        'Trong bốn số hạng của lập phương hiệu, số hạng nào mang dấu trừ?',
        'Khai triển theo thứ tự bậc, rồi gộp số hạng bậc sáu với phần bị trừ.',
    ),
    'A54': (
        'Hạng tử giữa của ngoặc thứ hai có phải là đối của tích hai đơn thức không?',
        'Nếu có dạng (a+b)(a²−ab+b²), viết lại bằng tổng hai lập phương rồi tính.',
    ),
    'A55': (
        'So dấu của hạng tử giữa ở ngoặc thứ hai với dấu trong ngoặc thứ nhất.',
        'Đối chiếu ba hạng tử với a², ab và b² rồi chuyển tích thành hiệu hai lập phương.',
    ),
    'B39': (
        'Hai vế của hiệu là bình phương của những biểu thức nào?',
        'Sau lần tách đầu tiên, xem nhân tử nào còn là hiệu hai bình phương.',
    ),
    'B40': (
        'Căn của hạng tử bậc tám là đơn thức nào?',
        'Đối chiếu hệ số giữa với hai lần tích của hai biểu thức vừa tìm.',
    ),
    'B41': (
        'Tìm căn của hai hạng tử ngoài và kiểm tra dấu của hạng tử giữa.',
        'Viết thành bình phương hiệu, rồi kiểm tra biểu thức trong ngoặc còn tách được không.',
    ),
    'B42': (
        'Tìm căn bậc ba của hạng tử bậc sáu và của số hạng tự do.',
        'Dùng hai biểu thức đó đối chiếu cả hai hạng tử giữa của lập phương tổng.',
    ),
    'B43': (
        'Tìm dấu xen kẽ và căn bậc ba của hai hạng tử ngoài.',
        'Viết thành lập phương hiệu rồi xét xem biểu thức trong ngoặc còn tách được không.',
    ),
    'B44': (
        'Viết mỗi số hạng thành lập phương của một biểu thức đơn giản.',
        'Dùng tổng hai lập phương và kiểm tra tiếp từng nhân tử.',
    ),
    'B45': (
        'Số hạng bậc sáu và số hạng tự do là lập phương của gì?',
        'Tách hiệu hai lập phương rồi xét nhân tử bậc hai vừa xuất hiện.',
    ),
    'B46': (
        'Tìm ước chung của các hệ số và số mũ nhỏ nhất của x.',
        'Chia từng hạng tử cho nhân tử chung đã chọn rồi kiểm tra còn nhân tử chung trong ngoặc không.',
    ),
    'B47': (
        'Ghép các hạng tử có hệ số liên hệ theo cùng một tỉ lệ.',
        'Đặt nhân tử chung ở từng nhóm. Tìm ngoặc xuất hiện lặp lại rồi đặt chung lần nữa.',
    ),
    'B48': (
        'Tìm phần số và phần x chung giữa hai hạng tử.',
        'Sau khi đặt chung, kiểm tra lần lượt các hiệu hai bình phương còn lại.',
    ),
    'A56': (
        'So sánh các hạng tử ở vị trí tương ứng trong hai lập phương.',
        'Cộng hai khai triển rồi kiểm tra hạng tử bậc nhất trước khi chia.',
    ),
    'A57': (
        'So sánh bình phương trong tích đầu với biểu thức bậc hai của tích còn lại.',
        'Đặt số chia làm nhân tử chung và xử lý dấu giữa hai phần thương.',
    ),
}


NEW_GUIDANCE = {
    "A_COLLECT": ("So sánh các hạng tử cùng bậc ở ba nhóm. Bậc nào có thể triệt tiêu?",
                  "Đổi dấu cả nhóm thứ hai rồi cộng hệ số theo từng bậc."),
    "A_DIST": ("Tích của những đơn thức nào tạo ra cùng bậc cao nhất?",
               "Phân phối trong cả hai tích, sau đó so hệ số của các hạng tử cùng bậc."),
    "A_SUM": ("So sánh bình phương từng phần và hạng tử giữa của hai bình phương.",
              "Khai triển đủ hai hạng tử giữa rồi kiểm tra bậc nào triệt tiêu."),
    "A_DIFF": ("Kiểm tra dấu của hạng tử giữa trong từng bình phương hiệu.",
               "Khai triển riêng từng ngoặc, rồi xử lý dấu trừ giữa hai kết quả."),
    "A_PRODUCT": ("Hai tích có thừa số nào giống nhau?",
                  "Đặt thừa số chung, thu gọn hiệu trong ngoặc, rồi khai triển phần còn lại."),
    "A_CUBE_SUM": ("Khi cộng hai lập phương, những số hạng nào có dấu ngược nhau?",
                   "Khai triển từng lập phương và gộp theo bậc."),
    "A_CUBE_DIFF": ("Tìm phần bậc hai giống nhau trong hai lập phương.",
                    "Khai triển từng lập phương hiệu. Đổi dấu cả nhóm thứ hai trước khi gộp."),
    "A_SUM_CUBES": ("Tìm hai biểu thức a và b trong ngoặc thứ nhất. Một biểu thức có thể là nhị thức.",
                    "Kiểm tra mẫu a²−ab+b² rồi đổi tích thành tổng hai lập phương."),
    "A_DIFF_CUBES": ("Tìm hai biểu thức a và b trong ngoặc thứ nhất. Giữ nguyên ngoặc của nhị thức.",
                     "Kiểm tra mẫu a²+ab+b² rồi đổi tích thành hiệu hai lập phương."),
    "A_DIV_MONO": ("Hai nhóm trong số bị chia có những hạng tử nào giống nhau?",
                    "Bỏ ngoặc, thu gọn các hạng tử triệt tiêu rồi chia từng hạng tử còn lại."),
    "A_DIV_POLY": ("So sánh tích (x−4)(x+4) với số chia.",
                    "Viết hai tích theo cùng số chia, thu gọn thương và kiểm tra bậc của phần dư."),
    "B_DSQ": ("Viết số hạng bậc tám và số hạng tự do thành bình phương.",
               "Sau lần phân tích đầu tiên, hãy kiểm tra xem nhân tử nào còn là hiệu hai bình phương."),
    "B_ID_SUM2": ("Thử tìm tam thức có bình phương bằng đa thức đã cho.",
                   "Sau khi nhận ra bình phương, hãy tìm hai nhân tử bậc nhất của tam thức."),
    "B_ID_DIFF2": ("Nhìn dấu của hạng tử giữa và căn của hai hạng tử ngoài.",
                    "Viết thành bình phương hiệu rồi xét tiếp hiệu hai bình phương bên trong."),
    "B_ID_SUM3": ("Hạng tử nào xuất hiện trong tất cả các số hạng?",
                   "Đặt nhân tử chung rồi tìm biểu thức có lập phương bằng phần còn lại."),
    "B_ID_DIFF3": ("Đặt phần số và phần biến chung trước. Các hệ số còn lại có dấu xen kẽ không?",
                    "Viết phần trong ngoặc thành lập phương hiệu rồi phân tích tiếp bên trong."),
    "B_ID_CUBE_SUM": ("Có thể đưa phần số và lũy thừa của x nào ra ngoài?",
                       "Viết hai hạng tử trong ngoặc thành lập phương rồi áp dụng hằng đẳng thức."),
    "B_ID_CUBE_DIFF": ("Tìm nhân tử chung và hai lập phương trong phần còn lại.",
                        "Dùng hiệu hai lập phương, rồi kiểm tra xem nhân tử nào còn là hiệu hai bình phương."),
    "B_GCF": ("Tìm ước chung của các hệ số và bậc nhỏ nhất của biến.",
               "Đặt nhân tử chung, rồi thử nhóm từng cặp hạng tử trong ngoặc."),
    "B_GROUP": ("Ghép các hạng tử có cùng hệ số hoặc có tỉ lệ giống nhau.",
                 "Đặt nhân tử chung của mỗi nhóm, rồi kiểm tra biểu thức còn lại có thể tách tiếp không."),
    "B_COMMON": ("Tìm nhân tử chung của hai hạng tử trước khi xét hiệu trong ngoặc.",
                  "Tách hiệu hai bình phương, rồi xem các nhân tử mới có dạng tổng hoặc hiệu hai lập phương không."),
}

CHALLENGE_GUIDANCE.update({
    code: NEW_GUIDANCE[skill]
    for code, _, skill, level, *_ in NEW_PAIRS
    if level == "Thử thách"
})


def challenge_hints(code):
    first, second = CHALLENGE_GUIDANCE[code]
    if problem_module(code) == "A":
        verify = {
            "A": "Đối chiếu từng bậc với biểu thức ban đầu, rồi viết mỗi bậc còn lại một lần.",
            "B": "Kiểm tra phép tính hệ số và dấu. Thu gọn tất cả các hạng tử đồng dạng.",
        }
    else:
        verify = {
            "A": "Kiểm tra từng nhân tử xem còn tách được, rồi nhân lại để đối chiếu với đề.",
            "B": "Thử áp dụng thêm nhân tử chung hoặc hằng đẳng thức vào phần chưa tách hết.",
        }
    return (
        {"A": first, "B": "Quan sát cấu trúc đề. Những nhóm nào liên quan đến cùng một phép biến đổi?"},
        {"A": second, "B": first + " Hãy thử viết rõ phép biến đổi đó trên một dòng."},
        verify,
    )
