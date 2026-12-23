"""Kiểm thử ngân hàng bài và bộ lọc kỹ năng."""

from tests import test_acceptance

from collections import Counter

from guidance.hints import match_error
from algebra.polynomial_division import check_division
from algebra.problems import DIVISORS, INDEPENDENT_PROBLEMS, NEW_PAIR_LEVELS, PAIR_METADATA, PROBLEMS, SKILL_NAMES, problem_module, problem_skill
from algebra.step_checker import check_step, parse_step
from streamlit.testing.v1 import AppTest


class BankTest(test_acceptance.WorkflowTest):
    def test_moc30_adds_one_pair_to_every_skill_and_level(self):
        from algebra.recommendations import LEVELS, difficulty

        buckets = Counter((problem_skill(code), difficulty(code)) for code in NEW_PAIR_LEVELS)
        self.assertEqual(buckets, Counter({(skill, level): 1 for skill in SKILL_NAMES for level in LEVELS}))
        for code in NEW_PAIR_LEVELS:
            independent_id, _ = INDEPENDENT_PROBLEMS[code]
            self.assertEqual(difficulty(independent_id), difficulty(code))

    def test_every_pair(self):
        practice_ids = {code for code, *_ in PROBLEMS}
        self.assertEqual(len(practice_ids), len(PROBLEMS))
        self.assertEqual(practice_ids, set(INDEPENDENT_PROBLEMS))
        self.assertEqual(practice_ids, set(PAIR_METADATA))
        self.assertEqual(len({code for code, _ in INDEPENDENT_PROBLEMS.values()}), len(PROBLEMS))
        used_polynomials = set()
        for code, source, _, _ in PROBLEMS:
            with self.subTest(code=code):
                metadata = PAIR_METADATA[code]
                independent_id, independent = INDEPENDENT_PROBLEMS[code]
                self.assertIn(metadata.skill, SKILL_NAMES)
                self.assertEqual(problem_skill(code), problem_skill(independent_id))
                for problem_id, question, answer in (
                    (code, source, metadata.practice_answer),
                    (independent_id, independent, metadata.independent_answer),
                ):
                    step = parse_step(question)
                    self.assertNotIn(step.polynomial, used_polynomials)
                    used_polynomials.add(step.polynomial)
                    if problem_id in DIVISORS:
                        status = check_division(question, DIVISORS[problem_id], answer)[1]
                    else:
                        status = check_step(step, parse_step(answer), problem_module(problem_id))[0]
                    self.assertEqual(status, "complete")

    def test_new_error_variants(self):
        cases = {
            "A04": ("-6x^2", "A_DIST_01"),
            "A05": ("4x^2+25", "A_SQ_01"),
            "A06": ("x^2+49", "A_SQ_01"),
            "B05": ("(2x-3)^2", "B_DSQ_01"),
            "B06": ("5(x-2)^2", "B_DSQ_01"),
            "A07": ("12x", "A_DIST_01"),
            "A08": ("9x^2+16", "A_SQ_01"),
            "A09": ("9x^2+49", "A_SQ_01"),
            "A10": ("x^2+10", "A_PRODUCT_01"),
            "A11": ("2x^2-12", "A_PRODUCT_01"),
            "A12": ("6x^2+10", "A_PRODUCT_01"),
            "B07": ("(4x-9)^2", "B_DSQ_01"),
            "B08": ("3(2x-5)^2", "B_DSQ_01"),
        }
        for code, question, scale, root in PROBLEMS:
            if code in cases:
                answer, expected = cases[code]
                with self.subTest(code=code):
                    self.assertEqual(
                        match_error(code, parse_step(question), parse_step(answer), scale, root),
                        expected,
                    )

    def test_skill_navigation_and_teacher_bank(self):
        app = AppTest.from_file(str(self.directory / "app.py")).run()

        def click(label):
            next(button for button in app.button if button.label == label).click().run()
            self.assertFalse(app.exception)

        app.radio(key="module_choice").set_value("A").run()
        app.selectbox(key="skill_choice").set_value("A_DIFF").run()
        self.assertFalse(app.exception)
        self.assertTrue(any("A03" in caption.value for caption in app.caption))
        click("Bài tiếp theo")
        self.assertTrue(any("A06" in caption.value for caption in app.caption))
        app.text_input[0].set_value("x^2-14x+49")
        click("Kiểm tra")
        click("Làm bài độc lập")
        self.assertTrue(any("IA06" in caption.value for caption in app.caption))
        click("Bài tiếp theo")
        self.assertTrue(any("A09" in caption.value for caption in app.caption))
        click("Bài tiếp theo")
        self.assertTrue(any("A20" in caption.value for caption in app.caption))
        click("Bài tiếp theo")
        self.assertTrue(any("A50" in caption.value for caption in app.caption))
        for code in ("A70", "A71", "A72", "A73"):
            click("Bài tiếp theo")
            self.assertTrue(any(code in caption.value for caption in app.caption))
        click("Bài tiếp theo")
        self.assertTrue(any("A03" in caption.value for caption in app.caption))
        app.radio(key="module_choice").set_value("B").run()
        self.assertFalse(app.exception)
        self.assertIsNone(app.selectbox(key="skill_choice").value)

        teacher = AppTest.from_string("from ui.teacher import show_teacher\nshow_teacher()").run()
        teacher.selectbox[0].set_value("A").run()
        teacher.selectbox[1].set_value("A_DIFF").run()
        self.assertFalse(teacher.exception)
        self.assertEqual(set(teacher.dataframe[0].value["Mã bài"]), {"A03", "A06", "A09", "A20", "IA06", "A50", "A70", "A71", "A72", "A73"})
        teacher.radio[0].set_value("Ngân hàng bài").run()
        self.assertFalse(teacher.exception)
        self.assertEqual(set(teacher.dataframe[0].value["Mã bài luyện"]), {"A03", "A06", "A09", "A20", "A50", "A70", "A71", "A72", "A73"})

    def test_product_repair_and_independent_pair(self):
        app = AppTest.from_file(str(self.directory / "app.py")).run()
        app.radio(key="module_choice").set_value("A").run()
        app.selectbox(key="skill_choice").set_value("A_PRODUCT").run()
        self.assertFalse(app.exception)

        def click(label):
            next(button for button in app.button if button.label == label).click().run()
            self.assertFalse(app.exception)

        app.text_input[0].set_value("x^2+10")
        click("Kiểm tra")
        click("Gợi ý cố định")
        self.assertTrue(any("các tích" in item.value for item in app.info))
        app.text_input[0].set_value("x^2+7x+10")
        click("Kiểm tra")
        self.assertTrue(app.session_state.complete)
        click("Làm bài độc lập")
        self.assertTrue(any("IA10" in caption.value for caption in app.caption))
        app.text_input[0].set_value("x^2+10x+21")
        click("Nộp kết quả")
        self.assertTrue(app.session_state.complete)

    def test_common_factor_and_grouping_navigation(self):
        app = AppTest.from_file(str(self.directory / "app.py")).run()

        def click(label):
            next(button for button in app.button if button.label == label).click().run()
            self.assertFalse(app.exception)

        def submit(value, label="Kiểm tra"):
            app.text_input[0].set_value(value)
            click(label)

        app.selectbox(key="skill_choice").set_value("B_GCF").run()
        self.assertTrue(any("B09" in caption.value for caption in app.caption))
        submit("x(6x+9)")
        self.assertFalse(app.session_state.complete)
        self.assertTrue(any("phân tích tiếp" in item.value for item in app.success))
        submit("3x(2x+3)")
        self.assertTrue(app.session_state.complete)

        app.selectbox(key="skill_choice").set_value("B_GROUP").run()
        self.assertTrue(any("B12" in caption.value for caption in app.caption))
        submit("x^2(x+2)+3(x+2)")
        self.assertFalse(app.session_state.complete)
        self.assertTrue(any("phân tích tiếp" in item.value for item in app.success))
        submit("(x+2)(x^2+3)")
        click("Làm bài độc lập")
        self.assertTrue(any("I12" in caption.value for caption in app.caption))
        submit("(x+4)(x^2+2)", "Nộp kết quả")
        self.assertTrue(app.session_state.complete)

        teacher = AppTest.from_string("from ui.teacher import show_teacher\nshow_teacher()").run()
        teacher.selectbox[0].set_value("B").run()
        teacher.selectbox[1].set_value("B_GROUP").run()
        self.assertFalse(teacher.exception)
        self.assertEqual(set(teacher.dataframe[0].value["Mã bài"]), {"B12", "I12"})
        teacher.radio[0].set_value("Ngân hàng bài").run()
        self.assertEqual(set(teacher.dataframe[0].value["Mã bài luyện"]), {"B12", "B13", "B14", "B18", "B22", "B24", "B47", "B81", "B82", "B83", "B84"})

    def test_cubic_distribution_omission(self):
        self.assertEqual(
            match_error("A13", parse_step("2x^2(3x-4)"), parse_step("-8x^2"), None, None),
            "A_DIST_01",
        )

    def test_advanced_filter_and_independent_pair(self):
        from algebra.recommendations import LEVELS, difficulty

        advanced = [item for item in PROBLEMS if difficulty(item[0]) == LEVELS[2]]
        self.assertEqual(len(advanced), 56)
        self.assertEqual({problem_skill(item[0]) for item in advanced}, set(SKILL_NAMES))

        app = AppTest.from_file(str(self.directory / "app.py")).run()
        app.selectbox(key="skill_choice").set_value("B_DSQ").run()
        app.selectbox(key="difficulty_choice").set_value("Nâng cao").run()

        def click(label):
            next(button for button in app.button if button.label == label).click().run()
            self.assertFalse(app.exception)

        self.assertTrue(any("B20" in caption.value for caption in app.caption))
        click("Bài tiếp theo")
        self.assertTrue(any("B23" in caption.value for caption in app.caption))
        app.text_input[0].set_value("(x^2-9)(x^2+9)")
        click("Kiểm tra")
        self.assertFalse(app.session_state.complete)
        app.text_input[0].set_value("(x^2+9)(x+3)(x-3)")
        click("Kiểm tra")
        self.assertTrue(app.session_state.complete)
        click("Làm bài độc lập")
        self.assertTrue(any("I23" in caption.value for caption in app.caption))
        app.text_input[0].set_value("(x-5)(x+5)(x^2+25)")
        click("Nộp kết quả")
        self.assertTrue(app.session_state.complete)

    def test_identity_group_and_cube_solution(self):
        from algebra.problems import IDENTITY_SKILLS, SKILL_NAMES

        app = AppTest.from_file(str(self.directory / "app.py")).run()
        app.checkbox(key="identities_only").check().run()
        selector = app.selectbox(key="skill_choice")
        self.assertEqual(set(selector.options), {"Tất cả kỹ năng", *(SKILL_NAMES[key] for key in IDENTITY_SKILLS)})
        selector.set_value("B_ID_CUBE_SUM").run()

        def click(label):
            next(button for button in app.button if button.label == label).click().run()
            self.assertFalse(app.exception)

        self.assertTrue(any("B33" in caption.value for caption in app.caption))
        click("Gợi ý cố định")
        self.assertIn("dưới dạng lập phương", app.info[0].value)
        app.text_input[0].set_value("(x+5)(x^2-5x+25)")
        click("Kiểm tra")
        self.assertTrue(app.session_state.complete)
        click("Làm bài độc lập")
        self.assertTrue(any("I33" in caption.value for caption in app.caption))
        app.text_input[0].set_value("(x+6)(x^2-6x+36)")
        click("Nộp kết quả")
        self.assertTrue(app.session_state.complete)
        app.radio(key="module_choice").set_value("A").run()
        self.assertFalse(app.exception)
        self.assertFalse(any(box.label == "Dùng hằng đẳng thức" for box in app.checkbox))

    def test_cubic_expansion_in_student_view(self):
        from algebra.recommendations import LEVELS, difficulty

        for skill in ("A_CUBE_SUM", "A_CUBE_DIFF", "A_SUM_CUBES", "A_DIFF_CUBES"):
            self.assertEqual(
                {difficulty(code) for code, *_ in PROBLEMS if problem_skill(code) == skill},
                set(LEVELS),
            )
        app = AppTest.from_file(str(self.directory / "app.py")).run()
        app.radio(key="module_choice").set_value("A").run()
        app.selectbox(key="skill_choice").set_value("A_SUM_CUBES").run()
        self.assertFalse(app.exception)
        self.assertTrue(any("A29" in caption.value for caption in app.caption))

        def click(label):
            next(button for button in app.button if button.label == label).click().run()
            self.assertFalse(app.exception)

        click("Gợi ý cố định")
        self.assertIn("nhân tử thứ nhất", app.info[0].value)
        app.text_input[0].set_value("x^3+7^3")
        click("Kiểm tra")
        self.assertFalse(app.session_state.complete)
        click("Gợi ý cố định")
        self.assertIn("Tính các lũy thừa", app.info[0].value)
        app.text_input[0].set_value("x^3+343")
        click("Kiểm tra")
        self.assertTrue(app.session_state.complete)
        click("Làm bài độc lập")
        self.assertTrue(any("IA29" in caption.value for caption in app.caption))
        app.text_input[0].set_value("x^3+512")
        click("Nộp kết quả")
        self.assertTrue(app.session_state.complete)
