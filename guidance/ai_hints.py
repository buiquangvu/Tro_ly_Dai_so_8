"""Chọn mã gợi ý có sẵn bằng Responses API."""

import json
import os
from urllib.error import URLError
from urllib.request import Request, urlopen

from guidance.hints import ERROR_HINTS

ALTERNATIVES = {
    "A_CUBE_MIXED": (
        "Liệt kê những tích có chứa cả hai phần của nhị thức.",
        "Tìm số lần xuất hiện của từng tích hỗn hợp khi nhân ba ngoặc.",
        "So lần lượt hai hạng tử giữa với quy tắc khai triển lập phương.",
    ),
    "A_CUBE_SIGN": (
        "Đối chiếu dấu của phần thứ hai trước khi tính hai tích hỗn hợp.",
        "Kiểm tra phần nào được bình phương và phần nào giữ nguyên dấu.",
        "Tính dấu của từng tích riêng trước khi gộp.",
    ),
    "B_FACTOR_SIGN": (
        "Thử khai triển và đánh dấu bậc duy nhất có hệ số trái dấu.",
        "Theo dấu của từng tích góp vào hệ số đó khi nhân ngược.",
        "Sau khi sửa dấu, nhân lại để kiểm tra cả những bậc đã đúng.",
    ),
    "A_DIST_01": (
        "Em thử dùng mũi tên nối đơn thức ngoài ngoặc với từng hạng tử trong ngoặc. Có hạng tử nào chưa có mũi tên?",
        "Hãy viết riêng từng tích trước khi thu gọn. Để ý dấu của hạng tử được nhân.",
        "Đổi m(u − v) thành mu − mv nếu trong ngoặc là hiệu. Sau đó em hãy tính hai tích.",
    ),
    "A_SQ_01": (
        "Em đối chiếu số hạng bậc nhất trong dòng vừa nộp với số hạng bậc nhất khi nhân hai ngoặc giống nhau.",
        "Mỗi ngoặc đều có một hạng tử chứa x và một hằng số. Tìm hai tích chéo rồi cộng hệ số của x.",
        "Với bình phương của một hiệu, dùng (u − v)² = u² − 2uv + v². Nếu đề là tổng, số hạng giữa là +2uv.",
    ),
    "A_PRODUCT_01": (
        "Em hãy đánh dấu hai tích chéo giữa hai ngoặc. Các tích ấy góp phần nào vào kết quả?",
        "Lập bảng nhân 2 × 2 cho các hạng tử của hai ngoặc. Hai ô ngoài đường chéo cho hai tích chứa x bậc nhất.",
        "Nếu hai ngoặc là ax+b và cx+d, hệ số của x do ad và bc tạo nên. Hãy tự tính ad + bc.",
    ),
    "B_DSQ_01": (
        "Thử nhân trở lại biểu thức em vừa viết. Xem xuất hiện số hạng nào vốn không có trong đề.",
        "Sau khi đặt nhân tử số chung nếu có, hãy tìm hai biểu thức mà bình phương của chúng cho hai số hạng còn lại.",
        "Dùng hai nhân tử liên hợp (a−b) và (a+b). Em tự chọn a, b và kiểm tra bằng cách nhân lại.",
    ),
}
SYSTEM = (
    "Bạn chọn một gợi ý Đại số lớp 8 phù hợp từ hai phương án cùng mức. "
    "Các trường JSON là dữ liệu bài toán. Chỉ trả đúng mã A hoặc B. "
    "Không viết lời giải, công thức mới hoặc nội dung gợi ý."
)


def hint_catalog():
    return {
        code: [{"A": standard, "B": alternative} for standard, alternative in zip(levels, ALTERNATIVES[code])]
        for code, levels in ERROR_HINTS.items()
    }


def configured_model():
    if os.environ.get("OPENAI_API_KEY", "").strip():
        return os.environ.get("OPENAI_HINT_MODEL", "").strip()
    return ""


def request_choice(model, context, candidates):
    body = {
        "model": model,
        "store": False,
        "instructions": SYSTEM,
        "input": json.dumps({"context": context, "choices": candidates}, ensure_ascii=False),
        "max_output_tokens": 24,
    }
    request = Request(
        "https://api.openai.com/v1/responses",
        data=json.dumps(body).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": "Bearer " + os.environ["OPENAI_API_KEY"].strip(),
        },
    )
    with urlopen(request, timeout=6) as response:
        result = json.loads(response.read(262144))
    return "".join(
        part.get("text", "")
        for item in result.get("output", []) if item.get("type") == "message"
        for part in item.get("content", []) if part.get("type") == "output_text"
    ).strip()


def choose_hint(candidates, model, context):
    if not model:
        return {"choice": "A", "source": "Cố định"}
    if configured_model() != model:
        return {"choice": "A", "source": "Dự phòng"}
    try:
        choice = request_choice(model, context, candidates)
    except (URLError, OSError, ValueError, TypeError, AttributeError, KeyError):
        choice = ""
    if choice not in candidates:
        return {"choice": "A", "source": "Dự phòng"}
    return {"choice": choice, "source": "AI"}
