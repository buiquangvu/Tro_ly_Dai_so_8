"""Student pilot for domains and step-by-step fraction simplification."""

from collections import Counter
from time import time_ns

import streamlit as st

from algebra.fractions import (
    ASSIGNED_ERROR_CODES, BY_CODE, COMBINE_ERROR_CODES, COMMON_ERROR_CODES, HINTS, MESSAGES, PROBLEMS, PRODUCT_ERROR_CODES, SKILL_NAMES,
    FractionExpression, FractionFoundation, FractionOperation, check_common_denominator, check_domain, check_reciprocal, fraction_step,
)
from algebra import fraction_foundations as foundations
from algebra import fraction_expressions as expressions
from algebra.fraction_independent import EVENT, PAIRS, STATUSES, display_grade, grade_independent
from algebra.fraction_practice import DIFFICULTY, next_fraction, targeted_fraction
from algebra.recommendations import LEVELS
from practice.class_reviews import ALL_REVIEW_NAMES, review_tag
from guidance.fraction_levels import ALTERNATIVE_PROMPTS, LEVEL_NAMES, level_hints
from guidance.ai_hints import choose_hint, configured_model
from practice.fraction_hints import AI, FALLBACK, FIXED, approved_hint
from practice.fraction_progress import ProgressChanged, read_assigned_progress, read_personal_progress, save_progress
from practice.session_log import PracticeChangedError, record_event


def fresh(problem):
    return {
        "domain": False,
        "accepted": [] if isinstance(problem, (FractionExpression, FractionOperation, FractionFoundation)) else [[problem.numerator, problem.denominator]],
        "draft": ["", ""],
        "attempts": 0, "hints": 0, "hint_index": 0, "status": "", "error": "",
        "pending_repair": False, "hint_at_error": 0, "repair": "",
    }


def store(identity, problem, revision, state, assigned=None, *, event_type="submission", **evidence):
    if event_type == "submission":
        status = evidence.get("status")
        if status == "incorrect" and evidence.get("error_code"):
            code = evidence["error_code"]
            state["pending_review_error"] = code
            state.setdefault("repair_start", [state["attempts"], 0])
            if not assigned:
                counts = state.setdefault("personal_error_counts", {})
                counts[code] = counts.get(code, 0) + 1
        elif status in ("continue", "complete"):
            if code := state.pop("pending_review_error", None):
                state["repaired_review_error"] = code
            if start := state.pop("repair_start", None):
                first_attempt, max_level = start
                if assigned:
                    evidence["repair"] = (first_attempt, max_level)
                else:
                    key = "hf_repaired_after" if max_level else "hf_repaired_alone"
                    state[key] = state.get(key, 0) + 1
    if event_type == "hint_viewed" and (start := state.get("repair_start")):
        state["repair_start"] = [start[0], max(start[1], evidence["hint_level"])]
    if not assigned:
        state["personal_updated_ns"] = time_ns()
    try:
        if assigned:
            assignment, run_id = assigned
            record_event(
                identity[1], run_id, problem.code, event_type, state["attempts"],
                student_revision=identity[2], assigned_task=(assignment, problem.code),
                expected_event_id=revision or None, fraction_state=state, **evidence,
            )
        elif identity:
            save_progress(identity, problem.code, revision, state)
        else:
            st.session_state[f"fraction_guest_{problem.code}"] = (revision + 1, state)
    except PracticeChangedError:
        st.session_state.fraction_notice = "Bài vừa được cập nhật ở phiên khác. Hãy xem tiến độ mới."
    except (PermissionError, ProgressChanged) as error:
        st.session_state.fraction_notice = str(error)
    st.rerun()


def latex_fraction(numerator, denominator):
    return r"\frac{" + numerator.replace("*", r"\cdot ") + "}{" + denominator.replace("*", r"\cdot ") + "}"


FRACTION_GROUPS = {
    "recognize": SKILL_NAMES["recognize"],
    "domain": SKILL_NAMES["domain"],
    "equality": SKILL_NAMES["equality"],
    "evaluate": SKILL_NAMES["evaluate"],
    "simplify": "Rút gọn phân thức",
    "common": "Quy đồng hai phân thức",
    "add": "Cộng hai phân thức",
    "subtract": "Trừ hai phân thức",
    "multiply": "Nhân hai phân thức",
    "divide": "Chia hai phân thức",
    "mixed": SKILL_NAMES["mixed"],
    "quick": SKILL_NAMES["quick"],
}


def fraction_group(problem):
    return problem.skill if isinstance(problem, (FractionExpression, FractionOperation, FractionFoundation)) else "simplify"


