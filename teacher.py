"""Màn hình tổng hợp dành cho giáo viên, chạy riêng trên máy quản lý."""

import streamlit as st

from hint_evaluation import COMPARISON_LABELS, EPISODE_LABELS, EXPOSURE_LABELS, METHOD_NOTES, hint_evaluation
from hint_review import show_hint_reviews
from grading_review import collect_review, review_workbook
from error_summary import DETAIL_LABELS, TOTAL_LABELS as ERROR_TOTAL_LABELS, error_totals, load_error_rows
from pair_summary import PAIR_LABELS, TOTAL_LABELS, pair_rows, totals_by_problem
from polynomial_division import division_expression
from problems import (
    DIVISORS,
    INDEPENDENT_PROBLEMS, MODULE_NAMES, PAIR_METADATA, PROBLEMS, SKILL_NAMES, problem_skill,
)
from recommendations import LEVELS, difficulty
from practice_summary import display_rows, load_summary, summary_csv
from session_log import read_events
from ai_hints import configured_model
from trials import PHASES, REPORT_LABELS, prepare_round, publish_round, list_rounds, engine_revision, participant_states, trial_event_rows, trial_rows
from workspace_ui import STYLE, header
from trial_reporting import PROGRESS_LABELS, TRACE_LABELS, experiment_workbook, progress_rows


def main():
    st.set_page_config(page_title="Theo dõi luyện tập Đại số 8", layout="wide")
    st.markdown(STYLE, unsafe_allow_html=True)
    header("Góc giáo viên", "Theo dõi luyện tập, thử nghiệm và rà soát gợi ý")
    show_teacher()


def show_teacher():
    st.subheader("Báo cáo và ngân hàng bài")
    st.button("Cập nhật dữ liệu")
    rows = load_summary()

    module_filter, skill_filter = st.columns(2)
    module = module_filter.selectbox(
        "Mô đun", [None, *MODULE_NAMES],
        format_func=lambda key: MODULE_NAMES[key] if key else "Tất cả",
    )
    if module is not None:
        rows = [row for row in rows if row["module"] == module]
    skills = [key for key in SKILL_NAMES if module is None or key.startswith(module + "_")]
    skill = skill_filter.selectbox(
        "Kỹ năng", [None, *skills],
        format_func=lambda key: SKILL_NAMES[key] if key else "Tất cả kỹ năng",
    )
    if skill is not None:
        rows = [row for row in rows if row["skill"] == skill]
    view = st.radio("Báo cáo", ["Từng lượt làm bài", "Cặp luyện tập và độc lập", "Mẫu lỗi và gợi ý", "Diễn biến tự sửa", "Ngân hàng bài", "Đợt thử nghiệm"], horizontal=True)
    if view == "Đợt thử nghiệm":
        show_trials()
    elif view == "Ngân hàng bài":
        show_bank(module, skill)
    elif not rows:
        st.info("Chưa có lượt làm bài phù hợp.")
    elif view == "Cặp luyện tập và độc lập":
        show_pairs(rows)
    elif view == "Mẫu lỗi và gợi ý":
        show_errors(module, skill)
    elif view == "Diễn biến tự sửa":
        show_corrections(rows)
    else:
        show_attempts(rows)


