"""Màn hình tổng hợp dành cho giáo viên, chạy riêng trên máy quản lý."""

import streamlit as st

from reports.followup_summary import FOLLOWUP_LABELS, followup_rows
from reports.hint_evaluation import COMPARISON_LABELS, EPISODE_LABELS, EXPOSURE_LABELS, METHOD_NOTES, hint_evaluation
from reports.practice_hint_evaluation import (
    DETAIL_LABELS as PRACTICE_HINT_DETAILS, METHOD_NOTES as PRACTICE_HINT_NOTES,
    SUMMARY_LABELS as PRACTICE_HINT_SUMMARY, evaluate_practice_hints,
)
from reports.hint_review import show_hint_reviews
from reports.grading_review import collect_review, review_workbook
from reports.error_summary import DETAIL_LABELS, TOTAL_LABELS as ERROR_TOTAL_LABELS, error_totals, load_error_rows
from reports.pair_summary import PAIR_LABELS, TOTAL_LABELS, pair_rows, totals_by_problem
from algebra.exercise_catalog import CATALOG, CATALOG_MODULES, CATALOG_SKILLS, catalog_filter, skills_for_module
from algebra.polynomial_division import division_expression
from algebra.problems import (
    DIVISORS,
    MODULE_NAMES, SKILL_NAMES, problem_skill,
)
from algebra.recommendations import LEVELS, difficulty
from practice.practice_summary import display_rows, load_summary, summary_csv
from practice.session_log import read_events
from guidance.ai_hints import configured_model
from experiments.fraction_trials import MODULE_LABEL as FRACTION_TRIAL_LABEL, OUTCOME_LABELS, SKILLS as FRACTION_TRIAL_SKILLS, fraction_rows, prepare_fraction_round
from experiments.transfer import PHASE_LABELS, prepare_transfer_round, trial_trace
from functools import partial
from reports.transfer_evaluation import METHOD as TRANSFER_METHOD, transfer_evaluation, transfer_labels
from experiments.trials import REPORT_LABELS, prepare_round, publish_round, list_rounds, engine_matches, participant_states, trial_rows, class_rounds, trial_class_names
from ui.student_access import administrator_access
from ui.workspace_ui import STYLE, header
from reports.trial_reporting import PROGRESS_LABELS, TRACE_LABELS, experiment_workbook, progress_rows


def main():
    st.set_page_config(page_title="Theo dõi luyện tập Đại số 8", layout="wide")
    st.markdown(STYLE, unsafe_allow_html=True)
    header("Quản trị hệ thống", "Báo cáo lượt khách, ngân hàng bài và thử nghiệm")
    if administrator_access():
        show_teacher()


def show_teacher(*, guest_reports_only=False):
    st.subheader("Báo cáo lượt khách" if guest_reports_only else "Báo cáo và ngân hàng bài")
    st.button("Cập nhật dữ liệu")
    st.caption("Các báo cáo luyện tập ở đây sử dụng lượt khách. Lịch sử tài khoản học sinh được xem từ trang cá nhân.")
    rows = load_summary(guest_only=True)

    module, skill = report_filters(include_fraction=not guest_reports_only)
    if module is not None:
        rows = [row for row in rows if row["module"] == module]
    if skill is not None:
        rows = [row for row in rows if row["skill"] == skill]
    options = ["Từng lượt làm bài", "Cặp luyện tập và độc lập", "Mẫu lỗi và gợi ý",
               "Diễn biến tự sửa", "Luyện bài tương tự", "Hiệu quả gợi ý khi luyện"]
    if not guest_reports_only:
        options += ["Ngân hàng bài", "Đợt thử nghiệm"]
    view = st.radio("Báo cáo", options, horizontal=True)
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
    elif view == "Luyện bài tương tự":
        show_followups(rows)
    elif view == "Hiệu quả gợi ý khi luyện":
        show_practice_hint_evaluation(rows)
    else:
        show_attempts(rows)


def report_filters(*, include_fraction=False):
    module_filter, skill_filter = st.columns(2)
    modules = CATALOG_MODULES if include_fraction else MODULE_NAMES
    labels = CATALOG_SKILLS if include_fraction else SKILL_NAMES
    module = module_filter.selectbox(
        "Mô đun", [None, *modules],
        format_func=lambda key: modules[key] if key else "Tất cả",
    )
    skills = [key for key in skills_for_module(module) if key in labels]
    skill = skill_filter.selectbox(
        "Kỹ năng", [None, *skills],
        format_func=lambda key: labels[key] if key else "Tất cả kỹ năng",
    )
    return module, skill