def select_fraction(records):
    with st.container(key="practice_filters_fraction"):
        skill_col, level_col = st.columns(2)
        group = skill_col.selectbox(
            "Kỹ năng", [None, *FRACTION_GROUPS], key="fraction_group",
            index=[None, *FRACTION_GROUPS].index(st.session_state.get("fraction_saved_group")),
            format_func=lambda item: FRACTION_GROUPS[item] if item else "Tất cả kỹ năng",
        )
        st.session_state.fraction_saved_group = group
        level = level_col.selectbox(
            "Mức độ", [None, *LEVELS], key="fraction_level",
            index=[None, *LEVELS].index(st.session_state.get("fraction_saved_level")),
            format_func=lambda item: item or "Tất cả mức độ",
        )
        st.session_state.fraction_saved_level = level
    options = [problem.code for problem in PROBLEMS if (group is None or fraction_group(problem) == group)
               and (level is None or DIFFICULTY[problem.code] == level)]
    show_fraction_history(options, records)
    if not options:
        st.info("Kỹ năng này chưa có bài ở mức đã chọn. Em hãy chọn kỹ năng hoặc mức độ khác.")
        return None
    remembered = st.session_state.get("fraction_saved_code")
    if st.session_state.get("fraction_code") not in options:
        st.session_state.fraction_code = remembered if remembered in options else options[0]
    code = st.selectbox(
        "Chọn bài phân thức", options, key="fraction_code",
        format_func=lambda item: f"{item} · {SKILL_NAMES[BY_CODE[item].skill]} · {DIFFICULTY[item]}",
    )
    st.session_state.fraction_saved_code = code
    st.caption(f"Bài {options.index(code) + 1}/{len(options)} · {code}")
    return BY_CODE[code]


PROGRESS_LABELS = ("Chưa làm", "Đang làm", "Hoàn thành")


def personal_status(state):
    if state.get("status") == "complete":
        return PROGRESS_LABELS[2]
    return PROGRESS_LABELS[1] if state else PROGRESS_LABELS[0]


def open_personal_fraction(code):
    group = fraction_group(BY_CODE[code])
    if st.session_state.get("fraction_group") not in (None, group):
        st.session_state.fraction_group = group
        st.session_state.fraction_saved_group = group
    choose_fraction(code)


def show_fraction_history(options, records):
    states = {code: state for code, (_, state) in records.items()}
    unfinished = [code for code, state in states.items() if personal_status(state) == PROGRESS_LABELS[1]]
    if unfinished:
        latest = min(unfinished, key=lambda code: (-states[code].get("personal_updated_ns", 0), code))
        st.button(f"Tiếp tục bài dở · {latest}", on_click=open_personal_fraction, args=(latest,))

    with st.expander("Tiến độ và lịch sử phân thức"):
        st.caption("Theo kỹ năng và mức độ đang chọn. Bài được giao có tiến độ riêng.")
        statuses = Counter(personal_status(states.get(code, {})) for code in options)
        for column, status in zip(st.columns(3), PROGRESS_LABELS):
            column.metric(status, statuses[status])
        wanted = st.selectbox("Lọc lịch sử theo tiến độ", ["Tất cả", *PROGRESS_LABELS], key="fraction_history_status")
        rows = []
        errors = Counter()
        for code in options:
            state = states.get(code, {})
            status = personal_status(state)
            if wanted != "Tất cả" and wanted != status:
                continue
            for error, count in state.get("personal_error_counts", {}).items():
                tag = review_tag(error)
                errors[ALL_REVIEW_NAMES.get(tag, error)] += count
            last = state.get("pending_review_error") or state.get("repaired_review_error")
            independent = state.get("independent")
            rows.append({
                "Mã bài": code, "Kỹ năng": SKILL_NAMES[BY_CODE[code].skill], "Mức độ": DIFFICULTY[code],
                "Tiến độ": status, "Lượt kiểm tra": state.get("attempts", 0), "Lượt xem gợi ý": state.get("hints", 0),
                "Tự sửa": state.get("hf_repaired_alone"),
                "Sửa sau gợi ý": state.get("hf_repaired_after"),
                "Nhóm lỗi gần nhất": ALL_REVIEW_NAMES.get(review_tag(last), last or "—"),
                "Độc lập · Điều kiện": display_grade(independent["domain"], "correct") if independent else "—",
                "Độc lập · Kết quả": display_grade(independent["result"], "complete") if independent else "—",
            })
        if rows:
            st.dataframe(rows, hide_index=True)
        else:
            st.caption("Chưa có bài phù hợp với bộ lọc lịch sử.")
        if errors:
            st.caption("Các nhóm lỗi được ghi đếm từ Mốc 63")
            st.dataframe([{"Nhóm lỗi": name, "Số lần": count} for name, count in errors.most_common()], hide_index=True)
        if any(state.get("status") == "complete" for state in states.values()):
            completed = [code for code, state in states.items() if state.get("status") == "complete"]
            latest = min(completed, key=lambda code: (-states[code].get("personal_updated_ns", 0), code))
            problem = BY_CODE[latest]
            repaired = states[latest].get("repaired_review_error") or ""
            candidates = [code for code, candidate in BY_CODE.items()
                          if candidate.skill == problem.skill and personal_status(states.get(code, {})) != PROGRESS_LABELS[2]]
            if target := targeted_fraction(problem, repaired, candidates):
                st.button(f"Bài luyện tiếp theo · {target}", on_click=open_personal_fraction, args=(target,))


