"""Local drill for parallel fraction submissions, scoped reports and recovery."""

import argparse
import json
import os
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from math import ceil
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from threading import Barrier
from time import perf_counter
from unittest.mock import patch

from algebra.fractions import BY_CODE, COMMON_ERROR_CODES, check_common_denominator, check_domain, fraction_step
from practice.backup import restore, snapshot, verify_database
from practice.classrooms import assignment_results, join_class, open_task, publish_assignment, teacher_classes, teacher_login
from practice.feedback_reviews import feedback_cases, save_feedback_review
from practice.fraction_hints import FIXED, approved_hint, publish_hint, published_hints
from practice.fraction_progress import read_assigned_progress, read_progress, save_progress
from practice.schools import (
    create_school, create_school_class, create_school_teacher, create_year,
    provision_school_admin, school_classes, school_login,
)
from practice.session_log import record_event
from practice.student_accounts import authenticate, create_student
from reports.fraction_hint_comparison import fraction_hint_comparison
from ui.fraction_ui import fresh

PROBLEM = BY_CODE["P20"]
CODE = COMMON_ERROR_CODES["unscaled_numerator"]
HINT = "Tính nhân tử phụ cho từng mẫu, rồi nhân với tử tương ứng."


@dataclass(frozen=True)
class Class:
    admin: tuple
    teacher: tuple
    id: str
    invite: str
    assignment: str


@dataclass(frozen=True)
class Task:
    student: tuple
    classroom: Class
    run: str

    def record(self, state, revision, status, *, event_type="submission", **evidence):
        return record_event(
            self.student[1], self.run, PROBLEM.code, event_type, state["attempts"],
            student_revision=self.student[2], expected_event_id=revision,
            assigned_task=(self.classroom.assignment, PROBLEM.code), fraction_state=state, status=status,
            **evidence,
        )

    def read(self):
        return read_assigned_progress(self.student, self.classroom.assignment, PROBLEM.code, self.run)


def require(condition, description):
    if not condition:
        raise RuntimeError(description)


def create_classes(per_school):
    classes = []
    for school_no in range(2):
        school = create_school(f"Trường mẫu {school_no + 1}")
        name = f"admin-{school_no}"
        provision_school_admin(school, name, "school-admin-demo")
        admin = school_login(name, "school-admin-demo")
        year = create_year(admin, 2026)
        for index in range(per_school):
            name = f"gv-{school_no}-{index}"
            create_school_teacher(admin, name, "teacher-demo-pass")
            teacher = teacher_login(name, "teacher-demo-pass")
            class_id = create_school_class(admin, f"8A{index + 1}", year, name)
            invite = next(row["join_code"] for row in teacher_classes(teacher) if row["id"] == class_id)
            assignment = publish_assignment(teacher, class_id, "Phép trừ phân thức", [PROBLEM.code], 1)
            classes.append(Class(admin, teacher, class_id, invite, assignment))
    return classes


def setup_task(classroom, name):
    create_student(name, "student-demo-pass")
    student = authenticate(name, "student-demo-pass")
    join_class(student, classroom.invite)
    return Task(student, classroom, open_task(student, classroom.assignment, PROBLEM.code))


def work(task, *, stop_after_error=False):
    state = fresh(PROBLEM)
    start = perf_counter()
    require(check_domain(PROBLEM, "-1, 1") == "correct", "Ca mẫu sai điều kiện.")
    state.update(domain=True, attempts=1)
    rev = task.record(state, None, "continue", submitted_step="-1, 1")
    domain = perf_counter() - start

    start = perf_counter()
    result = check_common_denominator(PROBLEM, "x", "x+2", "x^2-1")
    require(result == "unscaled_numerator", "Ca mẫu không sinh đúng lỗi quy đồng.")
    state.update(error=result, attempts=2)
    rev = task.record(state, rev, "incorrect", error_code=CODE, submitted_step="x; x+2; x^2-1")
    error = perf_counter() - start
    if stop_after_error:
        return

    start = perf_counter()
    require(approved_hint(task.student, task.classroom.assignment, PROBLEM.code, CODE) == HINT,
            "Thiếu gợi ý đã duyệt cho lớp.")
    state.update(hints=1, hint_index=1, shown_hint=HINT)
    rev = task.record(state, rev, FIXED, event_type="hint_viewed", hint_level=1, display_text=HINT)
    hint = perf_counter() - start

    start = perf_counter()
    common = ["x(x+1)", "(x+2)(x-1)", "x^2-1"]
    require(check_common_denominator(PROBLEM, *common) == "correct", "Ca mẫu chưa quy đồng đúng.")
    state.update(common=common, error="", attempts=3, hint_index=0)
    rev = task.record(state, rev, "continue")
    repair = perf_counter() - start

    start = perf_counter()
    require(fraction_step(PROBLEM, None, "2", "x^2-1", common=common) == "complete",
            "Ca mẫu chưa hoàn thành phép trừ.")
    state.update(accepted=[["2", "x^2-1"]], attempts=4, status="complete")
    task.record(state, rev, "complete")
    return {"dieu_kien": domain, "quy_dong_sai": error, "luu_goi_y": hint,
            "sua_quy_dong": repair, "hoan_thanh": perf_counter() - start}


def provision_hint(classroom, index):
    seed = setup_task(classroom, f"seed-{index}")
    work(seed, stop_after_error=True)
    scope = classroom.teacher, classroom.id, classroom.assignment
    event = feedback_cases(*scope)[0]["event_id"]
    save_feedback_review(*scope, event, "incomplete", hint=HINT)
    publish_hint(*scope, event, 1)
    save_progress(seed.student, PROBLEM.code, 0, fresh(PROBLEM))
    return seed


