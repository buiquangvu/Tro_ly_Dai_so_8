"""Đánh giá mù gợi ý AI đã ghi nhận trong đợt thử nghiệm."""

import hashlib
import json
from contextlib import closing
from datetime import datetime, timezone

import streamlit as st

from practice.practice_summary import summary_csv
from practice.session_log import connect
from experiments.transfer import trial_trace

RUBRIC = (
    ("accuracy", "Đúng toán", "Tính chính xác của phép biến đổi và thuật ngữ."),
    ("relevance", "Bám sát bước", "Phù hợp với biểu thức, lỗi và mức trợ giúp đang xét."),
    ("scaffolding", "Giúp tự tìm bước tiếp", "Gợi mở thao tác mà chưa làm thay học sinh."),
)
SCHEMA = """
CREATE TABLE IF NOT EXISTS trial_hint_reviews (
    round_code TEXT NOT NULL,
    case_id TEXT NOT NULL,
    scores TEXT NOT NULL,
    comment TEXT NOT NULL,
    reviewed_at TEXT NOT NULL,
    PRIMARY KEY (round_code, case_id)
)
"""
EXPORT_LABELS = {
    "case_id": "Mã ca", "participant": "Mã ẩn danh", "skill": "Kỹ năng",
    "problem_id": "Mã bài", "problem": "Đề bài", "previous": "Bước đúng gần nhất",
    "submitted": "Dòng sai", "level": "Mức", "ai_choice": "Phương án AI đã chọn",
    "fixed": "Gợi ý cố định", "ai": "Gợi ý AI", "model": "Mô hình",
    **{
        f"{source}_{key}": f"{label} · {source_label}"
        for source, source_label in (("fixed", "Cố định"), ("ai", "AI"))
        for key, label, _ in RUBRIC
    },
    "result": "Kết luận so sánh", "comment": "Nhận xét", "reviewed_at": "Thời điểm chấm UTC",
}


def review_cases(round_code, manifest):
    events = trial_trace(round_code, manifest)
    attempts = {}
    cases = []
    for event in events:
        key = (event["participant"], event["item_index"], event.get("attempt"))
        if event["action"] == "Nộp biểu thức" and event.get("status") == "incorrect":
            attempts[key] = event
        if event.get("source") != "AI" or event["action"] != "Mở gợi ý":
            continue
        variants = manifest["hints"].get(event.get("error_code"), ())
        level = event.get("level", 0)
        options = event.get("hint_options") or (variants[level - 1] if 1 <= level <= len(variants) else {})
        if key not in attempts:
            continue
        choice = event.get("choice")
        fixed = options.get("A")
        if not fixed or not event.get("feedback") or event["feedback"] != options.get(choice):
            continue
        case_id = hashlib.sha256(
            f'{round_code}:{event["participant"]}:{event["sequence"]}'.encode()
        ).hexdigest()[:16]
        cases.append({
            "case_id": case_id, "participant": event["participant"],
            "skill": event["skill"], "problem_id": event["problem_id"], "problem": event["problem"],
            "previous": attempts[key]["previous"], "submitted": attempts[key]["submitted"],
            "level": level, "ai_choice": choice, "fixed": fixed, "ai": event["feedback"],
            "model": manifest.get("model", ""),
        })
    return cases


def blind_order(case_id):
    return ("ai", "fixed") if int(case_id[-1], 16) % 2 else ("fixed", "ai")


def save_review(round_code, case, scores, comment):
    fields = {f"{side}_{key}" for side in ("ai", "fixed") for key, _, _ in RUBRIC}
    if set(scores) != fields or any(type(value) is not int or value not in (0, 1, 2) for value in scores.values()):
        raise ValueError("Hãy chấm cả ba tiêu chí cho từng gợi ý.")
    with closing(connect()) as db, db:
        db.execute(SCHEMA)
        db.execute(
            "INSERT INTO trial_hint_reviews VALUES (?, ?, ?, ?, ?) "
            "ON CONFLICT (round_code, case_id) DO NOTHING",
            (round_code, case["case_id"], json.dumps(scores), comment.strip()[:1000],
             datetime.now(timezone.utc).isoformat(timespec="seconds")),
        )


