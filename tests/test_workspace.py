"""Kiểm thử khu vực chung và đề xuất cá nhân."""

from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from tests import test_acceptance
from algebra.recommendations import difficulty, recommend


class WorkspaceTest(test_acceptance.WorkflowTest):
    def test_recommendation_paths(self):
        def row(code, status, errors=0):
            return {
                "problem_id": code, "skill": "A_DIST", "status": status,
                "submissions": 1, "input_errors": 0, "incorrect_steps": errors,
            }

        code, label, _ = recommend([row("A01", "Chưa hoàn thành", 1)], "A01")
        self.assertEqual((code, label), ("A62", "Củng cố"))
        history = [row("IA04", "Đạt"), row("A04", "Hoàn thành"), row("A01", "Hoàn thành")]
        code, label, _ = recommend(history, "A04")
        self.assertEqual(label, "Nâng mức")
        self.assertIn(difficulty(code), ("Vận dụng", "Nâng cao"))

    def test_combined_navigation_and_history(self):
        path = str(self.directory / "app.py")
        app = AppTest.from_file(path).run()

        def click(label):
            next(button for button in app.button if button.label == label).click().run()
            self.assertFalse(app.exception)

        app.text_input[0].set_value("2(x-2)^2")
        click("Kiểm tra")
        session_id = app.session_state.session_id
        click("Mở bài được đề xuất")
        self.assertTrue(any("B06" in caption.value for caption in app.caption))

        app.selectbox(key="difficulty_choice").set_value("Nâng cao").run()
        self.assertFalse(app.exception)
        self.assertTrue(any("B16" in caption.value for caption in app.caption))
        with patch.dict("os.environ", {"ADMIN_PASSWORD": "testing-password"}):
            app.sidebar.selectbox(key="workspace_role").set_value("Giáo viên").run()
            self.assertFalse(app.exception)
            self.assertFalse(app.dataframe)
            self.assertTrue(any(button.label == "Đăng nhập giáo viên" for button in app.button))
            app.sidebar.selectbox(key="workspace_role").set_value("Quản trị").run()
            app.text_input[0].set_value("testing-password")
            click("Mở trang quản trị")
            next(radio for radio in app.radio if radio.label == "Quản trị").set_value("Báo cáo lượt khách").run()
            self.assertTrue(any(radio.label == "Báo cáo" for radio in app.radio))
            app.sidebar.selectbox(key="workspace_role").set_value("Học sinh").run()
            self.assertFalse(app.exception)
            self.assertEqual(app.session_state.session_id, session_id)

        fresh = AppTest.from_file(path).run()
        self.assertNotEqual(fresh.session_state.session_id, session_id)
        fresh.sidebar.text_input[0].set_value(session_id)
        next(button for button in fresh.button if button.label == "Nạp lịch sử").click().run()
        self.assertFalse(fresh.exception)
        self.assertEqual(fresh.session_state.session_id, session_id)
        self.assertTrue(any(button.label == "Mở bài được đề xuất" for button in fresh.button))
