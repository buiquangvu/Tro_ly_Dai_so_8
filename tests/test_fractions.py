import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from algebra.fractions import (
    BY_CODE, PROBLEMS, FractionExpression, FractionFoundation, FractionOperation, check_common_denominator, check_domain, fraction_step,
)
from algebra.step_checker import parse_step
from practice.class_reviews import class_error_review
from practice.classrooms import (
    assignment_results, create_class, create_teacher, join_class, open_task,
    publish_assignment, teacher_classes, teacher_login,
)
from practice.fraction_progress import ProgressChanged, read_assigned_progress, read_progress, save_progress
from practice.student_accounts import authenticate, create_student


class FractionsTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        env = patch.dict(os.environ, {"ALGEBRA_PRACTICE_DB": str(Path(directory.name) / "practice.db")})
        env.start()
        self.addCleanup(env.stop)

    def test_bank_and_accepted_answers(self):
        answers = [
            ("x+1", "1"), ("2x", "3"), ("x+2", "x+1"), ("x-3", "x+3"),
            ("x", "1"), ("x+2", "x"), ("x+3", "2"), ("x-3", "x+3"),
            ("0", "1"), ("x", "1"), ("3x", "2"), ("x^2-1", "1"),
        ]
        single = [problem for problem in PROBLEMS if problem.code <= "P63" and not isinstance(problem, (FractionExpression, FractionOperation, FractionFoundation))]
        for problem, answer in zip(single, answers, strict=True):
            with self.subTest(code=problem.code):
                roots = parse_step(problem.denominator).polynomial.real_roots()
                self.assertEqual(set(roots), set(problem.excluded))
                conditions = ", ".join(map(str, problem.excluded)) or "R"
                self.assertEqual(check_domain(problem, conditions), "correct")
                self.assertEqual(fraction_step(problem, (problem.numerator, problem.denominator), *answer), "complete")

    def test_domains_and_equivalence(self):
        problem = BY_CODE["P01"]
        start = problem.numerator, problem.denominator
        self.assertEqual(check_domain(problem, "R"), "missing_domain")
        self.assertEqual(check_domain(problem, "x ≠ 1; x ≠ -1"), "extra_domain")
        self.assertEqual(check_domain(problem, "x != 2"), "wrong_domain")
        self.assertEqual(fraction_step(problem, start, "x+1", "0"), "zero_denominator")
        self.assertEqual(fraction_step(problem, start, "(x+1)(x-2)", "x-2"), "new_exclusion")
        self.assertEqual(fraction_step(problem, start, "(x+1)(x^2-2)", "x^2-2"), "new_exclusion")
        self.assertEqual(fraction_step(problem, start, "(x+1)(x^2+1)", "x^2+1"), "continue")
        self.assertEqual(fraction_step(problem, start, "x", "1"), "not_equivalent")
        self.assertEqual(fraction_step(problem, start, "2x+2", "2"), "continue")
        self.assertEqual(fraction_step(problem, start, *start), "repeat")
        with self.assertRaises(ValueError):
            check_domain(problem, "1.25")
        with self.assertRaises(ValueError):
            fraction_step(problem, start, "x+1", "x^5")

    def test_progress_scope_and_stale_session(self):
        create_student("hs01", "test-password-01")
        create_student("hs02", "test-password-02")
        first = authenticate("hs01", "test-password-01")
        other = authenticate("hs02", "test-password-02")
        save_progress(first, "P01", 0, {"domain": True})
        self.assertEqual(read_progress(first, "P01"), (1, {"domain": True}))
        self.assertEqual(read_progress(other, "P01"), (0, None))
        with self.assertRaises(ProgressChanged):
            save_progress(first, "P01", 0, {"domain": False})

    def test_student_ui_preserves_domain_and_reviews_error(self):
        root = Path(__file__).resolve().parents[1]
        app = AppTest.from_file(root / "app.py", default_timeout=20).run()
        app.radio(key="module_choice").set_value("P").run()

        def enter(label, value):
            next(item for item in app.text_input if item.label == label).set_value(value)

        def click(label):
            next(item for item in app.button if item.label == label).click().run()
            self.assertFalse(app.exception)

        enter("Các giá trị x cần loại", "R")
        click("Kiểm tra điều kiện")
        self.assertTrue(any("thiếu" in item.value for item in app.warning))
        click("Mở gợi ý phân thức")
        enter("Các giá trị x cần loại", "1")
        click("Kiểm tra điều kiện")
        enter("Tử của bước tiếp theo", "x")
        enter("Mẫu của bước tiếp theo", "1")
        click("Kiểm tra bước rút gọn")
        self.assertTrue(any("thay đổi giá trị" in item.value for item in app.warning))
        enter("Tử của bước tiếp theo", "x+1")
        click("Kiểm tra bước rút gọn")
        self.assertTrue(any("tối giản" in item.value for item in app.success))
        self.assertTrue(any("Điều kiện từ mẫu ban đầu" == item.value for item in app.caption))
        state = app.session_state["fraction_guest_P01"][1]
        self.assertEqual((state["domain"], state["status"]), (True, "complete"))
        click("Luyện bài tương tự · P07")
        self.assertEqual(app.session_state.fraction_code, "P07")

    def test_operation_bank_and_error_diagnoses(self):
        examples = {
            "P13": ("x-1", "2x", "x(x-1)", None),
            "P14": ("2(x+1)", "3", "x(x+1)", None),
            "P15": ("x+2", "x", "x^2-4", None),
            "P16": ("x-1", "x", "x(x-1)", ("2x-1", "x(x-1)")),
            "P17": ("2(x+1)", "x", "x^2-1", ("3x+2", "x^2-1")),
            "P18": ("x", "1", "x+1", ("1", "1")),
            "P19": ("x-1", "x", "x(x-1)", ("-1", "x(x-1)")),
            "P20": ("x(x+1)", "(x+2)(x-1)", "x^2-1", ("2", "x^2-1")),
            "P21": ("x+2", "4", "x-2", ("1", "1")),
        }
        operations = [problem for problem in PROBLEMS if problem.code <= "P63" and isinstance(problem, FractionOperation) and problem.needs_common]
        self.assertEqual({problem.code for problem in operations}, set(examples))
        for code, (left, right, denominator, final) in examples.items():
            with self.subTest(code=code):
                problem = BY_CODE[code]
                roots = {root for text in problem.denominators
                         for root in parse_step(text).polynomial.real_roots()}
                self.assertEqual(roots, set(problem.excluded))
                self.assertEqual(check_common_denominator(problem, left, right, denominator), "correct")
                if final:
                    self.assertEqual(fraction_step(problem, None, *final), "complete")
        problem = BY_CODE["P20"]
        self.assertEqual(check_domain(problem, "1"), "missing_domain")
        self.assertEqual(check_common_denominator(problem, "x", "x+2", "x-1"), "missing_factor")
        self.assertEqual(check_common_denominator(problem, "x", "x+2", "x^2-1"), "unscaled_numerator")
        self.assertEqual(check_common_denominator(problem, "3", "2", "x^2-1"), "wrong_common_numerator")
        self.assertEqual(check_common_denominator(problem, "x", "x+2", "x(x^2-1)"), "new_exclusion")
        self.assertEqual(fraction_step(problem, None, "2x^2+2x-2", "x^2-1"), "subtraction_sign")
        self.assertEqual(fraction_step(problem, None, "2x", "x(x^2-1)"), "new_exclusion")
        common = examples["P20"][:3]
        self.assertEqual(fraction_step(problem, None, "2x-2", "x^2-1", common=common), "subtraction_sign")

    def test_subtraction_ui_guides_correction(self):
        root = Path(__file__).resolve().parents[1]
        create_teacher("gv01", "teacher-password")
        teacher = teacher_login("gv01", "teacher-password")
        classroom = create_class(teacher, "8A")
        assignment = publish_assignment(teacher, classroom, "Ôn phép trừ", ["P20"])
        create_student("hs01", "student-password")
        identity = authenticate("hs01", "student-password")
        join_class(identity, teacher_classes(teacher)[0]["join_code"])
        run = open_task(identity, assignment, "P20")
        app = AppTest.from_file(root / "app.py", default_timeout=20).run()

        def perform(label, fields):
            for name, value in fields.items():
                next(item for item in app.text_input if item.label == name).set_value(value)
            next(item for item in app.button if item.label == label).click().run()
            self.assertFalse(app.exception)
            return read_assigned_progress(identity, assignment, "P20", run)[1]

        perform("Đăng nhập học sinh", {})
        perform("Đăng nhập", {"Tên đăng nhập học sinh": "hs01", "Mật khẩu học sinh": "student-password"})
        app.sidebar.radio[0].set_value("Bài được giao").run()
        perform("Mở bài được giao", {})
        perform("Kiểm tra điều kiện", {"Các giá trị x cần loại": "-1, 1"})
        inputs = {"Mẫu chung": "x^2-1", "Tử thứ nhất sau quy đồng": "x", "Tử thứ hai sau quy đồng": "x+2"}
        self.assertEqual(perform("Kiểm tra quy đồng", inputs)["error"], "unscaled_numerator")
        inputs.update({"Tử thứ nhất sau quy đồng": "x(x+1)", "Tử thứ hai sau quy đồng": "(x+2)(x-1)"})
        self.assertTrue(perform("Kiểm tra quy đồng", inputs)["common"])
        wrong = {"Tử của bước tiếp theo": "2x^2+2x-2"}
        self.assertEqual(perform("Kiểm tra phép tính", wrong)["error"], "subtraction_sign")
        self.assertEqual(perform("Kiểm tra phép tính", {"Tử của bước tiếp theo": "2"})["status"], "complete")
        self.assertTrue(any(item.value == "Điều kiện từ hai mẫu ban đầu" for item in app.caption))
        row = assignment_results(teacher, classroom, assignment)[0]
        self.assertEqual((row["status"], row["common_errors"], row["combine_errors"]), ("Hoàn thành", 1, 1))
        views = class_error_review(teacher, classroom, assignment)
        self.assertEqual(set(views), {"fraction_common", "fraction_subtraction_sign"})
        self.assertEqual(BY_CODE[views["fraction_subtraction_sign"]["suggested"]].skill, "subtract")

    def test_fraction_module_filters_and_remembers_unfinished_problem(self):
        root = Path(__file__).resolve().parents[1]
        app = AppTest.from_file(root / "app.py", default_timeout=20).run()
        self.assertNotIn("Phân thức đại số", app.sidebar.radio[0].options)
        app.radio(key="module_choice").set_value("P").run()
        self.assertFalse(app.exception)
        app.selectbox(key="fraction_group").set_value("subtract").run()
        picker = app.selectbox(key="fraction_code")
        self.assertEqual([item.split(" · ")[0] for item in picker.options], ["P19", "P20", "P21", "P72", "P73", "P89"])
        picker.set_value("P20").run()
        next(field for field in app.text_input if field.label == "Các giá trị x cần loại").set_value("-1, 1")
        next(button for button in app.button if button.label == "Kiểm tra điều kiện").click().run()
        app.radio(key="module_choice").set_value("B").run()
        self.assertTrue(any(field.label == "Dùng hằng đẳng thức" for field in app.checkbox))
        app.radio(key="module_choice").set_value("P").run()
        self.assertFalse(app.exception)
        self.assertEqual(app.selectbox(key="fraction_group").value, "subtract")
        self.assertEqual(app.selectbox(key="fraction_code").value, "P20")
        self.assertTrue(any(field.label == "Mẫu chung" for field in app.text_input))
        self.assertFalse(any(field.label == "Dùng hằng đẳng thức" for field in app.checkbox))
        app.sidebar.radio(key="student_mode").set_value("Thử nghiệm").run()
        self.assertFalse(any(radio.label == "Mô đun" for radio in app.radio))
        app.sidebar.radio[0].set_value("Luyện tập thông thường").run()
        self.assertFalse(app.exception)
        self.assertEqual(app.radio(key="module_choice").value, "P")
        self.assertEqual(app.selectbox(key="fraction_code").value, "P20")

    def test_multiplication_and_division_bank(self):
        from algebra.fractions import check_reciprocal

        answers = {
            "P22": ("x+1", "x-1"), "P23": ("2(x+2)", "x+3"), "P24": ("2", "3"),
            "P25": ("x-2", "x+2"), "P26": ("x-1", "1"), "P27": ("x", "x+1"),
            "P28": ("x-3", "x-2"), "P29": ("1", "2"), "P30": ("x+2", "1"),
            "P31": ("6", "x-1"), "P32": ("x", "x+1"), "P33": ("(x+2)^2", "(x^2+1)^2"),
        }
        self.assertEqual({p.code for p in PROBLEMS if p.code <= "P63" and p.skill in ("multiply", "divide")}, set(answers))
        for code, result in answers.items():
            with self.subTest(code=code):
                problem = BY_CODE[code]
                constraints = list(problem.denominators)
                if problem.sign == "/":
                    constraints.append(problem.right_numerator)
                    self.assertEqual(check_reciprocal(problem, problem.right_denominator, problem.right_numerator), "correct")
                roots = {root for source in constraints for root in parse_step(source).polynomial.real_roots()}
                self.assertEqual(roots, set(problem.excluded))
                self.assertEqual(fraction_step(problem, None, *result), "complete")
        problem = BY_CODE["P28"]
        self.assertEqual(check_domain(problem, "2, 3"), "missing_divisor_domain")
        self.assertEqual(check_domain(problem, "-1, 2"), "missing_division_domain")
        self.assertEqual(check_domain(problem, "-1, 2, 3, 4"), "extra_division_domain")
        self.assertEqual(check_domain(problem, "-1, 2, 3"), "correct")
        self.assertEqual(check_reciprocal(problem, "x+1", "x-3"), "wrong_reciprocal")
        self.assertEqual(fraction_step(problem, None, "(x-3)^2", "(x-2)(x-3)"), "continue")
        self.assertEqual(fraction_step(problem, None, "x(x-3)", "x(x-2)"), "new_exclusion")

    def test_division_assigned_ui_and_followup(self):
        root = Path(__file__).resolve().parents[1]
        student_name = "chia-01"
        create_student(student_name, "student-password")
        identity = authenticate(student_name, "student-password")
        create_teacher("gv-chia", "teacher-password")
        teacher = teacher_login("gv-chia", "teacher-password")
        classroom = create_class(teacher, "8A")
        assignment = publish_assignment(teacher, classroom, "Luyện chia phân thức", ["P28"])
        join_class(identity, teacher_classes(teacher)[0]["join_code"])
        app = AppTest.from_file(root / "app.py", default_timeout=20).run()

        def action(label, fields=None):
            for name, value in (fields or {}).items():
                next(field for field in app.text_input if field.label == name).set_value(value)
            next(button for button in app.button if button.label == label).click().run()
            self.assertFalse(app.exception)

        action("Đăng nhập học sinh")
        action("Đăng nhập", {"Tên đăng nhập học sinh": student_name, "Mật khẩu học sinh": "student-password"})
        app.sidebar.radio[0].set_value("Bài được giao").run()
        action("Mở bài được giao")
        action("Kiểm tra điều kiện", {"Các giá trị x cần loại": "2, 3"})
        self.assertTrue(any("sau dấu chia bằng 0" in item.value for item in app.warning))
        action("Mở gợi ý phân thức")
        action("Kiểm tra điều kiện", {"Các giá trị x cần loại": "-1, 2, 3"})
        action("Kiểm tra nghịch đảo", {"Tử của phân thức nghịch đảo": "x+1", "Mẫu của phân thức nghịch đảo": "x-3"})
        self.assertTrue(any("đổi chỗ" in item.value for item in app.warning))
        action("Kiểm tra nghịch đảo", {"Tử của phân thức nghịch đảo": "x-3", "Mẫu của phân thức nghịch đảo": "x+1"})
        action("Kiểm tra phép tính", {"Tử của bước tiếp theo": "x-3", "Mẫu của bước tiếp theo": "x-2"})
        result = assignment_results(teacher, classroom, assignment)[0]
        self.assertEqual((result["status"], result["domain_errors"], result["combine_errors"]), ("Hoàn thành", 1, 1))
        views = class_error_review(teacher, classroom, assignment)
        self.assertEqual(set(views), {"fraction_divisor", "fraction_reciprocal"})
        self.assertTrue(all(BY_CODE[view["suggested"]].skill == "divide" for view in views.values()))

        app.sidebar.radio[0].set_value("Luyện tập thông thường").run()
        app.radio(key="module_choice").set_value("P").run()
        app.selectbox(key="fraction_group").set_value("multiply").run()
        self.assertEqual(app.selectbox(key="fraction_code").value, "P22")
        action("Kiểm tra điều kiện", {"Các giá trị x cần loại": "0, 1"})
        action("Kiểm tra phép tính", {"Tử của bước tiếp theo": "x+1", "Mẫu của bước tiếp theo": "x-1"})
        action("Luyện bài tương tự · P23")
        self.assertEqual(app.selectbox(key="fraction_code").value, "P23")
