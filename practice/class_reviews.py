"""Diagnosis and targeted follow-up based on events from assigned practice."""

from collections import defaultdict

from algebra.fractions import BY_CODE as FRACTION_CODES, FractionOperation
from practice.audit import record_audit
from practice.classroom_schema import SCHEDULE_PHASE
from practice.classrooms import classroom_db, insert_assignment, require_class
from practice.followup import ERROR_TAGS, EXERCISE_TAGS, closest_practice
from algebra.fraction_practice import targeted_fraction
from practice.review import REVIEW_NAMES
from practice.session_log import ERROR_SCHEMA
from reports.followup_summary import CHECK_LABELS

FRACTION_REVIEW_NAMES = {
    "fraction_expression": "Biến đổi biểu thức phân thức nhiều phép tính",
    "fraction_recognize": "Nhận biết phân thức, tử thức và mẫu thức",
    "fraction_equality": "So sánh hai phân thức và điều kiện xác định",
    "fraction_evaluate": "Thay số và tính giá trị phân thức",
    "fraction_domain": "Điều kiện xác định của phân thức",
    "fraction_value": "Giá trị phân thức khi rút gọn",
    "fraction_restriction": "Mẫu mới làm mất giá trị hợp lệ",
    "fraction_common": "Quy đồng hai phân thức",
    "fraction_combine": "Cộng hoặc trừ hai phân thức cùng mẫu",
    "fraction_divisor": "Điều kiện xác định của phép chia",
    "fraction_reciprocal": "Đổi phép chia thành phép nhân với nghịch đảo",
    "fraction_product": "Nhân phân thức và rút gọn tích",
    "fraction_subtraction_sign": "Dấu của tử thứ hai khi trừ",
}
ALL_REVIEW_NAMES = {**REVIEW_NAMES, **FRACTION_REVIEW_NAMES}
FRACTION_REASONS = {
    "fraction_expression": "Ôn từng phép biến đổi và giữ điều kiện xác định của biểu thức ban đầu.",
    "fraction_recognize": "Ôn nhận biết mẫu khác đa thức 0 và cách viết đa thức với mẫu 1.",
    "fraction_equality": "Ôn tính tích chéo và so sánh điều kiện của từng mẫu ban đầu.",
    "fraction_evaluate": "Ôn thay số vào tử và mẫu, kiểm tra mẫu trước khi tính thương.",
    "fraction_domain": "Ôn cách tìm các giá trị làm mẫu hoặc số chia ban đầu bằng 0.",
    "fraction_value": "Ôn khử nhân tử chung và đối chiếu tích chéo.",
    "fraction_restriction": "Ôn đối chiếu nghiệm của mẫu mới với điều kiện ban đầu.",
    "fraction_common": "Ôn chọn mẫu chung và nhân cả tử lẫn mẫu với nhân tử phụ.",
    "fraction_combine": "Ôn cách giữ mẫu chung và thực hiện phép tính trên hai tử.",
    "fraction_divisor": "Ôn điều kiện hai mẫu khác 0 và số chia khác 0.",
    "fraction_reciprocal": "Ôn đổi chỗ tử và mẫu của phân thức đứng sau dấu chia.",
    "fraction_product": "Ôn cách nhân tử với tử, mẫu với mẫu rồi rút gọn.",
    "fraction_subtraction_sign": "Ôn đổi dấu từng hạng tử của tử thứ hai.",
}
PILOT_TAGS = ("minus_group", "conjugate_signs", *FRACTION_REVIEW_NAMES)


FOUNDATION_REVIEW_SKILLS = {
    "fraction_recognize": "recognize", "fraction_equality": "equality", "fraction_evaluate": "evaluate",
}
FOUNDATION_REVIEW_CODES = {
    "F_FOUND_RECOGNITION": "fraction_recognize", "F_FOUND_PARTS": "fraction_recognize",
    "F_FOUND_CROSS_PRODUCTS": "fraction_equality", "F_FOUND_EQUAL_VALUE": "fraction_equality",
    "F_FOUND_EQUAL_DOMAIN": "fraction_equality", "F_FOUND_SUBSTITUTION": "fraction_evaluate",
    "F_FOUND_UNDEFINED": "fraction_evaluate", "F_FOUND_VALUE": "fraction_evaluate",
}


def review_tag(error_code):
    if (error_code or "").startswith("F_EXPR_"):
        return "fraction_expression"
    if error_code in FOUNDATION_REVIEW_CODES:
        return FOUNDATION_REVIEW_CODES[error_code]
    if error_code == "F_DOMAIN_DIVISOR_ZERO" or (error_code or "").startswith("F_DOMAIN_DIVISION_"):
        return "fraction_divisor"
    if error_code in ("F_COMBINE_RECIPROCAL", "F_COMBINE_INVERTED_FIRST", "F_COMBINE_RECIPROCAL_EXCLUSION"):
        return "fraction_reciprocal"
    if error_code == "F_COMBINE_SUBTRACTION_SIGN":
        return "fraction_subtraction_sign"
    if (error_code or "").startswith("F_COMMON_"):
        return "fraction_common"
    if (error_code or "").startswith("F_COMBINE_PRODUCT_"):
        return "fraction_product"
    if (error_code or "").startswith("F_COMBINE_"):
        return "fraction_combine"
    if error_code == "F_STEP_NEW_EXCLUSION":
        return "fraction_restriction"
    if error_code in ("F_STEP_VALUE", "F_STEP_ZERO_DENOMINATOR", "F_STEP_CANCEL_TERMS"):
        return "fraction_value"
    if ((error_code or "").startswith("F_DOMAIN_EXPR_")
            or error_code in ("F_DOMAIN_MISSING", "F_DOMAIN_EXTRA", "F_DOMAIN_MIXED")):
        return "fraction_domain"
    return ERROR_TAGS.get(error_code)

