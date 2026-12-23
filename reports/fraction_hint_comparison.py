"""Descriptive comparison of fraction hint use and subsequent checks."""

from collections import defaultdict

from algebra.fractions import BY_CODE
from practice.class_reviews import assignment_events, require_assignment, review_tag
from practice.classrooms import classroom_db, require_class
from practice.fraction_hints import AI, FALLBACK, FIXED

LABELS = {
    "source": "Nguồn gợi ý",
    "episodes": "Lượt mở gợi ý sau lỗi",
    "checked": "Đã kiểm tra lại",
    "repaired": "Đúng ngay lần kiểm tra kế",
    "review_checked": "Đã kiểm tra ở bài ôn",
    "review_completed": "Đã hoàn thành bài ôn",
    "review_repeated": "Gặp lại nhóm lỗi ở bài ôn",
}
SOURCES = (FIXED, AI, FALLBACK)


def hint_episodes(events):
    pending = {}
    episodes = []
    for event in events:
        if event["problem_id"] not in BY_CODE:
            continue
        run = event["run_id"]
        if event["event_type"] == "submission":
            episode = pending.pop(run, None)
            if episode and episode["source"]:
                episode["checked"] = True
                episode["repaired"] = event["status"] in ("continue", "complete")
            if event["status"] == "incorrect" and event["error_code"]:
                pending[run] = {
                    "attempt": event["attempt_no"], "history_id": event["history_id"],
                    "tag": review_tag(event["error_code"]), "source": None,
                    "checked": False, "repaired": False,
                }
        elif event["event_type"] == "hint_viewed":
            episode = pending.get(run)
            if (episode and not episode["source"] and episode["attempt"] == event["attempt_no"]
                    and event["hint_level"] == 1 and event["status"] in SOURCES):
                episode.update(source=event["status"], hint_id=event["event_id"])
                episodes.append(episode)
    return episodes


def fraction_hint_comparison(teacher, class_id, assignment_id):
    with classroom_db() as db:
        require_class(db, teacher, class_id)
        require_assignment(db, class_id, assignment_id)
        episodes = hint_episodes(assignment_events(db, assignment_id))
        if not episodes:
            return []
        latest = defaultdict(list)
        for episode in episodes:
            latest[episode["history_id"], episode["tag"]].append(episode)

        counts = {source: dict.fromkeys(list(LABELS)[1:], 0) for source in SOURCES}
        for episode in episodes:
            row = counts[episode["source"]]
            row["episodes"] += 1
            row["checked"] += episode["checked"]
            row["repaired"] += episode["repaired"]

        reviews = db.execute(
            """SELECT v.assignment_id, v.tag FROM class_reviews v JOIN assignments a ON a.id = v.assignment_id
               WHERE v.source_id = ? AND a.class_id = ?""", (assignment_id, class_id),
        ).fetchall()
        for review in reviews:
            by_student = defaultdict(list)
            for event in assignment_events(db, review["assignment_id"]):
                by_student[event["history_id"]].append(event)
            for student, events in by_student.items():
                checks = [event for event in events if event["event_type"] == "submission"]
                if not checks:
                    continue
                prior = next((item for item in reversed(latest[student, review["tag"]])
                              if item["hint_id"] < events[0]["event_id"]), None)
                if not prior:
                    continue
                row = counts[prior["source"]]
                row["review_checked"] += 1
                row["review_completed"] += any(event["event_type"] == "completed" for event in events)
                row["review_repeated"] += any(
                    event["status"] == "incorrect" and review_tag(event["error_code"]) == review["tag"]
                    for event in checks
                )
        return [dict(source=source, **counts[source]) for source in SOURCES]
