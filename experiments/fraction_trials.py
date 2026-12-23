"""Fixed pre/practice/post plans for fraction trials using the shared trial store."""

import streamlit as st

from algebra.fraction_expressions import HINTS, MESSAGES, check_expression, latex_expression, parse_expression
from algebra.fraction_independent import PAIRS, grade_pair
from algebra.fraction_practice import DIFFICULTY
from algebra.fractions import ASSIGNED_ERROR_CODES, BY_CODE, FractionExpression, SKILL_NAMES, check_domain
from experiments.trial import finish_item, transition
from experiments.trials import PHASES, engine_matches, engine_revision, participant_id, trial_event_rows, trial_rows
from guidance.ai_hints import choose_hint
from guidance.fraction_levels import ALTERNATIVE_PROMPTS, LEVEL_NAMES, level_hints

PROTOCOL = 1
TRANSFER_PHASES = {**{key: PHASES[key] for key in ("pre", "practice")},
                   "transfer": "Bài tương tự", "post": PHASES["post"]}
TRANSFER_BANK = {
    "P01": ("(x^2-25)/(x+5)", (-5,)),
    "P16": ("1/x+1/(x+4)", (-4, 0)),
    "P20": ("x/(x-4)-(x+5)/(x+4)", (-4, 4)),
    "P22": ("((x+5)/(x+3))*((x+3)/(x-4))", (-3, 4)),
    "P28": ("((x-6)/(x+4))/((x-6)/(x-3))", (-4, 3, 6)),
    "P51": ("(1/(x-4)+1/(x+4))*((x^2-16)/2)", (-4, 4)),
}
MODULE_LABEL = "Phân thức đại số"
BEFORE = {
    "P01": ("(x^2-16)/(x-4)", (4,)),
    "P16": ("1/x+1/(x-3)", (0, 3)),
    "P20": ("x/(x-3)-(x+4)/(x+3)", (-3, 3)),
    "P22": ("((x+4)/(x+2))*((x+2)/(x-3))", (-2, 3)),
    "P28": ("((x-5)/(x+3))/((x-5)/(x-2))", (-3, 2, 5)),
    "P51": ("(1/(x-3)+1/(x+3))*((x^2-9)/2)", (-3, 3)),
}
SKILLS = {f"P_{BY_CODE[code].skill}": (code, SKILL_NAMES[BY_CODE[code].skill]) for code in BEFORE}
OUTCOME_LABELS = {
    "pre_domain": "ĐKXĐ trước", "pre_result": "Kết quả cuối trước",
    "post_domain": "ĐKXĐ sau", "post_result": "Kết quả cuối sau",
}
CONDITION_HINT = ("Xét từng mẫu và số chia trong đề. Hãy tìm những giá trị làm chúng bằng 0.",)


def expression_text(problem):
    if isinstance(problem, FractionExpression):
        return problem.expression
    left = f"({problem.numerator})/({problem.denominator})"
    if hasattr(problem, "right_numerator"):
        return f"({left}){problem.sign}(({problem.right_numerator})/({problem.right_denominator}))"
    return left


def prepare_fraction_round(title, skills, model="", *, assessment_level=None, practice_level=None, include_transfer=False):
    title = title.strip()
    keys = list(dict.fromkeys(skills))
    if not 1 <= len(title) <= 80 or not keys or any(key not in SKILLS for key in keys):
        raise ValueError("Nhập tên đợt và chọn các kỹ năng Phân thức đại số.")
    groups = {}
    for key in keys:
        code, name = SKILLS[key]
        level = DIFFICULTY[code]
        if any(selected is not None and selected != level for selected in (assessment_level, practice_level)):
            raise ValueError(f"{name} hiện có bộ trước–luyện–sau ở mức {level}. Hãy chọn mức này.")
        groups[key] = (code, name, level)

    manifest = {"engine": engine_revision(), "fraction_protocol": PROTOCOL, "model": model, "items": []}
    if include_transfer:
        manifest["transfer_protocol"] = 1
    for phase in TRANSFER_PHASES if include_transfer else PHASES:
        for skill, (code, name, level) in groups.items():
            problem = BY_CODE[code] if phase == "practice" else PAIRS[code]
            source, excluded = BEFORE[code] if phase == "pre" else (expression_text(problem), problem.excluded)
            hints = {}
            if phase == "transfer":
                source, excluded = TRANSFER_BANK[code]
            if phase in ("practice", "transfer"):
                hints = {
                    "condition": list(level_hints("condition", CONDITION_HINT)),
                    "normal": list(level_hints("expression", HINTS["mixed"])),
                    **{error: list(level_hints("expression", values))
                       for error, values in HINTS.items() if error.startswith("expression_")},
                }
            manifest["items"].append({
                "phase": phase, "code": code if phase == "practice" else f"{code}-{phase.upper()}",
                "source": source, "excluded": list(excluded), "skill": skill, "skill_name": name,
                "module": "P", "level": level, "fraction_hints": hints,
                "alternative_prompts": {key: ALTERNATIVE_PROMPTS[key] for key in ("condition", "expression")}
                if phase in ("practice", "transfer") else {},
            })
    return title, manifest


