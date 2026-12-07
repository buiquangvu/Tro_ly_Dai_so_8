"""Chế độ thử nghiệm theo bộ đề cố định và mã tham gia ẩn danh."""

import hashlib
import json
import secrets
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

from ai_hints import hint_catalog
from challenge_hints import CHALLENGE_GUIDANCE, challenge_hints
from contextual_hints import contextual_hints
from general_hints import GENERAL_HINTS
from identity_hints import CUBIC_EXPANSION, cubic_expansion_hints, identity_hints
from polynomial_division import division_expression
from recommendations import LEVELS, difficulty
from step_checker import parse_step
from problems import DIVISORS, INDEPENDENT_PROBLEMS, IDENTITY_SKILLS, MODULE_NAMES, PAIR_METADATA, PROBLEMS, SKILL_NAMES, problem_module
from session_log import connect

SCHEMA = """
CREATE TABLE IF NOT EXISTS trial_rounds (
    code TEXT PRIMARY KEY, title TEXT NOT NULL, manifest TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS trial_participants (
    token TEXT PRIMARY KEY, round_code TEXT NOT NULL,
    revision INTEGER NOT NULL, state TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS trial_events (
    token TEXT NOT NULL, revision INTEGER NOT NULL,
    timestamp_utc TEXT NOT NULL, evidence TEXT NOT NULL,
    PRIMARY KEY (token, revision)
);
"""
PHASES = {"pre": "Trước luyện tập", "practice": "Luyện tập", "post": "Sau luyện tập"}
REPORT_LABELS = {
    "participant": "Mã ẩn danh", "module": "Mô đun", "skill_code": "Mã kỹ năng",
    "skill": "Kỹ năng", "group": "Nhóm gợi ý",
    "assessment_level": "Mức đề trước–sau", "practice_level": "Mức đề luyện",
    "ai": "Lượt AI chọn", "fixed": "Lượt cố định", "fallback": "Lượt dự phòng", "hint_choices": "Nhật ký mã gợi ý",
    "pre_id": "Mã đề trước", "pre": "Kết quả trước",
    "practice_id": "Mã đề luyện", "practice": "Kết quả luyện",
    "practice_attempts": "Lượt nộp hợp lệ khi luyện", "practice_repeats": "Bước lặp khi luyện", "hint": "Mức gợi ý cao nhất",
    "self_repairs": "Số lần tự sửa trước gợi ý", "guided_repairs": "Số lần sửa sau gợi ý",
    "post_id": "Mã đề sau", "post": "Kết quả sau",
}


def engine_revision():
    digest = hashlib.sha256()
    for name in ("step_checker.py", "hints.py", "problems.py", "trial.py", "trials.py", "ai_hints.py", "polynomial_division.py", "challenge_hints.py", "bank_moc30.py", "recommendations.py", "general_hints.py", "contextual_hints.py", "identity_hints.py"):
        digest.update(Path(__file__).with_name(name).read_bytes())
    return digest.hexdigest()


def default_trial_hints(code, source, skill, module):
    if skill in IDENTITY_SKILLS:
        return identity_hints(skill, "incorrect")
    if code in CHALLENGE_GUIDANCE:
        return challenge_hints(code)
    step = parse_step(source)
    if skill in CUBIC_EXPANSION:
        return cubic_expansion_hints(skill, "incorrect", step.structure)
    _, hints = contextual_hints(code, step, "incorrect")
    return hints or GENERAL_HINTS.get(skill, GENERAL_HINTS[module])


