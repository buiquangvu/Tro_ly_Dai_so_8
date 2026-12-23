import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from practice.classrooms import (
    archive_class, assignment_results, class_roster, create_class, create_teacher, join_class,
    open_task, publish_assignment, set_membership, student_assignments, teacher_classes,
    teacher_login, transfer_class, update_teacher,
)
from practice.practice_summary import load_summary
from practice.session_log import export_csv, read_events, record_event
from practice.student_accounts import authenticate, create_student


class ClassroomsTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        env = patch.dict(os.environ, {
            "ALGEBRA_PRACTICE_DB": str(Path(folder.name) / "practice.db"),
            "ADMIN_PASSWORD": "admin-testing-only",
        })
        env.start()
        self.addCleanup(env.stop)
        create_student("hs01", "student-password")
        self.student = authenticate("hs01", "student-password")
        create_teacher("gv01", "teacher-password")
        self.teacher = teacher_login("gv01", "teacher-password")

    def test_scoped_progress_and_revocation(self):
        create_student("hs02", "another-student")
        other_student = authenticate("hs02", "another-student")
        create_teacher("gv02", "another-teacher")
        other = teacher_login("gv02", "another-teacher")
        classroom = create_class(self.teacher, "8A")
        assignment = publish_assignment(self.teacher, classroom, "Ôn dấu", ["A16", "A17", "A16"])
        invite = teacher_classes(self.teacher)[0]["join_code"]
        join_class(self.student, invite)
        join_class(self.student, invite)
        self.assertEqual(len(class_roster(self.teacher, classroom)), 1)
        self.assertEqual(student_assignments(other_student, classroom), [])
        with self.assertRaises(PermissionError):
            open_task(other_student, assignment, "A16")
        with self.assertRaises(PermissionError):
            assignment_results(other, classroom, assignment)
        with self.assertRaises(PermissionError):
            publish_assignment(other, classroom, "Thử", ["A16"])
        with self.assertRaises(PermissionError):
            class_roster(other, classroom)

        history_id, revision = self.student[1:]
        run = open_task(self.student, assignment, "A16")
        self.assertEqual(open_task(self.student, assignment, "A16"), run)
        with self.assertRaises(PermissionError):
            record_event(history_id, run, "A16", "problem_started", 0, student_revision=revision)
        event = record_event(history_id, run, "A16", "problem_started", 0,
                             student_revision=revision, assigned_task=(assignment, "A16"))
        record_event(history_id, run, "A16", "submission", 1, status="complete",
                     student_revision=revision, assigned_task=(assignment, "A16"), expected_event_id=event)
        record_event(history_id, "personal", "A17", "submission", 1, status="complete",
                     student_revision=revision)
        results = assignment_results(self.teacher, classroom, assignment)
        self.assertEqual([(row["problem_id"], row["status"]) for row in results],
                         [("A16", "Hoàn thành"), ("A17", "Chưa mở")])
        self.assertNotIn(run, export_csv(history_id, personal_only=True).decode())
        self.assertNotIn(run, {row["run_id"] for row in load_summary(history_id, personal_only=True)})

        set_membership(self.teacher, classroom, "hs01", False)
        with self.assertRaises(ValueError):
            join_class(self.student, invite)
        with self.assertRaises(PermissionError):
            open_task(self.student, assignment, "A16")
        self.assertEqual(assignment_results(self.teacher, classroom, assignment)[0]["status"], "Hoàn thành")
        set_membership(self.teacher, classroom, "hs01", True)
        archive_class(classroom, True)
        with self.assertRaises(PermissionError):
            open_task(self.student, assignment, "A17")
        transfer_class(classroom, "gv02")
        self.assertEqual(teacher_classes(self.teacher), [])
        self.assertTrue(assignment_results(other, classroom, assignment))
        update_teacher("gv02", active=False)
        with self.assertRaises(PermissionError):
            assignment_results(other, classroom, assignment)

    def test_student_solves_assigned_task_and_teacher_exports_in_app(self):
        app_path = Path(__file__).resolve().parents[1] / "app.py"
        teacher = AppTest.from_file(app_path, default_timeout=20).run()

        def fill(app, label, value):
            next(field for field in app.text_input if field.label == label).set_value(value)

        def click(app, label):
            next(button for button in app.button if button.label == label).click().run()
            self.assertFalse(app.exception)

        teacher.sidebar.selectbox(key="workspace_role").set_value("Giáo viên").run()
        fill(teacher, "Tên đăng nhập giáo viên", "gv01")
        fill(teacher, "Mật khẩu tài khoản giáo viên", "teacher-password")
        click(teacher, "Đăng nhập giáo viên")
        fill(teacher, "Tên lớp mới", "8A")
        click(teacher, "Tạo lớp")
        teacher.sidebar.selectbox(key="teacher_class_section").set_value("Giao bài").run()
        next(field for field in teacher.selectbox if field.label == "Kỹ năng giao bài").set_value("A_COLLECT").run()
        fill(teacher, "Tên bài giao", "Ôn dấu")
        teacher.multiselect[0].set_value(["A16"])
        click(teacher, "Giao bài cho lớp")
        invite = teacher_classes(self.teacher)[0]["join_code"]

        def login_student(assigned=True):
            app = AppTest.from_file(app_path, default_timeout=20).run()
            click(app, "Đăng nhập học sinh")
            fill(app, "Tên đăng nhập học sinh", "hs01")
            fill(app, "Mật khẩu học sinh", "student-password")
            click(app, "Đăng nhập")
            if assigned:
                app.sidebar.radio[0].set_value("Bài được giao").run()
            return app

        student = login_student()
        fill(student, "Mã tham gia lớp", invite)
        click(student, "Tham gia lớp")
        click(student, "Mở bài được giao")
        run = student.session_state.run_id
        fill(student, "Nhập một dòng biến đổi", "3x^2+7x+8")
        click(student, "Kiểm tra")
        self.assertTrue(student.warning)
        other_browser = login_student(assigned=False)
        click(other_browser, "Mở bài được giao · A16")
        other_browser.run()
        self.assertEqual(other_browser.session_state.run_id, run)
        fill(other_browser, "Nhập một dòng biến đổi", "3x^2+7x-8")
        click(other_browser, "Kiểm tra")
        self.assertTrue(other_browser.session_state.complete)
        self.assertEqual(sum(e["event_type"] == "problem_started" for e in read_events(self.student[1], run_id=run)), 1)
        other_browser.sidebar.radio[0].set_value("Luyện tập thông thường").run()
        self.assertFalse(other_browser.exception)
        self.assertNotEqual(other_browser.session_state.run_id, run)
        teacher.sidebar.selectbox(key="teacher_class_section").set_value("Lớp của tôi").run()
        click(teacher, "Mở báo cáo bài giao")
        teacher.run()
        self.assertEqual(teacher.sidebar.selectbox(key="teacher_class_section").value, "Tiến độ & giao ôn")
        self.assertEqual(teacher.dataframe[0].value["Tiến độ"].tolist(), ["Hoàn thành"])
        self.assertTrue(teacher.get("download_button"))

    def test_fraction_assignment_resume_report_and_targeted_review(self):
        from practice.class_reviews import class_error_review, publish_review
        from practice.fraction_progress import read_progress

        app_path = Path(__file__).resolve().parents[1] / "app.py"

        def fill(app, label, value):
            next(field for field in app.text_input if field.label == label).set_value(value)

        def click(app, label):
            next(button for button in app.button if button.label == label).click().run()
            self.assertFalse(app.exception)

        teacher = AppTest.from_file(app_path, default_timeout=20).run()
        teacher.sidebar.selectbox(key="workspace_role").set_value("Giáo viên").run()
        fill(teacher, "Tên đăng nhập giáo viên", "gv01")
        fill(teacher, "Mật khẩu tài khoản giáo viên", "teacher-password")
        click(teacher, "Đăng nhập giáo viên")
        fill(teacher, "Tên lớp mới", "8A")
        click(teacher, "Tạo lớp")
        teacher.sidebar.selectbox(key="teacher_class_section").set_value("Giao bài").run()
        next(field for field in teacher.selectbox if field.label == "Kỹ năng giao bài").set_value("fraction.factor").run()
        fill(teacher, "Tên bài giao", "Rút gọn phân thức")
        teacher.multiselect[0].set_value(["P01"])
        click(teacher, "Giao bài cho lớp")
        classroom = teacher_classes(self.teacher)[0]
        class_id, invite = classroom["id"], classroom["join_code"]

        def login_student():
            app = AppTest.from_file(app_path, default_timeout=20).run()
            click(app, "Đăng nhập học sinh")
            fill(app, "Tên đăng nhập học sinh", "hs01")
            fill(app, "Mật khẩu học sinh", "student-password")
            click(app, "Đăng nhập")
            app.sidebar.radio[0].set_value("Bài được giao").run()
            return app

        student = login_student()
        fill(student, "Mã tham gia lớp", invite)
        click(student, "Tham gia lớp")
        assignment_id = student_assignments(self.student, class_id)[0]["id"]
        click(student, "Mở bài được giao")
        fill(student, "Các giá trị x cần loại", "R")
        click(student, "Kiểm tra điều kiện")
        fill(student, "Các giá trị x cần loại", "1")
        click(student, "Kiểm tra điều kiện")
        fill(student, "Tử của bước tiếp theo", "(x+1)(x-2)")
        fill(student, "Mẫu của bước tiếp theo", "x-2")
        click(student, "Kiểm tra bước rút gọn")

        second_browser = login_student()
        click(second_browser, "Mở bài được giao")
        self.assertTrue(any(item.value == "Điều kiện từ mẫu ban đầu" for item in second_browser.caption))
        self.assertTrue(second_browser.warning)
        fill(second_browser, "Tử của bước tiếp theo", "x+1")
        fill(second_browser, "Mẫu của bước tiếp theo", "1")
        click(second_browser, "Kiểm tra bước rút gọn")

        row = assignment_results(self.teacher, class_id, assignment_id)[0]
        self.assertEqual((row["status"], row["domain_errors"], row["simplify_errors"]), ("Hoàn thành", 1, 1))
        self.assertEqual(read_progress(self.student, "P01"), (0, None))
        teacher.sidebar.selectbox(key="teacher_class_section").set_value("Tiến độ & giao ôn").run()
        self.assertTrue(teacher.get("download_button"))

        review = class_error_review(self.teacher, class_id, assignment_id)
        self.assertEqual(set(review), {"fraction_domain", "fraction_restriction"})
        code = review["fraction_domain"]["suggested"]
        review_id = publish_review(self.teacher, class_id, assignment_id, "fraction_domain", ["hs01"], code, 1)
        self.assertTrue(open_task(self.student, review_id, code))
        create_student("hs02", "another-student")
        other = authenticate("hs02", "another-student")
        join_class(other, invite)
        with self.assertRaises(PermissionError):
            open_task(other, review_id, code)