REVIEW_RESULT_LABELS = {
    "username": "Học sinh", "progress": "Tiến độ", "first": "Lần kiểm tra đầu",
    "before_hint": "Lần đầu đúng trước gợi ý", "repeated": "Gặp lại lỗi đang ôn",
}
EVIDENCE_LABELS = {
    "username": "Học sinh", "problem_id": "Mã bài", "attempt_no": "Lần kiểm tra",
    "previous_step": "Bước đúng gần nhất", "submitted_step": "Dòng đã nộp",
    "error_code": "Mã lỗi",
}


def require_assignment(db, class_id, assignment_id):
    row = db.execute(
        f"""SELECT a.id, t.term, {SCHEDULE_PHASE} AS phase FROM assignments a LEFT JOIN assignment_terms t ON t.assignment_id = a.id
           LEFT JOIN assignment_schedule q ON q.assignment_id = a.id
           WHERE a.id = ? AND a.class_id = ? AND COALESCE(q.draft, 0) = 0""", (assignment_id, class_id),
    ).fetchone()
    if not row:
        raise PermissionError("Bài giao không thuộc lớp này.")
    return row


def assignment_events(db, assignment_id):
    db.execute(ERROR_SCHEMA)
    return db.execute(
        """SELECT e.*, x.error_code, r.history_id, s.username
           FROM class_runs r JOIN student_accounts s USING(history_id)
           JOIN events e ON e.run_id = r.run_id AND e.session_id = r.history_id AND e.problem_id = r.problem_id
           LEFT JOIN event_errors x USING(event_id)
           WHERE r.assignment_id = ? ORDER BY e.event_id""", (assignment_id,),
    ).fetchall()


def review_options(db, class_id, assignment_id, events):
    active = {row["history_id"] for row in db.execute(
        """SELECT m.history_id FROM class_members m JOIN student_accounts s USING(history_id)
           WHERE m.class_id = ? AND m.active = 1 AND s.active = 1""", (class_id,),
    )}
    already = {(row["tag"], row["history_id"]) for row in db.execute(
        """SELECT v.tag, p.history_id FROM class_reviews v
           JOIN class_review_recipients p USING(assignment_id) WHERE v.source_id = ?""", (assignment_id,),
    )}
    original_codes = {row["problem_id"] for row in db.execute(
        "SELECT problem_id FROM assignment_problems WHERE assignment_id = ?", (assignment_id,),
    )}

    students = {tag: {} for tag in PILOT_TAGS}
    evidence = defaultdict(list)
    pending = defaultdict(set)
    for event in events:
        if event["event_type"] != "submission":
            continue
        run_id, status = event["run_id"], event["status"]
        tag = review_tag(event["error_code"])
        if status == "incorrect" and tag in students:
            key = event["history_id"]
            profile = students[tag].setdefault(key, {
                "username": event["username"], "codes": set(), "open_runs": set(),
                "eligible": key in active and (tag, key) not in already,
                "already": (tag, key) in already,
            })
            profile["codes"].add(event["problem_id"])
            profile["open_runs"].add(run_id)
            pending[run_id].add((tag, key))
            evidence[tag].append({field: event[field] for field in EVIDENCE_LABELS})
        elif status in ("continue", "complete"):
            for tag, key in pending.pop(run_id, ()):
                students[tag][key]["open_runs"].discard(run_id)

    views = {}
    for tag, profiles in students.items():
        if not profiles:
            continue
        source = evidence[tag][-1]["problem_id"]
        if tag in FRACTION_REVIEW_NAMES:
            candidates = sorted(FRACTION_CODES.keys() - original_codes)
            if tag in FOUNDATION_REVIEW_SKILLS:
                candidates = [code for code in candidates if FRACTION_CODES[code].skill == FOUNDATION_REVIEW_SKILLS[tag]]
            if tag == "fraction_expression":
                candidates = [code for code in candidates if FRACTION_CODES[code].skill in ("mixed", "quick")]
            if tag == "fraction_common":
                candidates = [code for code in candidates if isinstance(FRACTION_CODES[code], FractionOperation)
                              and FRACTION_CODES[code].needs_common]
            if tag in ("fraction_divisor", "fraction_reciprocal"):
                candidates = [code for code in candidates if FRACTION_CODES[code].skill == "divide"]
            if tag == "fraction_product":
                candidates = [code for code in candidates if FRACTION_CODES[code].skill in ("multiply", "divide")]
            if tag == "fraction_combine":
                candidates = [code for code in candidates if FRACTION_CODES[code].skill in ("add", "subtract")]
            if tag == "fraction_subtraction_sign":
                candidates = [code for code in candidates if FRACTION_CODES[code].skill == "subtract"]
            suggested = targeted_fraction(FRACTION_CODES[source], evidence[tag][-1]["error_code"], candidates)
        else:
            candidates = sorted(EXERCISE_TAGS[tag] - original_codes)
            suggested = closest_practice([], source, candidates)
        views[tag] = {
            "students": sorted(profiles.values(), key=lambda row: row["username"]),
            "evidence": evidence[tag], "candidates": candidates, "suggested": suggested,
        }
    return views


