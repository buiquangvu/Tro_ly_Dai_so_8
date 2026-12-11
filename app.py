import re
from uuid import UUID, uuid4

import streamlit as st

from ai_hints import choose_hint, configured_model, hint_catalog
from challenge_hints import CHALLENGE_GUIDANCE, challenge_hints
from contextual_hints import contextual_hints
from general_hints import GENERAL_HINTS
from hints import ERROR_LABELS, match_error
from identity_hints import CUBIC_EXPANSION, FORMULAS, cubic_expansion_hints, identity_hints
from polynomial_division import FORMAT_HELP, INSTRUCTION, check_division, division_expression, division_hints
from problems import DIVISORS, INDEPENDENT_TO_PRACTICE, IDENTITY_SKILLS, INDEPENDENT_PROBLEMS, MODULE_NAMES, PROBLEMS, SKILL_NAMES, problem_module, problem_skill
from session_log import export_csv, record_event
from step_checker import SUPERSCRIPTS, check_step, parse_step
from trial import show_trial
from practice_resume import practice_progress, restore_practice, resumable
from practice_summary import load_summary
from recommendations import CHALLENGE_LEVEL, LEVELS, difficulty, recommend
from teacher import show_teacher
from workspace_ui import STYLE, header, lesson_context, teacher_access

PRACTICE_HINTS = hint_catalog()
PRACTICE_INDEX = {problem[0]: index for index, problem in enumerate(PROBLEMS)}

def current_hints():
    error_code = st.session_state.error_code
    if error_code in PRACTICE_HINTS:
        return "", PRACTICE_HINTS[error_code]
    problem_id = current_problem()[0]
    feedback = st.session_state.feedback
    status = feedback[0] if feedback else ""
    skill = problem_skill(problem_id)
    if problem_id in DIVISORS:
        return "division", division_hints(problem_id, error_code, status == "continue")
    if problem_id in CHALLENGE_GUIDANCE and status in ("", "input"):
        return "challenge", challenge_hints(problem_id)
    if skill in IDENTITY_SKILLS:
        return "identity", identity_hints(skill, status)
    previous = parse_step(st.session_state.accepted_steps[-1])
    if skill in CUBIC_EXPANSION:
        return "cubic_expansion", cubic_expansion_hints(skill, status, previous.structure)
    stage, hints = contextual_hints(problem_id, previous, status)
    default = GENERAL_HINTS.get(problem_skill(problem_id), GENERAL_HINTS[problem_module(problem_id)])
    return stage, hints or default

def log_event(event_type, **details):
    problem_id = current_problem()[0]
    record_event(
        st.session_state.session_id,
        st.session_state.run_id,
        problem_id,
        event_type,
        st.session_state.attempts,
        max_hint_level=st.session_state.max_hint_level,
        **details,
    )


def current_problem():
    practice = PROBLEMS[st.session_state.problem_index]
    if st.session_state.practice_run_id is not None:
        problem_id, original = INDEPENDENT_PROBLEMS[practice[0]]
        return problem_id, original, None, None
    return practice


def reset_problem():
    problem_id, original, _, _ = current_problem()
    set_math_draft(problem_id, "")
    st.session_state.accepted_steps = [division_expression(original, DIVISORS.get(problem_id))]
    st.session_state.feedback = None
    st.session_state.first_wrong_attempt = None
    st.session_state.repair_hint_level = 0
    st.session_state.last_repair_result = None
    st.session_state.complete = False
    st.session_state.independent_submitted = False
    st.session_state.attempts = 0
    st.session_state.input_errors = 0
    st.session_state.error_code = ""
    st.session_state.hint_level = 0
    st.session_state.shown_hints = []
    st.session_state.max_hint_level = 0
    st.session_state.run_id = uuid4().hex
    log_event("problem_started", practice_run_id=st.session_state.practice_run_id)


def start_independent():
    st.session_state.practice_run_id = st.session_state.run_id
    reset_problem()


