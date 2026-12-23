"""Optional transfer stage between trial practice and the final assessment."""

import streamlit as st

from algebra.polynomial_division import FORMAT_HELP, check_division, division_expression, division_hints
from algebra.problems import DIVISORS, INDEPENDENT_PROBLEMS, PAIR_METADATA, PROBLEMS
from algebra.recommendations import difficulty
from algebra.step_checker import check_step, parse_step
from experiments.fraction_trials import fraction_trace, show_fraction_trial
from experiments.trial import finish_item, show_trial, transition
from experiments.trials import (
    PHASES, default_trial_hints, engine_matches, load_participant, prepare_round, trial_event_rows,
)
from guidance.ai_hints import choose_hint
from guidance.hints import match_error

TRANSFER = "transfer"
TRANSFER_LABEL = "Bài tương tự"
TRANSFER_PROTOCOL = 1
PHASE_LABELS = {**PHASES, TRANSFER: TRANSFER_LABEL}


def item_signature(item):
    divisor = item.get("divisor")
    return (
        parse_step(item["source"]).polynomial,
        parse_step(divisor).polynomial if divisor else None,
    )


def prepare_transfer_round(title, skills, model="", **levels):
    title, manifest = prepare_round(title, skills, model, **levels)
    manifest["transfer_protocol"] = TRANSFER_PROTOCOL
    practice_items = [item for item in manifest["items"] if item["phase"] == "practice"]
    transfer_items = []
    for practice in practice_items:
        skill, level = practice["skill"], practice["level"]
        used = {
            item_signature(item) for item in manifest["items"] if item["skill"] == skill
        }
        candidates = [
            (code, source, scale, root) for code, source, scale, root in PROBLEMS
            if PAIR_METADATA[code].skill == skill and difficulty(code) == level
        ]
        paired_code, paired_source = INDEPENDENT_PROBLEMS[practice["code"]]
        candidates.append((paired_code, paired_source, None, None))
        for code, source, scale, root in candidates:
            item = {**practice, "phase": TRANSFER, "code": code, "source": source,
                    "scale": scale, "root": root, "divisor": DIVISORS.get(code)}
            if item_signature(item) in used:
                continue
            if not item["divisor"]:
                item["default_hints"] = default_trial_hints(code, source, skill, item["module"])
            transfer_items.append(item)
            break
        else:
            raise ValueError(f'{practice["skill_name"]} chưa có đề tương tự riêng ở mức {level}.')
    first_post = next(index for index, item in enumerate(manifest["items"]) if item["phase"] == "post")
    manifest["items"][first_post:first_post] = transfer_items
    return title, manifest


def trial_trace(round_code, manifest):
    if "fraction_protocol" in manifest:
        return fraction_trace(round_code, manifest)
    if "transfer_protocol" not in manifest:
        return trial_event_rows(round_code, manifest)
    # The legacy reader can format the shared trace columns. Render the new
    # phase label from the original plan after adapting its input copy.
    compatible = {**manifest, "items": [
        {**item, "phase": "post"} if item["phase"] == TRANSFER else item
        for item in manifest["items"]
    ]}
    rows = trial_event_rows(round_code, compatible)
    for event in rows:
        event["phase"] = PHASE_LABELS[manifest["items"][event["item_index"]]["phase"]]
    return rows


def show_trial_with_transfer():
    token = st.session_state.get("trial_token")
    participant = load_participant(token, st.session_state.get("student_identity")) if token else None
    if participant:
        revision, state, title, manifest = participant
        if "fraction_protocol" in manifest:
            show_fraction_trial(token, revision, state, title, manifest)
            return
        if manifest.get("transfer_protocol") not in (None, TRANSFER_PROTOCOL):
            st.error("Đợt này cần phiên bản ứng dụng đã tạo kế hoạch thử nghiệm.")
            return
        index = state["index"]
        if (engine_matches(manifest) and index < len(manifest["items"])
                and manifest["items"][index]["phase"] == TRANSFER):
            show_transfer_item(token, revision, state, title, manifest)
            return
    show_trial()


def evaluate_step(item, answer, previous_source):
    divisor = item.get("divisor")
    if divisor:
        return check_division(item["source"], divisor, answer, previous=previous_source)
    previous, candidate = parse_step(previous_source), parse_step(answer)
    status, message = check_step(previous, candidate, item["module"])
    code = match_error(item["code"], previous, candidate, item["scale"], item["root"]) if status == "incorrect" else ""
    return candidate.source, status, message, code