def prepare_round(title, selected_skills, model="", *, assessment_level=None, practice_level=None):
    title = title.strip()
    skills = list(dict.fromkeys(selected_skills))
    if not 1 <= len(title) <= 80 or not skills or any(key not in SKILL_NAMES for key in skills):
        raise ValueError("Nhập tên đợt và chọn ít nhất một kỹ năng.")
    if any(level is not None and level not in LEVELS for level in (assessment_level, practice_level)):
        raise ValueError("Chọn mức độ hợp lệ.")

    selections = {}
    for skill in skills:
        available = [p for p in PROBLEMS if PAIR_METADATA[p[0]].skill == skill]
        before = next((p for p in available if assessment_level is None or difficulty(p[0]) == assessment_level), None)
        training = next((
            p for p in available if p != before
            and (practice_level is None or difficulty(p[0]) == practice_level)
        ), None)
        if before is None or training is None:
            name = f"{MODULE_NAMES[problem_module(available[0][0])]} · {SKILL_NAMES[skill]}"
            raise ValueError(f"{name} chưa có đủ đề riêng ở các mức đã chọn. Hãy đổi mức đề luyện hoặc mức đề trước–sau.")
        selections[skill] = {"pre": before, "practice": training}

    manifest = {"engine": engine_revision(), "hints": hint_catalog(), "model": model, "items": []}
    for phase in PHASES:
        for skill in skills:
            selection = selections[skill]
            if phase == "post":
                code, source = INDEPENDENT_PROBLEMS[selection["pre"][0]]
                scale, root = None, None
            else:
                code, source, scale, root = selection[phase]
            module = problem_module(code)
            item = {
                "phase": phase, "skill": skill, "skill_name": SKILL_NAMES[skill],
                "code": code, "source": source, "module": module, "level": difficulty(code),
                "scale": scale, "root": root, "divisor": DIVISORS.get(code),
            }
            if phase == "practice" and not item["divisor"]:
                item["default_hints"] = default_trial_hints(code, source, skill, module)
            manifest["items"].append(item)
    return title, manifest


def create_round(title, selected_skills, model=""):
    return publish_round(*prepare_round(title, selected_skills, model))


def publish_round(title, manifest):
    if manifest["engine"] != engine_revision():
        raise ValueError("Phiên bản đã thay đổi. Hãy xem trước bộ đề mới.")
    code = secrets.token_hex(5).upper()
    with closing(connect()) as db, db:
        db.executescript(SCHEMA)
        db.execute("INSERT INTO trial_rounds VALUES (?, ?, ?)", (code, title, json.dumps(manifest)))
    return code


def list_rounds():
    with closing(connect()) as db:
        db.executescript(SCHEMA)
        return [
            (code, title, json.loads(manifest))
            for code, title, manifest in db.execute("SELECT code, title, manifest FROM trial_rounds ORDER BY rowid DESC")
        ]


def join_round(code):
    code = code.strip().upper()
    token = secrets.token_hex(12)
    state = {"index": 0, "answers": {}, "attempts": 0, "hint": 0, "max_hint": 0,
             "error": "", "last_correct": None, "repair_hint": None, "repeats": 0,
             "self_repairs": 0, "guided_repairs": 0, "shown": [], "hint_events": [],
             "group": "Cố định", "hint_context": {}}
    with closing(connect()) as db, db:
        db.executescript(SCHEMA)
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT manifest FROM trial_rounds WHERE code = ?", (code,)).fetchone()
        if not row or json.loads(row[0])["engine"] != engine_revision():
            return None
        if json.loads(row[0]).get("model"):
            count = db.execute(
                "SELECT COUNT(*) FROM trial_participants WHERE round_code = ?", (code,)
            ).fetchone()[0]
            if count % 2:
                state["group"] = "AI"
        db.execute(
            "INSERT INTO trial_participants VALUES (?, ?, 0, ?)", (token, code, json.dumps(state))
        )
    return token


def load_participant(token):
    with closing(connect()) as db:
        db.executescript(SCHEMA)
        row = db.execute(
            "SELECT revision, state, title, manifest FROM trial_participants "
            "JOIN trial_rounds ON code = round_code WHERE token = ?", (token,),
        ).fetchone()
    if row is None:
        return None
    revision, state, title, manifest = row
    return revision, json.loads(state), title, json.loads(manifest)