def available_indices():
    skill = st.session_state.skill_choice
    level = st.session_state.get("difficulty_choice")
    module = st.session_state.module_choice
    identities = module == "B" and st.session_state.get("identities_only")
    return [
        index for index, problem in enumerate(PROBLEMS)
        if problem_module(problem[0]) == module
        and (not identities or problem_skill(problem[0]) in IDENTITY_SKILLS)
        and (skill is None or problem_skill(problem[0]) == skill)
        and (level is None or difficulty(problem[0]) == level)
    ]


def change_filters():
    st.session_state.practice_run_id = None
    indices = available_indices()
    if indices:
        st.session_state.problem_index = indices[0]
        reset_problem()


def change_skill():
    st.session_state.difficulty_choice = None
    change_filters()


def change_identity_group():
    st.session_state.skill_choice = None
    change_skill()


def change_module():
    st.session_state.identities_only = False
    st.session_state.skill_choice = None
    change_skill()


def select_problem(problem_id, level=None):
    practice_id = INDEPENDENT_TO_PRACTICE.get(problem_id, problem_id)
    st.session_state.module_choice = problem_module(practice_id)
    st.session_state.identities_only = problem_skill(practice_id) in IDENTITY_SKILLS
    st.session_state.skill_choice = problem_skill(practice_id)
    st.session_state.difficulty_choice = level
    st.session_state.problem_index = PRACTICE_INDEX[practice_id]


def open_recommended(problem_id):
    select_problem(problem_id, CHALLENGE_LEVEL if difficulty(problem_id) == CHALLENGE_LEVEL else None)
    st.session_state.practice_run_id = None
    reset_problem()


def resume_run(run_id, keep_filters=False):
    row = next(
        (row for row in load_summary(st.session_state.session_id)
         if row["run_id"] == run_id and resumable(row)),
        None,
    )
    if row is None:
        st.session_state.student_notice = ("warning", "Lượt này đã đổi. Hãy chọn lại trong lịch sử.")
        return
    problem_id = row["problem_id"]
    if keep_filters:
        st.session_state.problem_index = PRACTICE_INDEX[problem_id]
    else:
        select_problem(problem_id, difficulty(problem_id))
    st.session_state.practice_run_id = row["practice_run_id"]
    _, original, _, _ = current_problem()
    state, draft = restore_practice(row, division_expression(original, DIVISORS.get(problem_id)))
    st.session_state.update(state)
    set_math_draft(problem_id, draft)
    st.session_state.student_notice = ("success", f"Đã mở lại lượt đang làm · {problem_id}.")


def open_by_code(problem_id):
    history = load_summary(st.session_state.session_id)
    previous = next(
        (row for row in history if row["problem_id"] == problem_id and resumable(row)),
        None,
    )
    if previous is not None:
        resume_run(previous["run_id"])
    else:
        select_problem(problem_id, difficulty(problem_id))
        st.session_state.practice_run_id = None
        reset_problem()


def open_filtered(problem_id):
    pending = next(
        (row for row in load_summary(st.session_state.session_id)
         if row["problem_id"] == problem_id and resumable(row)),
        None,
    )
    if pending is not None:
        resume_run(pending["run_id"], keep_filters=True)
    else:
        st.session_state.problem_index = PRACTICE_INDEX[problem_id]
        st.session_state.practice_run_id = None
        reset_problem()


def set_math_draft(problem_id, source):
    field = f"step_{problem_id}"
    st.session_state[field] = source
    if problem_id in DIVISORS:
        quotient, _, remainder = source.partition(";")
        st.session_state[field + "_q"] = quotient.strip()
        st.session_state[field + "_r"] = remainder.strip()


