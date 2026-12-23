import os
import tempfile
import unittest
from io import BytesIO
from pathlib import Path
from unittest.mock import patch

from openpyxl import load_workbook
from streamlit.testing.v1 import AppTest

from algebra.fraction_expressions import original_expression
from experiments.fraction_trials import SKILLS, fraction_rows, item_problem, prepare_fraction_round
from experiments.transfer import trial_trace
from experiments.trials import list_rounds, participant_states
from reports.transfer_evaluation import transfer_evaluation
from reports.trial_reporting import experiment_workbook, progress_rows

ROOT = Path(__file__).resolve().parents[1]


class FractionTransferTest(unittest.TestCase):
    def test_transfer_inventory(self):
        for skill in SKILLS:
            _, manifest = prepare_fraction_round("Thử", [skill], include_transfer=True)
            items = manifest["items"]
            self.assertEqual([item["phase"] for item in items], ["pre", "practice", "transfer", "post"])
            self.assertEqual(len({item["source"] for item in items}), 4)
            problem = item_problem(items[2])
            _, domain = original_expression(problem)
            self.assertEqual(set(domain.real_roots()), set(problem.excluded))

    def test_teacher_and_student_transfer_with_repeated_error(self):
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, {
            "ALGEBRA_PRACTICE_DB": str(Path(folder) / "test.sqlite3"),
        }):
            teacher = AppTest.from_string("from ui.teacher import show_teacher\nshow_teacher()", default_timeout=30).run()
            teacher.radio[0].set_value("Đợt thử nghiệm").run()
            teacher.text_input[0].set_value("Đợt chia")
            teacher.multiselect[0].set_value(["P_divide"])
            teacher.selectbox(key="trial_assessment_level").set_value("Nâng cao")
            next(check for check in teacher.checkbox if check.label == "Thêm bài tương tự sau luyện tập").check()
            self.click(teacher, "Xem trước bộ đề")
            self.assertIn("Bài tương tự", teacher.dataframe[0].value["Giai đoạn"].tolist())
            self.click(teacher, "Xác nhận và mở đợt")
            code, _, manifest = list_rounds()[0]

            app = AppTest.from_file(ROOT / "app.py", default_timeout=30).run()
            app.sidebar.radio(key="student_mode").set_value("Thử nghiệm").run()
            self.click(app, "Vào đợt", {"Mã đợt": code})
            self.click(app, "Nộp đáp án", {"Các giá trị x cần loại": "-3,2,5",
                                         "Tử của kết quả cuối": "x-2", "Mẫu của kết quả cuối": "x+3"})
            self.click(app, "Kiểm tra điều kiện", {"Các giá trị x cần loại": "2,3"})
            self.click(app, "Kiểm tra điều kiện", {"Các giá trị x cần loại": "-1,2,3"})
            self.click(app, "Kiểm tra bước", {"Dòng biến đổi": "(x-3)/(x-2)"})
            self.assertFalse(any(button.label == "Mở gợi ý tiếp theo" for button in app.button))
            self.click(app, "Kiểm tra điều kiện", {"Các giá trị x cần loại": "-4,3"})
            self.click(app, "Mở gợi ý tiếp theo")
            self.click(app, "Kiểm tra điều kiện", {"Các giá trị x cần loại": "-4,3,6"})
            self.click(app, "Kiểm tra bước", {"Dòng biến đổi": "(x-3)/(x+4)"})
            self.assertFalse(any("gợi ý" in button.label for button in app.button))
            self.click(app, "Nộp đáp án", {"Các giá trị x cần loại": "-2,1,4",
                                         "Tử của kết quả cuối": "x-1", "Mẫu của kết quả cuối": "x+2"})
            people = participant_states(code)
            rows = fraction_rows(code, manifest, people)
            self.assertEqual((rows[0]["transfer"], rows[0]["post"]), ("Đạt", "Đạt"))
            trace = trial_trace(code, manifest)
            summary, details = transfer_evaluation(manifest, rows, trace)
            self.assertEqual((details[0]["repeat_errors"], details[0]["guided_repairs"]), (1, 1))
            self.assertEqual((summary[0]["first_complete"], summary[0]["repeat_pairs"]), (0, 1))
            workbook = load_workbook(BytesIO(experiment_workbook(
                progress_rows(people, rows, manifest), rows, trace, transfer=(summary, details),
            )))
            headers = next(workbook["Chi tiết bài tương tự"].values)
            self.assertIn("Số lượt lặp mã lỗi bài luyện", headers)
            teacher.run()
            teacher.radio(key="trial_section").set_value("Kết quả bài tương tự").run()
            self.assertFalse(teacher.exception)

    def click(self, app, label, fields=None):
        for name, value in (fields or {}).items():
            next(field for field in app.text_input if field.label == name).set_value(value)
        next(button for button in app.button if button.label == label).click().run()
        self.assertFalse(app.exception)