def show_bank_catalog(on_select=None):
    show_bank(*report_filters(include_fraction=True), on_select=on_select)

def show_practice_hint_evaluation(rows):
    st.caption("Dữ liệu luyện tập thông thường, phân theo nguồn gợi ý thực tế.")
    level = st.selectbox("Mức độ bài gốc", [None, *LEVELS], format_func=all_label)
    allowed = {
        (row["session_id"], row["run_id"]) for row in rows
        if row["activity"] == "Luyện tập" and (level is None or row["difficulty"] == level)
    }
    summary, details = evaluate_practice_hints(read_events(guest_only=True), allowed) if allowed else ([], [])
    if not details:
        st.info("Chưa có đợt sai toán trong phạm vi đã chọn.")
        return

    st.dataframe(display_rows(summary, PRACTICE_HINT_SUMMARY), hide_index=True)
    with st.expander("Cách tính và phạm vi"):
        for note in PRACTICE_HINT_NOTES:
            st.write(note)
        st.caption("Để xem so sánh theo nhóm được phân công, mở Đợt thử nghiệm → Đánh giá gợi ý AI.")
    with st.expander("Chi tiết từng đợt sửa"):
        st.dataframe(display_rows(details, PRACTICE_HINT_DETAILS), hide_index=True)
    summary_download, detail_download = st.columns(2)
    summary_download.download_button(
        "Tải CSV tổng hợp nguồn gợi ý", data=summary_csv(summary, PRACTICE_HINT_SUMMARY),
        file_name="tong_hop_nguon_goi_y_khi_luyen.csv", mime="text/csv",
    )
    detail_download.download_button(
        "Tải CSV chi tiết đợt sửa", data=summary_csv(details, PRACTICE_HINT_DETAILS),
        file_name="chi_tiet_dot_sua_va_bai_tuong_tu.csv", mime="text/csv",
    )


def show_followups(rows):
    sessions = sorted({row["session_id"] for row in rows})
    session_id = st.selectbox("Mã phiên", [None, *sessions], format_func=all_label)
    selected = followup_rows(
        read_events(session_id, guest_only=True),
        {(row["session_id"], row["run_id"]) for row in rows},
    )
    if not selected:
        st.info("Chưa có lượt luyện bài tương tự phù hợp.")
        return
    st.caption(
        "Lần kiểm tra đầu tính cả lỗi nhập liệu. Kết quả trước gợi ý cho thấy "
        "học sinh đã áp dụng lại như thế nào ở bài này."
    )
    st.dataframe(display_rows(selected, FOLLOWUP_LABELS), hide_index=True)
    st.download_button(
        "Tải CSV luyện bài tương tự", data=summary_csv(selected, FOLLOWUP_LABELS),
        file_name="luyen_bai_tuong_tu.csv", mime="text/csv",
    )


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
        events = read_events(session_id=session, guest_only=True)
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
    rows = load_error_rows(module, guest_only=True)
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
    for event in read_events(session_id, run_id, guest_only=True):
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
    "module": "Mô đun", "paired": "Có bài độc lập",
    "practice_id": "Mã bài luyện", "practice": "Đề luyện", "practice_answer": "Đáp án luyện mẫu",
    "independent_id": "Mã bài độc lập", "independent": "Đề độc lập",
    "independent_answer": "Đáp án độc lập mẫu", "skill": "Mã kỹ năng", "difficulty": "Mức độ", "level": "Đặc điểm bài",
}


