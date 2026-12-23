"""Kiểm thử xuất bằng chứng và bảng Excel rà soát."""

from io import BytesIO

from openpyxl import load_workbook
from streamlit.testing.v1 import AppTest

from tests import test_acceptance
from reports.grading_review import collect_review, review_workbook
from practice.session_log import read_events, record_event


class GradingReviewTest(test_acceptance.WorkflowTest):
    def test_filter_and_export(self):
        record_event("session", "run", "B04", "submission", 1, status="input")
        record_event("session", "run", "B04", "submission", 2, status="incorrect",
                     submitted_step="=1+1", display_text="Bước sai")
        record_event("session", "run", "B04", "hint_viewed", 2, status="AI",
                     hint_level=1, display_text="Gợi ý đã hiện")
        record_event("other", "run", "B04", "hint_viewed", 2, status="Dự phòng")
        runs = [{"session_id": "session", "run_id": "run", "activity": "Luyện tập"}]
        submissions, hints = collect_review(read_events(), runs)
        self.assertEqual(len(submissions), 2)
        self.assertEqual(len(hints), 1)
        self.assertEqual(submissions[1]["sources"], "AI")
        self.assertIsNone(submissions[0]["display_text"])
        book = load_workbook(BytesIO(review_workbook(submissions, hints)))
        sheet = book["Rà soát"]
        cells = {cell.value: sheet.cell(3, cell.column) for cell in sheet[1]}
        self.assertEqual(cells["Dòng nộp"].value, "=1+1")
        self.assertEqual(cells["Dòng nộp"].data_type, "s")
        self.assertEqual(cells["Phản hồi đã lưu"].value, "Bước sai")
        self.assertIsNone(cells["Quyết định"].value)
        self.assertEqual(len(sheet.data_validations.dataValidation), 3)
        self.assertEqual(book["Gợi ý"].max_row, 2)

    def test_teacher_review_download(self):
        app = AppTest.from_file(str(self.directory / "app.py")).run()
        app.text_input[0].set_value("2(x-2)^2")
        next(button for button in app.button if button.label == "Kiểm tra").click().run()
        next(button for button in app.button if button.label == "Gợi ý cố định").click().run()
        self.assertFalse(app.exception)
        messages = [row["display_text"] for row in read_events() if row["display_text"]]
        self.assertEqual(len(messages), 2)
        teacher = AppTest.from_string("from ui.teacher import show_teacher\nshow_teacher()").run()
        teacher.checkbox[0].check().run()
        self.assertFalse(teacher.exception)
        self.assertTrue(any("1 lần nộp và 1 lượt" in item.value for item in teacher.caption))
        self.assertTrue(any(node.label == "Xuất bảng rà soát chấm" for node in teacher.get("download_button")))
