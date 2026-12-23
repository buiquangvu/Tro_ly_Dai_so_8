from io import BytesIO
from unittest.mock import patch

from openpyxl import load_workbook
from streamlit.testing.v1 import AppTest

from tests import test_acceptance
from reports.hint_review import review_cases
from reports.trial_reporting import experiment_workbook, progress_rows
from experiments.trials import (
    create_round, join_round, list_rounds, load_participant, prepare_round,
    publish_round, save_progress, trial_event_rows, trial_rows,
)


class TrialMoc31Test(test_acceptance.WorkflowTest):
    def test_same_skill_name_is_separate_in_legacy_export(self):
        draft = prepare_round(
            "Hai kỹ năng trùng tên", ["A_CUBE_SUM", "B_ID_SUM3"],
            assessment_level="Nâng cao", practice_level="Thử thách",
        )
        code = publish_round(*draft)
        token = join_round(code)
        revision, state, _, manifest = load_participant(token)
        state["answers"] = {str(i): {"result": "Đạt" if i % 2 == 0 else "Chưa đạt"}
                            for i in range(6)}
        state["index"] = 6
        self.assertTrue(save_progress(token, revision, state))
        for item in manifest["items"]:
            item.pop("level")
        people = [(token, state)]
        rows = trial_rows(code, manifest)
        self.assertEqual([row["skill_code"] for row in rows], ["A_CUBE_SUM", "B_ID_SUM3"])
        self.assertNotEqual(rows[0]["module"], rows[1]["module"])
        self.assertEqual([row["post"] for row in rows], ["Đạt", "Chưa đạt"])
        self.assertEqual([row["assessment_level"] for row in rows], ["Nâng cao"] * 2)
        progress = progress_rows(people, rows, manifest)
        self.assertEqual(progress[0]["paired"], 2)
        sheet = load_workbook(BytesIO(experiment_workbook(progress, rows, [])))["Kết quả theo kỹ năng"]
        values = list(sheet.values)
        self.assertEqual(len(values), 3)
        self.assertIn("Mã kỹ năng", values[0])

    def test_teacher_previews_before_publication(self):
        teacher = AppTest.from_string("from ui.teacher import show_teacher\nshow_teacher()").run()
        teacher.radio[0].set_value("Đợt thử nghiệm").run()
        teacher.text_input[0].set_value("Đợt duyệt")
        teacher.multiselect[0].set_value(["A_DIV_POLY"])
        teacher.selectbox(key="trial_assessment_level").set_value("Nâng cao")
        teacher.selectbox(key="trial_practice_level").set_value("Thử thách")
        next(b for b in teacher.button if b.label == "Xem trước bộ đề").click().run()
        self.assertFalse(teacher.exception)
        self.assertEqual(list_rounds(), [])
        preview = teacher.dataframe[0].value
        self.assertEqual(preview["Mức độ"].tolist(), ["Nâng cao", "Thử thách", "Nâng cao"])
        self.assertEqual(len(set(preview["Mã đề"])), 3)
        next(b for b in teacher.button if b.label == "Xác nhận và mở đợt").click().run()
        self.assertFalse(teacher.exception)
        self.assertTrue(teacher.success)
        manifest = list_rounds()[0][2]
        self.assertEqual([item["code"] for item in manifest["items"]], preview["Mã đề"].tolist())

    def test_unmatched_error_has_skill_hint_and_blind_review(self):
        code = create_round("Gợi ý theo kỹ năng", ["A_DIST"], "test")
        join_round(code)
        token = join_round(code)
        app = AppTest.from_file(str(self.directory / "app.py")).run()
        app.radio(key="student_mode").set_value("Thử nghiệm").run()
        app.text_input[1].set_value(token)

        def click(label):
            next(b for b in app.button if b.label == label).click().run()
            self.assertFalse(app.exception)

        click("Vào đợt")
        app.text_input[0].set_value("6x^2-15x")
        click("Nộp đáp án")
        app.text_input[0].set_value("123")
        click("Kiểm tra bước")
        with patch("guidance.ai_hints.configured_model", return_value="test"), patch(
            "guidance.ai_hints.request_choice", return_value="B",
        ):
            click("Mở gợi ý tiếp theo")
        manifest = list_rounds()[0][2]
        event = trial_event_rows(code, manifest)[-1]
        self.assertEqual((event["error_code"], event["hint_kind"], event["source"]), ("", "Theo kỹ năng", "AI"))
        self.assertEqual(event["feedback"], event["hint_options"]["B"])
        self.assertEqual(review_cases(code, manifest)[0]["fixed"], event["hint_options"]["A"])