def toggle_division_input(problem_id):
    field = f"step_{problem_id}"
    split = st.session_state.get("split_division_input", False)
    if split:
        quotient = st.session_state.get(field + "_q", "")
        remainder = st.session_state.get(field + "_r", "")
        source = f"{quotient}; {remainder}" if remainder else quotient
    else:
        source = st.session_state.get(field, "")
    set_math_draft(problem_id, source)
    st.session_state.split_division_input = not split


def insert_math(symbol, field, target_key=None):
    if target_key is not None:
        field += st.session_state.get(target_key, "_q")
    value = st.session_state.get(field, "")
    if len(value) + len(symbol) <= 100:
        st.session_state[field] = value + symbol


def preview_formula(source, divisor):
    parts = source.split(";") if divisor else [source]
    if divisor and len(parts) != 2:
        raise ValueError("Nhập thương và phần dư, phân cách bằng dấu ;.")
    formulas = []
    for part in parts:
        normalized = parse_step(part).source
        normalized = re.sub(
            r"[⁰¹²³⁴⁵⁶⁷⁸⁹]+",
            lambda match: "^{" + match[0].translate(SUPERSCRIPTS) + "}",
            normalized,
        )
        formulas.append(normalized.replace("**", "^").replace("*", r"\cdot "))
    return formulas


def math_input(problem_id, independent, divisor, locked):
    field = f"step_{problem_id}"
    split = bool(divisor and st.session_state.get("split_division_input", False))
    with st.form(f"solution_{problem_id}"):
        if split:
            quotient_col, remainder_col = st.columns(2)
            quotient = quotient_col.text_input(
                "Thương", key=field + "_q", max_chars=100,
                disabled=locked, placeholder="Ví dụ x+1",
            )
            remainder = remainder_col.text_input(
                "Phần dư", key=field + "_r", max_chars=100,
                disabled=locked, placeholder="Nhập 0 nếu chia hết",
            )
            source = f"{quotient}; {remainder}"
        else:
            source = st.text_input(
                "Nhập kết quả cuối cùng" if independent else "Nhập một dòng biến đổi",
                key=field, max_chars=100, disabled=locked,
                help="Có thể dùng số mũ như x^2 hoặc x².",
                placeholder="Ví dụ x+1; 0" if divisor else "Ví dụ 2(x+3)",
            )
        primary, secondary = st.columns(2)
        with primary:
            submitted = st.form_submit_button(
                "Nộp kết quả" if independent else "Kiểm tra", disabled=locked, type="primary",
            )
        with secondary:
            preview = st.form_submit_button("Xem trước biểu thức", disabled=locked)
        if not locked:
            if divisor:
                st.form_submit_button(
                    "Dùng một ô với dấu ;" if split else "Tách ô thương và phần dư",
                    on_click=toggle_division_input, args=(problem_id,),
                )
            with st.expander("Bàn phím Toán"):
                keys = [("x", "x"), ("²", "^2"), ("³", "^3"), ("(", "("), (")", ")"), ("−", "-")]
                target_key = None
                if split:
                    target_key = f"math_target_{problem_id}"
                    st.selectbox(
                        "Chèn vào", ["_q", "_r"], key=target_key,
                        format_func=lambda key: "Thương" if key == "_q" else "Phần dư",
                    )
                elif divisor:
                    keys.append((";", "; "))
                for index, (label, symbol) in enumerate(keys):
                    if index % 3 == 0:
                        columns = st.columns(3)
                    with columns[index % 3]:
                        st.form_submit_button(label, on_click=insert_math, args=(symbol, field, target_key))
                st.form_submit_button("Xóa nội dung nhập", on_click=set_math_draft, args=(problem_id, ""))
    if preview:
        try:
            formulas = preview_formula(source, divisor)
        except ValueError as error:
            st.warning(str(error))
        else:
            st.caption("Xem trước · Chưa nộp")
            for label, formula in zip(("Thương", "Phần dư") if divisor else ("",), formulas):
                if label:
                    st.caption(label)
                st.latex(formula)
    return source, submitted