def legacy_compatible(manifest):
    # The shared report reader formats polynomial module names; restore the
    # fraction label after extracting its common fields.
    return {**manifest, "items": [{**item, "module": "A"} for item in manifest["items"]]}


def fraction_rows(code, manifest, participants):
    rows = trial_rows(code, legacy_compatible(manifest), participants=participants)
    answers_by_person = {participant_id(token): state["answers"] for token, state in participants}
    indices = {(item["skill"], item["phase"]): str(index)
               for index, item in enumerate(manifest["items"])}
    for row in rows:
        row["module"] = MODULE_LABEL
        answers = answers_by_person[row["participant"]]
        for phase in ("pre", "post"):
            answer = answers.get(indices[row["skill_code"], phase], {})
            for field in ("domain", "result"):
                row[f"{phase}_{field}"] = answer.get(f"grade_{field}", "Chưa nộp")
    return rows


def fraction_trace(code, manifest):
    compatible = legacy_compatible(manifest)
    compatible["items"] = [{**item, "phase": "post"} if item["phase"] == "transfer" else item
                           for item in compatible["items"]]
    return [{**row, "module": MODULE_LABEL,
             "phase": TRANSFER_PHASES[manifest["items"][row["item_index"]]["phase"]]}
            for row in trial_event_rows(code, compatible)]


def item_problem(item):
    return FractionExpression(item["code"], item["source"], tuple(item["excluded"]), item["skill"])


def show_fraction_trial(token, revision, state, title, manifest):
    if st.sidebar.button("Rời màn hình thử nghiệm"):
        st.session_state.pop("trial_token", None)
        st.session_state.pop("trial_notice", None)
        st.rerun()
    st.subheader(title)
    st.caption("Giữ mã này để tiếp tục nếu đóng trang.")
    st.code(token, language=None)
    if not engine_matches(manifest) or manifest.get("fraction_protocol") != PROTOCOL:
        st.error("Đợt này yêu cầu phiên bản đã dùng lúc tạo.")
        return
    index = state["index"]
    if index == len(manifest["items"]):
        st.success("Em đã hoàn thành quy trình thử nghiệm.")
        return
    item = manifest["items"][index]
    problem = item_problem(item)
    phase = item["phase"]
    st.write(f'{TRANSFER_PHASES[phase]} · {MODULE_LABEL} · {item["skill_name"]} · Bài {index + 1}/{len(manifest["items"])}')
    st.latex(latex_expression(parse_expression(problem.expression)))
    if notice := st.session_state.pop("trial_notice", None):
        (st.warning if notice[0] == "warning" else st.success)(notice[1])
    if phase in ("pre", "post"):
        assess(token, revision, state, problem)
    else:
        practice(token, revision, state, item, problem, manifest["model"])


def assess(token, revision, state, problem):
    index = state["index"]
    with st.form(f"fraction_trial_assess_{index}"):
        domain = st.text_input("Các giá trị x cần loại", placeholder="Ví dụ -1, 2 hoặc R", max_chars=100)
        top = st.text_input("Tử của kết quả cuối", max_chars=100)
        bottom = st.text_input("Mẫu của kết quả cuối", max_chars=100, help="Điền 1 nếu kết quả là đa thức.")
        submitted = st.form_submit_button("Nộp đáp án")
    if not submitted:
        return
    try:
        domain_status, result_status = grade_pair(problem, domain, top, bottom)
    except ValueError as exc:
        st.warning(str(exc))
        return
    state["attempts"] += 1
    domain_ok, value_ok = domain_status == "correct", result_status == "complete"
    finish_item(state, "Đạt" if domain_ok and value_ok else "Chưa đạt")
    answer = state["answers"][str(index)]
    answer.update(grade_domain="Đạt" if domain_ok else "Chưa đạt", grade_result="Đạt" if value_ok else "Chưa đạt")
    transition(token, revision, state, item_index=index, action="Nộp đáp án",
               attempt=1, submitted=f"Điều kiện: {domain.strip()} | ({top.strip()})/({bottom.strip()})",
               status="complete" if domain_ok and value_ok else "incorrect",
               feedback=f'Điều kiện: {answer["grade_domain"]} · Kết quả: {answer["grade_result"]}')


