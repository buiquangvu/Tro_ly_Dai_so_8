import re
from uuid import UUID, uuid4

import streamlit as st

from guidance.ai_hints import choose_hint, configured_model, hint_catalog
from guidance.challenge_hints import CHALLENGE_GUIDANCE, challenge_hints
from guidance.contextual_hints import contextual_hints
from guidance.general_hints import GENERAL_HINTS
from guidance.hints import ERROR_LABELS, match_error
from guidance.identity_hints import CUBIC_EXPANSION, FORMULAS, cubic_expansion_hints, identity_hints
from algebra.polynomial_division import FORMAT_HELP, INSTRUCTION, check_division, division_expression, division_hints
from algebra.problems import DIVISORS, INDEPENDENT_TO_PRACTICE, IDENTITY_SKILLS, INDEPENDENT_PROBLEMS, MODULE_NAMES, PROBLEMS, SKILL_NAMES, problem_module, problem_skill
from guidance.repair_hints import (
    GCF_TERM_ERROR, GCF_TERM_HINTS, REPAIR_ERROR_LABELS, SAME_SIGN_ERROR, SIGN_ERROR, SIGN_HINTS,
    matches_minus_group_error, matches_positive_square_error, matches_undivided_term,
)
from practice.followup import last_repaired_error, similar_practice, targeted_practice
from practice.review import review_cards
from practice.session_log import PracticeChangedError, export_csv, read_events, record_event
from algebra.step_checker import SUPERSCRIPTS, check_step, parse_step
from experiments.transfer import show_trial_with_transfer
from practice.practice_resume import practice_progress, restore_practice, resumable
from practice.practice_summary import load_summary
from algebra.recommendations import CHALLENGE_LEVEL, LEVELS, difficulty, recommend
from practice.student_accounts import is_guest_history
from ui.student_access import (
    administrator_access, apply_student_transition, show_account_admin, show_student_access,
)
from practice.classrooms import open_task, student_assignments, student_classes
from practice.fraction_progress import read_personal_progress
from ui.assignment_schedule_ui import describe_schedule, progress_label
from ui.classroom_ui import show_class_admin, show_student_classes, show_teacher_classes
from algebra.fractions import BY_CODE as FRACTION_CODES
from ui.fraction_ui import personal_status, show_fraction_practice
from ui.operations_ui import show_operations
from ui.school_ui import show_school_admin, system_schools
from ui.teacher import show_bank_catalog, show_teacher, show_trials
from ui.workspace_ui import STYLE, header, lesson_context

PRACTICE_HINTS = hint_catalog()
PRACTICE_INDEX = {problem[0]: index for index, problem in enumerate(PROBLEMS)}

def current_hints():
    error_code = st.session_state.error_code
    if error_code == GCF_TERM_ERROR:
        return "common_factor", GCF_TERM_HINTS
    if error_code == SIGN_ERROR:
        return "minus_group", SIGN_HINTS
    if error_code == SAME_SIGN_ERROR:
        return "", PRACTICE_HINTS["B_DSQ_01"]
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
    identity = st.session_state.get("student_identity")
    try:
        st.session_state.last_practice_event_id = record_event(
            st.session_state.session_id,
            st.session_state.run_id,
            problem_id,
            event_type,
            st.session_state.attempts,
            max_hint_level=st.session_state.max_hint_level,
            student_revision=identity[2] if identity else None,
            expected_event_id=st.session_state.get("last_practice_event_id"),
            assigned_task=st.session_state.get("assigned_task"),
            **details,
        )
    except PracticeChangedError:
        if st.session_state.get("assigned_task"):
            st.session_state.pop("class_loaded_run", None)
        else:
            st.session_state.practice_reload_run = st.session_state.run_id
        st.rerun()
    except PermissionError:
        if st.session_state.get("assigned_task"):
            st.session_state.pop("class_target", None)
            st.session_state.pop("class_loaded_run", None)
            st.session_state.class_notice = "Bài được giao hiện không mở. Em hãy kiểm tra lịch bài hoặc danh sách lớp."
        st.rerun()