def show_student_navigation(history, progress, run_id):
    with st.sidebar:
        with st.expander("Tìm bài theo mã"):
            selection = st.selectbox(
                "Mã bài luyện", [None, *PRACTICE_INDEX], key="quick_problem",
                format_func=lambda code: (
                    f"{code} · {SKILL_NAMES[problem_skill(code)]} · {difficulty(code)} · "
                    f"{progress.get(code, 'Chưa làm')}" if code else "Gõ mã bài, ví dụ A23"
                ),
            )
            if selection:
                st.button("Mở bài theo mã", on_click=open_by_code, args=(selection,))
        with st.expander("Tiếp tục bài đang làm"):
            pending = {
                row["run_id"]: row for row in history
                if row["run_id"] != run_id and resumable(row)
            }
            if not pending:
                st.caption("Chưa có lượt khác để mở lại.")
            else:
                selection = st.selectbox(
                    "Lượt đang làm", [None, *pending], key="pending_practice",
                    format_func=lambda key: (
                        f'{pending[key]["problem_id"]} · {pending[key]["activity"]} · '
                        f'{pending[key]["submissions"]} lượt nộp · {pending[key]["started_at"]}'
                        if key else "Chọn một lượt đã lưu"
                    ),
                )
                if selection:
                    st.button("Tiếp tục lượt đã lưu", on_click=resume_run, args=(selection,))


def show_problem_browser(indices, history, progress):
    with st.expander("Danh sách bài và tiến độ"):
        status = st.selectbox(
            "Hiện bài theo tiến độ", ["Tất cả", "Chưa làm", "Đang làm", "Hoàn thành"],
            key="browse_progress",
        )
        codes = [PROBLEMS[index][0] for index in indices]
        filtered = [code for code in codes if status == "Tất cả" or progress.get(code, "Chưa làm") == status]
        if filtered:
            selection = st.selectbox(
                "Bài trong bộ lọc", filtered, key="browse_code",
                format_func=lambda code: f"{code} · {SKILL_NAMES[problem_skill(code)]} · "
                                         f"{progress.get(code, 'Chưa làm')}",
            )
            st.button("Mở bài đã chọn", on_click=open_filtered, args=(selection,))
        else:
            st.caption("Chưa có bài ở trạng thái này trong bộ lọc hiện tại.")
        pending = next(
            (row for row in history if resumable(row) and row["run_id"] != st.session_state.run_id),
            None,
        )
        if pending:
            st.button(
                f'Tiếp tục lượt đang làm · {pending["problem_id"]}',
                on_click=resume_run, args=(pending["run_id"],),
            )


def next_problem(direction=1):
    indices = available_indices()
    if not indices:
        return
    current = st.session_state.problem_index
    target = indices[(indices.index(current) + direction) % len(indices)] if current in indices else indices[0]
    st.session_state.practice_run_id = None
    st.session_state.problem_index = target
    reset_problem()


