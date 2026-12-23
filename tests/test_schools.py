import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from practice.classrooms import (
    assignment_results, class_assignments, copy_assignment, create_class, create_teacher,
    join_class, open_task, publish_assignment, student_assignments, student_classes,
    teacher_classes, teacher_login, transfer_class,
)
from practice.practice_summary import load_summary
from practice.schools import (
    attach_existing_teacher, attach_legacy_class, create_school, create_school_class, create_school_teacher,
    create_year, move_student, provision_school_admin, school_classes, school_login, school_update_teacher,
    school_admin_context, school_year_overview, set_school_admin_active, update_school_class,
)
from practice.session_log import record_event
from practice.student_accounts import authenticate, create_student


class SchoolsTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        env = patch.dict(os.environ, {
            "ALGEBRA_PRACTICE_DB": str(Path(folder.name) / "practice.db"),
            "ADMIN_PASSWORD": "system-admin-demo",
        })
        env.start()
        self.addCleanup(env.stop)

    def provision(self, suffix):
        school = create_school(f"Trường {suffix}")
        provision_school_admin(school, f"admin-{suffix}", "school-password")
        admin = school_login(f"admin-{suffix}", "school-password")
        year = create_year(admin, 2026)
        create_school_teacher(admin, f"gv-{suffix}", "teacher-password")
        teacher = teacher_login(f"gv-{suffix}", "teacher-password")
        return school, admin, year, teacher

    def test_scope_and_copy_with_term(self):
        school_a, admin_a, year_a, teacher_a = self.provision("a")
        _, admin_b, year_b, teacher_b = self.provision("b")
        source = create_school_class(admin_a, "8A", year_a, teacher_a[0])
        target = create_class(teacher_a, "8B", year_a)
        foreign = create_class(teacher_b, "8C", year_b)
        with self.assertRaises(ValueError):
            create_class(teacher_a, "Sai năm", year_b)
        with self.assertRaises(PermissionError):
            update_school_class(admin_b, source, archived=True)
        with self.assertRaises(PermissionError):
            school_update_teacher(admin_b, teacher_a[0], active=False)
        with self.assertRaises(ValueError):
            transfer_class(source, teacher_b[0])
        self.assertEqual([row["id"] for row in school_classes(admin_b)], [foreign])
        with self.assertRaises(ValueError):
            publish_assignment(teacher_a, source, "Thiếu học kỳ", ["A16"])
        assigned = publish_assignment(teacher_a, source, "Đa thức", ["A16", "A17"], 1)
        with self.assertRaises(PermissionError):
            copy_assignment(teacher_a, assigned, foreign, "Bản sao", 2)
        copied = copy_assignment(teacher_a, assigned, target, "Bản sao", 2)
        self.assertEqual(class_assignments(teacher_a, target, 1), [])
        self.assertEqual(class_assignments(teacher_a, target, 2)[0]["id"], copied)
        with self.assertRaises(PermissionError):
            assignment_results(teacher_b, source, assigned)
        create_student("hs01", "student-password")
        student = authenticate("hs01", "student-password")
        invite = next(row["join_code"] for row in teacher_classes(teacher_a) if row["id"] == target)
        join_class(student, invite)
        self.assertEqual([row["problem_id"] for row in student_assignments(student, target)], ["A16", "A17"])
        self.assertTrue(all(row["status"] == "Chưa mở" for row in assignment_results(teacher_a, target, copied)))
        set_school_admin_active(school_a, admin_a[0], False)
        self.assertIsNone(school_admin_context(admin_a))
        self.assertIsNone(school_login(admin_a[0], "school-password"))
        set_school_admin_active(school_a, admin_a[0], True)
        self.assertTrue(school_login(admin_a[0], "school-password"))

    def test_existing_class_and_student_transfer_keep_history(self):
        create_teacher("legacy-gv", "teacher-password")
        teacher = teacher_login("legacy-gv", "teacher-password")
        old_class = create_class(teacher, "Lớp cũ")
        old_task = publish_assignment(teacher, old_class, "Cũ", ["A16"])
        school, admin, year, _ = self.provision("a")
        attach_existing_teacher(school, teacher[0])
        with self.assertRaises(ValueError):
            school_update_teacher(admin, teacher[0], active=False)
        attach_legacy_class(admin, old_class, year)
        target_year = create_year(admin, 2027)
        new_class = create_school_class(admin, "Lớp mới", target_year, teacher[0])
        _, _, year_b, teacher_b = self.provision("b")
        foreign = create_class(teacher_b, "Lớp khác trường", year_b)

        create_student("hs01", "student-password")
        student = authenticate("hs01", "student-password")
        invite = next(row["join_code"] for row in teacher_classes(teacher) if row["id"] == old_class)
        join_class(student, invite)
        run = open_task(student, old_task, "A16")
        event_id = record_event(student[1], run, "A16", "problem_started", 0,
                                student_revision=student[2], assigned_task=(old_task, "A16"))
        record_event(student[1], run, "A16", "submission", 1, status="complete",
                     student_revision=student[2], assigned_task=(old_task, "A16"), expected_event_id=event_id)
        record_event(student[1], "self-study", "A17", "submission", 1, status="complete",
                     student_revision=student[2])
        with self.assertRaises(PermissionError):
            move_student(admin, "hs01", old_class, foreign)
        move_student(admin, "hs01", old_class, new_class)
        self.assertEqual([row["id"] for row in student_classes(student)], [new_class])
        self.assertEqual(student_classes(student)[0]["start_year"], 2027)
        self.assertEqual(assignment_results(teacher, old_class, old_task)[0]["status"], "Hoàn thành")
        self.assertEqual(load_summary(student[1], personal_only=True)[0]["run_id"], "self-study")
        with self.assertRaises(PermissionError):
            open_task(student, old_task, "A16")

    def test_school_admin_ui_creates_year(self):
        school = create_school("Trường kiểm thử")
        provision_school_admin(school, "admin-school", "school-password")
        app = AppTest.from_file(Path(__file__).resolve().parents[1] / "app.py", default_timeout=20).run()
        app.sidebar.selectbox(key="workspace_role").set_value("Quản trị trường").run()
        app.text_input[0].set_value("admin-school")
        app.text_input[1].set_value("school-password")
        next(item for item in app.button if item.label == "Đăng nhập quản trị trường").click().run()
        next(item for item in app.radio if item.label == "Quản lý trường").set_value("Năm học và lớp").run()
        app.number_input[0].set_value(2027)
        next(item for item in app.button if item.label == "Tạo năm học").click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.selectbox[0].options, ["2027–2028"])

    def test_year_overview_respects_school_and_year(self):
        _, admin, year, teacher = self.provision("one")
        _, foreign_admin, foreign_year, _ = self.provision("two")
        classroom = create_school_class(admin, "8A", year, teacher[0])
        create_school_class(foreign_admin, "8B", foreign_year, "gv-two")
        create_student("hs-one", "student-password")
        student = authenticate("hs-one", "student-password")
        join_class(student, teacher_classes(teacher)[0]["join_code"])
        publish_assignment(teacher, classroom, "Ôn tập", ["A16"], term=1)
        self.assertEqual(school_year_overview(admin, year), [{
            "name": "8A", "teacher": "gv-one", "archived": 0, "member_count": 1, "assignment_count": 1,
        }])
        self.assertEqual(school_year_overview(admin, foreign_year), [])