def show_fraction_practice(identity=None, *, assigned=None, problem_code=None):
    st.subheader("Phân thức đại số")
    if notice := st.session_state.pop("fraction_notice", None):
        st.warning(notice)
    if assigned:
        problem = BY_CODE[problem_code]
    else:
        try:
            records = read_personal_progress(identity) if identity else {
                code: st.session_state[f"fraction_guest_{code}"] for code in BY_CODE
                if f"fraction_guest_{code}" in st.session_state
            }
        except PermissionError as error:
            st.warning(str(error))
            return
        records = {code: row for code, row in records.items() if code in BY_CODE}
        problem = select_fraction(records)
    if problem is None:
        return
    st.caption(f"{problem.code} · {DIFFICULTY[problem.code]}")
    try:
        if assigned:
            revision, saved = read_assigned_progress(identity, assigned[0], problem.code, assigned[1])
        else:
            revision, saved = records.get(problem.code, (0, None))
    except PermissionError as error:
        st.warning(str(error))
        return
    state = saved or fresh(problem)
    if state["status"] == "complete" and problem.code in PAIRS:
        show_independent(identity, problem, revision, state, assigned)
    if isinstance(problem, FractionFoundation):
        show_foundation(identity, problem, revision, state, assigned)
        return
    if isinstance(problem, FractionExpression):
        show_expression(identity, problem, revision, state, assigned)
        return
    operation = isinstance(problem, FractionOperation)
    division = operation and problem.sign == "/"
    needs_common = operation and problem.needs_common
    reciprocal = state.get("reciprocal")
    expression = latex_fraction(problem.numerator, problem.denominator)
    if operation:
        st.caption(SKILL_NAMES[problem.skill])
        relation = {"common": r"\quad;\quad", "multiply": r"\cdot", "divide": r"\div"}.get(problem.skill, problem.sign)
        expression += relation + latex_fraction(problem.right_numerator, problem.right_denominator)
    else:
        st.caption("Tìm điều kiện xác định, rồi rút gọn từng bước.")
    st.latex(expression)
    common = state.get("common")
    if common:
        left, right, denominator = common
        st.caption("Hai phân thức sau quy đồng")
        relation = r"\quad;\quad" if problem.skill == "common" else problem.sign
        st.latex(latex_fraction(left, denominator) + relation + latex_fraction(right, denominator))

    if reciprocal:
        st.caption("Đổi phép chia thành phép nhân")
        st.latex(latex_fraction(problem.numerator, problem.denominator) + r"\cdot" + latex_fraction(*reciprocal))

    if state["domain"]:
        domain = (r"x\in\mathbb{R},\quad x\notin\{" + ", ".join(map(str, problem.excluded)) + r"\}"
                  if problem.excluded else r"x\in\mathbb{R}")
        if division:
            st.caption("Điều kiện từ hai mẫu ban đầu và số chia khác 0")
        else:
            st.caption("Điều kiện từ hai mẫu ban đầu" if operation else "Điều kiện từ mẫu ban đầu")
        st.latex(domain)
        if state["status"] in ("continue", "complete") and (not operation or state["accepted"] or state["status"] == "complete"):
            message = "common_complete" if problem.skill == "common" and state["status"] == "complete" else state["status"]
            (st.success if state["status"] == "complete" else st.info)(MESSAGES[message])
        if state["repair"]:
            st.success(state["repair"])
        if state["accepted"]:
            st.caption("Bước đúng gần nhất")
            st.code(f'({state["accepted"][-1][0]}) / ({state["accepted"][-1][1]})', language=None)
    if not state["domain"]:
        show_domain_form(identity, problem, revision, state, assigned)
    elif division and not reciprocal:
        show_reciprocal_form(identity, problem, revision, state, assigned)
    elif needs_common and not common:
        show_common_form(identity, problem, revision, state, assigned)
    elif state["status"] != "complete":
        show_step_form(identity, problem, revision, state, assigned)
    if state["error"] in MESSAGES:
        st.warning(MESSAGES[state["error"]])
    if state["status"] != "complete":
        stage = "simplify"
        if not state["domain"]:
            stage = "division_condition" if division else "operation_condition" if operation else "condition"
        elif division and not reciprocal:
            stage = "reciprocal"
        elif needs_common and not common:
            stage = "common"
        elif operation and not state["accepted"]:
            stage = {"+": "combine_add", "-": "combine_subtract"}.get(problem.sign, "combine_product")
        error = state["error"]
        if (operation and not division and not state["domain"]) or (stage.startswith("combine_") and error == "not_equivalent"):
            error = ""
        show_hints(identity, problem, revision, state, assigned, stage, HINTS.get(error, HINTS[stage]))

    if state["accepted"]:
        with st.expander("Các bước rút gọn đã lưu"):
            for p, q in state["accepted"]:
                st.code(f"({p}) / ({q})", language=None)
    if state["attempts"] or state["hints"]:
        st.caption(f'{state["attempts"]} lần kiểm tra · {state["hints"]} lượt mở gợi ý')
    show_next_fraction(problem, state, assigned, show_after_error=True)