def practice(token, revision, state, item, problem, model):
    index = state["index"]
    transfer = item["phase"] == "transfer"
    if transfer:
        st.caption("Thử tự làm trước. Gợi ý mở sau lượt kiểm tra hợp lệ đầu tiên.")
    domain = not state.get("fraction_domain")
    previous = state["last_correct"] or problem.expression
    if not domain:
        st.caption("Bước đúng gần nhất")
        st.code(previous, language=None)
    with st.form(f"fraction_trial_practice_{index}", clear_on_submit=True):
        source = st.text_input(
            "Các giá trị x cần loại" if domain else "Dòng biến đổi",
            max_chars=100 if domain else 180,
            placeholder="Ví dụ -1, 2 hoặc R" if domain else "(x+1)/(x-2)",
        )
        submitted = st.form_submit_button("Kiểm tra điều kiện" if domain else "Kiểm tra bước")
    if submitted:
        try:
            result = check_domain(problem, source) if domain else check_expression(problem, previous, source)
        except ValueError as exc:
            st.warning(str(exc))
        else:
            progress_practice(token, revision, state, source, previous, domain, result)

    key = "condition" if domain else state["error"] if state["error"] in item["fraction_hints"] else "normal"
    hints = item["fraction_hints"][key]
    if (not transfer or state["attempts"]) and state["hint"] < len(hints) and st.button("Mở gợi ý tiếp theo"):
        level = state["hint"] + 1
        candidates = {"A": hints[level - 1]}
        if level == 1:
            candidates["B"] = item["alternative_prompts"]["condition" if domain else "expression"]
        model = model if state["group"] == "AI" and len(candidates) > 1 else ""
        selection = choose_hint(candidates, model, {
            "problem": problem.code, "skill": item["skill"], "stage": "condition" if domain else "expression",
            "error": state["error"], "level": level,
        })
        message = candidates[selection["choice"]]
        state["shown"].append(message)
        state["hint_events"].append({**selection, "level": level, "hint_kind": "Phân thức"})
        state.update(hint=level, max_hint=max(state["max_hint"], level))
        if state["repair_hint"] is not None:
            state["repair_hint"] = max(state["repair_hint"], level)
        transition(token, revision, state, item_index=index, action="Mở gợi ý", attempt=state["attempts"],
                   previous=previous, error_code=ASSIGNED_ERROR_CODES.get(state["error"], ""),
                   **selection, level=level, feedback=message, hint_kind="Phân thức", hint_options=candidates)
    for level, message in enumerate(state["shown"]):
        st.info(f"Mức {level + 1} · {LEVEL_NAMES[level]} · {message}")
    skip_action = "Bỏ qua bài tương tự" if transfer else "Bỏ qua bài luyện"
    if st.button(skip_action):
        state.pop("fraction_domain", None)
        finish_item(state, "Bỏ qua")
        transition(token, revision, state, item_index=index, action=skip_action)


def progress_practice(token, revision, state, source, previous, domain, result):
    index = state["index"]
    state["attempts"] += 1
    attempt = state["attempts"]
    status = "continue" if result == "correct" else result if result in ("continue", "complete", "repeat") else "incorrect"
    message = {
        "correct": "Điều kiện xác định đúng.",
        "continue": "Bước biến đổi đúng. Em hãy làm tiếp.",
        "complete": "Đã hoàn thành bài luyện.",
        "repeat": "Em vừa nộp lại bước đúng gần nhất.",
    }.get(result) or MESSAGES[result]
    repair = ""
    if status == "repeat":
        state["repeats"] += 1
    elif status == "incorrect" and state["repair_hint"] is None:
        state["repair_hint"] = 0
    elif status in ("continue", "complete") and state["repair_hint"] is not None:
        guided = state["repair_hint"] > 0
        state["guided_repairs" if guided else "self_repairs"] += 1
        repair = "Sau gợi ý" if guided else "Trước gợi ý"
        state["repair_hint"] = None
    if status == "complete":
        state.pop("fraction_domain", None)
        finish_item(state, "Đạt")
    else:
        if status == "continue":
            if domain:
                state["fraction_domain"] = True
            else:
                state["last_correct"] = source.strip()
        state.update(error=result if status == "incorrect" else "", hint=0, shown=[])
    st.session_state.trial_notice = ("success" if status in ("continue", "complete") else "warning", message)
    transition(token, revision, state, item_index=index, action="Nộp biểu thức", attempt=attempt,
               previous=previous, submitted=source.strip(), status=status,
               error_code=ASSIGNED_ERROR_CODES.get(result, ""), repair=repair, feedback=message)
