"""Kiểm thử chọn mã gợi ý và đường dự phòng mà không gọi mạng."""

from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from tests import test_acceptance
from guidance.ai_hints import choose_hint, hint_catalog
from experiments.trials import create_round, join_round, list_rounds, load_participant, trial_rows


class AiHintTest(test_acceptance.WorkflowTest):
    def test_invalid_response_and_unavailable_service(self):
        options = hint_catalog()["A_DIST_01"][0]
        self.assertEqual(choose_hint(options, "", {})["source"], "Cố định")
        with patch("guidance.ai_hints.configured_model", return_value="test"):
            with patch("guidance.ai_hints.request_choice", return_value="Đáp án là..."):
                self.assertEqual(choose_hint(options, "test", {}), {"choice": "A", "source": "Dự phòng"})
            with patch("guidance.ai_hints.request_choice", side_effect=TimeoutError):
                self.assertEqual(choose_hint(options, "test", {}), {"choice": "A", "source": "Dự phòng"})

    def test_group_assignment_and_recorded_ai_choice(self):
        code = create_round("So sánh thử", ["A_DIST"], "test")
        fixed = join_round(code)
        ai = join_round(code)
        self.assertEqual(load_participant(fixed)[1]["group"], "Cố định")
        self.assertEqual(load_participant(ai)[1]["group"], "AI")
        app = AppTest.from_file(str(self.directory / "app.py")).run()
        app.radio(key="student_mode").set_value("Thử nghiệm").run()
        app.text_input[1].set_value(ai)

        def click(label):
            next(button for button in app.button if button.label == label).click().run()
            self.assertFalse(app.exception)

        def submit(text, label):
            app.text_input[0].set_value(text)
            click(label)

        click("Vào đợt")
        submit("6x^2-15x", "Nộp đáp án")
        submit("-6x^2", "Kiểm tra bước")
        with patch("guidance.ai_hints.configured_model", return_value="test"), patch(
            "guidance.ai_hints.request_choice", return_value="B"
        ) as call:
            click("Mở gợi ý tiếp theo")
            context = call.call_args.args[1]
            self.assertEqual(set(context), {"problem", "previous", "submitted", "error", "level"})
            self.assertNotIn(ai, str(context))
        self.assertTrue(any(hint_catalog()["A_DIST_01"][0]["B"] in item.value for item in app.info))
        submit("-6x^2-8x", "Kiểm tra bước")
        rows = trial_rows(code, list_rounds()[0][2])
        row = next(row for row in rows if row["group"] == "AI")
        self.assertEqual((row["ai"], row["fixed"], row["fallback"]), (1, 0, 0))
        self.assertEqual(row["hint_choices"], "1:B (AI)")

        teacher = AppTest.from_string("from ui.teacher import show_teacher\nshow_teacher()").run()
        teacher.radio[0].set_value("Đợt thử nghiệm").run()
        self.assertFalse(teacher.exception)
        self.assertEqual(set(next(table.value for table in teacher.dataframe if "Người tham gia" in table.value.columns)["Nhóm gợi ý"]), {"Cố định", "AI"})
