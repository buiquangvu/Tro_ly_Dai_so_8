"""Kiểm thử luồng sửa trực tiếp và báo cáo giáo viên."""

from streamlit.testing.v1 import AppTest

from practice.session_log import read_events
from tests.test_acceptance import WorkflowTest


class RepairTest(WorkflowTest):
    def test_edit_and_repair_classification(self):
        app = AppTest.from_file(str(self.directory / "app.py")).run()

        def click(label):
            next(item for item in app.button if item.label == label).click().run()
            self.assertFalse(app.exception)

        def submit(source, label="Kiểm tra"):
            app.text_input[0].set_value(source)
            click(label)

        submit("2(x-2)^2")
        click("Tự sửa")
        self.assertEqual(app.text_input[0].value, "2(x-2)^2")
        submit("2(x^2-4)")
        self.assertTrue(any("trước khi xem gợi ý" in item.value for item in app.success))
        submit("2(x-2)^2")
        click("Gợi ý cố định")
        click("Gợi ý cố định")
        submit("2(x-2")
        submit("2(x-2)(x+2)")
        self.assertTrue(any("đến mức 2" in item.value for item in app.success))
        run_id, session_id = app.session_state.run_id, app.session_state.session_id
        click("Làm bài độc lập")
        submit("3(x-3)(x+3)", "Nộp kết quả")

        events = read_events(session_id, run_id)
        repairs = [
            (row["first_wrong_attempt"], row["repair_hint_level"])
            for row in events if row["repair_hint_level"] is not None
        ]
        self.assertEqual(repairs, [(1, 0), (3, 2)])
        self.assertTrue(any(row["problem_id"] == "I04" and row["status"] == "complete" for row in events))

        teacher = AppTest.from_string("from ui.teacher import show_teacher\nshow_teacher()").run()
        teacher.radio[0].set_value("Diễn biến tự sửa").run()
        self.assertFalse(teacher.exception)
        details = teacher.dataframe[0].value["Kết quả"].tolist()
        self.assertTrue(any("Tự sửa trước" in detail for detail in details))
        self.assertTrue(any("Sửa sau gợi ý mức 2" in detail for detail in details))
        self.assertIn("Đạt", details)
