"""Teacher workflow for reviewing feedback shown on a submitted step."""

import streamlit as st

from algebra.fractions import BY_CODE
from practice.fraction_hints import CODES, publish_hint, published_hints, withdraw_hint
from practice.feedback_reviews import EXPORT_LABELS, MAX_TEXT, VERDICTS, feedback_cases, save_feedback_review
from practice.practice_summary import summary_csv


def show_feedback_reviews(teacher, class_id, assignment_id):
    with st.expander("Rà soát phản hồi từng bước"):
        suffix = f"_{assignment_id}"
        if not st.checkbox("Mở danh sách bước giải để rà soát", key=f"feedback_open{suffix}"):
            return
        cases = feedback_cases(teacher, class_id, assignment_id)
        if not cases:
            st.caption("Chưa có bước giải đã nộp trong bài giao.")
            return

        reviewed = sum(row["verdict"] is not None for row in cases)
        waiting = sum(row["stage"] == "Cần xử lý" for row in cases)
        st.caption(f"{reviewed}/{len(cases)} bước đã rà soát · {waiting} ca cần xử lý")
        statuses = ["Tất cả", "Chưa rà soát", "Đã xác nhận", "Cần xử lý", "Đã xử lý"]
        scope = st.selectbox("Trạng thái rà soát", statuses, key=f"feedback_stage{suffix}")
        selected = {row["event_id"]: row for row in cases if scope == "Tất cả" or row["stage"] == scope}
        if not selected:
            st.caption("Không có bước giải ở trạng thái đã chọn.")
            return
        regression = [row for row in cases if row["problem_id"] in BY_CODE
                      and row["verdict"] in ("incomplete", "misdiagnosed")]
        if regression:
            st.download_button(
                "Tải CSV ca phân thức cần kiểm tra lại", summary_csv(regression, EXPORT_LABELS),
                file_name=f"ca_kiem_tra_phan_thuc_{assignment_id[:8]}.csv", mime="text/csv",
                key=f"fraction_regression{suffix}",
            )
        st.download_button(
            "Tải CSV rà soát phản hồi", summary_csv(list(selected.values()), EXPORT_LABELS),
            file_name=f"ra_soat_phan_hoi_{assignment_id[:8]}.csv", mime="text/csv",
            key=f"feedback_export{suffix}",
        )

        event_id = st.selectbox(
            "Bước cần rà soát", list(selected), key=f"feedback_event{suffix}",
            format_func=lambda key: (
                f'{selected[key]["username"]} · {selected[key]["problem_id"]} · '
                f'Lần {selected[key]["attempt_no"]} · {selected[key]["result"]}'
            ),
        )
        row = selected[event_id]
        st.caption(f'Kết quả hệ thống · {row["result"]} · {row["error_code"] or "Chưa gắn mã lỗi"}')
        st.write("Bước đúng gần nhất")
        st.code(row["previous_step"] or "Chưa có", language=None)
        st.write("Dòng học sinh đã nộp")
        st.code(row["submitted_step"] or "Chưa có biểu thức đã đọc", language=None)
        st.write("Phản hồi đã hiển thị")
        st.text(row["feedback"] or "Nhật ký chưa lưu nội dung phản hồi.")
        st.write("Gợi ý đã mở sau bước này")
        st.text(row["hint_text"] or "Chưa ghi nhận lượt mở gợi ý.")
        if row["reviewer"]:
            st.caption(f'Cập nhật gần nhất · {row["reviewer"]} · {row["updated_at"]} UTC')

        revision = row["revision"]
        with st.form(f"feedback_review_{event_id}_{revision}"):
            verdicts = [None, *VERDICTS]
            verdict = st.selectbox(
                "Đánh giá phản hồi", verdicts, index=verdicts.index(row["verdict"]),
                format_func=lambda key: VERDICTS.get(key, "Chọn đánh giá"),
            )
            note = st.text_area("Nhận xét", value=row["note"] or "", max_chars=MAX_TEXT)
            diagnosis = st.text_area("Chẩn đoán đề xuất", value=row["diagnosis"] or "", max_chars=MAX_TEXT)
            hint = st.text_area("Gợi ý đề xuất", value=row["hint"] or "", max_chars=MAX_TEXT)
            followup = st.text_area("Bài ôn đề xuất", value=row["followup"] or "", max_chars=MAX_TEXT)
            resolved = st.checkbox("Đánh dấu đã xử lý", value=bool(row["resolved"]))
            if st.form_submit_button("Lưu rà soát phản hồi"):
                try:
                    save_feedback_review(
                        teacher, class_id, assignment_id, event_id, verdict, note,
                        diagnosis, hint, followup, resolved=resolved, revision=revision,
                    )
                    st.session_state.review_notice = "Đã lưu rà soát phản hồi."
                    st.rerun()
                except (ValueError, PermissionError) as error:
                    st.error(str(error))

        if row["problem_id"] in BY_CODE:
            show_fraction_hint_review(teacher, class_id, assignment_id, row)


def show_fraction_hint_review(teacher, class_id, assignment_id, row):
    st.caption("Gợi ý được duyệt dùng cho các bài giao của lớp có cùng mã lỗi. Viết lời nhắc chung và bỏ thông tin cá nhân trước khi duyệt.")
    if row["error_code"] in CODES and row["verdict"] == "incomplete" and row["hint"]:
        if st.button("Duyệt gợi ý cho lớp", key=f"fraction_publish_{row['event_id']}"):
            try:
                publish_hint(teacher, class_id, assignment_id, row["event_id"], row["revision"])
                st.session_state.review_notice = "Đã duyệt gợi ý phân thức cho lớp."
                st.rerun()
            except (ValueError, PermissionError) as error:
                st.error(str(error))
    approved = published_hints(teacher, class_id)
    if approved:
        code = st.selectbox("Mã lỗi có gợi ý đang dùng", list(approved), key=f"fraction_approved_{assignment_id}")
        entry = approved[code]
        st.text(entry["hint"])
        if st.button("Thu hồi gợi ý đang dùng", key=f"fraction_withdraw_{assignment_id}"):
            try:
                withdraw_hint(teacher, class_id, code, entry["event_id"], entry["hint"])
                st.session_state.review_notice = "Đã thu hồi gợi ý phân thức."
                st.rerun()
            except (ValueError, PermissionError) as error:
                st.error(str(error))
