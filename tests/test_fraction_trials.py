import os
import tempfile
import unittest
from io import BytesIO
from pathlib import Path
from unittest.mock import patch

from openpyxl import load_workbook
from streamlit.testing.v1 import AppTest

from algebra.fraction_expressions import original_expression
from experiments.fraction_trials import OUTCOME_LABELS, SKILLS, fraction_rows, item_problem, prepare_fraction_round
from experiments.transfer import trial_trace
from experiments.trials import REPORT_LABELS, join_round, list_rounds, load_participant, participant_states, save_progress
from reports.trial_reporting import experiment_workbook, progress_rows

ROOT = Path(__file__).resolve().parents[1]


class FractionTrialsTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        env = patch.dict(os.environ, {"ALGEBRA_PRACTICE_DB": str(Path(folder.name) / "trial.sqlite3")})
        env.start()
        self.addCleanup(env.stop)

    def test_all_six_frozen_plans_have_distinct_items_and_valid_domains(self):
        for skill in SKILLS:
            with self.subTest(skill=skill):
                _, manifest = prepare_fraction_round("Kiểm thử", [skill])
                items = manifest["items"]
                self.assertEqual([item["phase"] for item in items], ["pre", "practice", "post"])
                self.assertEqual(len({item["level"] for item in items}), 1)
                self.assertEqual(len({item["source"] for item in items}), 3)
                for item in items:
                    problem = item_problem(item)
                    _, constraints = original_expression(problem)
                    self.assertEqual(set(constraints.real_roots()), set(problem.excluded))
        with self.assertRaisesRegex(ValueError, "Nâng cao"):
            prepare_fraction_round("Sai mức", ["P_divide"], assessment_level="Cơ bản")

    def test_ai_group_preserves_candidate_and_fallback_source(self):
        from experiments.trials import publish_round
        with patch.dict(os.environ, {"OPENAI_API_KEY": "test-key", "OPENAI_HINT_MODEL": "test-model"}):
            title, manifest = prepare_fraction_round("So sánh gợi ý", ["P_divide"], "test-model")
            code = publish_round(title, manifest)
            fixed, ai = join_round(code), join_round(code)
            self.assertEqual(load_participant(fixed)[1]["group"], "Cố định")
            revision, state, *_ = load_participant(ai)
            self.assertEqual(state["group"], "AI")
            state["index"] = 1
            self.assertTrue(save_progress(ai, revision, state))
            app = AppTest.from_file(ROOT / "app.py", default_timeout=30).run()
            app.sidebar.radio(key="student_mode").set_value("Thử nghiệm").run()
            app.text_input[1].set_value(ai)
            next(button for button in app.button if button.label == "Vào đợt").click().run()
            with patch("guidance.ai_hints.request_choice", return_value="ngoài lựa chọn") as request:
                next(button for button in app.button if button.label == "Mở gợi ý tiếp theo").click().run()
            self.assertFalse(app.exception)
            self.assertEqual(set(request.call_args.args[2]), {"A", "B"})
            rows = fraction_rows(code, manifest, participant_states(code))
            self.assertEqual(rows[1]["fallback"], 1)
            self.assertEqual(trial_trace(code, manifest)[0]["source"], "Dự phòng")

    def test_teacher_publication_student_resume_and_exports(self):
        teacher = AppTest.from_string("from ui.teacher import show_teacher\nshow_teacher()", default_timeout=30).run()
        teacher.radio[0].set_value("Đợt thử nghiệm").run()
        teacher.text_input[0].set_value("Đợt chia phân thức")
        teacher.multiselect[0].set_value(["P_divide"])
        teacher.selectbox(key="trial_assessment_level").set_value("Nâng cao")
        next(button for button in teacher.button if button.label == "Xem trước bộ đề").click().run()
        self.assertFalse(teacher.exception)
        self.assertEqual(list_rounds(), [])
        self.assertEqual(teacher.dataframe[0].value["Mô đun"].tolist(), ["Phân thức đại số"] * 3)
        next(button for button in teacher.button if button.label == "Xác nhận và mở đợt").click().run()
        self.assertFalse(teacher.exception)
        code, _, manifest = list_rounds()[0]
        token = join_round(code)

        def resume():
            app = AppTest.from_file(ROOT / "app.py", default_timeout=30).run()
            app.sidebar.radio(key="student_mode").set_value("Thử nghiệm").run()
            app.text_input[1].set_value(token)
            click(app, "Vào đợt")
            return app

        def click(app, label, fields=None):
            for name, value in (fields or {}).items():
                next(field for field in app.text_input if field.label == name).set_value(value)
            next(button for button in app.button if button.label == label).click().run()
            self.assertFalse(app.exception)

        app = resume()
        self.assertFalse(any("gợi ý" in button.label.lower() for button in app.button))
        click(app, "Nộp đáp án", {"Các giá trị x cần loại": "-3,2",
                                 "Tử của kết quả cuối": "x-2", "Mẫu của kết quả cuối": "x+3"})
        click(app, "Kiểm tra điều kiện", {"Các giá trị x cần loại": "2,3"})
        click(app, "Mở gợi ý tiếp theo")
        app = resume()
        click(app, "Kiểm tra điều kiện", {"Các giá trị x cần loại": "-1,2,3"})
        click(app, "Kiểm tra bước", {"Dòng biến đổi": "(x-3)/(x-2)"})
        self.assertFalse(any("gợi ý" in button.label.lower() for button in app.button))
        click(app, "Nộp đáp án", {"Các giá trị x cần loại": "-2,1,4",
                                 "Tử của kết quả cuối": "x-1", "Mẫu của kết quả cuối": "x+2"})
        _, state, *_ = load_participant(token)
        self.assertEqual(state["index"], 3)
        people = participant_states(code)
        rows = fraction_rows(code, manifest, people)
        row = rows[0]
        self.assertEqual((row["pre_domain"], row["pre_result"], row["post"]), ("Chưa đạt", "Đạt", "Đạt"))
        self.assertEqual((row["fixed"], row["guided_repairs"]), (1, 1))
        self.assertNotEqual(row["participant"], token)
        trace = trial_trace(code, manifest)
        self.assertTrue(all(event["module"] == "Phân thức đại số" for event in trace))
        sheet = load_workbook(BytesIO(experiment_workbook(
            progress_rows(people, rows, manifest), rows, trace, outcome_labels={**REPORT_LABELS, **OUTCOME_LABELS}
        )))["Kết quả theo kỹ năng"]
        self.assertIn("ĐKXĐ trước", list(sheet.values)[0])
        self.assertNotIn(token, str(list(sheet.values)))
        teacher.run()
        self.assertFalse(teacher.exception)
        self.assertTrue(any(item.label == "Tải Excel dữ liệu thử nghiệm" for item in teacher.get("download_button")))