def independent_latex(problem):
    if isinstance(problem, FractionExpression):
        return expressions.latex_expression(expressions.parse_expression(problem.expression))
    expression = latex_fraction(problem.numerator, problem.denominator)
    if isinstance(problem, FractionOperation):
        sign = r"\quad;\quad" if problem.skill == "common" else {"*": r"\cdot ", "/": r"\div "}.get(problem.sign, problem.sign)
        expression += sign
        expression += latex_fraction(problem.right_numerator, problem.right_denominator)
    if isinstance(problem, FractionFoundation):
        if problem.comparison:
            expression += r"\quad;\quad" + latex_fraction(*problem.comparison)
        if problem.point is not None:
            expression += rf"\qquad x={problem.point}"
    return expression


def independent_fields(skill):
    if skill == "domain":
        return ()
    if skill in ("recognize", "equality"):
        stage = "recognition" if skill == "recognize" else "conclusion"
        choices = FOUNDATION_CHOICES[stage]
        answer = st.selectbox(FOUNDATION_LABELS[stage], list(choices), index=None, format_func=choices.__getitem__)
        return (answer,)
    if skill == "evaluate":
        return (st.text_input("Giá trị tại điểm đã cho", max_chars=100, placeholder="Ví dụ -1/2 hoặc KXĐ"),)
    if skill == "common":
        return tuple(st.text_input(label, max_chars=100)
                     for label in ("Tử thứ nhất sau quy đồng", "Tử thứ hai sau quy đồng", "Mẫu chung"))
    left, right = st.columns(2)
    return (left.text_input("Tử của kết quả cuối", max_chars=100),
            right.text_input("Mẫu của kết quả cuối", max_chars=100, help="Điền 1 nếu kết quả là đa thức."))


def show_independent(identity, problem, revision, state, assigned):
    paired = PAIRS[problem.code]
    with st.expander(f"Làm bài độc lập · {paired.code}", expanded="independent" in state):
        st.latex(independent_latex(paired))
        if result := state.get("independent"):
            domain, fraction = result["domain"], result["result"]
            st.write("**Điều kiện xác định** · " + display_grade(domain, "correct"))
            st.write("**Kết quả cuối** · " + display_grade(fraction, "complete"))
            for value in (domain, fraction):
                message = foundations.MESSAGES.get(value) or expressions.MESSAGES.get(value) or MESSAGES.get(value)
                if message and value not in ("correct", "complete"):
                    st.info(message)
            st.caption("Đã lưu lượt nộp bài độc lập.")
            return

        st.caption("Một lượt nộp hợp lệ. Hãy điền đủ các mục của đề.")
        with st.form(f"independent_{assigned or paired.code}_{revision}"):
            domain = None if paired.skill == "recognize" else st.text_input(
                "Các giá trị x cần loại", max_chars=100, placeholder="Ví dụ -1, 2 hoặc R")
            answers = independent_fields(paired.skill)
            submitted = st.form_submit_button("Nộp bài độc lập")
        if not submitted:
            return
        if None in answers:
            st.warning("Hãy chọn một phương án trước khi nộp.")
            return
        try:
            domain_status, result_status = grade_independent(paired, domain, *answers)
        except ValueError as error:
            st.warning(str(error))
            return
        state["independent"] = {"domain": domain_status, "result": result_status}
        status = STATUSES[
            None if domain_status is None else domain_status == "correct",
            None if result_status is None else result_status == "complete",
        ]
        evidence = [f"Điều kiện: {domain.strip()}"] if domain is not None else []
        evidence.extend(answer.strip() for answer in answers)
        store(identity, problem, revision, state, assigned, event_type=EVENT, status=status,
              previous_step=paired.code, submitted_step=" | ".join(evidence))