def show_transfer_item(token, revision, state, title, manifest):
    if st.sidebar.button("Rời màn hình thử nghiệm"):
        st.session_state.pop("trial_token", None)
        st.session_state.pop("trial_notice", None)
        st.rerun()
    index = state["index"]
    item = manifest["items"][index]
    divisor = item.get("divisor")
    question = division_expression(item["source"], divisor)
    st.subheader(title)
    st.caption("Giữ mã này để tiếp tục nếu đóng trang.")
    st.code(token, language=None)
    st.write(f'{TRANSFER_LABEL} · {item["skill_name"]} · Bài {index + 1}/{len(manifest["items"])}')
    st.caption("Hãy tự nộp bước đầu. Gợi ý mở sau lần kiểm tra hợp lệ đầu tiên.")
    st.write(
        "Tìm thương và số dư." if divisor else
        "Khai triển và thu gọn đa thức." if item["module"] == "A" else "Phân tích hoàn toàn thành nhân tử."
    )
    st.latex(question.replace("*", r"\cdot "))
    if divisor:
        st.caption(FORMAT_HELP)
    if notice := st.session_state.pop("trial_notice", None):
        level, text = notice
        (st.warning if level == "warning" else st.success)(text)
    previous = state["last_correct"] or question
    if state["last_correct"]:
        st.caption("Bước đúng gần nhất")
        st.code(previous, language=None)

    with st.form(f"trial_transfer_{token}_{index}", clear_on_submit=True):
        answer = st.text_input("Dòng biến đổi", max_chars=100)
        submitted = st.form_submit_button("Kiểm tra bước")
    if submitted:
        try:
            source, status, message, error = evaluate_step(item, answer, previous)
        except ValueError as exc:
            st.session_state.trial_notice = ("warning", str(exc))
            transition(token, revision, state, item_index=index, action="Lỗi nhập liệu",
                       previous=previous, feedback=str(exc))
        else:
            state["attempts"] += 1
            attempt = state["attempts"]
            repair = ""
            if status == "repeat":
                state["repeats"] += 1
            if status == "incorrect" and state["repair_hint"] is None:
                state["repair_hint"] = 0
            elif status in ("continue", "complete") and state["repair_hint"] is not None:
                guided = state["repair_hint"] > 0
                state["guided_repairs" if guided else "self_repairs"] += 1
                repair = "Sau gợi ý" if guided else "Trước gợi ý"
                state["repair_hint"] = None
            if status == "complete":
                finish_item(state, "Đạt")
            else:
                if status == "continue":
                    state["last_correct"] = source
                state.update(error=error, hint=0, shown=[],
                             hint_context={"previous": previous, "submitted": source, "error": error})
            st.session_state.trial_notice = ("success" if status in ("continue", "complete") else "warning", message)
            transition(token, revision, state, item_index=index, action="Nộp biểu thức", attempt=attempt,
                       previous=previous, submitted=source, status=status, repair=repair,
                       error_code=error, feedback=message)

    if state["attempts"]:
        matched = manifest["hints"].get(state["error"])
        if divisor:
            hints = division_hints(item["code"], state["error"], bool(state["last_correct"]))
            kind = "Phép chia"
        elif matched:
            hints, kind = matched, "Mẫu lỗi"
        else:
            hints, kind = item.get("default_hints", ()), "Theo kỹ năng"
        if state["hint"] < len(hints) and st.button("Mở gợi ý tiếp theo"):
            model = manifest["model"] if state["group"] == "AI" else ""
            candidates = hints[state["hint"]]
            level = state["hint"] + 1
            selected = choose_hint(candidates, model, {"problem": question, **state["hint_context"], "level": level})
            state["shown"].append(candidates[selected["choice"]])
            state["hint_events"].append({**selected, "level": level, "hint_kind": kind})
            state.update(hint=level, max_hint=max(state["max_hint"], level))
            if state["repair_hint"] is not None:
                state["repair_hint"] = max(state["repair_hint"], level)
            transition(token, revision, state, item_index=index, action="Mở gợi ý",
                       attempt=state["attempts"], previous=previous, error_code=state["error"],
                       source=selected["source"], choice=selected["choice"], level=level,
                       feedback=state["shown"][-1], hint_kind=kind, hint_options=candidates)
    for level, hint in enumerate(state["shown"], start=1):
        st.info(f"Mức {level} · {hint}")
    if st.button("Bỏ qua bài tương tự"):
        finish_item(state, "Bỏ qua")
        transition(token, revision, state, item_index=index, action="Bỏ qua bài tương tự")
