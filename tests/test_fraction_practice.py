import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from algebra.fraction_practice import DIFFICULTY, next_fraction
from algebra.fractions import BY_CODE
from algebra.recommendations import LEVELS
from practice.class_reviews import class_error_review, class_review_results, publish_review
from practice.classrooms import create_class, create_teacher, join_class, open_task, publish_assignment, teacher_classes, teacher_login
from practice.session_log import record_event
from practice.student_accounts import authenticate, create_student

APP = Path(__file__).resolve().parents[1] / "app.py"


class FractionPracticeTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        env = patch.dict(os.environ, {"ALGEBRA_PRACTICE_DB": str(Path(directory.name) / "practice.db")})
        env.start()
        self.addCleanup(env.stop)

    def test_levels_and_specific_error_examples(self):
        self.assertEqual(set(DIFFICULTY), set(BY_CODE))
        self.assertEqual(set(DIFFICULTY.values()), set(LEVELS))
        self.assertEqual(next_fraction(BY_CODE["P46"], "", "F_FOUND_UNDEFINED").code, "P62")
        self.assertEqual(next_fraction(BY_CODE["P42"], "", "F_FOUND_EQUAL_DOMAIN").code, "P63")
        self.assertEqual(next_fraction(BY_CODE["P28"], "", "F_DOMAIN_DIVISOR_ZERO").code, "P31")

    def test_ui_empty_filter_and_immediate_repair_followup(self):
        app = AppTest.from_file(APP, default_timeout=20).run()
        app.radio(key="module_choice").set_value("P").run()
        app.selectbox(key="fraction_group").set_value("domain").run()
        app.selectbox(key="fraction_level").set_value("Thử thách").run()
        self.assertFalse(app.exception)
        self.assertTrue(any("chưa có bài" in item.value for item in app.info))
        app.selectbox(key="fraction_group").set_value("mixed").run()
        self.assertEqual([item.split(" · ")[0] for item in app.selectbox(key="fraction_code").options], ["P51", "P53"])

        app.selectbox(key="fraction_group").set_value("divide").run()
        app.selectbox(key="fraction_level").set_value("Nâng cao").run()
        app.selectbox(key="fraction_code").set_value("P28").run()
        for answer in ("2, 3", "-1, 2, 3"):
            next(field for field in app.text_input if field.label == "Các giá trị x cần loại").set_value(answer)
            next(button for button in app.button if button.label == "Kiểm tra điều kiện").click().run()
            self.assertFalse(app.exception)
        self.assertTrue(any("lỗi vừa sửa" in item.value for item in app.caption))
        next(button for button in app.button if button.label == "Luyện bài tương tự · P31").click().run()
        self.assertEqual(app.selectbox(key="fraction_code").value, "P31")
        self.assertEqual(app.selectbox(key="fraction_level").value, "Nâng cao")

    def test_teacher_distinguishes_same_code_from_group(self):
        create_teacher("gv-muc", "teacher-password")
        teacher = teacher_login("gv-muc", "teacher-password")
        classroom = create_class(teacher, "8A")
        source = publish_assignment(teacher, classroom, "Phân thức tại điểm bị loại", ["P46"])
        create_student("hs-muc", "student-password")
        student = authenticate("hs-muc", "student-password")
        join_class(student, teacher_classes(teacher)[0]["join_code"])

        def record(assignment, problem, errors):
            run = open_task(student, assignment, problem)
            event_id = None
            for attempt, error in enumerate(errors, 1):
                event_id = record_event(
                    student[1], run, problem, "submission", attempt, status="incorrect",
                    error_code=error, student_revision=student[2], assigned_task=(assignment, problem),
                    expected_event_id=event_id, fraction_state={},
                )

        record(source, "P46", ["F_FOUND_UNDEFINED"])
        group = class_error_review(teacher, classroom, source)["fraction_evaluate"]
        self.assertEqual(group["suggested"], "P62")
        review = publish_review(teacher, classroom, source, "fraction_evaluate", [student[0]], "P62", 1)
        row = class_review_results(teacher, classroom, review)["rows"][0]
        self.assertIsNone(row["same_code_errors"])
        record(review, "P62", ["F_FOUND_SUBSTITUTION", "F_FOUND_UNDEFINED", "F_FOUND_UNDEFINED"])
        row = class_review_results(teacher, classroom, review)["rows"][0]
        self.assertEqual((row["repeated"], row["same_code_errors"]), ("Có", 2))