def show_expression(identity, problem, revision, state, assigned):
    st.caption(SKILL_NAMES[problem.skill])
    st.latex(expressions.latex_expression(expressions.parse_expression(problem.expression)))
    history = state.get("expression_steps", [])
    previous = history[-1] if history else problem.expression
    error = state["error"]
    if error:
        st.warning(expressions.MESSAGES.get(error) or MESSAGES[error])
    if state["repair"]:
        st.success(state["repair"])
    if state["domain"]:
        domain = (r"x\in\mathbb{R},\quad x\notin\{" + ", ".join(map(str, problem.excluded)) + r"\}"
                  if problem.excluded else r"x\in\mathbb{R}")
        st.caption("Điều kiện xác định của biểu thức ban đầu")
        st.latex(domain)
    if history:
        st.caption("Bước đúng gần nhất")
        st.code(previous, language=None)
        with st.expander("Các bước đúng đã lưu"):
            for step in history:
                st.code(step, language=None)
    if state["status"] == "complete":
        st.success("Đã hoàn thành bài và giữ điều kiện xác định ban đầu.")
        show_next_fraction(problem, state, assigned)
        return
    show_next_fraction(problem, state, assigned)
    if not state["domain"]:
        show_domain_form(identity, problem, revision, state, assigned)
        hints = ("Xét tất cả mẫu và số chia trong biểu thức ban đầu. Các biểu thức này phải khác 0.",)
        show_hints(identity, problem, revision, state, assigned, "condition", hints)
        return

    with st.form(f"fraction_expression_{assigned or problem.code}_{revision}"):
        source = st.text_input("Biểu thức của bước tiếp theo", value=state.get("expression_draft", ""),
                               max_chars=180, help="Dùng / để chia và ngoặc bao quanh tử hoặc mẫu có nhiều hạng tử.")
        submitted = st.form_submit_button("Kiểm tra bước biến đổi")
    if submitted:
        submit_expression(identity, problem, revision, state, assigned, previous, history, source)
    show_hints(identity, problem, revision, state, assigned, "expression",
               expressions.HINTS.get(error, expressions.HINTS[problem.skill]))


def submit_expression(identity, problem, revision, state, assigned, previous, history, source):
    try:
        result = expressions.check_expression(problem, previous, source)
    except ValueError as error:
        st.warning(str(error))
        return
    correct = result in ("continue", "complete")
    repaired = correct and state.get("pending_repair", False)
    if correct:
        state["expression_steps"] = [*history, source.strip()]
    state.update(
        status=result if correct else "", error="" if correct else result,
        attempts=state["attempts"] + 1, hint_index=0, expression_draft=source.strip(),
        pending_repair=not correct and (result != "repeat" or state.get("pending_repair", False)),
        repair="Em đã sửa đúng bước biến đổi." if repaired else "",
    )
    feedback = expressions.MESSAGES.get(result) or MESSAGES[result]
    store(identity, problem, revision, state, assigned,
          status=result if correct or result == "repeat" else "incorrect",
          previous_step=previous, submitted_step=source.strip(),
          error_code=ASSIGNED_ERROR_CODES.get(result, ""), display_text=feedback)


FOUNDATION_FLOW = {
    "recognize": ("recognition", "parts"),
    "domain": ("condition",),
    "equality": ("condition", "cross_products", "conclusion"),
    "evaluate": ("condition", "substitution", "computed_value"),
}
FOUNDATION_LABELS = {
    "recognition": "Nhận biết phân thức",
    "parts": "Tử thức và mẫu thức",
    "condition": "Điều kiện xác định",
    "cross_products": "Tích chéo",
    "conclusion": "Kết luận về hai phân thức",
    "substitution": "Thay giá trị của x",
    "computed_value": "Giá trị tại điểm đã cho",
}
FOUNDATION_INPUTS = {
    "parts": ("Tử thức", "Mẫu thức"),
    "condition": ("Các giá trị x cần loại",),
    "cross_products": ("Tử trái nhân mẫu phải", "Tử phải nhân mẫu trái"),
    "substitution": ("Giá trị của tử thức", "Giá trị của mẫu thức"),
    "computed_value": ("Giá trị của phân thức",),
}
FOUNDATION_CHOICES = {
    "recognition": {
        "fraction": "Là phân thức đại số",
        "invalid": "Mẫu là đa thức 0",
    },
    "conclusion": {
        "equal_same": "Bằng nhau trên miền chung, cùng điều kiện xác định",
        "equal_different": "Bằng nhau trên miền chung, khác điều kiện xác định",
        "unequal_same": "Không bằng nhau trên miền chung, cùng điều kiện xác định",
        "unequal_different": "Không bằng nhau trên miền chung, khác điều kiện xác định",
    },
}


