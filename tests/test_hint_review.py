"""Kiểm tra dựng cặp, ẩn nguồn, chấm và xuất kết quả."""

from streamlit.testing.v1 import AppTest

from tests import test_acceptance
from reports.hint_review import RUBRIC, blind_order, review_cases, reviewed_cases, save_review
from experiments.trials import create_round, join_round, list_rounds, load_participant, save_progress


class HintReviewTest(test_acceptance.WorkflowTest):
    def seed_case(self):
        code = create_round("Rà soát", ["A_DIST"], "test")
        join_round(code)
        token = join_round(code)
        _, state, _, manifest = load_participant(token)
        options = manifest["hints"]["A_DIST_01"][0]
        events = [
            {"action": "Nộp biểu thức", "status": "incorrect", "submitted": "-6x^2",
             "previous": "-2*x*(3*x+4)"},
            {"action": "Mở gợi ý", "source": "Dự phòng", "feedback": options["A"], "choice": "A"},
            {"action": "Mở gợi ý", "source": "AI", "feedback": options["B"], "choice": "B"},
        ]
        for revision, event in enumerate(events):
            self.assertTrue(save_progress(token, revision, state, {
                "item_index": 1, "attempt": 1, "level": 1, "error_code": "A_DIST_01", **event,
            }))
        return code, token, manifest

    def test_matching_scoring_and_idempotency(self):
        code, token, manifest = self.seed_case()
        cases = review_cases(code, manifest)
        self.assertEqual(len(cases), 1)
        case = cases[0]
        self.assertNotIn(token, str(case))
        self.assertEqual(case["submitted"], "-6x^2")
        self.assertEqual(set(blind_order(case["case_id"])), {"ai", "fixed"})
        scores = {f"{source}_{key}": 2 if source == "ai" else 1
                  for source in ("ai", "fixed") for key, _, _ in RUBRIC}
        save_review(code, case, scores, "Bám sát lỗi")
        save_review(code, case, {key: 0 for key in scores}, "Chấm lại")
        row = reviewed_cases(code, cases)[case["case_id"]]
        self.assertEqual((row["result"], row["comment"]), ("AI cao hơn", "Bám sát lỗi"))

    def test_teacher_blind_then_reveal(self):
        self.seed_case()
        teacher = AppTest.from_string("from ui.teacher import show_teacher\nshow_teacher()").run()
        teacher.radio[0].set_value("Đợt thử nghiệm").run()
        teacher.radio(key="trial_section").set_value("Chấm gợi ý ẩn nguồn").run()
        self.assertFalse(teacher.exception)
        self.assertFalse(any("· AI" in item.value for item in teacher.markdown))
        self.assertFalse(teacher.dataframe)
        scores = [box for box in teacher.selectbox if " — Gợi ý " in box.label]
        self.assertEqual(len(scores), 6)
        for box in scores:
            box.set_value(2)
        next(button for button in teacher.button if button.label == "Lưu điểm và mở nguồn").click().run()
        self.assertFalse(teacher.exception)
        self.assertTrue(any("· AI" in item.value for item in teacher.markdown))
        self.assertTrue(any(item.label == "Tải CSV đánh giá đã chấm" for item in teacher.get("download_button")))
