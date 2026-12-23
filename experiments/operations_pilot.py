"""Verify backup, restart, recovery and role boundaries on disposable data."""

import json
import os
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from experiments.fraction_pilot import click, compare_row, widget
from experiments.fraction_rollout import require, run_drill
from experiments.trials import class_rounds, join_round, load_participant
from experiments.usability_pilot import (
    STUDENT_NAME, STUDENT_PASSWORD, TEACHER_NAME, TEACHER_PASSWORD,
    check_trial_exports, open_class_trial, open_workspace, resume_trial, setup_teacher, signup_and_practice,
)
from practice.backup import restore, snapshot, verify_database
from practice.classrooms import create_class, create_teacher, teacher_login
from practice.schools import (
    create_school, issue_teacher_invitation, list_teacher_invitations, provision_school_admin, school_login,
)
from practice.student_accounts import student_display_name


def probe():
    # A fresh Python process logs in again and reads the same persistent file.
    teacher = open_workspace("Giáo viên")
    click(teacher, "Đăng nhập giáo viên", {
        "Tên đăng nhập giáo viên": TEACHER_NAME, "Mật khẩu tài khoản giáo viên": TEACHER_PASSWORD,
    })
    click(teacher, "Mở báo cáo bài giao")
    assignment = compare_row(teacher, "Tải CSV tiến độ lớp", ("Mã bài", "Tiến độ"))
    teacher.sidebar.selectbox(key="teacher_class_section").set_value("Đợt thử nghiệm").run()
    code = widget(teacher.selectbox, "Đợt đang xem").value
    trial = check_trial_exports(teacher)

    learner = open_workspace("Học sinh")
    click(learner, "Đăng nhập học sinh")
    click(learner, "Đăng nhập", {
        "Tên đăng nhập học sinh": STUDENT_NAME, "Mật khẩu học sinh": STUDENT_PASSWORD,
    })
    identity = learner.session_state.student_identity
    learner.radio(key="student_mode").set_value("Thử nghiệm").run()
    click(learner, "Vào đợt", {"Mã đợt": code})
    require(any("hoàn thành quy trình" in item.value for item in learner.success), "Mất tiến độ thử nghiệm.")
    token = learner.session_state.trial_token
    require(load_participant(token) is None and join_round(code) is None, "Khách truy cập được đợt của lớp.")

    outsider = teacher_login("gv-truong-khac", "synthetic-80-pass")
    try:
        class_rounds(outsider, teacher.selectbox(key="teacher_class_picker").value)
    except PermissionError:
        pass
    else:
        raise RuntimeError("Giáo viên ngoài lớp truy cập được đợt.")
    admin = school_login("admin-truong-khac", "synthetic-80-pass")
    require(list_teacher_invitations(admin) == [], "Quản trị ngoài trường thấy lời mời.")
    return {
        "bai_giao": assignment, "thu_nghiem": trial, "da_hoan_thanh_sau_dang_nhap_lai": True,
        "ten_hien_thi_duoc_khoi_phuc": student_display_name(identity) == "Học sinh diễn tập",
        "kiem_tra_ngoai_pham_vi": 4,
    }


def run_probe(database):
    result = subprocess.run(
        [sys.executable, "-m", "experiments.operations_pilot", "--probe"],
        env={**os.environ, "ALGEBRA_PRACTICE_DB": str(database)},
        capture_output=True, text=True, encoding="utf-8", timeout=60,
    )
    if result.returncode:
        raise RuntimeError(result.stderr)
    return json.loads(result.stdout)


def run_pilot():
    with TemporaryDirectory(prefix="lily-operations-80-") as folder:
        base = Path(folder)
        live, backup, restored = [base / f"{name}.sqlite3" for name in ("live", "backup", "restored")]
        with patch.dict(os.environ, {"ALGEBRA_PRACTICE_DB": str(live), "PYTHONIOENCODING": "utf-8"}):
            teacher, invite = setup_teacher()
            learner = signup_and_practice(invite)
            code = open_class_trial(teacher)
            resume_trial(code, learner)
            outsider_school = create_school("Trường ngoài phạm vi")
            provision_school_admin(outsider_school, "admin-truong-khac", "synthetic-80-pass")
            create_teacher("gv-truong-khac", "synthetic-80-pass")
            create_class(teacher_login("gv-truong-khac", "synthetic-80-pass"), "8B")
            main_admin = school_login("admin-dien-tap", "admin-synthetic-78")
            issue_teacher_invitation(main_admin, "gv-chua-kich-hoat")
            counts = snapshot(live, backup)
            require(restore(backup, restored) == counts == verify_database(restored), "Số dòng thay đổi.")
            restarted = run_probe(live)
            recovered = run_probe(restored)
            require(restarted == recovered and recovered["ten_hien_thi_duoc_khoi_phuc"],
                    "Báo cáo, đăng nhập hoặc hồ sơ khác sau phục hồi.")
        fraction = run_drill(1, 2)
    return {
        "du_lieu": "Giả lập · SQLite local", "kiem_tra_khoi_dong_lai_va_phuc_hoi": recovered,
        "bao_cao_truoc_sau_phuc_hoi_khop": True, "so_dong_ban_sao": counts,
        "dien_tap_phan_thuc": {"luot_dong_thoi": fraction["phien_dong_thoi"],
                               "ca_phan_quyen": fraction["ca_phan_quyen_moi_co_so_du_lieu"]},
    }


if __name__ == "__main__":
    print(json.dumps(probe() if sys.argv[1:] == ["--probe"] else run_pilot(), ensure_ascii=False, indent=2))
