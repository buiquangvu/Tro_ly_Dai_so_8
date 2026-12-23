"""Giao diện học sinh cho chế độ thử nghiệm."""

import streamlit as st

from guidance.ai_hints import choose_hint
from guidance.hints import ERROR_LABELS, match_error
from algebra.polynomial_division import FORMAT_HELP, INSTRUCTION, check_division, division_expression, division_hints
from algebra.problems import MODULE_NAMES
from algebra.step_checker import check_step, parse_step
from experiments.trials import PHASES, engine_matches, join_round, load_participant, save_progress


def transition(token, revision, state, **evidence):
    if not save_progress(token, revision, state, evidence, identity=st.session_state.get("student_identity")):
        st.session_state.trial_notice = ("warning", "Tiến độ đã đổi. Hãy kiểm tra bài đang mở.")
    st.rerun()


def finish_item(state, result):
    state["answers"][str(state["index"])] = {
        "result": result, "attempts": state["attempts"], "max_hint": state["max_hint"],
        "repeats": state.get("repeats", 0),
        "self_repairs": state["self_repairs"], "guided_repairs": state["guided_repairs"],
        "hint_events": state["hint_events"],
    }
    state.update(
        index=state["index"] + 1, attempts=0, repeats=0, hint=0, max_hint=0, error="", last_correct=None,
        repair_hint=None, self_repairs=0, guided_repairs=0, shown=[], hint_events=[], hint_context={}
    )


