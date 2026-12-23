from streamlit.testing.v1 import AppTest

from tests import test_acceptance


class M36InterfaceTest(test_acceptance.WorkflowTest):
    def click(self, app, label):
        next(button for button in app.button if button.label == label).click().run()
        self.assertFalse(app.exception)

    def test_split_division_preserves_input_and_targets_remainder(self):
        app = AppTest.from_file(str(self.directory / "app.py")).run()
        app.radio(key="module_choice").set_value("A").run()
        app.selectbox(key="skill_choice").set_value("A_DIV_POLY").run()
        self.click(app, "Bài tiếp theo")
        app.text_input(key="step_A39").set_value("x^2+2x-3; ")
        self.click(app, "Tách ô thương và phần dư")
        self.assertEqual(app.text_input(key="step_A39_q").value, "x^2+2x-3")
        app.selectbox(key="math_target_A39").set_value("_r")
        self.click(app, "−")
        self.assertEqual(app.text_input(key="step_A39_r").value, "-")
        self.assertEqual(app.text_input(key="step_A39_q").value, "x^2+2x-3")
        app.text_input(key="step_A39_r").set_value("5")
        self.click(app, "Xem trước biểu thức")
        self.assertEqual(app.session_state.attempts, 0)
        self.click(app, "Dùng một ô với dấu ;")
        self.assertEqual(app.text_input(key="step_A39").value, "x^2+2x-3; 5")
        self.click(app, "Kiểm tra")
        self.assertTrue(app.session_state.complete)

    def test_catalog_status_and_previous_navigation(self):
        app = AppTest.from_file(str(self.directory / "app.py")).run()
        self.assertEqual(app.selectbox(key="browse_code").value, "B04")
        app.text_input(key="step_B04").set_value("2(x²-4)")
        self.click(app, "Kiểm tra")
        run_id = app.session_state.run_id
        self.click(app, "Bài tiếp theo")
        app.selectbox(key="browse_progress").set_value("Đang làm").run()
        self.assertEqual(app.selectbox(key="browse_code").options, ["B04 · Nhân tử chung và hiệu hai bình phương · Đang làm"])
        self.click(app, "Mở bài đã chọn")
        self.assertEqual(app.session_state.run_id, run_id)
        self.assertIsNone(app.selectbox(key="skill_choice").value)
        self.click(app, "Bài tiếp theo")
        self.click(app, "Bài trước")
        self.assertTrue(any("B04" in caption.value for caption in app.caption))

    def test_teacher_search_matches_independent_code(self):
        teacher = AppTest.from_string("from ui.teacher import show_teacher\nshow_teacher()").run()
        teacher.radio[0].set_value("Ngân hàng bài").run()
        teacher.text_input(key="bank_search").set_value("ia23").run()
        self.assertFalse(teacher.exception)
        self.assertEqual(teacher.dataframe[0].value["Mã bài luyện"].tolist(), ["A23"])

    def test_stale_problem_index_recovers_within_active_filters(self):
        app = AppTest.from_file(str(self.directory / "app.py")).run()
        app.radio(key="module_choice").set_value("A").run()
        app.selectbox(key="skill_choice").set_value("A_DIV_POLY").run()
        app.session_state["problem_index"] = 0
        app.run()
        self.assertFalse(app.exception)
        self.assertTrue(any("bộ lọc hiện tại" in item.value for item in app.info))
        self.assertTrue(any("A38" in item.value for item in app.caption))
        self.click(app, "Bài tiếp theo")
        self.assertTrue(any("A39" in item.value for item in app.caption))
