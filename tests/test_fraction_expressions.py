import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from algebra.fraction_expressions import check_expression, original_expression
from algebra.fractions import BY_CODE, PROBLEMS, FractionExpression, check_domain
from practice.class_reviews import class_error_review
from practice.classrooms import (
    assignment_results, create_class, create_teacher, join_class, publish_assignment, teacher_classes, teacher_login,
)
from practice.student_accounts import authenticate, create_student

APP = Path(__file__).resolve().parents[1] / "app.py"


class FractionExpressionsTest(unittest.TestCase):
    def test_new_bank_and_original_domain(self):
        answers = (
            "1/(x+1)", "x", "1", "1", "1/(x+2)", "(2x-1)/(x^2-1)",
            "x/(x-1)", "3/(x+1)", "x/(x-2)", "2", "0", "(x-1)/x",
        )
        problems = [problem for problem in PROBLEMS if problem.code <= "P63" and isinstance(problem, FractionExpression)]
        self.assertEqual([p.code for p in problems], [f"P{number}" for number in range(50, 62)])
        for problem, answer in zip(problems, answers, strict=True):
            with self.subTest(code=problem.code):
                _, constraints = original_expression(problem)
                self.assertEqual(set(constraints.real_roots()), set(problem.excluded))
                self.assertEqual(check_expression(problem, problem.expression, answer), "complete")

    def test_valid_paths_and_hidden_new_exclusions(self):
        problem = BY_CODE["P51"]
        first_path = "(2x/(x^2-1))*((x^2-1)/2)"
        second_path = "(x+1)/2+(x-1)/2"
        for path in (first_path, second_path):
            self.assertEqual(check_expression(problem, problem.expression, path), "continue")
            self.assertEqual(check_expression(problem, path, "x"), "complete")
        self.assertEqual(check_expression(problem, second_path, "(2x)/2"), "continue")
        self.assertEqual(check_expression(problem, second_path, " (x + 1) / 2 + (x - 1)/ 2 "), "repeat")
        self.assertEqual(check_expression(problem, second_path, "x^2/x"), "expression_new_exclusion")
        self.assertEqual(check_expression(problem, second_path, "x/(1/(x-1))/(1/(x-1))"), "expression_value")
        self.assertEqual(check_expression(problem, second_path, "x+0/x"), "expression_new_exclusion")
        self.assertEqual(check_expression(problem, second_path, "x/(1/(x-2)*(x-2))"), "expression_new_exclusion")
        self.assertEqual(check_expression(problem, second_path, "x / (x-x)"), "expression_zero_divisor")
        with self.assertRaises(ValueError):
            check_expression(problem, second_path, "(1/x)^2")
        self.assertEqual(check_domain(BY_CODE["P61"], "-1, 1"), "expression_domain_missing")

    def test_assigned_expression_records_and_repairs_error(self):
        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ, {
            "ALGEBRA_PRACTICE_DB": str(Path(directory) / "practice.db"),
        }):
            create_teacher("gv-th", "teacher-password")
            teacher = teacher_login("gv-th", "teacher-password")
            classroom = create_class(teacher, "8A")
            assignment = publish_assignment(teacher, classroom, "Biểu thức có ngoặc", ["P51"])
            create_student("hs-th", "student-password")
            student = authenticate("hs-th", "student-password")
            join_class(student, teacher_classes(teacher)[0]["join_code"])
            app = AppTest.from_file(APP, default_timeout=20).run()

            def click(label, fields=None):
                for name, value in (fields or {}).items():
                    next(field for field in app.text_input if field.label == name).set_value(value)
                next(button for button in app.button if button.label == label).click().run()
                self.assertFalse(app.exception)

            click("Đăng nhập học sinh")
            click("Đăng nhập", {"Tên đăng nhập học sinh": "hs-th", "Mật khẩu học sinh": "student-password"})
            app.sidebar.radio[0].set_value("Bài được giao").run()
            click("Mở bài được giao")
            click("Kiểm tra điều kiện", {"Các giá trị x cần loại": "-1, 1"})
            click("Kiểm tra bước biến đổi", {"Biểu thức của bước tiếp theo": "x^2/x"})
            self.assertTrue(any("giá trị x hợp lệ" in item.value for item in app.warning))
            click("Mở gợi ý phân thức")
            click("Kiểm tra bước biến đổi", {"Biểu thức của bước tiếp theo": "(x+1)/2+(x-1)/2"})
            self.assertTrue(any("sửa đúng" in item.value for item in app.success))
            click("Kiểm tra bước biến đổi", {"Biểu thức của bước tiếp theo": "x"})
            rows = assignment_results(teacher, classroom, assignment)
            self.assertEqual((rows[0]["status"], rows[0]["expression_errors"]), ("Hoàn thành", 1))
            group = class_error_review(teacher, classroom, assignment)["fraction_expression"]
            self.assertEqual(BY_CODE[group["suggested"]].skill, "mixed")