def reviewed_cases(round_code, cases):
    with closing(connect()) as db:
        db.execute(SCHEMA)
        saved = {
            case_id: {**json.loads(scores), "comment": comment, "reviewed_at": timestamp}
            for case_id, scores, comment, timestamp in db.execute(
                "SELECT case_id, scores, comment, reviewed_at FROM trial_hint_reviews WHERE round_code = ?",
                (round_code,),
            )
        }
    reviewed = {}
    for case in cases:
        evidence = saved.get(case["case_id"])
        if evidence is None:
            continue
        difference = sum(evidence[f"ai_{key}"] - evidence[f"fixed_{key}"] for key, _, _ in RUBRIC)
        if case["ai"] == case["fixed"]:
            result = "Cùng nội dung"
        elif difference > 0:
            result = "AI cao hơn"
        elif difference < 0:
            result = "Cố định cao hơn"
        else:
            result = "Bằng điểm"
        reviewed[case["case_id"]] = {**case, **evidence, "result": result}
    return reviewed


def show_hint_reviews(round_code, manifest):
    st.subheader("Đánh giá chất lượng gợi ý")
    cases = review_cases(round_code, manifest)
    if not cases:
        st.info("Chưa có lượt AI chọn thành công có đủ dữ liệu để đối chiếu.")
        return
    reviews = reviewed_cases(round_code, cases)
    st.caption(f"Đã chấm {len(reviews)}/{len(cases)} ca. Mỗi ca là hai gợi ý cùng mức trên một bước sai.")
    if reviews:
        results = ("AI cao hơn", "Cố định cao hơn", "Bằng điểm", "Cùng nội dung")
        st.table([{
            "Kết quả": result, "Số ca": sum(row["result"] == result for row in reviews.values())
        } for result in results])
        st.download_button(
            "Tải CSV đánh giá đã chấm", summary_csv(list(reviews.values()), EXPORT_LABELS),
            file_name=f"danh_gia_goi_y_{round_code}.csv", mime="text/csv",
        )

    options = {case["case_id"]: case for case in cases}
    case_id = st.selectbox(
        "Ca đối chiếu", list(options), key=f"hint_case_{round_code}",
        format_func=lambda key: (
            f'{options[key]["problem_id"]} · Mức {options[key]["level"]} · {key[:8]}'
            + (" · Đã chấm" if key in reviews else "")
        ),
    )
    case = options[case_id]
    for label, key in (("Đề bài", "problem"), ("Bước đúng gần nhất", "previous"), ("Dòng sai", "submitted")):
        st.write(label)
        st.code(case[key], language=None)
    order = blind_order(case_id)
    if case_id in reviews:
        row = reviews[case_id]
        for index, source in enumerate(order, 1):
            name = "AI" if source == "ai" else "Cố định"
            st.markdown(f"**Gợi ý {index} · {name}**")
            st.write(case[source])
            st.caption(" · ".join(f'{label}: {row[f"{source}_{key}"]}/2' for key, label, _ in RUBRIC))
        st.write(row["result"])
        if row["comment"]:
            st.write(row["comment"])
        return

    st.caption("Thang điểm: 0 = chưa đạt, 1 = một phần, 2 = đạt. Nguồn chỉ hiện sau khi lưu.")
    with st.form(f"blind_hint_{case_id}"):
        scores = {}
        for index, (column, source) in enumerate(zip(st.columns(2), order), 1):
            with column:
                st.markdown(f"**Gợi ý {index}**")
                st.write(case[source])
                for key, label, description in RUBRIC:
                    scores[f"{source}_{key}"] = st.selectbox(
                        f"{label} — Gợi ý {index}", [0, 1, 2], index=None,
                        help=description, key=f"{case_id}_{index}_{key}",
                    )
        comment = st.text_area("Nhận xét", max_chars=1000)
        if st.form_submit_button("Lưu điểm và mở nguồn"):
            try:
                save_review(round_code, case, scores, comment)
            except ValueError as error:
                st.error(str(error))
            else:
                st.rerun()
