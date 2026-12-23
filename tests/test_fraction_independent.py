import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from algebra.fraction_independent import EVENT, PAIRS, grade_independent, grade_pair
from algebra.fractions import BY_CODE
from practice.classrooms import (
    assignment_results, create_class, create_teacher, join_class, open_task, publish_assignment,
    teacher_classes, teacher_login,
)
from practice.session_log import PracticeChangedError, record_event
from practice.student_accounts import authenticate, create_student
from ui.fraction_ui import fresh

APP = Path(__file__).resolve().parents[1] / "app.py"


class IndependentFractionTest(unittest.TestCase):
    def test_pairs_and_separate_grading(self):
        answers = {
            "P01": ("3", "x+3", "1"),
            "P16": ("-2,0", "2x+2", "x(x+2)"),
            "P20": ("-2,2", "x+6", "x^2-4"),
            "P22": ("-1,3", "x+2", "x-3"),
            "P28": ("-2,1,4", "x-1", "x+2"),
            "P51": ("-2,2", "x+1", "1"),
        }
        self.assertTrue(set(answers) <= set(PAIRS))
        for code, answer in answers.items():
            paired = PAIRS[code]
            self.assertNotIn(paired.code, BY_CODE)
            self.assertEqual(paired.skill, BY_CODE[code].skill)
            self.assertEqual(grade_pair(paired, *answer), ("correct", "complete"))
        self.assertEqual(grade_pair(PAIRS["P28"], "-2,1", "x-1", "x+2"),
                         ("missing_divisor_domain", "complete"))
        self.assertEqual(grade_pair(PAIRS["P51"], "-2,2", "x(x+1)", "x"),
                         ("correct", "expression_new_exclusion"))

    def test_six_new_pairs_and_components(self):
        cases = {
            "P36": ((None, "invalid"), (None, "complete")),
            "P69": (("-2,2", "20(x-2)", "3x(x+2)", "12(x+2)^2(x-2)"), ("correct", "complete")),
            "P77": (("-3,3",), ("correct", None)),
            "P78": (("-3", "equal_different"), ("correct", "complete")),
            "P79": (("-3,3", "KXĐ"), ("correct", "complete")),
            "P81": (("-4,2", "1", "x+4"), ("correct", "complete")),
        }
        self.assertEqual(len(PAIRS), 22)
        for code, (answer, expected) in cases.items():
            with self.subTest(code=code):
                self.assertEqual(PAIRS[code].skill, BY_CODE[code].skill)
                self.assertEqual(grade_independent(PAIRS[code], *answer), expected)
        self.assertEqual(grade_independent(PAIRS["P69"], "-2,2", "5", "x", "12(x^2-4)"),
                         ("correct", "missing_power"))
        self.assertEqual(grade_independent(PAIRS["P79"], "-3,3", "1"), ("correct", "undefined_value"))

    def test_assigned_pair_is_available_once_and_reports_partial_credit(self):
        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ, {
            "ALGEBRA_PRACTICE_DB": str(Path(directory) / "practice.db"),
        }):
            create_teacher("gv-doc", "teacher-password")
            teacher = teacher_login("gv-doc", "teacher-password")
            classroom = create_class(teacher, "8A")
            assignment = publish_assignment(teacher, classroom, "Luyện chia", ["P28"])
            create_student("hs-doc", "student-password")
            student = authenticate("hs-doc", "student-password")
            join_class(student, teacher_classes(teacher)[0]["join_code"])
            run = open_task(student, assignment, "P28")
            state = fresh(BY_CODE["P28"])
            event_args = dict(student_revision=student[2], assigned_task=(assignment, "P28"), fraction_state=state)
            with self.assertRaises(PracticeChangedError):
                record_event(student[1], run, "P28", EVENT, 0, **event_args)
            state.update(status="complete", domain=True, reciprocal=["x-3", "x+1"], accepted=[["x-3", "x-2"]])
            revision = record_event(student[1], run, "P28", "submission", 1, status="complete", **event_args)
            app = AppTest.from_file(APP, default_timeout=20).run()

            def click(label, fields=None):
                for name, value in (fields or {}).items():
                    next(field for field in app.text_input if field.label == name).set_value(value)
                next(button for button in app.button if button.label == label).click().run()
                self.assertFalse(app.exception)

            click("Đăng nhập học sinh")
            click("Đăng nhập", {"Tên đăng nhập học sinh": "hs-doc", "Mật khẩu học sinh": "student-password"})
            app.sidebar.radio[0].set_value("Bài được giao").run()
            click("Mở bài được giao")
            self.assertFalse(any(button.label == "Mở gợi ý phân thức" for button in app.button))
            click("Nộp bài độc lập", {"Các giá trị x cần loại": "-2,1", "Tử của kết quả cuối": "x-1", "Mẫu của kết quả cuối": ""})
            self.assertTrue(any(button.label == "Nộp bài độc lập" for button in app.button))
            click("Nộp bài độc lập", {"Các giá trị x cần loại": "-2,1", "Tử của kết quả cuối": "x-1", "Mẫu của kết quả cuối": "x+2"})
            app.run()
            self.assertFalse(any(button.label == "Nộp bài độc lập" for button in app.button))
            row = assignment_results(teacher, classroom, assignment)[0]
            self.assertEqual((row["status"], row["submissions"]), ("Hoàn thành", 1))
            self.assertEqual((row["independent_domain"], row["independent_result"]), ("Chưa đạt", "Đạt"))
            with self.assertRaises(PracticeChangedError):
                record_event(student[1], run, "P28", EVENT, 1, expected_event_id=revision, **event_args)

    def test_domain_only_report_has_no_result_grade(self):
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, {
            "ALGEBRA_PRACTICE_DB": str(Path(folder) / "test.sqlite3"),
        }):
            create_teacher("gv-dk", "teacher-password")
            teacher = teacher_login("gv-dk", "teacher-password")
            classroom = create_class(teacher, "8B")
            assignment = publish_assignment(teacher, classroom, "Điều kiện xác định", ["P77"])
            create_student("hs-dk", "student-password")
            student = authenticate("hs-dk", "student-password")
            join_class(student, teacher_classes(teacher)[0]["join_code"])
            run = open_task(student, assignment, "P77")
            kwargs = {"student_revision": student[2], "assigned_task": (assignment, "P77")}
            state = {"status": "complete"}
            revision = record_event(student[1], run, "P77", "submission", 1,
                                    status="complete", fraction_state=state, **kwargs)
            state["independent"] = {"domain": "correct", "result": None}
            record_event(student[1], run, "P77", EVENT, 1, status="domain_pass",
                         expected_event_id=revision, fraction_state=state, **kwargs)
            row = assignment_results(teacher, classroom, assignment)[0]
            self.assertEqual((row["independent_domain"], row["independent_result"]), ("Đạt", "Không áp dụng"))
