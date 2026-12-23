from streamlit.testing.v1 import AppTest

from tests import test_acceptance
from practice.practice_summary import load_summary
from practice.session_log import read_events


class StudentExperienceTest(test_acceptance.WorkflowTest):
    def click(self, app, label):
        next(button for button in app.button if button.label == label).click().run()
        self.assertFalse(app.exception)

    def submit(self, app, value):
        app.text_input[0].set_value(value)
        self.click(app, "Kiểm tra")

    def test_quick_find_tracks_progress_and_keypad_does_not_submit(self):
        app = AppTest.from_file(str(self.directory / "app.py")).run()
        quick = app.sidebar.selectbox(key="quick_problem")
        self.assertTrue(any("A23" in label and "Chưa làm" in label for label in quick.options))
        quick.set_value("A23").run()
        self.click(app, "Mở bài theo mã")
        self.assertEqual(app.radio(key="module_choice").value, "A")
        self.assertEqual(app.selectbox(key="skill_choice").value, "A_CUBE_SUM")
        app.text_input[0].set_value("x")
        self.click(app, "³")
        self.assertEqual(app.text_input[0].value, "x^3")
        self.assertEqual(app.session_state.attempts, 0)
        self.click(app, "Kiểm tra")
        self.assertTrue(any("A23" in label and "Đang làm" in label
                            for label in app.sidebar.selectbox(key="quick_problem").options))
        self.submit(app, "x³+27x²+243x+729")
        self.assertTrue(any("A23" in label and "Hoàn thành" in label
                            for label in app.sidebar.selectbox(key="quick_problem").options))

    def test_reopen_in_new_session_keeps_steps_and_repair_context(self):
        path = str(self.directory / "app.py")
        app = AppTest.from_file(path).run()
        self.submit(app, "2(x²-4)")
        self.submit(app, "2(x-2)^2")
        self.click(app, "Gợi ý cố định")
        session_id = app.session_state.session_id
        run_id = app.session_state.run_id
        steps = app.session_state.accepted_steps[:]

        fresh = AppTest.from_file(path).run()
        fresh.sidebar.text_input[0].set_value(session_id)
        self.click(fresh, "Nạp lịch sử")
        fresh.sidebar.selectbox(key="pending_practice").set_value(run_id).run()
        self.click(fresh, "Tiếp tục lượt đã lưu")
        self.assertEqual(fresh.session_state.run_id, run_id)
        self.assertEqual(fresh.session_state.accepted_steps, steps)
        self.assertEqual(fresh.session_state.attempts, 2)
        self.assertEqual(fresh.session_state.repair_hint_level, 1)
        self.assertEqual(fresh.text_input[0].value, "2(x-2)^2")
        self.submit(fresh, "2(x-2)(x+2)")
        events = read_events(session_id, run_id=run_id)
        self.assertEqual(sum(event["event_type"] == "problem_started" for event in events), 1)
        self.assertEqual(events[-2]["repair_hint_level"], 1)
        self.assertEqual(next(row for row in load_summary(session_id) if row["run_id"] == run_id)["status"],
                         "Hoàn thành")

    def test_unsubmitted_independent_run_can_resume_with_same_parent(self):
        app = AppTest.from_file(str(self.directory / "app.py")).run()
        self.submit(app, "2(x-2)(x+2)")
        parent_id = app.session_state.run_id
        self.click(app, "Làm bài độc lập")
        independent_id = app.session_state.run_id
        self.click(app, "Bài tiếp theo")
        app.sidebar.selectbox(key="pending_practice").set_value(independent_id).run()
        self.click(app, "Tiếp tục lượt đã lưu")
        self.assertEqual(app.session_state.run_id, independent_id)
        self.assertEqual(app.session_state.practice_run_id, parent_id)
        app.text_input[0].set_value("3(x-3)(x+3)")
        self.click(app, "Nộp kết quả")
        self.assertTrue(app.session_state.independent_submitted)
        self.assertTrue(app.session_state.complete)
        self.assertFalse(any(independent_id in option for widget in app.sidebar.selectbox
                             if widget.key == "pending_practice" for option in widget.options))