def describe(samples):
    ordered = sorted(samples)
    return {
        "so_mau": len(ordered),
        "trung_vi_ms": round(median(ordered) * 1000, 2),
        "p95_ms": round(ordered[ceil(.95 * len(ordered)) - 1] * 1000, 2),
        "lon_nhat_ms": round(ordered[-1] * 1000, 2),
    }


def reports(classes, count):
    comparison = []
    elapsed = []
    for classroom in classes:
        scope = classroom.teacher, classroom.id, classroom.assignment
        start = perf_counter()
        rows = assignment_results(*scope)
        sources = fraction_hint_comparison(*scope)
        feedback = feedback_cases(*scope)
        hints = published_hints(classroom.teacher, classroom.id)
        elapsed.append(perf_counter() - start)
        complete = [row for row in rows if row["status"] == "Hoàn thành"]
        require(len(rows) == count + 1 and len(complete) == count, "Sai số lượt của lớp.")
        require(all(row["common_errors"] == 1 and row["submissions"] == 4 and row["hints"] == 1
                    for row in complete), "Sai phân nhóm bước trong báo cáo lớp.")
        fixed = next(row for row in sources if row["source"] == FIXED)
        require(fixed["episodes"] == fixed["repaired"] == count, "Sai số liệu đối chiếu gợi ý.")
        require(len(feedback) == count * 4 + 2 and hints[CODE]["hint"] == HINT, "Thiếu dữ liệu rà soát.")
        comparison.append((rows, sources, feedback, hints))
    return comparison, elapsed


def check_scope(classes, tasks):
    first, other = classes[0], classes[-1]
    student = tasks[0].student
    forbidden = (
        lambda: assignment_results(first.teacher, other.id, other.assignment),
        lambda: fraction_hint_comparison(first.teacher, other.id, other.assignment),
        lambda: feedback_cases(first.teacher, other.id, other.assignment),
        lambda: published_hints(first.teacher, other.id),
        lambda: open_task(student, other.assignment, PROBLEM.code),
        lambda: approved_hint(student, other.assignment, PROBLEM.code, CODE),
        lambda: read_assigned_progress(student, other.assignment, PROBLEM.code, tasks[-1].run),
    )
    for action in forbidden:
        try:
            action()
        except PermissionError:
            continue
        raise RuntimeError("Truy cập ngoài lớp không bị từ chối.")
    require(other.id not in {row["id"] for row in school_classes(first.admin)},
            "Quản trị trường thấy lớp ngoài trường.")
    return len(forbidden) + 1


def run_drill(per_school, students):
    if not 1 <= per_school <= 4 or not 1 <= students <= 16 or 2 * per_school * students > 64:
        raise ValueError("Chọn 1–4 lớp mỗi trường, 1–16 học sinh mỗi lớp và tổng tối đa 64 lượt đồng thời.")
    with TemporaryDirectory(prefix="lily-fraction-drill-") as directory:
        base = Path(directory)
        live, backup, restored = (base / filename for filename in ("live.db", "backup.db", "restored.db"))
        with patch.dict(os.environ, {"ALGEBRA_PRACTICE_DB": str(live)}):
            classes = create_classes(per_school)
            seed = [provision_hint(classroom, index) for index, classroom in enumerate(classes)]
            tasks = [setup_task(classroom, f"hs-{i}-{j}") for i, classroom in enumerate(classes)
                     for j in range(students)]
            gate = Barrier(len(tasks))

            def submit(task):
                gate.wait(timeout=20)
                return work(task)

            start = perf_counter()
            with ThreadPoolExecutor(max_workers=len(tasks)) as pool:
                timings = list(pool.map(submit, tasks))
            wall = perf_counter() - start
            before, report_times = reports(classes, students)
            scoped = check_scope(classes, tasks)
            assigned_before = [task.read() for task in tasks + seed]
            personal_before = [read_progress(task.student, PROBLEM.code) for task in seed]
            counts = snapshot(live, backup)
            require(restore(backup, restored) == counts == verify_database(restored), "Sai thống kê sau khôi phục.")

        with patch.dict(os.environ, {"ALGEBRA_PRACTICE_DB": str(restored)}):
            after, _ = reports(classes, students)
            require(before == after, "Báo cáo thay đổi sau phục hồi.")
            require(assigned_before == [task.read() for task in tasks + seed], "Tiến độ bài giao thay đổi.")
            require(personal_before == [read_progress(task.student, PROBLEM.code) for task in seed],
                    "Tiến độ cá nhân thay đổi.")
            check_scope(classes, tasks)

    return {
        "truong": 2, "lop": len(classes), "phien_dong_thoi": len(tasks),
        "luot_hoan_thanh": len(tasks), "thao_tac_luu": 5 * len(tasks),
        "thoi_gian_nhom_ms": round(wall * 1000, 2),
        "theo_thao_tac": {key: describe([row[key] for row in timings]) for key in timings[0]},
        "cum_bao_cao_moi_lop": describe(report_times),
        "ca_phan_quyen_moi_co_so_du_lieu": scoped,
        "sao_luu_khoi_phuc": counts,
    }


def main():
    parser = argparse.ArgumentParser(description="Diễn tập nhiều lớp với phân thức và dữ liệu giả lập.")
    parser.add_argument("--classes-per-school", type=int, default=2)
    parser.add_argument("--students-per-class", type=int, default=8)
    args = parser.parse_args()
    print(json.dumps(run_drill(args.classes_per_school, args.students_per_class), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
