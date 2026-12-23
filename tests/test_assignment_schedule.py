import os
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from practice.classrooms import (
    AssignmentSchedule, assignment_drafts, assignment_results, class_assignments, classroom_db,
    create_class, create_teacher, join_class, open_task, publish_assignment,
    student_assignments, teacher_classes, teacher_login, update_assignment_draft,
)
from practice.session_log import read_events, record_event
from practice.student_accounts import authenticate, create_student
from ui.assignment_schedule_ui import local_time, parse_schedule


class AssignmentScheduleTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        env = patch.dict(os.environ, {"ALGEBRA_PRACTICE_DB": str(Path(directory.name) / "practice.db")})
        env.start()
        self.addCleanup(env.stop)
        create_teacher("gv01", "teacher-password")
        self.teacher = teacher_login("gv01", "teacher-password")
        self.class_id = create_class(self.teacher, "8A")
        create_student("hs01", "student-password")
        self.student = authenticate("hs01", "student-password")
        join_class(self.student, teacher_classes(self.teacher)[0]["join_code"])
        self.now = datetime.now(timezone.utc)

    def test_draft_visibility_atomic_edit_and_publish(self):
        draft = publish_assignment(self.teacher, self.class_id, "Nháp", ["A16"],
                                   schedule=AssignmentSchedule(required=False), draft=True)
        self.assertEqual(class_assignments(self.teacher, self.class_id), [])
        self.assertEqual(student_assignments(self.student, self.class_id), [])
        with self.assertRaises(PermissionError):
            open_task(self.student, draft, "A16")
        with self.assertRaises(ValueError):
            update_assignment_draft(self.teacher, self.class_id, draft, "Sai lịch", ["A17"], None,
                                    AssignmentSchedule(opens_at=self.now, due_at=self.now), publish=True)
        self.assertEqual(assignment_drafts(self.teacher, self.class_id)[0]["codes"], ["A16"])
        update_assignment_draft(self.teacher, self.class_id, draft, "Đã sửa", ["A17"], 2,
                                AssignmentSchedule(required=False), publish=True)
        self.assertFalse(assignment_drafts(self.teacher, self.class_id))
        visible, = student_assignments(self.student, self.class_id)
        self.assertEqual((visible["id"], visible["title"], visible["problem_id"], visible["required"]),
                         (draft, "Đã sửa", "A17", 0))
        with self.assertRaises(ValueError):
            update_assignment_draft(self.teacher, self.class_id, draft, "Ghi đè", ["A16"], None,
                                    AssignmentSchedule(), publish=True)

    def test_window_enforced_at_open_and_at_subsequent_event(self):
        later = publish_assignment(self.teacher, self.class_id, "Mở sau", ["A16"],
                                   schedule=AssignmentSchedule(opens_at=self.now + timedelta(days=1)))
        active = publish_assignment(self.teacher, self.class_id, "Đang mở", ["A16", "A17"],
                                    schedule=AssignmentSchedule(due_at=self.now + timedelta(days=1)))
        self.assertEqual(assignment_results(self.teacher, self.class_id, later)[0]["status"], "Sắp mở")
        with self.assertRaises(PermissionError):
            open_task(self.student, later, "A16")

        run_id = open_task(self.student, active, "A16")
        common = {"student_revision": self.student[2], "assigned_task": (active, "A16")}
        first = record_event(self.student[1], run_id, "A16", "problem_started", 0, **common)
        record_event(self.student[1], run_id, "A16", "submission", 1, status="complete",
                     expected_event_id=first, **common)
        pending = open_task(self.student, active, "A17")
        other = {"student_revision": self.student[2], "assigned_task": (active, "A17")}
        stamp = record_event(self.student[1], pending, "A17", "problem_started", 0, **other)
        with classroom_db(write=True) as db:
            db.execute("UPDATE assignment_schedule SET due_at = ? WHERE assignment_id = ?",
                       ((self.now - timedelta(minutes=10)).isoformat(), active))
        with self.assertRaises(PermissionError):
            record_event(self.student[1], pending, "A17", "submission", 1, status="complete",
                         expected_event_id=stamp, **other)
        self.assertEqual(len(read_events(self.student[1], run_id=pending)), 1)
        statuses = {row["problem_id"]: row["status"] for row in assignment_results(self.teacher, self.class_id, active)}
        self.assertEqual(statuses, {"A16": "Hoàn thành", "A17": "Quá hạn"})

    def test_vietnam_time_conversion(self):
        schedule = parse_schedule((True, "24/12/2026 07:30", "24/12/2026 20:00"))
        _, opens, due = schedule.storage()
        self.assertEqual(opens, "2026-12-24T00:30:00+00:00")
        self.assertEqual(local_time(due), "24/12/2026 20:00")
        with self.assertRaises(ValueError):
            parse_schedule((True, "31/02/2026 07:30", ""))

    def test_teacher_ui_saves_then_publishes_draft(self):
        app = AppTest.from_file(Path(__file__).resolve().parents[1] / "app.py", default_timeout=20).run()
        app.sidebar.selectbox(key="workspace_role").set_value("Giáo viên").run()
        app.text_input[0].set_value("gv01")
        app.text_input[1].set_value("teacher-password")
        next(item for item in app.button if item.label == "Đăng nhập giáo viên").click().run()
        app.sidebar.selectbox(key="teacher_class_section").set_value("Giao bài").run()
        next(item for item in app.selectbox if item.label == "Kỹ năng giao bài").set_value("A_COLLECT").run()
        next(item for item in app.text_input if item.label == "Tên bài giao").set_value("Bài về nhà")
        next(item for item in app.multiselect if item.label == "Bài trong ngân hàng").set_value(["A16"])
        next(item for item in app.button if item.label == "Lưu bản nháp").click().run()
        self.assertFalse(app.exception)
        self.assertEqual(student_assignments(self.student, self.class_id), [])
        next(item for item in app.button if item.label == "Xuất bản bài giao").click().run()
        self.assertFalse(app.exception)
        self.assertEqual(student_assignments(self.student, self.class_id)[0]["title"], "Bài về nhà")
        app.sidebar.selectbox(key="teacher_class_section").set_value("Tiến độ & giao ôn").run()
        next(item for item in app.selectbox if item.label == "Lọc tiến độ báo cáo").set_value("Chưa làm").run()
        self.assertEqual(app.dataframe[0].value["Tiến độ"].tolist(), ["Chưa làm"])
