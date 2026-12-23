import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from algebra.exercise_catalog import CATALOG, catalog_filter
from algebra.fraction_independent import PAIRS
from algebra.problems import PROBLEMS
from practice.classrooms import class_assignments, create_class, create_teacher, join_class, teacher_classes, teacher_login

from practice.student_accounts import authenticate, create_student

ROOT = Path(__file__).resolve().parents[1]


class ExerciseCatalogTest(unittest.TestCase):
    def test_catalog_filters_and_pair_ids(self):
        self.assertEqual(len(CATALOG), len(PROBLEMS) + 92)
        self.assertEqual(len(catalog_filter(module="P")), 92)
        self.assertEqual(set(catalog_filter(module="P", paired_only=True)), set(PAIRS))
        self.assertEqual(catalog_filter(query="p28-i"), ["P28"])
        self.assertEqual(catalog_filter(module="P", skill="fraction.divide", level="Thử thách"), ["P76"])
        self.assertEqual(catalog_filter(query="P28-PRE"), [])

    def test_system_catalog_shows_fraction_descriptions(self):
        app = AppTest.from_string("from ui.teacher import show_bank_catalog\nshow_bank_catalog()").run()
        next(field for field in app.selectbox if field.label == "Mô đun").set_value("P").run()
        app.text_input(key="bank_search").set_value("P28-I").run()
        self.assertFalse(app.exception)
        row = app.dataframe[0].value.iloc[0]
        self.assertEqual((row["Mã bài luyện"], row["Mã bài độc lập"], row["Mô đun"]),
                         ("P28", "P28-I", "Phân thức đại số"))

    def test_teacher_keeps_selection_across_filters_and_publishes(self):
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, {
            "ALGEBRA_PRACTICE_DB": str(Path(folder) / "test.sqlite3"),
        }):
            create_teacher("gv-bank", "teacher-password")
            teacher = teacher_login("gv-bank", "teacher-password")
            classroom = create_class(teacher, "8A")
            app = AppTest.from_file(ROOT / "app.py", default_timeout=30).run()
            app.sidebar.selectbox(key="workspace_role").set_value("Giáo viên").run()
            app.text_input[0].set_value("gv-bank")
            app.text_input[1].set_value("teacher-password")
            self.click(app, "Đăng nhập giáo viên")
            app.sidebar.selectbox(key="teacher_class_section").set_value("Giao bài").run()
            self.choose(app, "Mô đun giao bài", "P")
            next(field for field in app.text_input if field.label == "Tìm mã bài giao").set_value("P28-I").run()
            self.choose(app, "Xem đề trước khi giao", "P28")
            self.assertTrue(any("P28-I" in item.value for item in app.caption))
            selected = lambda: next(item for item in app.multiselect if item.label == "Bài trong ngân hàng")
            selected().set_value(["P28"]).run()
            self.choose(app, "Mô đun giao bài", "A")
            next(field for field in app.text_input if field.label == "Tìm mã bài giao").set_value("A16").run()
            self.assertEqual(selected().value, ["P28"])
            selected().set_value(["P28", "A16"]).run()
            next(field for field in app.text_input if field.label == "Tên bài giao").set_value("Hai mô đun")
            self.click(app, "Giao bài cho lớp")
            self.assertTrue(any(row["title"] == "Hai mô đun" for row in class_assignments(teacher, classroom)))
            self.assertFalse(app.error)
            create_student("hs-bank", "student-password")
            student = authenticate("hs-bank", "student-password")
            join_class(student, teacher_classes(teacher)[0]["join_code"])
            app.sidebar.selectbox(key="teacher_class_section").set_value("Tiến độ & giao ôn").run()
            self.click(app, "Chọn các bài này trong ngân hàng")
            self.assertEqual(app.selectbox(key="teacher_class_picker").value, classroom)
            self.assertEqual(set(selected().value), {"A16", "P28"})

    def click(self, app, label):
        next(button for button in app.button if button.label == label).click().run()
        self.assertFalse(app.exception)

    def choose(self, app, label, value):
        next(field for field in app.selectbox if field.label == label).set_value(value).run()
        self.assertFalse(app.exception)
