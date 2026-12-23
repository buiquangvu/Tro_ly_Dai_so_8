import os
import tempfile
import unittest
from io import BytesIO
from pathlib import Path
from unittest.mock import patch

from openpyxl import load_workbook
from streamlit.testing.v1 import AppTest

from algebra.problems import PAIR_METADATA
from experiments.transfer import item_signature, prepare_transfer_round, trial_trace
from experiments.trials import join_round, load_participant, participant_states, publish_round, save_progress, trial_rows
from reports.transfer_evaluation import transfer_evaluation
from reports.trial_reporting import experiment_workbook, progress_rows


class TransferTrialTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        env = patch.dict(os.environ, {
            "ALGEBRA_PRACTICE_DB": str(Path(folder.name) / "practice.db"),
            "OPENAI_API_KEY": "", "OPENAI_HINT_MODEL": "",
        })
        env.start()
        self.addCleanup(env.stop)

    def test_group_report_and_workbook_from_real_transfer_interaction(self):
        title, manifest = prepare_transfer_round("Đợt thử", ["A_COLLECT"], "demo-model")
        self.assertEqual([row["phase"] for row in manifest["items"]], ["pre", "practice", "transfer", "post"])
        items = manifest["items"]
        self.assertEqual(items[1]["level"], items[2]["level"])
        self.assertNotIn(item_signature(items[2]), [item_signature(items[i]) for i in (0, 1, 3)])
        assignment = publish_round(title, manifest)
        tokens = [join_round(assignment), join_round(assignment), join_round(assignment)]
        for token, group in zip(tokens, ("Cố định", "AI", "Cố định")):
            revision, state, *_ = load_participant(token)
            self.assertEqual(state["group"], group)
            state["index"] = 2
            self.assertTrue(save_progress(token, revision, state))

        root = Path(__file__).resolve().parents[1]
        correct = PAIR_METADATA[items[2]["code"]].practice_answer

        def resume(token):
            app = AppTest.from_file(root / "app.py", default_timeout=20).run()
            app.sidebar.radio(key="student_mode").set_value("Thử nghiệm").run()
            app.text_input[1].set_value(token)
            click(app, "Vào đợt")
            return app

        def click(app, name):
            next(item for item in app.button if item.label == name).click().run()
            self.assertFalse(app.exception)

        def submit(app, expression):
            app.text_input[0].set_value(expression)
            click(app, "Kiểm tra bước")

        fixed = resume(tokens[0])
        self.assertFalse(any(item.label == "Mở gợi ý tiếp theo" for item in fixed.button))
        submit(fixed, "(")
        self.assertFalse(any(item.label == "Mở gợi ý tiếp theo" for item in fixed.button))
        submit(fixed, correct)
        self.assertIsNotNone(next(item for item in fixed.button if item.label == "Nộp đáp án"))
        ai = resume(tokens[1])
        submit(ai, "0")
        click(ai, "Mở gợi ý tiếp theo")
        submit(ai, correct)
        participants = participant_states(assignment)
        rows, events = trial_rows(assignment, manifest, participants=participants), trial_trace(assignment, manifest)
        summary, details = transfer_evaluation(manifest, rows, events)
        self.assertEqual((summary[0]["planned"], summary[0]["checked"], summary[0]["first_rate"]), (2, 1, 100))
        self.assertEqual((summary[1]["first_rate"], summary[1]["repaired"], summary[1]["median_retries"],
                          summary[1]["fallback"]), (0, 1, 1, 1))
        self.assertEqual([row["before_hint"] for row in details], ["Có", "Không", "Chưa nộp hợp lệ"])
        self.assertTrue(all(event["phase"] == "Bài tương tự" for event in events))
        workbook = load_workbook(BytesIO(experiment_workbook(
            progress_rows(participants, rows, manifest), rows, events, transfer=(summary, details),
        )))
        self.assertIn("Chi tiết bài tương tự", workbook.sheetnames)
