import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from algebra import fraction_foundations as foundations
from algebra.fractions import BY_CODE, PROBLEMS, FractionFoundation, check_domain
from algebra.step_checker import parse_step
from practice.class_reviews import class_error_review
from practice.classrooms import (
    assignment_results, create_class, create_teacher, join_class, publish_assignment, teacher_classes, teacher_login,
)
from practice.student_accounts import authenticate, create_student

APP = Path(__file__).resolve().parents[1] / "app.py"


class FoundationTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        env = patch.dict(os.environ, {"ALGEBRA_PRACTICE_DB": str(Path(directory.name) / "practice.db")})
        env.start()
        self.addCleanup(env.stop)

    def test_foundation_bank_domain_products_and_exact_value(self):
        problems = [problem for problem in PROBLEMS if problem.code <= "P63" and isinstance(problem, FractionFoundation)]
        self.assertEqual([problem.code for problem in problems], [f"P{number}" for number in (*range(34, 50), 62, 63)])
        for problem in problems:
            with self.subTest(code=problem.code):
                if problem.skill == "recognize":
                    expected = "invalid" if problem.code == "P36" else "fraction"
                    self.assertEqual(foundations.recognize(problem, expected), "correct")
                    if expected == "fraction":
                        self.assertEqual(foundations.check_parts(problem, problem.numerator, problem.denominator), "correct")
                    continue
                denominators = [problem.denominator]
                if problem.comparison:
                    denominators.append(problem.comparison[1])
                roots = {root for text in denominators for root in parse_step(text).polynomial.real_roots()}
                self.assertEqual(roots, set(problem.excluded))
                self.assertEqual(check_domain(problem, ", ".join(map(str, sorted(roots))) or "R"), "correct")
        self.assertEqual(foundations.check_products(BY_CODE["P42"], "x^2-1", "(x+1)(x-1)"), "correct")
        self.assertEqual(foundations.check_conclusion(BY_CODE["P42"], "equal_same"), "equal_domain")
        self.assertEqual(foundations.check_conclusion(BY_CODE["P42"], "equal_different"), "correct")
        self.assertEqual(foundations.check_conclusion(BY_CODE["P43"], "equal_same"), "correct")
        self.assertEqual(foundations.check_conclusion(BY_CODE["P44"], "equal_different"), "equal_value")
        self.assertEqual(foundations.check_conclusion(BY_CODE["P44"], "unequal_different"), "correct")
        self.assertEqual(foundations.check_conclusion(BY_CODE["P45"], "unequal_same"), "correct")
        for code, answer in {"P46": "KXĐ", "P47": "-2/4", "P48": "0", "P49": "-3/5"}.items():
            self.assertEqual(foundations.check_value(BY_CODE[code], answer), "correct")
        self.assertEqual(foundations.check_value(BY_CODE["P46"], "2"), "undefined_value")
        self.assertEqual(foundations.check_substitution(BY_CODE["P49"], "-3", "-3"), "substitution")

    def click(self, app, label, fields=None):
        for name, value in (fields or {}).items():
            next(field for field in app.text_input if field.label == name).set_value(value)
        next(button for button in app.button if button.label == label).click().run()
        self.assertFalse(app.exception)

    def test_assigned_equality_reports_same_value_different_domain(self):
        create_teacher("gv-nen", "teacher-password")
        teacher = teacher_login("gv-nen", "teacher-password")
        classroom = create_class(teacher, "8A")
        assignment = publish_assignment(teacher, classroom, "So sánh điều kiện", ["P42"])
        create_student("hs-nen", "student-password")
        student = authenticate("hs-nen", "student-password")
        join_class(student, teacher_classes(teacher)[0]["join_code"])
        app = AppTest.from_file(APP, default_timeout=20).run()
        self.click(app, "Đăng nhập học sinh")
        self.click(app, "Đăng nhập", {"Tên đăng nhập học sinh": "hs-nen", "Mật khẩu học sinh": "student-password"})
        app.sidebar.radio[0].set_value("Bài được giao").run()
        self.click(app, "Mở bài được giao")
        self.click(app, "Kiểm tra điều kiện xác định", {"Các giá trị x cần loại": "1"})
        self.click(app, "Kiểm tra tích chéo", {"Tử trái nhân mẫu phải": "x^2-1", "Tử phải nhân mẫu trái": "x^2-1"})
        conclusion = next(item for item in app.selectbox if item.label == "Kết luận về hai phân thức")
        conclusion.set_value("equal_same")
        self.click(app, "Kiểm tra kết luận về hai phân thức")
        self.assertTrue(any("từng mẫu" in item.value for item in app.warning))
        self.click(app, "Mở gợi ý phân thức")
        next(item for item in app.selectbox if item.label == conclusion.label).set_value("equal_different")
        self.click(app, "Kiểm tra kết luận về hai phân thức")
        result = assignment_results(teacher, classroom, assignment)[0]
        self.assertEqual((result["status"], result["foundation_errors"]), ("Hoàn thành", 1))
        group = class_error_review(teacher, classroom, assignment)["fraction_equality"]
        self.assertEqual(BY_CODE[group["suggested"]].skill, "equality")

    def test_personal_practice_rejects_value_from_canceled_factor(self):
        app = AppTest.from_file(APP, default_timeout=20).run()
        app.radio(key="module_choice").set_value("P").run()
        app.selectbox(key="fraction_group").set_value("evaluate").run()
        self.assertEqual(app.selectbox(key="fraction_code").value, "P46")
        self.click(app, "Kiểm tra điều kiện xác định", {"Các giá trị x cần loại": "1"})
        self.click(app, "Kiểm tra thay giá trị của x", {"Giá trị của tử thức": "0", "Giá trị của mẫu thức": "0"})
        self.click(app, "Kiểm tra giá trị tại điểm đã cho", {"Giá trị của phân thức": "2"})
        self.assertTrue(any("mẫu ban đầu" in item.value.lower() for item in app.warning))
        self.click(app, "Kiểm tra giá trị tại điểm đã cho", {"Giá trị của phân thức": "KXĐ"})
        self.click(app, "Luyện bài tương tự · P62")
        self.assertEqual(app.selectbox(key="fraction_code").value, "P62")