def reveal_hint(use_ai):
    level = st.session_state.hint_level
    error_code = st.session_state.error_code
    stage, hints = current_hints()
    if (
        level >= len(hints) or st.session_state.practice_run_id is not None
        or st.session_state.complete
    ):
        return
    candidates = hints[level]
    model = configured_model() if use_ai else ""
    if use_ai and model:
        problem_id, original, _, _ = current_problem()
        if problem_id in DIVISORS:
            feedback = st.session_state.feedback
            context = {
                "problem": division_expression(original, DIVISORS[problem_id]),
                "previous": st.session_state.accepted_steps[-1],
                "submitted": feedback[2] if feedback and feedback[0] in ("continue", "incorrect") else "",
                "error": error_code,
                "level": level + 1,
                "stage": stage,
            }
        else:
            previous = parse_step(st.session_state.accepted_steps[-1])
            feedback = st.session_state.feedback
            submitted = ""
            if feedback and feedback[0] in ("continue", "incorrect"):
                step = parse_step(feedback[2])
                submitted = step.source if stage else str(step.polynomial.as_expr())
            context = {
                "problem": original,
                "previous": previous.source if stage else str(previous.polynomial.as_expr()),
                "submitted": submitted,
                "error": error_code,
                "level": level + 1,
            }
            if stage:
                context["stage"] = stage
        selected = choose_hint(candidates, model, context)
    else:
        selected = {"choice": "A", "source": "Dự phòng" if use_ai else "Cố định"}

    hint_text = candidates[selected["choice"]]
    st.session_state.shown_hints.append((hint_text, selected["source"]))
    st.session_state.hint_level += 1
    st.session_state.max_hint_level = max(
        st.session_state.max_hint_level, st.session_state.hint_level
    )
    if st.session_state.first_wrong_attempt is not None:
        st.session_state.repair_hint_level = max(
            st.session_state.repair_hint_level, st.session_state.hint_level
        )
    log_event(
        "hint_viewed", hint_level=st.session_state.hint_level,
        error_code=error_code, status=selected["source"], display_text=hint_text,
    )


def load_for_edit(problem_id, source):
    set_math_draft(problem_id, source)