def show_foundation(identity, problem, revision, state, assigned):
    st.caption(SKILL_NAMES[problem.skill])
    expression = latex_fraction(problem.numerator, problem.denominator)
    if problem.skill == "recognize" and problem.denominator == "1":
        expression = problem.numerator
    if problem.comparison:
        expression += r"\quad\text{và}\quad" + latex_fraction(*problem.comparison)
    if problem.point is not None:
        expression += rf"\qquad x={problem.point}"
    st.latex(expression)
    stages = FOUNDATION_FLOW[problem.skill]
    if problem.skill == "recognize" and foundations.parts(problem)[1].is_zero:
        stages = ("recognition",)
    checked = state.get("foundation_checks", [])
    if checked:
        with st.expander("Các bước đã kiểm tra"):
            for label, answer in checked:
                st.text(f"{label} · {answer}")
    error = state["error"]
    if error:
        st.warning(foundations.MESSAGES.get(error) or MESSAGES[error])
    if state["repair"]:
        st.success(state["repair"])
    if state["status"] == "complete":
        st.success("Đã hoàn thành bài.")
        show_next_fraction(problem, state, assigned)
        return

    show_next_fraction(problem, state, assigned)
    stage = stages[len(checked)]
    title = FOUNDATION_LABELS[stage]
    st.caption(f"Bước {len(checked) + 1}/{len(stages)} · {title}")
    if stage == "condition" and problem.comparison:
        st.write("Liệt kê các giá trị làm ít nhất một trong hai mẫu bằng 0.")
    hints = foundations.HINTS.get(error) or HINTS.get(error)
    if hints is None:
        hints = foundations.HINTS.get({"conclusion": "equal_value"}.get(stage, stage)) or HINTS["condition"]
    with st.form(f"fraction_foundation_{assigned or problem.code}_{revision}"):
        choices = FOUNDATION_CHOICES.get(stage)
        if choices:
            answer = st.selectbox(title, list(choices), index=None, format_func=choices.__getitem__)
            values = (answer,)
        else:
            help_text = {"condition": "Ví dụ -1, 2 hoặc R", "computed_value": "Ví dụ -1/2 hoặc KXĐ"}
            values = tuple(st.text_input(label, max_chars=100, placeholder=help_text.get(stage))
                           for label in FOUNDATION_INPUTS[stage])
        submitted = st.form_submit_button("Kiểm tra " + title.lower())
    if submitted:
        if None in values:
            st.warning("Em hãy chọn một phương án.")
        else:
            submit_foundation(identity, problem, revision, state, assigned, stage, title, values, checked, stages)
    show_hints(identity, problem, revision, state, assigned, stage, hints)


def submit_foundation(identity, problem, revision, state, assigned, stage, title, values, checked, stages):
    checks = {
        "recognition": foundations.recognize, "parts": foundations.check_parts,
        "condition": check_domain, "cross_products": foundations.check_products,
        "conclusion": foundations.check_conclusion, "substitution": foundations.check_substitution,
        "computed_value": foundations.check_value,
    }
    try:
        result = checks[stage](problem, *values)
    except ValueError as error:
        st.warning(str(error))
        return
    choices = FOUNDATION_CHOICES.get(stage)
    answer = choices[values[0]] if choices else " | ".join(value.strip() for value in values)
    correct = result == "correct"
    if correct:
        state["foundation_checks"] = [*checked, (title, answer)]
    status = ("complete" if len(checked) + 1 == len(stages) else "continue") if correct else "incorrect"
    repaired = correct and state["error"]
    state.update(status=status, error="" if correct else result,
                 attempts=state["attempts"] + 1, hint_index=0,
                 repair="Em đã sửa đúng bước vừa làm." if repaired else "")
    feedback = "Bước này đúng." if correct else foundations.MESSAGES.get(result) or MESSAGES[result]
    evidence = f"{title} · ({problem.numerator}) / ({problem.denominator})"
    if problem.comparison:
        evidence += f" và ({problem.comparison[0]}) / ({problem.comparison[1]})"
    if problem.point is not None:
        evidence += f" tại x = {problem.point}"
    store(identity, problem, revision, state, assigned, status=status, previous_step=evidence,
          submitted_step=answer, error_code=ASSIGNED_ERROR_CODES.get(result, ""), display_text=feedback)


def show_hints(identity, problem, revision, state, assigned, stage, hints):
    hints = level_hints(stage, hints)
    index = state["hint_index"]
    if index:
        st.info(state.get("shown_hint") or hints[min(index, len(hints)) - 1])
        label = LEVEL_NAMES[min(index, len(hints)) - 1]
        source = state.get("hint_source", "Cố định")
        st.caption(f"Mức {min(index, len(hints))} · {label} · {source}")
    if index >= len(hints):
        return

    alternative = None
    model = configured_model()
    code_map = {
        "common": COMMON_ERROR_CODES, "combine_add": COMBINE_ERROR_CODES,
        "combine_subtract": COMBINE_ERROR_CODES, "combine_product": PRODUCT_ERROR_CODES,
    }.get(stage, ASSIGNED_ERROR_CODES)
    code = code_map.get(state["error"])
    if index == 0:
        if assigned:
            try:
                alternative = approved_hint(identity, assigned[0], problem.code, code)
            except PermissionError as error:
                st.warning(str(error))
                return
        else:
            alternative = ALTERNATIVE_PROMPTS[stage]
        if alternative == hints[0]:
            alternative = None

    st.caption(f"Gợi ý tiếp theo · Mức {index + 1} · {LEVEL_NAMES[index]}")
    if alternative:
        with st.container(key="step_actions"):
            fixed_col, ai_col = st.columns(2)
            fixed = fixed_col.button("Mở gợi ý phân thức")
            use_ai = ai_col.button("Gợi ý AI phân thức", disabled=not model)
    else:
        fixed = st.button("Mở gợi ý phân thức")
        use_ai = False
    if alternative and not model:
        st.caption("Gợi ý AI cần cấu hình mô hình. Em vẫn có thể mở gợi ý cố định.")
    if not (fixed or use_ai):
        return
    message, source = hints[index], FIXED if assigned and alternative else "Cố định"
    if use_ai:
        candidates = {"A": message, "B": alternative}
        context = {"problem": problem.code, "skill": problem.skill, "stage": stage,
                   "error_code": code, "attempt": state["attempts"]}
        selection = choose_hint(candidates, model, context)
        source = AI if selection["source"] == "AI" else FALLBACK
        message = candidates[selection["choice"]]
    state.update(hint_index=index + 1, hints=state["hints"] + 1, shown_hint=message, hint_source=source)
    store(identity, problem, revision, state, assigned, event_type="hint_viewed",
          status=source, hint_level=index + 1, display_text=message)