def show_bank(module, skill, *, on_select=None):
    level_col, search_col = st.columns(2)
    level = level_col.selectbox("Mức độ", [None, *LEVELS], format_func=all_label, key="bank_level")
    query = search_col.text_input(
        "Tìm mã bài", max_chars=30, placeholder="Ví dụ A23 hoặc IA23", key="bank_search",
    ).strip().upper()
    paired_only = st.checkbox("Chỉ bài có đề độc lập", key="bank_paired_only")
    rows = [CATALOG[code] for code in catalog_filter(module, skill, level, query, paired_only)]
    if not rows:
        st.info("Chưa tìm thấy bài theo các bộ lọc hiện tại.")
        return
    st.caption(f"{len(rows)} bài luyện · {sum(row['paired'] == 'Có' for row in rows)} bài có đề độc lập")
    st.dataframe(display_rows(rows, BANK_LABELS), hide_index=True)
    if on_select is not None:
        code = st.selectbox(
            "Bài cần chọn để giao", [row["practice_id"] for row in rows],
            format_func=lambda item: f'{item} · {CATALOG_SKILLS[CATALOG[item]["skill"]]}',
        )
        st.button("Chọn bài để giao", type="primary", on_click=on_select, args=(code,))
    st.download_button(
        "Tải CSV ngân hàng bài", data=summary_csv(rows, BANK_LABELS),
        file_name="ngan_hang_bai.csv", mime="text/csv",
    )


def trial_plan_rows(manifest):
    return [
        {"Giai đoạn": PHASE_LABELS[item["phase"]], "Mô đun": FRACTION_TRIAL_LABEL if item["module"] == "P" else MODULE_NAMES[item["module"]],
         "Mã kỹ năng": item["skill"], "Kỹ năng": item["skill_name"],
         "Mức độ": item.get("level", difficulty(item["code"])), "Mã đề": item["code"],
         "Đề": division_expression(item["source"], item.get("divisor"))}
        for item in manifest["items"]
    ]


def show_trials(*, teacher=None, classroom=None):
    class_id = classroom["id"] if classroom else None
    draft_key = ("trial_draft" if teacher is None
                 else f"trial_draft_{teacher[0]}_{teacher[1]}_{class_id}")
    if classroom:
        st.caption(f'Thử nghiệm của lớp {classroom["name"]}. Học sinh đăng nhập rồi vào bằng mã đợt.')
    if classroom and classroom["archived"]:
        st.info("Lớp đã lưu trữ. Có thể xem và xuất dữ liệu các đợt đã mở.")
    else:
        show_trial_creation(draft_key, teacher, class_id)
    rounds = {code: (title, manifest) for code, title, manifest in (
        class_rounds(teacher, class_id) if teacher is not None else list_rounds()
    )}
    if not rounds:
        st.caption("Chưa có đợt thử nghiệm trong phạm vi này.")
        return
    labels = {} if teacher is not None else trial_class_names()
    selected_key = f"{draft_key}_selected"
    published = st.session_state.pop(f"{draft_key}_published", None)
    if published in rounds:
        st.session_state[selected_key] = published
        st.session_state.trial_section = "Dữ liệu thử nghiệm"
        st.success("Đã mở đợt mới. Sao chép mã bên dưới để gửi cho học sinh.")
    code = st.selectbox(
        "Đợt đang xem", list(rounds), key=selected_key,
        format_func=lambda value: f'{rounds[value][0]} · {value}' + (
            f' · {labels.get(value, "Theo mã đợt")}' if teacher is None else ""
        ),
    )
    if not classroom or not classroom["archived"]:
        st.caption("Mã đợt đang xem · Học sinh nhập mã này tại Thử nghiệm")
        st.code(code, language=None)
    show_trial_report(code, rounds[code][1])