def main():
    st.set_page_config(page_title="Trợ lý Đại số lớp 8", layout="wide")
    st.markdown(STYLE, unsafe_allow_html=True)
    area = st.sidebar.selectbox("Khu vực", ["Học sinh", "Giáo viên"], key="workspace_role")
    if area == "Giáo viên":
        header("Góc giáo viên", "Theo dõi luyện tập, thử nghiệm và rà soát gợi ý")
        if teacher_access():
            show_teacher()
        return
    header("AI-STEP: Trợ lý Đại số lớp 8", "Luyện từng bước và kiểm tra cách làm")
    st.markdown(
        '<p class="algebra-mobile-note">Mở thanh bên để chọn kỹ năng, tìm mã bài hoặc tiếp tục bài đã lưu.</p>',
        unsafe_allow_html=True,
    )

    mode = st.sidebar.radio("Chế độ", ["Luyện tập thông thường", "Thử nghiệm"])
    if mode == "Thử nghiệm":
        show_trial()
        return

    resumed = st.session_state.pop("resume_requested", None)
    if resumed:
        st.session_state.session_id = resumed
        st.session_state.practice_run_id = None
        reset_problem()

    if "problem_index" not in st.session_state:
        st.session_state.problem_index = 0
        st.session_state.session_id = uuid4().hex
        st.session_state.practice_run_id = None
        reset_problem()

    current_module = problem_module(current_problem()[0])
    current_module = st.sidebar.radio(
        "Mô đun", MODULE_NAMES, index=list(MODULE_NAMES).index(current_module),
        key="module_choice", format_func=MODULE_NAMES.__getitem__, on_change=change_module,
    )
    if current_module == "B":
        st.sidebar.checkbox(
            "Dùng hằng đẳng thức", key="identities_only", on_change=change_identity_group,
        )
    skills = (
        IDENTITY_SKILLS if current_module == "B" and st.session_state.get("identities_only")
        else [key for key in SKILL_NAMES if key.startswith(current_module + "_")]
    )
    st.sidebar.selectbox(
        "Kỹ năng", [None, *skills],
        format_func=lambda key: SKILL_NAMES[key] if key else "Tất cả kỹ năng",
        key="skill_choice", on_change=change_skill,
    )
    st.sidebar.selectbox(
        "Mức độ", [None, *LEVELS],
        format_func=lambda key: key or "Tất cả mức độ",
        key="difficulty_choice", on_change=change_filters,
    )
    indices = available_indices()
    if not indices:
        if st.session_state.difficulty_choice == CHALLENGE_LEVEL:
            st.info("Kỹ năng này chưa có bài Thử thách. Em hãy chọn kỹ năng hoặc mức độ khác.")
        else:
            st.info("Kỹ năng này chưa có bài ở mức đã chọn. Em hãy chọn mức khác.")
        return
    # Widget state can be restored independently of the active exercise.
    if st.session_state.problem_index not in indices:
        st.session_state.practice_run_id = None
        st.session_state.problem_index = indices[0]
        reset_problem()
        st.info("Đã mở bài đầu tiên phù hợp với bộ lọc hiện tại.")
    if notice := st.session_state.pop("student_notice", None):
        level, text = notice
        if level == "warning":
            st.warning(text)
        else:
            st.success(text)
    problem_browser = st.container()
    index = indices.index(st.session_state.problem_index)
    problem_id, original, scale, root = current_problem()
    independent = st.session_state.practice_run_id is not None
    locked = st.session_state.complete or st.session_state.independent_submitted
    st.caption(
        f"Bài làm độc lập · {problem_id}" if independent
        else f"Bài {index + 1}/{len(indices)} · {problem_id}"
    )
    practice_id = PROBLEMS[st.session_state.problem_index][0]
    st.subheader(SKILL_NAMES[problem_skill(problem_id)])
    if st.session_state.complete:
        label, tone = "Đã hoàn thành", "done"
    elif locked:
        label, tone = "Đã nộp kết quả", "waiting"
    else:
        label, tone = "Đang làm" if st.session_state.attempts else "Chưa nộp", "waiting"
    lesson_context(problem_id, f"{MODULE_NAMES[current_module]} · {difficulty(practice_id)}", label, tone)
    if not independent and current_module == "B" and st.session_state.get("identities_only"):
        with st.expander("Ôn 7 hằng đẳng thức"):
            for skill in IDENTITY_SKILLS:
                st.write(f"{SKILL_NAMES[skill]}: {FORMULAS[skill]}")
    if independent:
        st.write("Nhập kết quả cuối cùng. Bài này có một lượt nộp hợp lệ.")
    divisor = DIVISORS.get(problem_id)
    st.write(
        ("Tìm thương và số dư." if independent else INSTRUCTION) if divisor
        else "Dùng hằng đẳng thức để viết tích thành tổng hoặc hiệu hai lập phương, rồi thu gọn."
        if problem_skill(problem_id) in ("A_SUM_CUBES", "A_DIFF_CUBES")
        else "Khai triển và thu gọn đa thức." if current_module == "A"
        else "Phân tích đa thức thành nhân tử."
    )

    with st.container(border=True):
        st.latex(division_expression(original, divisor).replace("*", r"\cdot "))
    if divisor:
        st.caption("Nhập 0 nếu chia hết." if st.session_state.get("split_division_input") else FORMAT_HELP)
    with st.expander("Cách nhập biểu thức"):
        st.markdown("Dùng `x^2` cho x² và `*` để viết phép nhân. Em có thể nhập `2(x+3)` hoặc `2*(x+3)`.")
        st.write("Mỗi lần kiểm tra, nhập một biểu thức. Nếu bước chưa đúng, em có thể sửa và thử lại trong bài luyện.")

    if not independent and not locked:
        st.write("Bước đúng gần nhất")
        st.code(st.session_state.accepted_steps[-1], language=None)

    source, submitted = math_input(problem_id, independent, divisor, locked)

    if submitted:
        st.session_state.attempts += 1
        st.session_state.last_repair_result = None
        st.session_state.hint_level = 0
        st.session_state.shown_hints = []
        st.session_state.error_code = ""
        previous_source = st.session_state.accepted_steps[-1]
        try:
            if divisor:
                submitted_source, status, message, error_code = check_division(
                    original, divisor, source, previous=None if independent else previous_source,
                )
            else:
                previous = parse_step(previous_source)
                candidate = parse_step(source)
                submitted_source = candidate.source
                status, message = check_step(previous, candidate, current_module, detect_repeat=not independent)
                error_code = (
                    match_error(problem_id, previous, candidate, scale, root)
                    if status == "incorrect" and not independent else ""
                )
            if error_code in ERROR_LABELS:
                message += f" Dạng cần kiểm tra — {ERROR_LABELS[error_code].lower()}."
        except ValueError as error:
            st.session_state.input_errors += 1
            st.session_state.feedback = ("input", str(error), source)
            log_event("submission", status="input", previous_step=previous_source, display_text=str(error))
        else:
            if not independent:
                st.session_state.error_code = error_code
            repair = None
            if not independent:
                if status == "incorrect" and st.session_state.first_wrong_attempt is None:
                    st.session_state.first_wrong_attempt = st.session_state.attempts
                if status in ("continue", "complete") and st.session_state.first_wrong_attempt is not None:
                    repair = (
                        st.session_state.first_wrong_attempt, st.session_state.repair_hint_level
                    )
            if independent:
                message = "Kết quả đúng." if status == "complete" else "Kết quả chưa đạt yêu cầu của bài."
            log_event(
                "submission",
                status=status,
                previous_step=previous_source,
                submitted_step=submitted_source,
                error_code=st.session_state.error_code,
                repair=repair,
                display_text=message,
            )
            if independent:
                st.session_state.independent_submitted = True
                st.session_state.complete = status == "complete"
                st.session_state.feedback = (
                    "complete" if st.session_state.complete else "incorrect",
                    message,
                    submitted_source,
                )
                st.rerun()

            if repair is not None:
                st.session_state.last_repair_result = repair[1]
                st.session_state.first_wrong_attempt = None
                st.session_state.repair_hint_level = 0
            st.session_state.feedback = (status, message, submitted_source)
            if status in ("continue", "complete"):
                st.session_state.accepted_steps.append(submitted_source)
            if status == "complete":
                st.session_state.complete = True
                st.rerun()

    if st.session_state.feedback is not None:
        status, message, submitted_source = st.session_state.feedback
        st.write("Dòng vừa nộp")
        if submitted_source.strip():
            st.code(submitted_source, language=None)
        if status in ("incorrect", "input", "repeat"):
            st.warning(message)
            if not independent and submitted_source.strip():
                st.button(
                    "Đưa dòng vừa nộp vào ô sửa",
                    on_click=load_for_edit,
                    args=(problem_id, submitted_source),
                )
        else:
            st.success(message)

    level_used = st.session_state.last_repair_result
    if level_used == 0:
        st.success("Em đã tự sửa đúng bước này trước khi xem gợi ý.")
    elif level_used is not None:
        st.success(f"Em đã sửa đúng bước này sau khi xem gợi ý đến mức {level_used}.")

    if not independent and not st.session_state.complete:
        _, active_hints = current_hints()
        level = st.session_state.hint_level
        fixed, ai = st.columns(2)
        fixed.button(
            "Gợi ý cố định", on_click=reveal_hint, args=(False,),
            disabled=level == len(active_hints),
        )
        ai.button(
            "Gợi ý AI", on_click=reveal_hint, args=(True,),
            disabled=level == len(active_hints),
            help="AI chọn phương án có sẵn. Nếu không kết nối được, ứng dụng dùng gợi ý dự phòng.",
        )
        if configured_model():
            st.caption("Khi mở gợi ý AI, ứng dụng gửi biểu thức toán đã đọc sang dịch vụ AI.")
        else:
            st.caption("Máy chủ chưa cấu hình AI. Nút Gợi ý AI sẽ dùng gợi ý dự phòng.")
        for number, (hint, source) in enumerate(st.session_state.shown_hints, start=1):
            st.info(f"Mức {number} · {source} · {hint}")

    previous, independent_action, following = st.columns(3)
    previous.button("Bài trước", on_click=next_problem, args=(-1,), disabled=len(indices) < 2)
    if not independent and st.session_state.complete:
        independent_action.button("Làm bài độc lập", on_click=start_independent, type="primary")
    following.button("Bài tiếp theo", on_click=next_problem, type="primary" if independent and locked else "secondary")

    if not independent:
        with st.expander("Các bước đúng đã ghi nhận"):
            st.code("\n".join(st.session_state.accepted_steps), language=None)
    stats = (
        f"Lượt nộp: {st.session_state.attempts} · "
        f"Lỗi nhập liệu: {st.session_state.input_errors} · "
        f"Mức gợi ý cao nhất: {st.session_state.max_hint_level or 'Chưa dùng'}"
    )
    st.caption(stats)
    if not independent and st.session_state.complete and st.session_state.max_hint_level:
        st.write("Hoàn thành sau khi xem gợi ý.")
    elif not independent and st.session_state.complete:
        st.write("Hoàn thành mà chưa xem gợi ý.")

    history = load_summary(st.session_state.session_id)
    progress = practice_progress(history)
    with problem_browser:
        show_problem_browser(indices, history, progress)
    with st.container(border=True):
        st.caption("Tiến độ bài luyện trong bộ lọc hiện tại")
        filtered = [progress.get(PROBLEMS[i][0], "Chưa làm") for i in indices]
        done = filtered.count("Hoàn thành")
        st.write(f"**{done}/{len(filtered)} bài đã hoàn thành**")
        st.progress(done / len(filtered))
        for column, label in zip(st.columns(3), ("Chưa làm", "Đang làm", "Hoàn thành")):
            column.metric(label, filtered.count(label))

    with st.expander("Bài luyện đề xuất và tiến độ", expanded=locked):
        cols = st.columns(3)
        cols[0].metric("Bài luyện hoàn thành", len({row["problem_id"] for row in history if row["status"] == "Hoàn thành"}))
        cols[1].metric("Bài độc lập đạt", len({row["problem_id"] for row in history if row["status"] == "Đạt"}))
        cols[2].metric("Lượt có bước sai", sum(row["incorrect_steps"] > 0 for row in history))
        suggestion = recommend(history, practice_id)
        if suggestion:
            code, reason, explanation = suggestion
            level = difficulty(code)
            heading = SKILL_NAMES[problem_skill(code)]
            if reason != level:
                heading = f"{reason} · {heading}"
            st.write(f"**{heading} · {level}**")
            st.caption(explanation)
            button = "Thử bài Thử thách" if level == CHALLENGE_LEVEL else "Mở bài được đề xuất"
            st.button(button, on_click=open_recommended, args=(code,))
        else:
            st.caption("Sau khi em nộp bài, kết quả sẽ được dùng để đề xuất bài luyện phù hợp.")
        if any(row["submissions"] for row in history):
            st.dataframe([
                {"Bài": row["problem_id"], "Kỹ năng": SKILL_NAMES.get(row["skill"], ""),
                 "Mức độ": difficulty(row["problem_id"]), "Kết quả": row["status"], "Bước sai": row["incorrect_steps"]}
                for row in history if row["submissions"]
            ][:10], hide_index=True)

    show_student_navigation(history, progress, st.session_state.run_id)

    with st.sidebar:
        session_id = st.session_state.session_id
        st.caption(f"Mã lịch sử {session_id}")
        with st.expander("Dùng lại lịch sử cũ"):
            with st.form("resume_practice", clear_on_submit=True):
                code = st.text_input("Mã lịch sử đã lưu", max_chars=36)
                if st.form_submit_button("Nạp lịch sử"):
                    try:
                        known_id = UUID(code.strip()).hex
                    except ValueError:
                        known_id = ""
                    if known_id and load_summary(known_id):
                        st.session_state.resume_requested = known_id
                        st.rerun()
                    st.error("Không tìm thấy mã lịch sử này.")
        st.download_button(
            "Tải CSV phiên này",
            data=export_csv(session_id),
            file_name=f"nhat_ky_{session_id[:8]}.csv",
            mime="text/csv",
        )


if __name__ == "__main__":
    main()