def class_error_review(teacher, class_id, assignment_id):
    with classroom_db() as db:
        require_class(db, teacher, class_id)
        require_assignment(db, class_id, assignment_id)
        return review_options(db, class_id, assignment_id, assignment_events(db, assignment_id))


def publish_review(teacher, class_id, source_id, tag, usernames, code, term, *, schedule=None):
    with classroom_db(write=True) as db:
        require_class(db, teacher, class_id, editable=True)
        require_assignment(db, class_id, source_id)
        options = review_options(db, class_id, source_id, assignment_events(db, source_id))
        view = options.get(tag)
        if not view or code not in view["candidates"]:
            raise ValueError("Chọn một bài ôn khác đề gốc và có nhãn phù hợp.")
        allowed = {row["username"] for row in view["students"] if row["eligible"]}
        selected = set(usernames)
        if not selected or not selected <= allowed:
            raise ValueError("Danh sách học sinh đã thay đổi hoặc đã nhận bài ôn. Hãy tải lại báo cáo.")
        review_id = insert_assignment(db, class_id, f"Ôn lỗi · {ALL_REVIEW_NAMES[tag]}", [code], term, schedule=schedule)
        db.execute("INSERT INTO class_reviews VALUES (?, ?, ?)", (review_id, source_id, tag))
        db.executemany(
            """INSERT INTO class_review_recipients
               SELECT ?, history_id FROM student_accounts WHERE username = ?""",
            [(review_id, name) for name in sorted(selected)],
        )
        record_audit(db, "Giao bài ôn theo nhóm", review_id, role="Giáo viên", actor=teacher[0], scope=class_id)
        return review_id


def class_review_results(teacher, class_id, assignment_id):
    with classroom_db() as db:
        require_class(db, teacher, class_id)
        assignment = require_assignment(db, class_id, assignment_id)
        review = db.execute(
            "SELECT v.tag, v.source_id, a.title FROM class_reviews v JOIN assignments a ON a.id = v.source_id WHERE v.assignment_id = ?",
            (assignment_id,),
        ).fetchone()
        if not review:
            return None

        recipients = db.execute(
            """SELECT p.history_id, s.username, r.run_id FROM class_review_recipients p
               JOIN student_accounts s USING(history_id)
               LEFT JOIN class_runs r ON r.assignment_id = p.assignment_id AND r.history_id = p.history_id
               WHERE p.assignment_id = ? ORDER BY s.username""", (assignment_id,),
        ).fetchall()
        by_student = defaultdict(list)
        for event in assignment_events(db, assignment_id):
            by_student[event["history_id"]].append(event)

        baseline_codes = defaultdict(set)
        if review["tag"] in FRACTION_REVIEW_NAMES:
            for event in assignment_events(db, review["source_id"]):
                if event["event_type"] == "submission" and event["status"] == "incorrect":
                    if review_tag(event["error_code"]) == review["tag"]:
                        baseline_codes[event["history_id"]].add(event["error_code"])

        results = []
        for recipient in recipients:
            events = by_student[recipient["history_id"]]
            first = next((event for event in events if event["event_type"] == "submission"), None)
            first_hint = next((event for event in events if event["event_type"] == "hint_viewed"), None)
            correct = first and first["status"] in ("continue", "complete")
            repeated = any(
                event["event_type"] == "submission" and event["status"] == "incorrect"
                and review_tag(event["error_code"]) == review["tag"]
                for event in events
            )
            results.append({
                "username": recipient["username"],
                "progress": "Hoàn thành" if any(event["event_type"] == "completed" for event in events)
                else assignment["phase"] if assignment["phase"] in ("Quá hạn", "Sắp mở")
                else "Đang làm" if recipient["run_id"] else "Chưa mở",
                "first": CHECK_LABELS[first["status"]] if first else "Chưa kiểm tra",
                "before_hint": ("Có" if correct and (not first_hint or first["event_id"] < first_hint["event_id"])
                                else "Không") if first else "Chưa kiểm tra",
                "repeated": "Có" if repeated else "Chưa ghi nhận" if first else "Chưa kiểm tra",
                "same_code_errors": sum(
                    event["event_type"] == "submission" and event["status"] == "incorrect"
                    and event["error_code"] in baseline_codes[recipient["history_id"]] for event in events
                ) if first else None,
            })
        return {"tag": review["tag"], "source": review["title"], "rows": results}