def show_attempts(rows):
    sessions = sorted({row["session_id"] for row in rows})
    problems = sorted({row["problem_id"] for row in rows})
    filters = st.columns(5)
    session = filters[0].selectbox("Mã phiên", [None, *sessions], format_func=all_label)
    problem = filters[1].selectbox("Mã bài", [None, *problems], format_func=all_label)
    status = filters[2].selectbox(
        "Trạng thái", [None, "Chưa nộp", "Chưa hoàn thành", "Hoàn thành", "Đạt", "Chưa đạt"],
        format_func=all_label,
    )
    activity = filters[3].selectbox(
        "Loại lượt", [None, "Luyện tập", "Làm độc lập"], format_func=all_label
    )
    level = filters[4].selectbox("Mức độ", [None, *LEVELS], format_func=all_label, key="attempt_level")
    selected = [
        row for row in rows
        if (level is None or row["difficulty"] == level)
        and (session is None or row["session_id"] == session)
        and (problem is None or row["problem_id"] == problem)
        and (status is None or row["status"] == status)
        and (activity is None or row["activity"] == activity)
    ]
    completed = [row for row in selected if row["status"] == "Hoàn thành"]
    assisted = sum(row["max_hint_level"] > 0 for row in completed)
    totals = st.columns(4)
    totals[0].metric("Lượt làm bài", len(selected))
    totals[1].metric("Đã hoàn thành", len(completed))
    totals[2].metric("Hoàn thành sau khi xem gợi ý", assisted)
    totals[3].metric("Bài độc lập đạt", sum(row["status"] == "Đạt" for row in selected))

    if not selected:
        st.info("Không có lượt làm bài phù hợp với bộ lọc.")
        return

    st.dataframe(display_rows(selected), hide_index=True)
    st.download_button(
        "Tải CSV bảng đang xem",
        data=summary_csv(selected),
        file_name="tong_hop_luot_lam_bai.csv",
        mime="text/csv",
    )

    if st.checkbox("Chuẩn bị bảng rà soát chấm (Excel)"):
        events = read_events(session_id=session)
        submissions, hints = collect_review(events, selected)
        if submissions or hints:
            st.caption(f"{len(submissions)} lần nộp và {len(hints)} lượt mở gợi ý theo bộ lọc.")
            st.download_button(
                "Xuất bảng rà soát chấm",
                data=review_workbook(submissions, hints),
                file_name="Bang_ra_soat_cham_Dai_so_8.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        else:
            st.info("Chưa có lần nộp hoặc lượt mở gợi ý trong phạm vi đã chọn.")


def show_pairs(rows):
    pairs = pair_rows(rows)
    sessions = sorted({pair["session_id"] for pair in pairs})
    problems = sorted({pair["practice_problem"] for pair in pairs})
    filters = st.columns(2)
    session = filters[0].selectbox(
        "Mã phiên", [None, *sessions], format_func=all_label, key="pair_session"
    )
    problem = filters[1].selectbox(
        "Mã bài luyện", [None, *problems], format_func=all_label, key="pair_problem"
    )
    selected = [
        pair for pair in pairs
        if (session is None or pair["session_id"] == session)
        and (problem is None or pair["practice_problem"] == problem)
    ]
    if not selected:
        st.info("Không có cặp bài phù hợp với bộ lọc.")
        return

    totals = totals_by_problem(selected)
    overall = totals[0]
    metrics = st.columns(4)
    metrics[0].metric("Độc lập đã mở", overall["opened"])
    metrics[1].metric("Đã nộp hợp lệ", overall["submitted"])
    metrics[2].metric("Đạt", overall["passed"])
    rate = overall["pass_rate"]
    metrics[3].metric("Tỷ lệ đạt trên số bài đã nộp hợp lệ", f"{rate:g}%" if rate is not None else "—")
    st.caption(
        "Tỷ lệ nộp = số bài nộp hợp lệ / số bài đã mở. "
        "Tỷ lệ đạt = số bài đạt / số bài nộp hợp lệ. Ô trống khi mẫu số bằng 0."
    )

    st.subheader("Tổng hợp theo mã bài luyện")
    st.dataframe(display_rows(totals, TOTAL_LABELS), hide_index=True)
    st.download_button(
        "Tải CSV tổng hợp",
        data=summary_csv(totals, TOTAL_LABELS),
        file_name="tong_hop_cap_bai.csv",
        mime="text/csv",
    )
    st.subheader("Chi tiết từng cặp bài")
    st.dataframe(display_rows(selected, PAIR_LABELS), hide_index=True)
    st.download_button(
        "Tải CSV chi tiết cặp bài",
        data=summary_csv(selected, PAIR_LABELS),
        file_name="chi_tiet_cap_bai.csv",
        mime="text/csv",
    )


def show_errors(module, skill):
    rows = load_error_rows(module)
    if skill is not None:
        rows = [row for row in rows if problem_skill(row["problem_id"]) == skill]
    if not rows:
        st.info("Chưa có mã mẫu lỗi trong dữ liệu đang xem.")
        return

    codes = sorted({row["error_code"] for row in rows})
    code = st.selectbox("Mã mẫu lỗi", [None, *codes], format_func=all_label)
    selected = [row for row in rows if code is None or row["error_code"] == code]
    totals = error_totals(selected)
    st.caption(
        "Tỷ lệ = số lần có bước hợp lệ kế tiếp đúng / số lần có bước hợp lệ "
        "kế tiếp, trong nhóm đã xem gợi ý. Lượt nhập sai cú pháp được bỏ qua."
    )
    st.subheader("Tổng hợp mẫu lỗi")
    st.dataframe(display_rows(totals, ERROR_TOTAL_LABELS), hide_index=True)
    st.download_button(
        "Tải CSV tổng hợp mẫu lỗi",
        data=summary_csv(totals, ERROR_TOTAL_LABELS),
        file_name="tong_hop_mau_loi.csv",
        mime="text/csv",
    )
    st.subheader("Chi tiết từng lần ghi nhận")
    st.dataframe(display_rows(selected, DETAIL_LABELS), hide_index=True)
    st.download_button(
        "Tải CSV chi tiết mẫu lỗi",
        data=summary_csv(selected, DETAIL_LABELS),
        file_name="chi_tiet_mau_loi.csv",
        mime="text/csv",
    )


TIMELINE_LABELS = {
    "kind": "Loại bài", "problem_id": "Mã bài", "attempt_no": "Lần nộp",
    "action": "Sự kiện", "previous_step": "Bước đúng gần nhất",
    "submitted_step": "Dòng nộp", "detail": "Kết quả",
    "error_code": "Mã mẫu lỗi", "hint_level": "Mức gợi ý vừa mở",
    "hint_source": "Nguồn gợi ý",
    "first_wrong_attempt": "Bắt đầu sửa từ lần nộp",
    "repair_hint_level": "Mức gợi ý cao nhất trong lượt sửa",
}
EVENT_NAMES = {
    "problem_started": "Mở bài",
    "submission": "Nộp biểu thức",
    "hint_viewed": "Xem gợi ý",
    "completed": "Hoàn thành",
}
STATUS_NAMES = {
    "input": "Lỗi nhập liệu", "incorrect": "Sai toán", "repeat": "Bước lặp",
    "continue": "Đúng, còn làm tiếp", "complete": "Đạt yêu cầu",
}


def show_corrections(rows):
    practice_runs = [row for row in rows if row["activity"] == "Luyện tập"]
    if not practice_runs:
        st.info("Chưa có lượt luyện tập để xem.")
        return

    sessions = sorted({row["session_id"] for row in practice_runs})
    session_id = st.selectbox("Mã phiên", sessions, key="repair_session")
    runs = {row["run_id"]: row for row in practice_runs if row["session_id"] == session_id}
    run_id = st.selectbox(
        "Lượt luyện", list(runs), key="repair_run",
        format_func=lambda key: f'{runs[key]["problem_id"]} · {key[:8]}',
    )
    timeline = []
    for event in read_events(session_id, run_id):
        event["kind"] = "Luyện tập" if event["run_id"] == run_id else "Độc lập"
        event["action"] = EVENT_NAMES[event["event_type"]]
        event["detail"] = STATUS_NAMES.get(event["status"], "")
        event["hint_source"] = event["status"] if event["event_type"] == "hint_viewed" else ""
        if (
            event["kind"] == "Độc lập"
            and event["event_type"] == "submission"
            and event["status"] != "input"
        ):
            event["detail"] = "Đạt" if event["status"] == "complete" else "Chưa đạt"
        level = event["repair_hint_level"]
        if level is not None:
            how = "Tự sửa trước gợi ý" if level == 0 else f"Sửa sau gợi ý mức {level}"
            event["detail"] = f'{how}. {event["detail"]}.'
        timeline.append(event)

    st.caption("Mức gợi ý bằng 0 ở lượt sửa nghĩa là bước đó được sửa trước khi xem gợi ý.")
    st.dataframe(display_rows(timeline, TIMELINE_LABELS), hide_index=True)
    st.download_button(
        "Tải CSV diễn biến", data=summary_csv(timeline, TIMELINE_LABELS),
        file_name=f"dien_bien_{run_id[:8]}.csv", mime="text/csv",
    )


BANK_LABELS = {
    "practice_id": "Mã bài luyện", "practice": "Đề luyện", "practice_answer": "Đáp án luyện mẫu",
    "independent_id": "Mã bài độc lập", "independent": "Đề độc lập",
    "independent_answer": "Đáp án độc lập mẫu", "skill": "Mã kỹ năng", "difficulty": "Mức độ", "level": "Đặc điểm bài",
}


def show_bank(module, skill):
    level_col, search_col = st.columns(2)
    level = level_col.selectbox("Mức độ", [None, *LEVELS], format_func=all_label, key="bank_level")
    query = search_col.text_input(
        "Tìm mã bài", max_chars=30, placeholder="Ví dụ A23 hoặc IA23", key="bank_search",
    ).strip().upper()
    rows = []
    for practice_id, practice, _, _ in PROBLEMS:
        metadata = PAIR_METADATA[practice_id]
        if module is not None and not metadata.skill.startswith(module + "_"):
            continue
        if skill is not None and metadata.skill != skill:
            continue
        practice_level = difficulty(practice_id)
        if level is not None and level != practice_level:
            continue
        independent_id, independent = INDEPENDENT_PROBLEMS[practice_id]
        if query and query not in practice_id and query not in independent_id:
            continue
        rows.append({
            "practice_id": practice_id, "practice": division_expression(practice, DIVISORS.get(practice_id)),
            "practice_answer": metadata.practice_answer, "independent_id": independent_id,
            "independent": division_expression(independent, DIVISORS.get(independent_id)), "independent_answer": metadata.independent_answer,
            "skill": metadata.skill, "difficulty": practice_level, "level": metadata.level,
        })
    if not rows:
        st.info("Chưa tìm thấy bài theo các bộ lọc hiện tại.")
        return
    st.caption(f"{len(rows)} cặp bài luyện và bài độc lập")
    st.dataframe(display_rows(rows, BANK_LABELS), hide_index=True)
    st.download_button(
        "Tải CSV ngân hàng bài", data=summary_csv(rows, BANK_LABELS),
        file_name="ngan_hang_bai.csv", mime="text/csv",
    )


def trial_plan_rows(manifest):
    return [
        {"Giai đoạn": PHASES[item["phase"]], "Mô đun": MODULE_NAMES[item["module"]],
         "Mã kỹ năng": item["skill"], "Kỹ năng": item["skill_name"],
         "Mức độ": item.get("level", difficulty(item["code"])), "Mã đề": item["code"],
         "Đề": division_expression(item["source"], item.get("divisor"))}
        for item in manifest["items"]
    ]


def show_trials():
    with st.form("new_trial"):
        title = st.text_input("Tên đợt mới", max_chars=80)
        skills = st.multiselect(
            "Kỹ năng thử nghiệm", list(SKILL_NAMES),
            format_func=lambda code: f"{MODULE_NAMES[code[0]]} · {SKILL_NAMES[code]}",
        )
        assessment_level = st.selectbox("Mức đề trước–sau", LEVELS, key="trial_assessment_level")
        practice_level = st.selectbox(
            "Mức đề luyện", [None, *LEVELS],
            format_func=lambda value: value or "Tự chọn bài khác cùng kỹ năng",
            key="trial_practice_level",
        )
        compare_ai = st.checkbox("So sánh gợi ý cố định với AI")
        if compare_ai:
            st.caption(
                "Phân nhóm luân phiên theo thứ tự tham gia. Nhóm AI gửi đề và biểu thức đã đọc "
                "sang API khi học sinh mở gợi ý. API trả về mã phương án."
            )
        preview = st.form_submit_button("Xem trước bộ đề")

    if preview:
        st.session_state.pop("trial_draft", None)
        try:
            model = configured_model() if compare_ai else ""
            if compare_ai and not model:
                raise ValueError("Cần cấu hình OPENAI_API_KEY và OPENAI_HINT_MODEL trên máy chủ.")
            st.session_state.trial_draft = prepare_round(
                title, skills, model, assessment_level=assessment_level, practice_level=practice_level,
            )
        except ValueError as error:
            st.error(str(error))
    draft = st.session_state.get("trial_draft")
    if draft:
        draft_title, draft_manifest = draft
        st.subheader(f"Duyệt bộ đề · {draft_title}")
        st.caption(
            "Mã đợt sẽ dùng đúng bộ đề đang hiển thị. Nếu sửa lựa chọn, hãy bấm Xem trước bộ đề lại."
        )
        st.write(f'Chế độ gợi ý: {"Cố định và AI" if draft_manifest["model"] else "Cố định"}')
        st.dataframe(trial_plan_rows(draft_manifest), hide_index=True)
        if st.button("Xác nhận và mở đợt"):
            try:
                code = publish_round(draft_title, draft_manifest)
            except ValueError as error:
                st.error(str(error))
            else:
                st.session_state.pop("trial_draft", None)
                st.session_state.published_trial = code
                st.rerun()
    if code := st.session_state.pop("published_trial", None):
        st.success(f"Mã đợt: {code}")

    rounds = {code: (title, manifest) for code, title, manifest in list_rounds()}
    if not rounds:
        return
    code = st.selectbox("Đợt đang xem", list(rounds), format_func=lambda x: f"{rounds[x][0]} · {x}")
    _, manifest = rounds[code]
    section = st.radio(
        "Nội dung đợt", ["Dữ liệu thử nghiệm", "Đánh giá gợi ý AI", "Chấm gợi ý ẩn nguồn"],
        horizontal=True, key="trial_section",
    )
    if section == "Chấm gợi ý ẩn nguồn":
        show_hint_reviews(code, manifest)
        return
    if manifest["engine"] != engine_revision():
        st.info("Đợt này có thể xem và xuất lại báo cáo tại đây. Học sinh tiếp tục làm trên phiên bản đã tạo đợt.")
    with st.expander("Bộ đề cố định của đợt"):
        st.dataframe(trial_plan_rows(manifest), hide_index=True)
    participants = participant_states(code)
    rows = trial_rows(code, manifest, participants=participants)
    if section == "Đánh giá gợi ý AI":
        events = trial_event_rows(code, manifest)
        progress = progress_rows(participants, rows, manifest)
        show_hint_evaluation(code, manifest, progress, rows, events)
        return
    paired = [row for row in rows if row["pre"] != "Chưa nộp" and row["post"] != "Chưa nộp"]
    st.metric("Cặp trước–sau đã nộp đủ", len(paired))
    st.caption("Số đạt trước và sau dưới đây tính trên cùng số cặp đã nộp đủ, mỗi cặp là một người ở một kỹ năng.")
    columns = st.columns(2)
    columns[0].metric("Đạt trước luyện tập", sum(row["pre"] == "Đạt" for row in paired))
    columns[1].metric("Đạt sau luyện tập", sum(row["post"] == "Đạt" for row in paired))
    if not rows:
        st.info("Đợt này chưa có người tham gia.")
        return
    if manifest.get("model"):
        st.caption(f'Tên mô hình đã lưu cho đợt: {manifest["model"]}')
    progress = progress_rows(participants, rows, manifest)
    st.subheader("Tiến độ theo nhóm")
    st.caption("Người hoàn thành đã đi hết quy trình, kể cả khi bỏ qua bài luyện.")
    st.dataframe(display_rows(progress, PROGRESS_LABELS), hide_index=True)
    st.subheader("Kết quả theo người và kỹ năng")
    st.dataframe(display_rows(rows, REPORT_LABELS), hide_index=True)
    st.download_button(
        "Tải CSV thử nghiệm", data=summary_csv(rows, REPORT_LABELS),
        file_name=f"thu_nghiem_{code}.csv", mime="text/csv",
    )

    events = trial_event_rows(code, manifest)
    st.download_button(
        "Tải Excel dữ liệu thử nghiệm", data=experiment_workbook(progress, rows, events),
        file_name=f"du_lieu_thu_nghiem_{code}.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
    st.subheader("Nhật ký từng bước")
    if not events:
        st.info("Chưa có sự kiện chi tiết. Đợt từ bản cũ có thể chỉ có dữ liệu tổng hợp.")
        return
    people = sorted({event["participant"] for event in events})
    person = st.selectbox("Lọc nhật ký theo mã ẩn danh", [None, *people], format_func=all_label)
    selected = [
        {key: event.get(key) for key in TRACE_LABELS}
        for event in events if person is None or event["participant"] == person
    ]
    st.dataframe(display_rows(selected, TRACE_LABELS), hide_index=True)
    st.download_button(
        "Tải CSV nhật ký đang xem", data=summary_csv(selected, TRACE_LABELS),
        file_name=f"nhat_ky_thu_nghiem_{code}.csv", mime="text/csv",
    )



def show_hint_evaluation(code, manifest, progress, outcomes, events):
    comparison, exposure, episodes = hint_evaluation(progress, outcomes, events)
    st.subheader("Kết quả theo nhóm phân công")
    if not manifest.get("model"):
        st.info("Đợt này chỉ có nhóm gợi ý cố định. Có thể xem chỉ số của nhóm đã tham gia.")
    else:
        st.caption(f'Mô hình đã lưu cho đợt: {manifest["model"]}')
    st.caption("Đọc tỷ lệ cùng mẫu số. Ô trống nghĩa là không có mẫu số.")
    sections = {
        "Kết quả trước–sau": (
            "joined", "finished", "paired_people", "paired", "pre_rate", "post_rate", "gain", "improved", "declined",
        ),
        "Sửa lỗi trong bài luyện": (
            "practice_traced", "episodes", "hinted", "repaired_hinted", "hinted_rate",
            "median_attempts", "unfinished_hinted", "skipped_hinted",
        ),
        "Lượt mở gợi ý": ("fixed", "ai", "fallback", "ai_rate"),
    }
    for heading, keys in sections.items():
        st.markdown(f"**{heading}**")
        labels = {key: COMPARISON_LABELS[key] for key in ("group", *keys)}
        st.dataframe(display_rows(comparison, labels), hide_index=True)
    with st.expander("Cách tính các chỉ số"):
        for note in METHOD_NOTES:
            st.write(note)
    if exposure:
        st.subheader("Đợt sai theo nguồn gợi ý đã dùng")
        st.dataframe(display_rows(exposure, EXPOSURE_LABELS), hide_index=True)
        with st.expander("Chi tiết từng đợt sai"):
            st.dataframe(display_rows(episodes, EPISODE_LABELS), hide_index=True)
    else:
        st.info("Chưa có đợt sai nào trong nhật ký chi tiết để tính chỉ số sửa lỗi.")
    st.download_button(
        "Tải CSV so sánh gợi ý", data=summary_csv(comparison, COMPARISON_LABELS),
        file_name=f"so_sanh_goi_y_{code}.csv", mime="text/csv",
    )
    st.download_button(
        "Tải Excel đánh giá gợi ý",
        data=experiment_workbook(progress, outcomes, events, evaluation=(comparison, exposure, episodes)),
        file_name=f"danh_gia_goi_y_{code}.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )


def all_label(value):
    return "Tất cả" if value is None else value


if __name__ == "__main__":
    main()
