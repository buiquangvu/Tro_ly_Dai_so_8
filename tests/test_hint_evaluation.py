from io import BytesIO

from openpyxl import load_workbook
from streamlit.testing.v1 import AppTest

from tests import test_acceptance
from reports.hint_evaluation import hint_evaluation
from reports.trial_reporting import experiment_workbook, progress_rows
from experiments.trials import PHASES, create_round, join_round, list_rounds, load_participant, save_progress


def evidence(sequence, participant, *, group="AI", attempt=1, status=None, source=None, phase="practice"):
    action = "Mở gợi ý" if source else "Bỏ qua bài luyện" if status == "skip" else "Nộp biểu thức"
    return dict(
        sequence=sequence, participant=participant, group=group,
        skill="Nhân phân phối", skill_code="A_DIST", problem_id="A04",
        phase=PHASES[phase], action=action, attempt=attempt, status=status, source=source,
    )


class HintEvaluationTest(test_acceptance.WorkflowTest):
    def test_paired_outcomes_and_episodes_are_distinct(self):
        manifest = {"model": "demo", "items": ["before", "practice", "after"]}
        people = [("one", {"group": "AI", "index": 3}), ("two", {"group": "AI", "index": 1}),
                  ("three", {"group": "Cố định", "index": 3})]
        outcomes = [
            dict(participant="one", group="AI", pre="Chưa đạt", post="Đạt", ai=3, fallback=2, fixed=0),
            dict(participant="two", group="AI", pre="Đạt", post="Chưa nộp", ai=0, fallback=1, fixed=0),
            dict(participant="three", group="Cố định", pre="Đạt", post="Chưa đạt", ai=0, fallback=0, fixed=1),
        ]
        events = [
            evidence(1, "one", source="AI"),  # before the first error
            evidence(2, "one", status="incorrect"),
            evidence(3, "one", source="Dự phòng"),
            evidence(4, "one", status="repeat", attempt=2),
            evidence(5, "one", status="input", attempt=2),
            evidence(6, "one", source="AI", attempt=2),
            evidence(7, "one", status="continue", attempt=3),
            evidence(8, "one", status="incorrect", attempt=4),
            evidence(9, "one", source="Dự phòng", attempt=4),
            evidence(10, "one", status="skip", attempt=4),
            evidence(1, "two", status="incorrect"),
            evidence(2, "two", source="Dự phòng"),
            evidence(1, "three", group="Cố định", status="incorrect"),
            evidence(2, "three", group="Cố định", source="Cố định"),
            evidence(3, "three", group="Cố định", status="complete", attempt=2),
        ]
        progress = progress_rows(people, outcomes, manifest)
        comparison, exposure, episodes = hint_evaluation(progress, outcomes, list(reversed(events)))
        fixed, ai = comparison
        self.assertEqual((ai["paired_people"], ai["paired"], ai["pre_rate"], ai["post_rate"]), (1, 1, 0.0, 100.0))
        self.assertEqual((fixed["declined"], ai["improved"], ai["gain"]), (1, 1, 100.0))
        self.assertEqual((ai["hinted"], ai["repaired_hinted"], ai["hinted_rate"]), (3, 1, 33.3))
        self.assertEqual((ai["median_attempts"], ai["unfinished_hinted"], ai["skipped_hinted"]), (2, 1, 1))
        self.assertEqual((ai["ai"], ai["fallback"], ai["ai_rate"]), (3, 3, 50.0))
        self.assertEqual((episodes[0]["ai"], episodes[0]["exposure"]), (1, "AI + Dự phòng"))
        self.assertIn("Cố định", [row["exposure"] for row in exposure])
        book = load_workbook(BytesIO(experiment_workbook(progress, outcomes, events)))
        self.assertEqual(book["So sánh gợi ý"].max_row, 3)
        self.assertEqual(book["Từng đợt sai"].max_row, 5)
        self.assertIn("Cách tính chỉ số", book.sheetnames)

    def test_empty_and_legacy_records_do_not_create_fake_repair_rates(self):
        outcomes = [dict(participant="p", group="Cố định", pre="Đạt", post="Đạt", ai=0, fallback=0, fixed=2)]
        progress = progress_rows([], outcomes, {"items": []})
        comparison, exposure, episodes = hint_evaluation(progress, outcomes, [])
        row = comparison[0]
        self.assertEqual((row["pre_rate"], row["post_rate"], row["fixed"]), (100.0, 100.0, 2))
        self.assertEqual(row["practice_traced"], 0)
        self.assertIsNone(row["hinted_rate"])
        self.assertIsNone(row["ai_rate"])
        self.assertFalse(exposure or episodes)

    def test_teacher_evaluation_view(self):
        code = create_round("Xem đánh giá", ["A_DIST"], "demo")
        join_round(code)
        token = join_round(code)
        revision, state, _, _ = load_participant(token)
        state["index"] = 1
        state["attempts"] = 1
        save_progress(token, revision, state, {
            "item_index": 1, "action": "Nộp biểu thức", "status": "incorrect", "attempt": 1,
        })
        state["hint_events"] = [{"source": "Dự phòng", "choice": "A", "level": 1}]
        save_progress(token, revision + 1, state, {
            "item_index": 1, "action": "Mở gợi ý", "source": "Dự phòng", "attempt": 1,
        })
        teacher = AppTest.from_string("from ui.teacher import show_teacher\nshow_teacher()").run()
        teacher.radio[0].set_value("Đợt thử nghiệm").run()
        teacher.radio(key="trial_section").set_value("Đánh giá gợi ý AI").run()
        self.assertFalse(teacher.exception)
        summary = next(table.value for table in teacher.dataframe if "Lượt AI thực sự chọn" in table.value)
        row = summary[summary["Nhóm phân công"] == "AI"].iloc[0]
        self.assertEqual((row["Lượt AI thực sự chọn"], row["Lượt dùng gợi ý dự phòng"]), (0, 1))
        labels = [button.label for button in teacher.get("download_button")]
        self.assertIn("Tải CSV so sánh gợi ý", labels)
        self.assertIn("Tải Excel đánh giá gợi ý", labels)
        self.assertTrue(list_rounds())