def current_problem():
    practice = PROBLEMS[st.session_state.problem_index]
    if st.session_state.practice_run_id is not None:
        problem_id, original = INDEPENDENT_PROBLEMS[practice[0]]
        return problem_id, original, None, None
    return practice


def reset_problem(followup_parent_id=None, followup_selection=None, run_id=None):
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
    st.session_state.run_id = run_id or uuid4().hex
    st.session_state.followup_parent_id = followup_parent_id
    st.session_state.followup_reason = followup_selection[1] if followup_selection else ""
    log_event(
        "problem_started", practice_run_id=st.session_state.practice_run_id,
        followup_parent_id=followup_parent_id, followup_selection=followup_selection,
    )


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
    if st.session_state.module_choice == "P" or "problem_index" not in st.session_state:
        return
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


def open_similar(suggestion, parent_id=None):
    parent_id = parent_id or st.session_state.run_id
    select_problem(suggestion.problem_id, difficulty(suggestion.problem_id))
    st.session_state.practice_run_id = None
    reset_problem(
        followup_parent_id=parent_id,
        followup_selection=(suggestion.error_code, suggestion.reason, suggestion.matched_error),
    )


def resume_run(run_id, keep_filters=False):
    row = next(
        (row for row in load_summary(st.session_state.session_id, personal_only=True)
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
    history = load_summary(st.session_state.session_id, personal_only=True)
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
        (row for row in load_summary(st.session_state.session_id, personal_only=True)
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


def show_review(history):
    with st.expander("Ôn lại lỗi của em"):
        if not any(row["incorrect_steps"] for row in history):
            st.caption("Các lỗi được nhận diện khi luyện tập sẽ xuất hiện ở đây.")
            return
        events = read_events(st.session_state.session_id, personal_only=True)
        cards = review_cards(history, events)
        if not cards:
            st.caption("Chưa ghi nhận lỗi thuộc các nhóm đang được hỗ trợ ôn tập.")
        for card in cards:
            source = card["source"]
            tag = card["tag"]
            with st.container(border=True):
                st.write(f'**{card["name"]}**')
                count = card["count"]
                frequency = f"Đã gặp lại · {count} lần cần sửa" if card["recurred"] else "Gặp 1 lần"
                st.caption(f'{frequency} · Bài gần nhất {source["problem_id"]}')
                st.write("Đã sửa bước sai trong bài gốc." if card["repaired"] else "Bước sai trong bài gốc còn chờ sửa.")
                st.write(card["practice_status"])
                if (not card["repaired"] and resumable(source)
                        and source["run_id"] != st.session_state.run_id):
                    st.button(
                        "Mở bài gốc để sửa", key=f"review_source_{tag}",
                        on_click=resume_run, args=(source["run_id"],),
                    )
                if card["pending"] == st.session_state.run_id:
                    st.caption("Em đang làm bài ôn này.")
                elif card["pending"]:
                    st.button(
                        "Tiếp tục bài ôn", key=f"review_resume_{tag}",
                        on_click=resume_run, args=(card["pending"],),
                    )
                elif suggestion := card["suggestion"]:
                    st.caption(f"{difficulty(suggestion.problem_id)} · {suggestion.reason}")
                    st.button(
                        "Mở bài ôn theo lỗi", key=f"review_practice_{tag}",
                        on_click=open_similar, args=(suggestion, source["run_id"]),
                    )


def show_resume_shortcut(history):
    pending = next(
        (row for row in history
         if row["run_id"] != st.session_state.run_id and resumable(row)),
        None,
    )
    if pending:
        st.button(
            f'Tiếp tục bài đã lưu · {pending["problem_id"]}',
            key="resume_latest_practice", on_click=resume_run, args=(pending["run_id"],),
            help="Mở lượt đang làm gần nhất trong mã lịch sử này.",
        )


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


def render_problem(current_module, position):
    problem_id, original, scale, root = current_problem()
    independent = st.session_state.practice_run_id is not None
    locked = st.session_state.complete or st.session_state.independent_submitted
    st.caption(
        f"Bài làm độc lập · {problem_id}" if independent
        else f"{position} · {problem_id}"
    )
    practice_id = PROBLEMS[st.session_state.problem_index][0]
    st.subheader(SKILL_NAMES[problem_skill(problem_id)])
    if st.session_state.get("followup_parent_id"):
        st.caption("Bài luyện tương tự · Em hãy thử bước đầu trước khi mở gợi ý.")
        if reason := st.session_state.get("followup_reason"):
            st.caption(reason)
    if st.session_state.complete:
        label, tone = "Đã hoàn thành", "done"
    elif locked:
        label, tone = "Đã nộp kết quả", "waiting"
    else:
        label, tone = ("Đang làm", "active") if st.session_state.attempts else ("Chưa nộp", "waiting")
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
        latest_step = st.empty()
        latest_step.code(st.session_state.accepted_steps[-1], language=None)

    feedback = st.session_state.feedback
    editing = (
        not independent and feedback is not None
        and feedback[0] in ("incorrect", "input", "repeat")
    )
    if editing:
        st.caption("Sửa trực tiếp dòng vừa nhập, rồi bấm Kiểm tra để thử lại.")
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
            if (
                not divisor and not independent and status == "incorrect"
            ):
                skill = problem_skill(problem_id)
                if skill == "A_COLLECT" and matches_minus_group_error(previous, candidate):
                    error_code = SIGN_ERROR
                if skill == "B_DSQ" and matches_positive_square_error(previous, candidate, scale, root):
                    error_code = SAME_SIGN_ERROR
                if skill == "B_GCF" and matches_undivided_term(previous, candidate):
                    error_code = GCF_TERM_ERROR
            error_label = ERROR_LABELS.get(error_code) or REPAIR_ERROR_LABELS.get(error_code)
            if error_label:
                message += f" Dạng cần kiểm tra — {error_label.lower()}."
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
            if status == "continue":
                latest_step.code(submitted_source, language=None)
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
                    "Tự sửa",
                    on_click=load_for_edit,
                    args=(problem_id, submitted_source),
                )
        else:
            st.success(message)
            if not independent:
                st.caption("Nhập bước tiếp theo ở ô trên." if status == "continue" else "Đã hoàn thành bài luyện.")

    level_used = st.session_state.last_repair_result
    if level_used == 0:
        st.success("Em đã tự sửa đúng bước này trước khi xem gợi ý.")
    elif level_used is not None:
        st.success(f"Em đã sửa đúng bước này sau khi xem gợi ý đến mức {level_used}.")

    if not independent and not st.session_state.complete:
        _, active_hints = current_hints()
        level = st.session_state.hint_level
        fixed, ai = st.container(key="step_actions").columns(2)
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
        hints_shown = st.session_state.shown_hints
        if configured_model() and any(source == "Dự phòng" for _, source in hints_shown):
            st.caption("AI chưa trả được gợi ý. Em có thể tiếp tục với gợi ý dự phòng bên dưới.")
        for number, (hint, source) in enumerate(hints_shown, start=1):
            st.info(f"Mức {number} · {source} · {hint}")

    return problem_id, practice_id, independent, locked


FREE_PRACTICE = "Luyện tập thông thường"
STUDENT_HOME = "Học hôm nay"
ASSIGNED_PRACTICE = "Bài được giao"


def open_today(mode, resume=None, fraction=None, task=None):
    st.session_state.student_mode = mode
    if resume:
        st.session_state.today_resume = resume
    if fraction:
        st.session_state.module_choice = "P"
        for key in ("fraction_group", "fraction_level", "fraction_saved_group", "fraction_saved_level"):
            st.session_state.pop(key, None)
        st.session_state.fraction_code = fraction
        st.session_state.fraction_saved_code = fraction
    if task:
        st.session_state.today_task = task


def show_student_home(identity):
    st.subheader(STUDENT_HOME)
    pending = next(
        (row for row in load_summary(identity[1], personal_only=True) if resumable(row)), None,
    )
    records = read_personal_progress(identity)
    unfinished = [
        (code, state) for code, (_, state) in records.items()
        if code in FRACTION_CODES and personal_status(state) == "Đang làm"
    ]
    if pending or unfinished:
        st.markdown("#### Tiếp tục luyện tự do")
        if pending:
            st.button(
                f'Tiếp tục bài đa thức · {pending["problem_id"]}', on_click=open_today,
                args=(FREE_PRACTICE,), kwargs={"resume": pending["run_id"]},
            )
        if unfinished:
            code, _ = max(unfinished, key=lambda item: item[1].get("personal_updated_ns", 0))
            st.button(
                f"Tiếp tục bài phân thức · {code}", on_click=open_today,
                args=(FREE_PRACTICE,), kwargs={"fraction": code},
            )
    classes = student_classes(identity)
    active_classes = [row for row in classes if not row["archived"]]
    st.markdown("#### Bài được giao cần làm")
    tasks = [
        (classroom, row)
        for classroom in active_classes
        for row in student_assignments(identity, classroom["id"])
        if row["required"] and row["phase"] == "Đang mở" and row["status"] != "Hoàn thành"
    ]
    tasks.sort(key=lambda item: (not item[1]["due_at"], item[1]["due_at"] or ""))
    if not active_classes:
        st.caption("Em chưa tham gia lớp đang hoạt động. Nếu có mã của giáo viên, em có thể nhập ngay.")
        with st.container(key="entry_actions"):
            join, practice = st.columns(2)
            join.button("Nhập mã tham gia lớp", type="primary", on_click=open_today, args=(ASSIGNED_PRACTICE,))
            practice.button("Vào luyện tự do", on_click=open_today, args=(FREE_PRACTICE,))
    elif not tasks:
        st.caption("Em không có bài bắt buộc đang mở cần làm.")
    for classroom, row in tasks[:3]:
        code = row["problem_id"]
        with st.container(border=True):
            st.markdown(f'**{row["title"]}**')
            st.caption(f'{classroom["name"]} · {progress_label(row["status"])} · {describe_schedule(row)}')
            st.button(
                f"Mở bài được giao · {code}", key=f'today_task_{row["id"]}_{code}', on_click=open_today,
                args=(ASSIGNED_PRACTICE,), kwargs={"task": (classroom["id"], row["id"], code)},
            )
    if classes:
        st.button("Xem tất cả bài được giao", on_click=open_today, args=(ASSIGNED_PRACTICE,))
    if active_classes:
        st.button("Vào luyện tự do", on_click=open_today, args=(FREE_PRACTICE,))


def show_assigned_practice(identity):
    if notice := st.session_state.pop("class_notice", None):
        st.warning(notice)
    try:
        target = show_student_classes(identity)
        if not target:
            return
        assignment_id, problem_id = target
        run_id = open_task(identity, assignment_id, problem_id)
    except PermissionError as error:
        st.warning(str(error))
        return
    if problem_id in FRACTION_CODES:
        show_fraction_practice(identity, assigned=(assignment_id, run_id), problem_code=problem_id)
        return
    if run_id != st.session_state.get("class_loaded_run"):
        st.session_state.session_id = identity[1]
        st.session_state.problem_index = PRACTICE_INDEX[problem_id]
        st.session_state.practice_run_id = None
        st.session_state.assigned_task = target
        events = read_events(identity[1], run_id=run_id)
        if events:
            original = current_problem()[1]
            state, draft = restore_practice(
                {"session_id": identity[1], "run_id": run_id},
                division_expression(original, DIVISORS.get(problem_id)),
            )
            st.session_state.update(state)
            set_math_draft(problem_id, draft)
        else:
            reset_problem(run_id=run_id)
        st.session_state.class_loaded_run = run_id
    if st.session_state.complete:
        st.success(f"Đã hoàn thành bài được giao · {problem_id}")
    render_problem(problem_module(problem_id), "Bài được giao")
    with st.expander("Các bước đúng đã ghi nhận"):
        st.code("\n".join(st.session_state.accepted_steps), language=None)


def main():
    st.set_page_config(page_title="Trợ lý Đại số lớp 8", layout="wide")
    st.markdown(STYLE, unsafe_allow_html=True)
    identity = apply_student_transition()
    area = st.sidebar.selectbox("Khu vực", ["Học sinh", "Giáo viên", "Quản trị", "Quản trị trường"], key="workspace_role", format_func=lambda role: "Quản trị hệ thống" if role == "Quản trị" else role)
    if area == "Quản trị trường":
        header("Quản trị trường", "Giáo viên, lớp và năm học")
        show_school_admin()
        return
    if area == "Quản trị":
        header("Quản trị hệ thống", "Tài khoản, báo cáo chung và vận hành")
        if administrator_access():
            section = st.radio(
                "Quản trị", ["Học sinh", "Giáo viên và lớp", "Trường", "Báo cáo lượt khách",
                             "Ngân hàng bài", "Đợt thử nghiệm", "Vận hành"], horizontal=True,
            )
            if section == "Học sinh":
                show_account_admin()
            elif section == "Giáo viên và lớp":
                show_class_admin()
            elif section == "Trường":
                system_schools()
            elif section == "Báo cáo lượt khách":
                show_teacher(guest_reports_only=True)
            elif section == "Ngân hàng bài":
                show_bank_catalog()
            elif section == "Đợt thử nghiệm":
                show_trials()
            else:
                show_operations()
        return
    if area == "Giáo viên":
        header("Góc giáo viên", "Lớp phụ trách, giao bài và theo dõi tiến độ")
        show_teacher_classes()
        return
    header("AI-STEP · Trợ lý Đại số lớp 8", "Kiểm tra từng bước và tự sửa lỗi với gợi ý")

    if not show_student_access(identity):
        return

    modes = [STUDENT_HOME, FREE_PRACTICE, "Thử nghiệm", ASSIGNED_PRACTICE] if identity else [FREE_PRACTICE, "Thử nghiệm"]
    mode = st.sidebar.radio("Chế độ", modes, key="student_mode")
    if mode != FREE_PRACTICE and "module_choice" in st.session_state:
        st.session_state.module_choice = st.session_state.module_choice
    if mode == STUDENT_HOME:
        try:
            show_student_home(identity)
        except PermissionError as error:
            st.warning(str(error))
        return
    if mode == ASSIGNED_PRACTICE:
        show_assigned_practice(identity)
        return
    if st.session_state.pop("assigned_task", None):
        for key in ("class_loaded_run", "problem_index", "skill_choice", "difficulty_choice",
                    "identities_only"):
            st.session_state.pop(key, None)
    if mode == "Thử nghiệm":
        show_trial_with_transfer()
        return

    resumed = st.session_state.pop("resume_requested", None)
    if resumed and identity is None and is_guest_history(resumed):
        st.session_state.session_id = resumed
        st.session_state.practice_run_id = None
        reset_problem()

    if today_resume := st.session_state.pop("today_resume", None):
        st.session_state.session_id = identity[1]
        resume_run(today_resume)

    if "problem_index" not in st.session_state and st.session_state.get("module_choice") != "P":
        st.session_state.problem_index = 0
        st.session_state.session_id = identity[1] if identity else uuid4().hex
        st.session_state.practice_run_id = None
        reset_problem()

    if updated_run := st.session_state.pop("practice_reload_run", None):
        row = next(
            (item for item in load_summary(st.session_state.session_id, personal_only=True) if item["run_id"] == updated_run),
            None,
        )
        if row and resumable(row):
            resume_run(updated_run)
            st.session_state.student_notice = ("warning", "Đã tải bước được lưu từ phiên khác. Em hãy kiểm tra lại dòng cần nhập.")
        else:
            st.session_state.practice_run_id = None
            reset_problem()
            st.session_state.student_notice = ("warning", "Lượt cũ đã kết thúc ở phiên khác. Đã mở lượt mới.")

    modules = {**MODULE_NAMES, "B": "Phân tích đa thức thành nhân tử", "P": "Phân thức đại số"}
    if "module_choice" not in st.session_state:
        st.session_state.module_choice = problem_module(current_problem()[0])
    with st.container(key="practice_filters"):
        current_module = st.radio(
            "Mô đun", modules, key="module_choice", format_func=modules.__getitem__,
            on_change=change_module, horizontal=True,
        )
        if current_module != "P":
            if current_module == "B":
                st.checkbox("Dùng hằng đẳng thức", key="identities_only", on_change=change_identity_group)
            skills = (
                IDENTITY_SKILLS if current_module == "B" and st.session_state.get("identities_only")
                else [key for key in SKILL_NAMES if key.startswith(current_module + "_")]
            )
            skill_col, level_col = st.columns(2)
            skill_col.selectbox(
                "Kỹ năng", [None, *skills],
                format_func=lambda key: SKILL_NAMES[key] if key else "Tất cả kỹ năng",
                key="skill_choice", on_change=change_skill,
            )
            level_col.selectbox(
                "Mức độ", [None, *LEVELS],
                format_func=lambda key: key or "Tất cả mức độ",
                key="difficulty_choice", on_change=change_filters,
            )
    if current_module == "P":
        show_fraction_practice(identity)
        return
    indices = available_indices()
    if not indices:
        if st.session_state.difficulty_choice == CHALLENGE_LEVEL:
            st.info("Kỹ năng này chưa có bài Thử thách. Em hãy chọn kỹ năng hoặc mức độ khác.")
        else:
            st.info("Kỹ năng này chưa có bài ở mức đã chọn. Em hãy chọn mức khác.")
        show_resume_shortcut(load_summary(st.session_state.session_id, personal_only=True))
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
    resume_shortcut = st.container()
    problem_browser = st.container()
    index = indices.index(st.session_state.problem_index)
    problem_id, practice_id, independent, locked = render_problem(
        current_module, f"Bài {index + 1}/{len(indices)}",
    )

    history = load_summary(st.session_state.session_id, personal_only=True)
    with resume_shortcut:
        show_resume_shortcut(history)
    if not independent and st.session_state.complete:
        events = read_events(st.session_state.session_id, run_id=st.session_state.run_id)
        repaired_error = last_repaired_error(events)
        suggestion = similar_practice(history, problem_id, repaired_error) or targeted_practice(
            history, problem_id, repaired_error,
        )
        if suggestion:
            st.button(
                "Luyện bài tương tự", on_click=open_similar, args=(suggestion,), type="primary",
            )
            st.caption(f"{difficulty(suggestion.problem_id)} · {suggestion.reason}")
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

    history_label = "Lịch sử luyện tập và đề xuất" if identity else "Bài luyện đề xuất và tiến độ"
    with st.expander(history_label, expanded=locked):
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

    show_review(history)
    show_student_navigation(history, progress, st.session_state.run_id)

    with st.sidebar:
        session_id = st.session_state.session_id
        if identity is None:
            st.caption(f"Mã lịch sử {session_id}")
            st.caption("Lưu mã này để mở lại các bước đã kiểm tra trên thiết bị khác.")
            with st.expander("Dùng lại lịch sử cũ"):
                with st.form("resume_practice", clear_on_submit=True):
                    code = st.text_input("Mã lịch sử đã lưu", max_chars=36)
                    if st.form_submit_button("Nạp lịch sử"):
                        try:
                            known_id = UUID(code.strip()).hex
                        except ValueError:
                            known_id = ""
                        if known_id and load_summary(known_id, guest_only=True):
                            st.session_state.resume_requested = known_id
                            st.rerun()
                        st.error("Không tìm thấy mã lịch sử này.")
        st.download_button(
            "Tải CSV phiên này",
            data=export_csv(session_id, personal_only=True),
            file_name=f"nhat_ky_{session_id[:8]}.csv",
            mime="text/csv",
        )


if __name__ == "__main__":
    main()