def save_progress(token, revision, state, evidence=None):
    with closing(connect()) as db, db:
        db.executescript(SCHEMA)
        event = db.execute(
            "UPDATE trial_participants SET state = ?, revision = revision + 1 "
            "WHERE token = ? AND revision = ?", (json.dumps(state), token, revision),
        )
        saved = event.rowcount == 1
        if saved and evidence is not None:
            db.execute(
                "INSERT INTO trial_events VALUES (?, ?, ?, ?)",
                (token, revision + 1, datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
                 json.dumps(evidence)),
            )
        return saved


def participant_states(round_code):
    with closing(connect()) as db:
        db.executescript(SCHEMA)
        results = db.execute(
            "SELECT token, state FROM trial_participants WHERE round_code = ? ORDER BY rowid",
            (round_code,),
        ).fetchall()
    return [(token, json.loads(payload)) for token, payload in results]


def participant_id(token):
    return hashlib.sha256(token.encode()).hexdigest()[:12]


def trial_rows(round_code, manifest, *, participants=None):
    if participants is None:
        participants = participant_states(round_code)
    rows = []
    items_by_skill = {}
    for index, item in enumerate(manifest["items"]):
        items_by_skill.setdefault(item["skill"], []).append((index, item))
    for token, state in participants:
        for skill, items in items_by_skill.items():
            row = {"participant": participant_id(token),
                   "skill_code": skill, "skill": items[0][1]["skill_name"],
                   "module": MODULE_NAMES[items[0][1]["module"]],
                   "group": state.get("group", "Cố định")}
            for index, item in items:
                phase = item["phase"]
                answer = state["answers"].get(str(index), {})
                row[phase + "_id"] = item["code"]
                row[phase] = answer.get("result", "Chưa nộp")
                if phase == "pre":
                    row["assessment_level"] = item.get("level", difficulty(item["code"]))
                if phase == "practice":
                    row["practice_level"] = item.get("level", difficulty(item["code"]))
                    ongoing = state["index"] == index and not answer
                    row["practice_attempts"] = state["attempts"] if ongoing else answer.get("attempts", 0)
                    row["practice_repeats"] = state.get("repeats", 0) if ongoing else answer.get("repeats", 0)
                    row["hint"] = state["max_hint"] if ongoing else answer.get("max_hint", 0)
                    for key in ("self_repairs", "guided_repairs"):
                        row[key] = state[key] if ongoing else answer.get(key, 0)
                    hint_events = state.get("hint_events", []) if ongoing else answer.get("hint_events", [])
                    row["hint_choices"] = "; ".join(
                        f'{event["level"]}:{event["choice"]} ({event["source"]})'
                        for event in hint_events
                    )
                    for key, source in (("ai", "AI"), ("fixed", "Cố định"), ("fallback", "Dự phòng")):
                        row[key] = sum(event["source"] == source for event in hint_events)
                    if ongoing and state["attempts"]:
                        row["practice"] = "Đang luyện"
            rows.append(row)
    return rows

def trial_event_rows(round_code, manifest):
    with closing(connect()) as db:
        db.executescript(SCHEMA)
        results = db.execute(
            "SELECT e.token, e.revision, e.timestamp_utc, e.evidence, p.state "
            "FROM trial_events e JOIN trial_participants p ON e.token = p.token "
            "WHERE p.round_code = ? ORDER BY p.rowid, e.revision",
            (round_code,),
        ).fetchall()
    rows = []
    for token, revision, time, payload, serialized_state in results:
        evidence = json.loads(payload)
        item = manifest["items"][evidence["item_index"]]
        rows.append({
            **evidence,
            "participant": participant_id(token),
            "group": json.loads(serialized_state).get("group", "Cố định"),
            "sequence": revision,
            "timestamp": time,
            "phase": PHASES[item["phase"]],
            "skill": item["skill_name"], "skill_code": item["skill"],
            "module": MODULE_NAMES[item["module"]],
            "difficulty": item.get("level", difficulty(item["code"])),
            "problem_id": item["code"],
            "problem": division_expression(item["source"], item.get("divisor")),
        })
    return rows