def show_next_fraction(problem, state, assigned, *, show_after_error=False):
    if assigned:
        return
    eligible = state["status"] == "complete" or state["repair"]
    if not eligible and not (show_after_error and state["error"] in HINTS):
        return
    repaired_code = state.get("repaired_review_error") if eligible else None
    target = next_fraction(problem, state["error"], repaired_code)
    if repaired_code:
        reason = ALL_REVIEW_NAMES.get(review_tag(repaired_code), SKILL_NAMES[problem.skill])
        st.caption(f"Luyện lại lỗi vừa sửa · {reason} · {DIFFICULTY[target.code]}")
    st.button(f"Luyện bài tương tự · {target.code}", on_click=open_personal_fraction, args=(target.code,))


def choose_fraction(code):
    st.session_state.fraction_code = code
    if st.session_state.get("fraction_level") is not None:
        st.session_state.fraction_level = DIFFICULTY[code]
        st.session_state.fraction_saved_level = DIFFICULTY[code]


def show_domain_form(identity, problem, revision, state, assigned):
    with st.form(f"fraction_domain_{assigned or problem.code}_{revision}"):
        answer = st.text_input(
            "Các giá trị x cần loại", max_chars=100, value=state.get("domain_draft", ""),
            placeholder="Ví dụ -1, 2 hoặc R", help="Nhập R nếu biểu thức xác định với mọi x thực.",
        )
        submitted = st.form_submit_button("Kiểm tra điều kiện")
    if not submitted:
        return
    try:
        result = check_domain(problem, answer)
    except ValueError as error:
        st.warning(str(error))
        return
    repaired = ASSIGNED_ERROR_CODES.get(state["error"], "").startswith("F_DOMAIN_")
    state.update(domain=result == "correct", domain_draft=answer.strip(), error="" if result == "correct" else result,
                 attempts=state["attempts"] + 1, hint_index=0,
                 repair="Em đã sửa đúng điều kiện xác định." if repaired and result == "correct" else "")
    if isinstance(problem, FractionExpression):
        conditions = "Xét mẫu và số chia trong biểu thức: " + problem.expression
    else:
        denominators = problem.denominators if isinstance(problem, FractionOperation) else (problem.denominator,)
        conditions = "Tìm nghiệm của mẫu: " + "; ".join(denominators)
        if isinstance(problem, FractionOperation) and problem.sign == "/":
            conditions += f"; tử của số chia: {problem.right_numerator}"
    store(identity, problem, revision, state, assigned,
          status="continue" if result == "correct" else "incorrect",
          previous_step=conditions,
          submitted_step=answer.strip(), error_code=ASSIGNED_ERROR_CODES.get(result, ""),
          display_text="Điều kiện xác định đúng." if result == "correct" else (expressions.MESSAGES.get(result) or MESSAGES[result]))


def show_reciprocal_form(identity, problem, revision, state, assigned):
    st.caption("Viết phân thức nghịch đảo của số chia.")
    with st.form(f"fraction_reciprocal_{assigned or problem.code}_{revision}"):
        left, right = st.columns(2)
        numerator = left.text_input("Tử của phân thức nghịch đảo", max_chars=100)
        denominator = right.text_input("Mẫu của phân thức nghịch đảo", max_chars=100)
        submitted = st.form_submit_button("Kiểm tra nghịch đảo")
    if not submitted:
        return
    try:
        result = check_reciprocal(problem, numerator, denominator)
    except ValueError as error:
        st.warning(str(error))
        return
    correct = result == "correct"
    repaired = bool(state["error"])
    parts = [numerator.strip(), denominator.strip()]
    state.update(error="" if correct else result, attempts=state["attempts"] + 1, hint_index=0,
                 repair="Em đã sửa đúng phân thức nghịch đảo." if correct and repaired else "")
    if correct:
        state["reciprocal"] = parts
    store(identity, problem, revision, state, assigned,
          status="continue" if correct else "incorrect",
          previous_step=f"({problem.right_numerator}) / ({problem.right_denominator})",
          submitted_step=f"({parts[0]}) / ({parts[1]})", error_code=ASSIGNED_ERROR_CODES.get(result, ""),
          display_text="Đã đổi đúng số chia thành phân thức nghịch đảo." if correct else MESSAGES[result])


