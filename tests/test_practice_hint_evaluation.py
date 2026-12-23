import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from guidance.repair_hints import SIGN_ERROR
from practice.practice_summary import summary_csv
from practice.session_log import read_events, record_event
from reports.practice_hint_evaluation import (
    DETAIL_LABELS, GROUPS, SUMMARY_LABELS, evaluate_practice_hints,
)


class PracticeHintEvaluationTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        env = patch.dict(os.environ, {"ALGEBRA_PRACTICE_DB": str(Path(directory.name) / "practice.db")})
        env.start()
        self.addCleanup(env.stop)

    def log(self, run, event, attempt=0, *, problem="A16", session="pupil", **details):
        record_event(session, run, problem, event, attempt, **details)

    def start_error(self, run="root"):
        self.log(run, "problem_started")
        self.log(run, "submission", 1, status="incorrect", error_code=SIGN_ERROR)

    def child(self, run, *, parent="root", error=SIGN_ERROR, matched=True):
        self.log(
            run, "problem_started", problem="A17", followup_parent_id=parent,
            followup_selection=(error, "Bỏ ngoặc", matched),
        )

    def evaluate(self, *parents):
        return evaluate_practice_hints(
            list(reversed(read_events())), {("pupil", run) for run in parents},
        )

    def test_actual_sources_classified_separately_with_unrepaired_and_without_hint(self):
        groups = [
            ["Cố định"], ["AI"], ["AI", "Dự phòng"], ["Dự phòng"],
            ["Cố định", "Dự phòng"], [],
        ]
        for index, sources in enumerate(groups):
            run = str(index)
            self.start_error(run)
            for source in sources:
                self.log(run, "hint_viewed", 1, status=source)
            if index != 3:
                self.log(run, "submission", 2, status="input")
                self.log(run, "submission", 3, status="repeat")
                self.log(run, "submission", 4, status="continue", repair=(1, 1))
        comparison, details = self.evaluate(*map(str, range(6)))
        self.assertEqual([row["group"] for row in comparison], list(GROUPS))
        self.assertEqual(comparison[0]["median_retries"], 3)
        self.assertEqual(comparison[2]["ai_rate"], 50)
        self.assertEqual(comparison[3]["repair_rate"], 0)
        self.assertIsNone(comparison[3]["median_retries"])
        self.assertIsNone(comparison[5]["ai_rate"])
        self.assertEqual(len(details), 6)

    def test_uses_first_tagged_child_after_correct_repair_and_excludes_other_sessions(self):
        self.start_error()
        self.log("root", "hint_viewed", 1, status="AI")
        self.child("before")
        self.log("root", "submission", 2, status="complete", repair=(1, 1))
        self.child("generic", matched=False)
        self.child("unrelated", error="A_DIV_SWAP")
        self.log("cross", "problem_started", session="other", followup_parent_id="root",
                 followup_selection=(SIGN_ERROR, "Đổi dấu", True))
        self.child("first")
        self.log("first", "submission", 1, problem="A17", status="input")
        self.log("first", "submission", 2, problem="A17", status="complete")
        self.child("later")
        self.log("later", "submission", 1, problem="A17", status="complete")
        totals, details = self.evaluate("root")
        self.assertEqual((totals[0]["opened"], totals[0]["checked"], totals[0]["correct"]), (1, 1, 0))
        self.assertEqual(details[0]["followup_run"], "first")
        self.assertEqual(details[0]["first_check"], "Lỗi nhập liệu")

    def test_first_correct_without_hint_distinguishes_checks_after_hint_and_unsubmitted(self):
        for root, child in (("a", "fresh"), ("b", "helped"), ("c", "pending")):
            self.start_error(root)
            self.log(root, "hint_viewed", 1, status="Cố định")
            self.log(root, "submission", 2, status="complete", repair=(1, 1))
            self.child(child, parent=root)
        self.log("fresh", "submission", 1, problem="A17", status="continue")
        self.log("helped", "hint_viewed", 0, problem="A17", status="Cố định")
        self.log("helped", "submission", 1, problem="A17", status="complete")
        summary, details = self.evaluate("a", "b", "c")
        row, = summary
        self.assertEqual((row["opened"], row["checked"], row["correct"], row["correct_rate"]), (3, 2, 1, 50))
        self.assertEqual([detail["before_hint"] for detail in details], ["Có", "Không", None])
        self.assertIn("Lượt dự phòng", summary_csv(summary, SUMMARY_LABELS).decode("utf-8-sig"))
        self.assertIn("Mã lượt bài tương tự", summary_csv(details, DETAIL_LABELS).decode("utf-8-sig"))

    def test_teacher_report_displays_fallback_and_provides_csv(self):
        self.start_error()
        self.log("root", "hint_viewed", 1, status="Dự phòng")
        self.log("root", "submission", 2, status="complete", repair=(1, 1))
        self.child("followup")
        self.log("followup", "submission", 1, problem="A17", status="complete")
        root = Path(__file__).resolve().parents[1]
        app = AppTest.from_string("from ui.teacher import show_teacher\nshow_teacher()", default_timeout=20).run()
        app.radio[0].set_value("Hiệu quả gợi ý khi luyện").run()
        self.assertFalse(app.exception)
        self.assertEqual(app.dataframe[0].value["Nguồn gợi ý trong lần sửa"].tolist(), ["Chỉ dự phòng"])
        self.assertEqual(app.dataframe[0].value["Lần đầu đúng trước gợi ý"].tolist(), [1])
        self.assertEqual(len(app.get("download_button")), 2)
