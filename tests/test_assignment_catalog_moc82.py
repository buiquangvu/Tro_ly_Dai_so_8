from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from experiments.fraction_pilot import choose, click, widget
from experiments.usability_pilot import signup_and_practice
from practice.classrooms import (
    class_assignments, create_class, create_teacher, publish_assignment,
    teacher_classes, teacher_login, teacher_published_assignments,
)
from practice.schools import (
    create_school, create_school_class, create_school_teacher, create_year,
    provision_school_admin, school_login, school_published_assignments,
)

APP = Path(__file__).resolve().parents[1] / "app.py"
PASSWORD = "synthetic-pass-82"


class AssignmentCatalogTest(TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        env = patch.dict("os.environ", {"ALGEBRA_PRACTICE_DB": str(Path(folder.name) / "test.sqlite3")})
        env.start()
        self.addCleanup(env.stop)

    def seed_school(self, suffix):
        school = create_school(f"Trường {suffix}")
        provision_school_admin(school, f"admin-{suffix}", PASSWORD)
        admin = school_login(f"admin-{suffix}", PASSWORD)
        year = create_year(admin, 2026)
        name = f"gv-{suffix}"
        create_school_teacher(admin, name, PASSWORD)
        teacher = teacher_login(name, PASSWORD)
        classroom = create_school_class(admin, "8A", year, name)
        return admin, year, teacher, classroom

    def test_school_list_is_scoped_and_filters_published_assignments(self):
        admin, year, teacher, classroom = self.seed_school("82a")
        _, other_year, other_teacher, other_classroom = self.seed_school("82b")
        published = publish_assignment(teacher, classroom, "Hiện hành", ["A16", "P01"], 1)
        publish_assignment(teacher, classroom, "Bản nháp", ["A16"], 1, draft=True)
        publish_assignment(other_teacher, other_classroom, "Ngoài trường", ["A16"], 1)
        signup_and_practice(teacher_classes(teacher)[0]["join_code"])
        rows = school_published_assignments(admin, year_id=year, class_id=classroom, teacher=teacher[0])
        self.assertEqual([(row["id"], row["problem_codes"], row["completed"]) for row in rows],
                         [(published, "A16, P01", 1)])
        self.assertEqual(school_published_assignments(admin, year_id=other_year), [])
        self.assertEqual(school_published_assignments(admin, teacher=other_teacher[0]), [])
        with self.assertRaises(PermissionError):
            school_published_assignments(admin, class_id=other_classroom)
        with self.assertRaises(PermissionError):
            teacher_published_assignments(other_teacher, classroom)

        app = AppTest.from_file(APP, default_timeout=30).run()
        app.sidebar.selectbox(key="workspace_role").set_value("Quản trị trường").run()
        click(app, "Đăng nhập quản trị trường", {
            "Tên đăng nhập quản trị trường": admin[0], "Mật khẩu tài khoản trường": PASSWORD,
        })
        widget(app.radio, "Quản lý trường").set_value("Danh sách bài").run()
        self.assertFalse(app.exception)
        self.assertNotIn("Chọn bài để giao", [button.label for button in app.button])
        widget(app.radio, "Nội dung danh sách bài").set_value("Bài đã giao").run()
        self.assertFalse(app.exception)
        self.assertEqual(app.dataframe[0].value["Tên bộ bài"].tolist(), ["Hiện hành"])
        self.assertEqual(app.dataframe[0].value["Lượt hoàn thành"].tolist(), [1])

    def test_teacher_picks_catalog_item_and_opens_published_report(self):
        create_teacher("gv-doc-lap82", PASSWORD)
        teacher = teacher_login("gv-doc-lap82", PASSWORD)
        classroom = create_class(teacher, "8A độc lập")
        app = AppTest.from_file(APP, default_timeout=30).run()
        app.sidebar.selectbox(key="workspace_role").set_value("Giáo viên").run()
        click(app, "Đăng nhập giáo viên", {
            "Tên đăng nhập giáo viên": teacher[0], "Mật khẩu tài khoản giáo viên": PASSWORD,
        })
        app.sidebar.selectbox(key="teacher_class_section").set_value("Danh sách bài").run()
        self.assertFalse(app.exception)
        app.text_input(key="bank_search").set_value("A16").run()
        choose(app, "Bài cần chọn để giao", "A16")
        click(app, "Chọn bài để giao")
        self.assertEqual(widget(app.multiselect, "Bài trong ngân hàng").value, ["A16"])
        click(app, "Giao bài cho lớp", {"Tên bài giao": "Bộ bài mẫu"})
        assignment = class_assignments(teacher, classroom)[0]["id"]
        app.sidebar.selectbox(key="teacher_class_section").set_value("Danh sách bài").run()
        widget(app.radio, "Nội dung danh sách bài").set_value("Bài đã giao").run()
        self.assertEqual(app.dataframe[0].value["Mã bài"].tolist(), ["A16"])
        click(app, "Mở báo cáo bộ bài")
        self.assertEqual(widget(app.selectbox, "Bài giao cần xem").value, assignment)
