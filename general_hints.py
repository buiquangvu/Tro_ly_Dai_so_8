"""Gợi ý khi bước làm chưa khớp với mẫu lỗi đã biết."""

GENERAL_HINTS = {
    "A_COLLECT": (
        {"A": "Em hãy đánh dấu các hạng tử cùng số mũ. Nếu có dấu trừ trước ngoặc, hãy xử lý ngoặc trước.",
         "B": "Nhìn biểu thức và tách các nhóm: chứa x², chứa x, và hằng số."},
        {"A": "Bỏ ngoặc theo dấu đứng trước ngoặc, rồi gom từng nhóm cùng bậc.",
         "B": "Nếu trước ngoặc có dấu trừ, đổi dấu từng hạng tử bên trong trước khi gom nhóm."},
        {"A": "Cộng hệ số trong từng nhóm, giữ nguyên phần biến và số mũ.",
         "B": "Viết mỗi bậc một lần. Hãy kiểm tra dấu của từng hệ số với bảng nhóm em vừa làm."},
    ),
    "A": (
        {"A": "Nhìn bước đúng gần nhất. Còn ngoặc cần khai triển hay hạng tử đồng dạng cần gộp?",
         "B": "Em hãy chọn một phép toán còn để nguyên trong bước đúng gần nhất."},
        {"A": "Nếu còn tích, thử phân phối. Nếu đã khai triển, nhóm các hạng tử cùng bậc.",
         "B": "Khi nhân hai biểu thức, hãy viết đủ các tích trước khi cộng các hệ số cùng bậc."},
        {"A": "Viết các tích thành đơn thức rồi cộng hệ số của những hạng tử có cùng số mũ.",
         "B": "Kiểm tra dấu của từng tích và viết kết quả với mỗi bậc xuất hiện một lần."},
    ),
    "B": (
        {"A": "Nhìn bước đúng gần nhất và tìm phần còn có thể viết thành tích.",
         "B": "Kiểm tra từng phần của biểu thức xem còn nhân tử chung hay hằng đẳng thức nào."},
        {"A": "Thử tìm nhân tử chung. Nếu đã đặt chung, hãy xem phần trong ngoặc còn tách được không.",
         "B": "Kiểm tra xem có thể nhóm hạng tử hoặc nhận ra hiệu hai bình phương không."},
        {"A": "Đưa nhân tử chung ra ngoài. Nếu phần còn lại là a² − b², viết thành (a−b)(a+b).",
         "B": "Sau khi viết thành tích, kiểm tra từng nhân tử và nhân trở lại để đối chiếu với đề."},
    ),
}
