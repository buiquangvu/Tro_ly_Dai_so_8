"""Kiểm thử cấu hình cố định và luồng thử nghiệm độc lập."""

from pathlib import Path
from io import BytesIO
from openpyxl import load_workbook

from streamlit.testing.v1 import AppTest

from tests import test_acceptance
from experiments.trials import (
    create_round, join_round, list_rounds, load_participant, participant_states,
    save_progress, trial_event_rows, trial_rows,
)
from reports.trial_reporting import experiment_workbook, progress_rows


class TrialTest(test_acceptance.WorkflowTest):
    def test_manifest_and_concurrent_updates(self):
        code = create_round("Đợt thử", ["A_DIST", "B_GROUP"])
        manifest = list_rounds()[0][2]
        self.assertEqual([item["phase"] for item in manifest["items"]], ["pre", "pre", "practice", "practice", "post", "post"])
        self.assertEqual(len({item["code"] for item in manifest["items"]}), 6)
        token = join_round(code.lower())
        revision, state, _, snapshot = load_participant(token)
        self.assertEqual(snapshot, manifest)
        self.assertTrue(save_progress(token, revision, state))
        self.assertFalse(save_progress(token, revision, state, {"item_index": 0, "action": "Bản cũ"}))
        self.assertEqual(trial_event_rows(code, manifest), [])
        rows = trial_rows(code, manifest)
        self.assertEqual(len(rows), 2)
        self.assertTrue(all(row["post"] == "Chưa nộp" for row in rows))
        self.assertTrue(all(row["participant"] != token for row in rows))

    def test_before_practice_after_and_resume(self):
        code = create_round("Thử phân phối", ["A_DIST"])
        app_path = str(self.directory / "app.py")
        app = AppTest.from_file(app_path).run()

        def click(label):
            next(button for button in app.button if button.label == label).click().run()
            self.assertFalse(app.exception)

        def submit(value, label):
            app.text_input[0].set_value(value)
            click(label)

        app.radio(key="student_mode").set_value("Thử nghiệm").run()
        app.text_input[0].set_value(code)
        click("Vào đợt")
        token = app.session_state.trial_token
        submit("6x^2", "Nộp đáp án")
        self.assertFalse(app.warning)
        self.assertEqual(load_participant(token)[1]["index"], 1)
        submit("-6x^2", "Kiểm tra bước")
        click("Mở gợi ý tiếp theo")
        self.assertTrue(app.info)
        submit("-6x^2-8x", "Kiểm tra bước")

        app = AppTest.from_file(app_path).run()
        app.radio(key="student_mode").set_value("Thử nghiệm").run()
        app.text_input[1].set_value(token)
        click("Vào đợt")
        self.assertFalse(app.info)
        submit("(", "Nộp đáp án")
        self.assertEqual(load_participant(token)[1]["index"], 2)
        submit("8x^2-6x", "Nộp đáp án")
        self.assertTrue(app.success)

        manifest = list_rounds()[0][2]
        rows = trial_rows(code, manifest)
        row = rows[0]
        trace = trial_event_rows(code, manifest)
        self.assertEqual(
            [event["action"] for event in trace],
            ["Nộp biểu thức", "Nộp biểu thức", "Mở gợi ý", "Nộp biểu thức", "Lỗi nhập liệu", "Nộp biểu thức"],
        )
        self.assertEqual(trace[3]["repair"], "Sau gợi ý")
        self.assertNotIn("submitted", trace[4])
        self.assertNotIn(token, str(trace))
        counts = progress_rows(participant_states(code), rows, manifest)
        self.assertEqual((counts[0]["joined"], counts[0]["finished"], counts[0]["paired"]), (1, 1, 1))
        book = load_workbook(BytesIO(experiment_workbook(counts, rows, trace)))
        self.assertEqual(book["Nhật ký từng bước"].max_row, 7)
        self.assertEqual([row["pre"], row["practice"], row["post"]], ["Chưa đạt", "Đạt", "Đạt"])
        self.assertEqual(row["guided_repairs"], 1)
        self.assertEqual(row["hint"], 1)

        teacher = AppTest.from_string("from ui.teacher import show_teacher\nshow_teacher()").run()
        teacher.radio[0].set_value("Đợt thử nghiệm").run()
        self.assertFalse(teacher.exception)
        self.assertEqual([metric.value for metric in teacher.metric], ["1", "0", "1"])