def show_trial_creation(draft_key, teacher, class_id):
    with st.form("new_trial"):
        title = st.text_input("Tên đợt mới", max_chars=80)
        skill_options = {code: f"{MODULE_NAMES[code[0]]} · {name}" for code, name in SKILL_NAMES.items()}
        skill_options.update({code: f"{FRACTION_TRIAL_LABEL} · {name}" for code, (_, name) in FRACTION_TRIAL_SKILLS.items()})
        skills = st.multiselect("Kỹ năng thử nghiệm", list(skill_options), format_func=skill_options.__getitem__)
        st.caption("Mỗi đợt phân thức dùng một nhóm kỹ năng cùng mức. Cơ bản: rút gọn, cộng, nhân. Vận dụng: trừ. Nâng cao: chia. Thử thách: biểu thức tổng hợp.")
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
        include_transfer = st.checkbox("Thêm bài tương tự sau luyện tập")
        preview = st.form_submit_button("Xem trước bộ đề")

    if preview:
        st.session_state.pop(draft_key, None)
        try:
            model = configured_model() if compare_ai else ""
            if compare_ai and not model:
                raise ValueError("Cần cấu hình OPENAI_API_KEY và OPENAI_HINT_MODEL trên máy chủ.")
            fraction_round = any(skill in FRACTION_TRIAL_SKILLS for skill in skills)
            if fraction_round:
                if any(skill not in FRACTION_TRIAL_SKILLS for skill in skills):
                    raise ValueError("Với đợt phân thức, chỉ chọn các kỹ năng thuộc mô đun này.")
                prepare = partial(prepare_fraction_round, include_transfer=include_transfer)
            else:
                prepare = prepare_transfer_round if include_transfer else prepare_round
            st.session_state[draft_key] = prepare(
                title, skills, model, assessment_level=assessment_level, practice_level=practice_level,
            )
        except ValueError as error:
            st.error(str(error))
    draft = st.session_state.get(draft_key)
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
                code = publish_round(draft_title, draft_manifest, teacher=teacher, class_id=class_id)
            except (ValueError, PermissionError) as error:
                st.error(str(error))
            else:
                st.session_state.pop(draft_key, None)
                st.session_state[f"{draft_key}_published"] = code
                st.rerun()

def show_trial_report(code, manifest):
    sections = ["Dữ liệu thử nghiệm", "Đánh giá gợi ý AI", "Chấm gợi ý ẩn nguồn"]
    if manifest.get("transfer_protocol"):
        sections.append("Kết quả bài tương tự")
    section = st.radio(
        "Nội dung đợt", sections,
        horizontal=True, key="trial_section",
    )
    if section == "Chấm gợi ý ẩn nguồn":
        show_hint_reviews(code, manifest)
        return
    if not engine_matches(manifest):
        st.info("Đợt này có thể xem và xuất lại báo cáo tại đây. Học sinh tiếp tục làm trên phiên bản đã tạo đợt.")
    with st.expander("Bộ đề cố định của đợt"):
        st.dataframe(trial_plan_rows(manifest), hide_index=True)
    participants = participant_states(code)
    is_fraction = "fraction_protocol" in manifest
    rows = (fraction_rows(code, manifest, participants) if is_fraction
            else trial_rows(code, manifest, participants=participants))
    outcome_labels = {**REPORT_LABELS, **OUTCOME_LABELS} if is_fraction else REPORT_LABELS
    if section == "Kết quả bài tương tự":
        show_transfer_evaluation(code, manifest, rows)
        return
    if section == "Đánh giá gợi ý AI":
        events = trial_trace(code, manifest)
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
    st.dataframe(display_rows(rows, outcome_labels), hide_index=True)
    st.download_button(
        "Tải CSV thử nghiệm", data=summary_csv(rows, outcome_labels),
        file_name=f"thu_nghiem_{code}.csv", mime="text/csv",
    )

    events = trial_trace(code, manifest)
    st.download_button(
        "Tải Excel dữ liệu thử nghiệm", data=experiment_workbook(progress, rows, events, transfer=transfer_evaluation(manifest, rows, events), outcome_labels=outcome_labels),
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



def show_transfer_evaluation(code, manifest, rows):
    summary, details = transfer_evaluation(manifest, rows, trial_trace(code, manifest))
    summary_labels, detail_labels = transfer_labels(summary, details)
    st.subheader("Kết quả bài tương tự theo nhóm phân công")
    st.dataframe(display_rows(summary, summary_labels), hide_index=True)
    if "fraction_protocol" in manifest:
        st.caption("Bước đầu là kiểm tra điều kiện. Cột đạt trong hai lần đầu yêu cầu cả điều kiện và kết quả đúng trước khi mở gợi ý.")
    with st.expander("Cách đọc kết quả bài tương tự"):
        for note in TRANSFER_METHOD:
            st.write(note)
    st.download_button(
        "Tải CSV tổng hợp bài tương tự", summary_csv(summary, summary_labels),
        file_name=f"tong_hop_bai_tuong_tu_{code}.csv", mime="text/csv",
    )
    if details:
        st.dataframe(display_rows(details, detail_labels), hide_index=True)
        st.download_button(
            "Tải CSV chi tiết bài tương tự", summary_csv(details, detail_labels),
            file_name=f"chi_tiet_bai_tuong_tu_{code}.csv", mime="text/csv",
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