def show_common_form(identity, problem, revision, state, assigned):
    left_value, right_value, common_value = state.get("common_draft", ("", "", ""))
    with st.form(f"fraction_common_{assigned or problem.code}_{revision}"):
        denominator = st.text_input("Mẫu chung", value=common_value, max_chars=100)
        left, right = st.columns(2)
        left_top = left.text_input("Tử thứ nhất sau quy đồng", value=left_value, max_chars=100)
        right_top = right.text_input("Tử thứ hai sau quy đồng", value=right_value, max_chars=100)
        submitted = st.form_submit_button("Kiểm tra quy đồng")
    if not submitted:
        return
    try:
        result = check_common_denominator(problem, left_top, right_top, denominator)
    except ValueError as error:
        st.warning(str(error))
        return
    parts = [left_top.strip(), right_top.strip(), denominator.strip()]
    state.update(common_draft=parts, attempts=state["attempts"] + 1, hint_index=0, repair="")
    if result == "correct":
        status = "complete" if problem.skill == "common" else "continue"
        state.update(common=parts, error="", status=status, draft=["", parts[2]])
        message = MESSAGES["common_complete"] if status == "complete" else "Quy đồng đúng. Hãy thực hiện phép tính."
        if state.pop("common_failed", False):
            state["repair"] = "Em đã sửa đúng bước quy đồng."
    else:
        status = "incorrect"
        message = MESSAGES[result]
        state.update(error=result, common_failed=True)
    store(identity, problem, revision, state, assigned, status=status,
          previous_step=f"Mẫu ban đầu: {problem.denominator}; {problem.right_denominator}",
          submitted_step=f"({parts[0]}) / ({parts[2]}); ({parts[1]}) / ({parts[2]})",
          error_code=COMMON_ERROR_CODES.get(result, ""), display_text=message)


def show_step_form(identity, problem, revision, state, assigned):
    combining = not state["accepted"]
    if combining:
        st.caption("Gộp hai phân thức đã quy đồng thành một phân thức." if state.get("common")
                   else "Nhân hai phân thức rồi viết kết quả dưới dạng một phân thức.")
    with st.form(f"fraction_simplify_{assigned or problem.code}_{revision}"):
        left, right = st.columns(2)
        numerator = left.text_input("Tử của bước tiếp theo", value=state["draft"][0], max_chars=100)
        denominator = right.text_input("Mẫu của bước tiếp theo", value=state["draft"][1],
                                       max_chars=100, help="Điền 1 nếu kết quả là đa thức.")
        submitted = st.form_submit_button("Kiểm tra phép tính" if combining else "Kiểm tra bước rút gọn")
    if not submitted:
        return
    try:
        previous = None if combining else state["accepted"][-1]
        status = fraction_step(problem, previous, numerator, denominator, common=state.get("common"))
    except ValueError as error:
        st.warning(str(error))
        return
    if combining and state.get("common"):
        left, right, common = state["common"]
        previous_text = f"({left}) / ({common}) {problem.sign} ({right}) / ({common})"
    elif combining:
        right_top, right_bottom = state.get("reciprocal", (problem.right_numerator, problem.right_denominator))
        previous_text = f"({problem.numerator}) / ({problem.denominator}) × ({right_top}) / ({right_bottom})"
    else:
        old_top, old_bottom = previous
        previous_text = f"({old_top}) / ({old_bottom})"
    parts = [numerator.strip(), denominator.strip()]
    state.update(draft=parts, attempts=state["attempts"] + 1, hint_index=0, repair="")
    if status in ("continue", "complete"):
        state["accepted"].append(parts)
        if state["pending_repair"]:
            state["repair"] = ("Em đã sửa đúng trước khi dùng gợi ý." if state["hints"] == state["hint_at_error"]
                               else "Em đã sửa đúng sau khi dùng gợi ý.")
        state.update(status=status, error="", pending_repair=False)
    else:
        state.update(status="", error=status)
        if status != "repeat" and not state["pending_repair"]:
            state.update(pending_repair=True, hint_at_error=state["hints"])
    if combining:
        codes = COMBINE_ERROR_CODES if problem.needs_common else PRODUCT_ERROR_CODES
    else:
        codes = ASSIGNED_ERROR_CODES
    store(identity, problem, revision, state, assigned,
          status=status if status in ("continue", "complete", "repeat") else "incorrect",
          previous_step=previous_text, submitted_step=f"({parts[0]}) / ({parts[1]})",
          error_code=codes.get(status, ""), display_text=MESSAGES[status])
