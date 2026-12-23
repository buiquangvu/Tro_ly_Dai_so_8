import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from experiments.trials import join_round, prepare_round, publish_round
from practice.backup import snapshot, verify_database
from practice.classrooms import create_class, create_teacher, register_student, teacher_classes, teacher_login
from practice.schools import create_school, issue_teacher_invitation, provision_school_admin, school_login


class BackupScopeTest(unittest.TestCase):
    def test_backup_counts_and_rejects_trial_missing_account_link(self):
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "practice.sqlite3"
            target = Path(folder) / "backup.sqlite3"
            with patch.dict("os.environ", {"ALGEBRA_PRACTICE_DB": str(source)}):
                create_teacher("gv-80", "teacher-password")
                teacher = teacher_login("gv-80", "teacher-password")
                classroom = create_class(teacher, "8A")
                invite = teacher_classes(teacher)[0]["join_code"]
                student, _ = register_student("hs-80", "Học sinh mẫu", "student-password", invite)
                school = create_school("Trường mẫu")
                provision_school_admin(school, "admin-80", "school-password")
                issue_teacher_invitation(school_login("admin-80", "school-password"), "gv-moi")
                code = publish_round(*prepare_round("Đợt mẫu", ["A_DIST"]), teacher=teacher, class_id=classroom)
                self.assertIsNotNone(join_round(code, student))
                counts = snapshot(source, target)
            for table in ("student_profiles", "teacher_invitations", "trial_classes", "trial_class_participants"):
                self.assertEqual(counts[table], 1)
            with closing(sqlite3.connect(target)) as db, db:
                db.execute("DELETE FROM trial_class_participants")
            with self.assertRaisesRegex(ValueError, "Thiếu liên kết tài khoản"):
                verify_database(target)
            self.assertEqual(verify_database(source), counts)
