"""Bundled fraction prompts. AI can select text, never generate a solution."""

LEVEL_NAMES = ("Gợi mở", "Cách làm", "Tự kiểm tra")

DOMAIN = (
    "Liệt kê riêng từng mẫu. Nếu có phép chia cho một phân thức, kiểm tra cả tử của số chia.",
    "Thế từng giá trị đã loại vào biểu thức ban đầu. Kiểm tra còn mẫu hoặc số chia nào bằng 0 ở giá trị chưa liệt kê.",
)
PRODUCT = (
    "Viết phép nhân tử với tử và mẫu với mẫu. Phân tích thành tích trước khi khử nhân tử chung.",
    "Kiểm tra nhân tử bị khử xuất hiện trong cả tử và mẫu, rồi đối chiếu với điều kiện ban đầu.",
)
LEVEL_GUIDANCE = {
    "condition": DOMAIN,
    "operation_condition": DOMAIN,
    "division_condition": DOMAIN,
    "common": (
        "Chia mẫu chung cho từng mẫu ban đầu để tìm nhân tử phụ, rồi nhân vào tử tương ứng.",
        "Kiểm tra hai tử riêng. Mỗi phân thức sau quy đồng phải có tích chéo bằng phân thức ban đầu.",
    ),
    "reciprocal": (
        "Giữ nguyên phân thức thứ nhất. Ở phân thức thứ hai, mẫu cũ lên tử và tử cũ xuống mẫu.",
        "Nhân số chia với phân thức em vừa viết và kiểm tra tích bằng 1 trên miền ban đầu.",
    ),
    "combine_add": (
        "Giữ mẫu chung rồi gộp các hạng tử đồng dạng ở tổng hai tử.",
        "Tách tổng tử em vừa viết thành hai phần và so với hai tử sau quy đồng.",
    ),
    "combine_subtract": (
        "Giữ mẫu chung và đặt riêng tử thứ hai trong ngoặc sau dấu trừ.",
        "Kiểm tra dấu của từng hạng tử từ tử thứ hai trước khi thu gọn.",
    ),
    "combine_product": PRODUCT,
    "simplify": PRODUCT,
    "expression": (
        "Chọn một phép tính hoặc một nhóm hạng tử để biến đổi. Giữ các phần còn lại như dòng trước.",
        "Đối chiếu dòng mới với dòng trước và thử tìm giá trị làm mẫu hoặc số chia mới bằng 0.",
    ),
    "recognition": (
        "Thu gọn mẫu trước khi quyết định. Một đa thức được viết với mẫu là 1.",
        "Kiểm tra mẫu có đồng nhất bằng 0 hay chỉ bằng 0 tại một vài điểm.",
    ),
    "parts": (
        "Đọc phần trên và phần dưới của vạch phân thức. Nếu đề là đa thức, hãy viết với mẫu 1.",
        "Ghép tử và mẫu em đã chọn, rồi so với đúng cách viết trong đề.",
    ),
    "cross_products": (
        "Nhân tử bên trái với mẫu bên phải, rồi nhân tử bên phải với mẫu bên trái.",
        "Khai triển riêng hai tích và đối chiếu hệ số của từng bậc.",
    ),
    "conclusion": (
        "So sánh hai tích chéo, sau đó so sánh riêng hai tập giá trị làm mẫu bằng 0.",
        "Kiểm tra hai nhận định độc lập: giá trị trên miền chung và các điểm phải loại của mỗi vế.",
    ),
    "substitution": (
        "Thay x bằng giá trị đề cho vào tử và mẫu. Nếu x âm, đặt số âm trong ngoặc.",
        "Tính lại lũy thừa trước, rồi kiểm tra riêng giá trị của tử và mẫu.",
    ),
    "computed_value": (
        "Xét giá trị của mẫu ban đầu trước khi thực hiện phép chia.",
        "Nếu mẫu khác 0, thử nhân ngược kết quả với giá trị của mẫu để kiểm tra tử.",
    ),
}


def level_hints(stage, base):
    method, verify = LEVEL_GUIDANCE[stage]
    return (base[0], base[1] if len(base) > 1 else method, verify)


DOMAIN_PROMPT = "Em đã xét đủ những biểu thức phải khác 0 trong đề chưa?"
ALTERNATIVE_PROMPTS = {
    "condition": DOMAIN_PROMPT,
    "operation_condition": DOMAIN_PROMPT,
    "division_condition": "Phân thức đứng sau dấu chia có thể bằng 0 khi nào?",
    "common": "Mẫu em chọn chia hết cho từng mẫu cũ chưa?",
    "reciprocal": "Em đang đổi chỗ tử và mẫu ở phân thức nào?",
    "combine_add": "Sau khi quy đồng, phần nào giữ nguyên khi cộng?",
    "combine_subtract": "Dấu trừ tác động lên bao nhiêu hạng tử trong tử thứ hai?",
    "combine_product": "Em có thể ghép các tử với nhau và các mẫu với nhau như thế nào?",
    "simplify": "Phần em muốn khử có phải là một nhân tử của cả tử và mẫu không?",
    "expression": "Nhìn lại phép tính em vừa thực hiện. Dấu và điều kiện xác định có được giữ đúng không?",
    "recognition": "Mẫu sau thu gọn có còn là một đa thức khác 0 không?",
    "parts": "Vạch phân thức chia biểu thức đã cho thành hai phần nào?",
    "cross_products": "Mỗi tử cần nhân với mẫu ở cùng vế hay ở vế còn lại?",
    "conclusion": "Hai phân thức bằng nhau trên miền chung có nhất thiết loại cùng giá trị x không?",
    "substitution": "Em đã thay giá trị của x ở cả tử lẫn mẫu chưa?",
    "computed_value": "Tại điểm đã cho, mẫu có cho phép em thực hiện phép chia không?",
}
