import os
import sqlite3
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from threading import Barrier
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from practice.backup import restore, snapshot, verify_database
from practice.classrooms import (
    assignment_results, join_class, open_task,
    publish_assignment, teacher_classes, teacher_login, transfer_class,
)
from practice.schools import (
    create_school, create_school_class, create_school_teacher, create_year, provision_school_admin,
    school_login, school_update_teacher,
)
from practice.session_log import PracticeChangedError, connect, read_events, record_event
from practice.student_accounts import authenticate, create_student


class OperationsTest(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.root = Path(self.folder.name)
        self.database = self.root / "current.sqlite3"
        env = patch.dict(os.environ, {"ALGEBRA_PRACTICE_DB": str(self.database)})
        env.start()
        self.addCleanup(env.stop)

    def classroom(self, suffix):
        school = create_school(f"Trường thử {suffix}")
        provision_school_admin(school, f"admin-{suffix}", "school-admin-pass")
        admin = school_login(f"admin-{suffix}", "school-admin-pass")
        year = create_year(admin, 2026)
        create_school_teacher(admin, f"gv-{suffix}", "teacher-password")
        teacher = teacher_login(f"gv-{suffix}", "teacher-password")
        class_id = create_school_class(admin, "8A", year, teacher[0])
        invite = next(row["join_code"] for row in teacher_classes(teacher) if row["id"] == class_id)
        assignment = publish_assignment(teacher, class_id, "Ôn đa thức", ["A16"], 1)
        return teacher, class_id, invite, assignment

    def student_task(self, username, invite, assignment):
        create_student(username, "student-password")
        student = authenticate(username, "student-password")
        join_class(student, invite)
        run = open_task(student, assignment, "A16")
        identity = dict(student_revision=student[2], assigned_task=(assignment, "A16"))
        prior = record_event(student[1], run, "A16", "problem_started", 0, **identity)
        return student, run, {**identity, "expected_event_id": prior}

    def complete(self, prepared):
        student, run, options = prepared
        return record_event(student[1], run, "A16", "submission", 1, status="complete",
                            submitted_step="3x^2+7x-8", **options)

    def test_snapshot_and_restore_fixture(self):
        teacher, class_id, invite, assignment = self.classroom("one")
        with closing(connect()) as writer:
            self.assertEqual(writer.execute("PRAGMA journal_mode=WAL").fetchone()[0], "wal")
            task = self.student_task("hs01", invite, assignment)
            self.complete(task)
            backup = self.root / "backup.sqlite3"
            counts = snapshot(self.database, backup)
        self.assertEqual(counts["student_accounts"], 1)
        self.assertEqual(counts["classrooms"], 1)
        self.assertEqual(counts["assignments"], 1)
        self.assertEqual(counts["class_runs"], 1)
        self.assertEqual(counts["events"], 3)
        with self.assertRaises(FileExistsError):
            snapshot(self.database, backup)
        with self.assertRaises(ValueError):
            restore(backup, self.database)
        restored = self.root / "restored.sqlite3"
        self.assertEqual(restore(backup, restored), counts)
        self.assertEqual(verify_database(restored), counts)
        with patch.dict(os.environ, {"ALGEBRA_PRACTICE_DB": str(restored)}):
            self.assertEqual(authenticate("hs01", "student-password")[1], task[0][1])
            self.assertEqual(assignment_results(teacher, class_id, assignment)[0]["status"], "Hoàn thành")
            self.assertEqual([row["event_type"] for row in read_events(task[0][1], run_id=task[1])],
                             ["problem_started", "submission", "completed"])

    def test_corrupt_source_leaves_no_output(self):
        source, dest = self.root / "invalid.sqlite3", self.root / "output.sqlite3"
        source.write_text("invalid")
        with self.assertRaises(sqlite3.DatabaseError):
            snapshot(source, dest)
        self.assertFalse(dest.exists())
        self.assertEqual(list(self.root.glob(".lily-snapshot-*")), [])

    def test_32_submissions_across_two_schools_and_duplicate_tab(self):
        classes = [self.classroom("one"), self.classroom("two")]
        tasks = [self.student_task(f"hs{index:02}", classes[index % 2][2], classes[index % 2][3])
                 for index in range(32)]
        gate = Barrier(len(tasks))

        def submit(task):
            gate.wait(timeout=20)
            return self.complete(task)

        with ThreadPoolExecutor(max_workers=len(tasks)) as pool:
            self.assertEqual(len(set(pool.map(submit, tasks))), 32)
        for teacher, class_id, _, assignment in classes:
            rows = assignment_results(teacher, class_id, assignment)
            self.assertEqual(len(rows), 16)
            self.assertTrue(all(row["status"] == "Hoàn thành" and row["submissions"] == 1 for row in rows))
        self.assertEqual(verify_database(self.database)["events"], 96)

        shared = self.student_task("duplicate", classes[0][2], classes[0][3])
        gate = Barrier(2)

        def same_task(_):
            try:
                submit(shared)
                return "saved"
            except PracticeChangedError:
                return "stale"

        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertCountEqual(pool.map(same_task, range(2)), ["saved", "stale"])
        self.assertEqual(len(read_events(shared[0][1], run_id=shared[1])), 3)

    def test_audit_scope_and_failed_actions(self):
        teacher, class_id, _, _ = self.classroom("one")
        other, _, _, _ = self.classroom("two")
        with self.assertRaises(ValueError):
            transfer_class(class_id, other[0])
        with self.assertRaises(ValueError):
            create_student("hs-invalid", "short")
        school_admin = school_login("admin-one", "school-admin-pass")
        school_update_teacher(school_admin, teacher[0], password="replacement-pass")
        with closing(connect()) as db:
            entries = db.execute("SELECT role, actor, action, target, scope FROM admin_audit").fetchall()
        self.assertTrue(any(row[:4] == ("Quản trị trường", "admin-one", "Đặt lại mật khẩu giáo viên", teacher[0])
                            for row in entries))
        self.assertTrue(any(row[0:3] == ("Giáo viên", teacher[0], "Giao bài") and row[4] == class_id
                            for row in entries))
        self.assertFalse(any("replacement-pass" in row or "hs-invalid" in row for row in entries))
        self.assertFalse(any(row[2] == "Chuyển giáo viên phụ trách" for row in entries))


    def test_audit_view_only_after_system_login(self):
        self.classroom("one")
        root = Path(__file__).resolve().parents[1]
        with patch.dict(os.environ, {"ADMIN_PASSWORD": "system-admin-pass"}):
            app = AppTest.from_file(root / "app.py", default_timeout=20).run()
            app.sidebar.selectbox(key="workspace_role").set_value("Quản trị").run()
            self.assertFalse(any(item.label == "Tải CSV nhật ký quản trị" for item in app.get("download_button")))
            app.text_input[0].set_value("system-admin-pass")
            next(item for item in app.button if item.label == "Mở trang quản trị").click().run()
            next(item for item in app.radio if item.label == "Quản trị").set_value("Vận hành").run()
            self.assertFalse(app.exception)
            next(item for item in app.selectbox if item.label == "Vai trò thực hiện").set_value("Giáo viên").run()
            self.assertIn("Giao bài", app.dataframe[0].value["Thao tác"].tolist())

    def test_fraction_rollout_and_recovery(self):
        from experiments.fraction_rollout import run_drill

        result = run_drill(per_school=1, students=2)
        self.assertEqual(result["luot_hoan_thanh"], 4)
        self.assertEqual(result["sao_luu_khoi_phuc"]["class_fraction_progress"], 6)
        self.assertEqual(result["sao_luu_khoi_phuc"]["class_fraction_hints"], 2)
        self.assertEqual(result["theo_thao_tac"]["hoan_thanh"]["so_mau"], 4)
        self.assertEqual(result["ca_phan_quyen_moi_co_so_du_lieu"], 8)
        self.assertFalse(self.database.exists())

    def test_snapshot_refuses_invalid_fraction_json_and_orphan_event(self):
        from practice.classrooms import classroom_db

        teacher, class_id, invite, _ = self.classroom("fractions")
        assignment = publish_assignment(teacher, class_id, "Trừ phân thức", ["P20"], 1)
        create_student("hs01", "student-password")
        student = authenticate("hs01", "student-password")
        join_class(student, invite)
        run = open_task(student, assignment, "P20")
        record_event(student[1], run, "P20", "submission", 1, student_revision=student[2],
                     assigned_task=(assignment, "P20"), fraction_state={"domain": True})
        destination = self.root / "invalid-snapshot.db"
        with classroom_db(write=True) as db:
            db.execute("UPDATE class_fraction_progress SET state = '{'")
        with self.assertRaisesRegex(ValueError, "tiến độ phân thức"):
            snapshot(self.database, destination)
        self.assertFalse(destination.exists())
        with classroom_db(write=True) as db:
            db.execute("UPDATE class_fraction_progress SET state = '{}', event_id = -1")
        with self.assertRaisesRegex(ValueError, "Liên kết dữ liệu phân thức"):
            snapshot(self.database, destination)
        self.assertFalse(destination.exists())
