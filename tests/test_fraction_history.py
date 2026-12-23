import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from algebra.fractions import BY_CODE
from ui.fraction_ui import fresh
from practice.fraction_progress import read_personal_progress, save_progress
from practice.student_accounts import authenticate, create_student

APP = Path(__file__).resolve().parents[1] / "app.py"


class FractionHistoryTest(unittest.TestCase):
    def test_guest_progress_and_resume_from_other_skill(self):
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, {
            "ALGEBRA_PRACTICE_DB": str(Path(folder) / "test.sqlite3"),
        }):
            app = AppTest.from_file(APP, default_timeout=20).run()
            app.radio(key="module_choice").set_value("P").run()
            app.selectbox(key="fraction_group").set_value("divide").run()
            for value in ("2, 3", "-1, 2, 3"):
                next(field for field in app.text_input if field.label == "Các giá trị x cần loại").set_value(value)
                next(button for button in app.button if button.label == "Kiểm tra điều kiện").click().run()
                self.assertFalse(app.exception)
            self.assertEqual(app.session_state["fraction_guest_P28"][1]["personal_error_counts"],
                             {"F_DOMAIN_DIVISOR_ZERO": 1})
            app.selectbox(key="fraction_group").set_value("mixed").run()
            next(button for button in app.button if button.label == "Tiếp tục bài dở · P28").click().run()
            self.assertFalse(app.exception)
            self.assertEqual(app.selectbox(key="fraction_code").value, "P28")
            self.assertTrue(any(button.label == "Kiểm tra nghịch đảo" for button in app.button))
            app.selectbox(key="fraction_history_status").set_value("Đang làm").run()
            self.assertEqual(app.dataframe[0].value["Mã bài"].tolist(), ["P28"])

    def test_old_personal_state_is_scoped_and_shows_independent_result(self):
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, {
            "ALGEBRA_PRACTICE_DB": str(Path(folder) / "test.sqlite3"),
        }):
            for username in ("hs-hist", "hs-other"):
                create_student(username, "student-password")
            first = authenticate("hs-hist", "student-password")
            other = authenticate("hs-other", "student-password")
            save_progress(first, "P28", 0, {"status": "complete", "independent": {"domain": "missing_domain", "result": "complete"}})
            self.assertEqual(set(read_personal_progress(first)), {"P28"})
            self.assertEqual(read_personal_progress(other), {})
            save_progress(first, "P29", 0, {**fresh(BY_CODE["P29"]), "attempts": 1})
            app = AppTest.from_file(APP, default_timeout=20).run()
            next(button for button in app.button if button.label == "Đăng nhập học sinh").click().run()
            for label, value in (("Tên đăng nhập học sinh", "hs-hist"), ("Mật khẩu học sinh", "student-password")):
                next(field for field in app.text_input if field.label == label).set_value(value)
            next(button for button in app.button if button.label == "Đăng nhập").click().run()
            next(button for button in app.button if button.label == "Tiếp tục bài phân thức · P29").click().run()
            self.assertEqual(app.session_state.fraction_code, "P29")
            app.selectbox(key="fraction_history_status").set_value("Hoàn thành").run()
            self.assertFalse(app.exception)
            self.assertEqual(app.dataframe[0].value["Độc lập · Điều kiện"].tolist(), ["Chưa đạt"])
            self.assertEqual(app.dataframe[0].value["Độc lập · Kết quả"].tolist(), ["Đạt"])
