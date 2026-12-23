import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from guidance.fraction_levels import ALTERNATIVE_PROMPTS, LEVEL_GUIDANCE

APP = Path(__file__).resolve().parents[1] / "app.py"


class FractionLevelsTest(unittest.TestCase):
    def test_free_practice_curated_ai_and_three_levels(self):
        self.assertEqual(set(ALTERNATIVE_PROMPTS), set(LEVEL_GUIDANCE))
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, {
            "ALGEBRA_PRACTICE_DB": str(Path(folder) / "test.sqlite3"),
            "OPENAI_API_KEY": "fake-key", "OPENAI_HINT_MODEL": "fake-model",
        }):
            app = AppTest.from_file(APP, default_timeout=20).run()
            app.radio(key="module_choice").set_value("P").run()
            app.selectbox(key="fraction_group").set_value("divide").run()

            def click(label, answer=None):
                if answer is not None:
                    next(field for field in app.text_input if field.label == "Các giá trị x cần loại").set_value(answer)
                next(button for button in app.button if button.label == label).click().run()
                self.assertFalse(app.exception)

            click("Kiểm tra điều kiện", "2, 3")
            with patch("guidance.ai_hints.request_choice", return_value="B") as request:
                click("Gợi ý AI phân thức")
            self.assertEqual(request.call_args.args[2]["B"], ALTERNATIVE_PROMPTS["division_condition"])
            self.assertEqual(set(request.call_args.args[1]), {"problem", "skill", "stage", "error_code", "attempt"})
            self.assertTrue(any("Mức 1 · Gợi mở" in caption.value for caption in app.caption))
            click("Mở gợi ý phân thức")
            click("Mở gợi ý phân thức")
            self.assertTrue(any("Mức 3 · Tự kiểm tra" in caption.value for caption in app.caption))
            self.assertFalse(any(button.label == "Mở gợi ý phân thức" for button in app.button))
            click("Kiểm tra điều kiện", "-1, 2, 3")
            self.assertEqual(app.session_state["fraction_guest_P28"][1]["hf_repaired_after"], 1)
