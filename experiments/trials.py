"""Chế độ thử nghiệm theo bộ đề cố định và mã tham gia ẩn danh."""

from experiments import CLASS_ACCESS_ENGINE_REVISION, LEGACY_ENGINE_REVISION, REORGANIZED_ENGINE_REVISION

import hashlib
import json
import secrets
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

from guidance.ai_hints import hint_catalog
from guidance.challenge_hints import CHALLENGE_GUIDANCE, challenge_hints
from guidance.contextual_hints import contextual_hints
from guidance.general_hints import GENERAL_HINTS
from guidance.identity_hints import CUBIC_EXPANSION, cubic_expansion_hints, identity_hints
from algebra.polynomial_division import division_expression
from algebra.recommendations import LEVELS, difficulty
from algebra.step_checker import parse_step
from algebra.problems import DIVISORS, INDEPENDENT_PROBLEMS, IDENTITY_SKILLS, MODULE_NAMES, PAIR_METADATA, PROBLEMS, SKILL_NAMES, problem_module
from practice.session_log import connect
from practice.audit import record_audit
from practice.classrooms import classroom_db, require_class
from experiments.trial_access import eligible_history, ensure_trial_access, participant_allowed, round_class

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


# Order matches the files included in the Mốc 36.1 engine fingerprint.
ENGINE_FILES = (
    "algebra/step_checker.py",
    "guidance/hints.py",
    "algebra/problems.py",
    "experiments/trial.py",
    "experiments/trials.py",
    "guidance/ai_hints.py",
    "algebra/polynomial_division.py",
    "guidance/challenge_hints.py",
    "algebra/bank_moc30.py",
    "algebra/recommendations.py",
    "guidance/general_hints.py",
    "guidance/contextual_hints.py",
    "guidance/identity_hints.py",
)
PROJECT_ROOT = Path(__file__).resolve().parents[1]


def engine_revision():
    digest = hashlib.sha256()
    for name in ENGINE_FILES:
        source = (PROJECT_ROOT / name).read_bytes()
        digest.update(source.replace(b"\r\n", b"\n"))
    revision = digest.hexdigest()
    return LEGACY_ENGINE_REVISION if revision == REORGANIZED_ENGINE_REVISION else revision


def engine_matches(manifest):
    current = engine_revision()
    return manifest["engine"] == current or (
        current == CLASS_ACCESS_ENGINE_REVISION and manifest["engine"] == LEGACY_ENGINE_REVISION
    )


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


def publish_round(title, manifest, *, teacher=None, class_id=None):
    if manifest["engine"] != engine_revision():
        raise ValueError("Phiên bản đã thay đổi. Hãy xem trước bộ đề mới.")
    code = secrets.token_hex(5).upper()
    if (teacher is None) != (class_id is None):
        raise PermissionError("Chọn lớp phụ trách để mở đợt thử nghiệm.")
    with classroom_db(write=True) as db:
        setup_scoped_trials(db)
        if teacher is not None:
            require_class(db, teacher, class_id, editable=True)
        db.execute("INSERT INTO trial_rounds VALUES (?, ?, ?)", (code, title, json.dumps(manifest)))
        if teacher is not None:
            db.execute("INSERT INTO trial_classes VALUES (?, ?)", (code, class_id))
            record_audit(db, "Mở đợt thử nghiệm lớp", code, role="Giáo viên", actor=teacher[0], scope=class_id)
    return code


def list_rounds():
    with closing(connect()) as db:
        db.executescript(SCHEMA)
        return [
            (code, title, json.loads(manifest))
            for code, title, manifest in db.execute("SELECT code, title, manifest FROM trial_rounds ORDER BY rowid DESC")
        ]


def setup_scoped_trials(db):
    # Execute separately so schema setup does not commit an active transaction.
    for statement in SCHEMA.split(";"):
        if statement.strip():
            db.execute(statement)
    ensure_trial_access(db)


def class_rounds(teacher, class_id):
    with classroom_db() as db:
        require_class(db, teacher, class_id)
        setup_scoped_trials(db)
        return [
            (row["code"], row["title"], json.loads(row["manifest"]))
            for row in db.execute(
                """SELECT r.* FROM trial_rounds r JOIN trial_classes t ON r.code = t.round_code
                   WHERE t.class_id = ? ORDER BY r.rowid DESC""", (class_id,),
            )
        ]


def trial_class_names():
    with classroom_db() as db:
        setup_scoped_trials(db)
        return dict(db.execute(
            """SELECT t.round_code, c.name FROM trial_classes t JOIN classrooms c ON c.id = t.class_id"""
        ).fetchall())


def join_round(code, identity=None):
    code = code.strip().upper()
    token = secrets.token_hex(12)
    state = {"index": 0, "answers": {}, "attempts": 0, "hint": 0, "max_hint": 0,
             "error": "", "last_correct": None, "repair_hint": None, "repeats": 0,
             "self_repairs": 0, "guided_repairs": 0, "shown": [], "hint_events": [],
             "group": "Cố định", "hint_context": {}}
    with classroom_db(write=True) as db:
        setup_scoped_trials(db)
        row = db.execute("SELECT manifest FROM trial_rounds WHERE code = ?", (code,)).fetchone()
        if not row or not engine_matches(json.loads(row[0])):
            return None
        class_id = round_class(db, code)
        if class_id is not None:
            history = eligible_history(db, identity, class_id)
            if not history:
                return None
            existing = db.execute(
                "SELECT token FROM trial_class_participants WHERE round_code = ? AND history_id = ?",
                (code, history),
            ).fetchone()
            if existing:
                return existing["token"]
        if json.loads(row[0]).get("model"):
            count = db.execute(
                "SELECT COUNT(*) FROM trial_participants WHERE round_code = ?", (code,)
            ).fetchone()[0]
            if count % 2:
                state["group"] = "AI"
        db.execute(
            "INSERT INTO trial_participants VALUES (?, ?, 0, ?)", (token, code, json.dumps(state))
        )
        if class_id is not None:
            db.execute("INSERT INTO trial_class_participants VALUES (?, ?, ?)", (token, code, history))
    return token


def load_participant(token, identity=None):
    with classroom_db() as db:
        setup_scoped_trials(db)
        row = db.execute(
            "SELECT revision, state, title, manifest, round_code FROM trial_participants "
            "JOIN trial_rounds ON code = round_code WHERE token = ?", (token,),
        ).fetchone()
        if row is None or not participant_allowed(db, token, row["round_code"], identity):
            return None
    revision, state, title, manifest, _ = row
    return revision, json.loads(state), title, json.loads(manifest)


def save_progress(token, revision, state, evidence=None, *, identity=None):
    with classroom_db(write=True) as db:
        setup_scoped_trials(db)
        row = db.execute("SELECT round_code FROM trial_participants WHERE token = ?", (token,)).fetchone()
        if row is None or not participant_allowed(db, token, row["round_code"], identity):
            return False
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