def show_trial():
    identity = st.session_state.get("student_identity")
    if "trial_token" not in st.session_state:
        st.caption("Với đợt của lớp, hãy đăng nhập tài khoản học sinh và nhập mã đợt của giáo viên.")
        with st.form("trial_join"):
            code = st.text_input("Mã đợt", max_chars=20)
            existing = st.text_input("Mã tiếp tục nếu đã tham gia", max_chars=24)
            submitted = st.form_submit_button("Vào đợt")
        if submitted:
            token = existing.strip().lower() or join_round(code, identity)
            if token and load_participant(token, identity):
                st.session_state.trial_token = token
                st.rerun()
            st.error("Chưa vào được đợt. Hãy kiểm tra mã, phiên bản và quyền tham gia của tài khoản.")
        return

    token = st.session_state.trial_token
    if st.sidebar.button("Rời màn hình thử nghiệm"):
        del st.session_state.trial_token
        st.session_state.pop("trial_notice", None)
        st.rerun()
    participant = load_participant(token, identity)
    if participant is None:
        st.session_state.pop("trial_token", None)
        st.session_state.pop("trial_notice", None)
        st.warning("Lượt thử nghiệm hiện không mở cho tài khoản này.")
        return
    revision, state, title, manifest = participant
    st.subheader(title)
    st.caption("Giữ mã này để tiếp tục nếu đóng trang.")
    st.code(token, language=None)
    if not engine_matches(manifest):
        st.error("Đợt này yêu cầu bản ứng dụng đã dùng lúc tạo đợt.")
        return
    items = manifest["items"]
    index = state["index"]
    if index == len(items):
        st.success("Em đã hoàn thành quy trình thử nghiệm.")
        return

    item = items[index]
    practice = item["phase"] == "practice"
    st.write(f'{PHASES[item["phase"]]} · {MODULE_NAMES[item["module"]]} · {item["skill_name"]} · Bài {index + 1}/{len(items)}')
    divisor = item.get("divisor")
    question = division_expression(item["source"], divisor)
    if divisor:
        st.caption(FORMAT_HELP)
    st.write(
        ("Tìm thương và số dư." if not practice else INSTRUCTION) if divisor
        else "Khai triển và thu gọn đa thức." if item["module"] == "A"
        else "Phân tích hoàn toàn thành nhân tử."
    )
    st.latex(question.replace("*", r"\cdot "))
    notice = st.session_state.pop("trial_notice", None)
    if notice:
        kind, message = notice
        if kind == "warning":
            st.warning(message)
        else:
            st.success(message)
    if practice and state["last_correct"]:
        st.write("Bước đúng gần nhất")
        st.code(state["last_correct"], language=None)

    with st.form(f"trial_answer_{token}_{index}", clear_on_submit=True):
        answer = st.text_input("Dòng biến đổi" if practice else "Đáp án cuối", max_chars=100)
        submitted = st.form_submit_button("Kiểm tra bước" if practice else "Nộp đáp án")
    if submitted:
        previous_source = state["last_correct"] or question
        try:
            if divisor:
                submitted_source, status, message, error_code = check_division(
                    item["source"], divisor, answer, previous=previous_source if practice else None,
                )
                hint_previous, hint_submitted = previous_source, submitted_source
            else:
                candidate = parse_step(answer)
                previous = parse_step(previous_source)
                status, message = check_step(previous, candidate, item["module"], detect_repeat=practice)
                submitted_source = candidate.source
                hint_previous = str(previous.polynomial.as_expr())
                hint_submitted = str(candidate.polynomial.as_expr())
                error_code = (
                    match_error(item["code"], previous, candidate, item["scale"], item["root"])
                    if practice and status == "incorrect" else ""
                )
            if not practice:
                error_code = ""
            if error_code in ERROR_LABELS:
                message += f" Dạng cần kiểm tra — {ERROR_LABELS[error_code].lower()}."
        except ValueError as error:
            st.session_state.trial_notice = ("warning", str(error))
            transition(
                token, revision, state, item_index=index, action="Lỗi nhập liệu",
                previous=state["last_correct"] or question, feedback=str(error),
            )
        else:
            state["attempts"] += 1
            if status == "repeat":
                state["repeats"] = state.get("repeats", 0) + 1
            repair = ""
            if practice:
                if status == "incorrect" and state["repair_hint"] is None:
                    state["repair_hint"] = 0
                elif status in ("continue", "complete") and state["repair_hint"] is not None:
                    counter = "guided_repairs" if state["repair_hint"] > 0 else "self_repairs"
                    state[counter] += 1
                    repair = "Sau gợi ý" if state["repair_hint"] > 0 else "Trước gợi ý"
                    state["repair_hint"] = None
            if not practice or status == "complete":
                finish_item(state, "Đạt" if status == "complete" else "Chưa đạt")
            else:
                if status == "continue":
                    state["last_correct"] = submitted_source
                state["error"] = error_code
                state["hint"] = 0
                state["shown"] = []
                state["hint_context"] = {
                    "problem": question,
                    "previous": hint_previous,
                    "submitted": hint_submitted,
                    "error": state["error"],
                }
            if practice:
                st.session_state.trial_notice = ("warning" if status in ("incorrect", "repeat") else "success", message)
            transition(
                token, revision, state, item_index=index, action="Nộp biểu thức",
                attempt=state["answers"].get(str(index), {}).get("attempts", state["attempts"]),
                previous=previous_source, submitted=submitted_source, status=status, repair=repair,
                error_code=error_code, feedback=message if practice else "",
            )

    if practice:
        matched = manifest["hints"].get(state["error"])
        if divisor:
            hints = division_hints(item["code"], state["error"], bool(state["last_correct"]))
            hint_kind = "Phép chia"
        elif matched:
            hints, hint_kind = matched, "Mẫu lỗi"
        else:
            hints, hint_kind = item.get("default_hints", ()), "Theo kỹ năng"
        if state["hint"] < len(hints) and st.button("Mở gợi ý tiếp theo"):
            model = manifest["model"] if state["group"] == "AI" else ""
            candidates = hints[state["hint"]]
            context = {"problem": question, **state["hint_context"], "level": state["hint"] + 1}
            selected = choose_hint(candidates, model, context)
            state["shown"].append(candidates[selected["choice"]])
            state["hint_events"].append({**selected, "level": state["hint"] + 1, "hint_kind": hint_kind})
            state["hint"] += 1
            state["max_hint"] = max(state["max_hint"], state["hint"])
            if state["repair_hint"] is not None:
                state["repair_hint"] = max(state["repair_hint"], state["hint"])
            transition(
                token, revision, state, item_index=index, action="Mở gợi ý",
                attempt=state["attempts"], previous=state["last_correct"] or question,
                error_code=state["error"], source=selected["source"], choice=selected["choice"],
                level=state["hint"], feedback=state["shown"][-1],
                hint_kind=hint_kind, hint_options=candidates,
            )
        for level, hint in enumerate(state["shown"], start=1):
            st.info(f"Mức {level} · {hint}")
        if st.button("Bỏ qua bài luyện"):
            finish_item(state, "Bỏ qua")
            transition(token, revision, state, item_index=index, action="Bỏ qua bài luyện")
