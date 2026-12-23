"""Workflow for system provisioners and scoped school administrators."""

import time
from datetime import date, datetime, timedelta, timezone

import streamlit as st

from practice.student_accounts import PASSWORD_POLICY

from practice.classrooms import list_teachers
from practice.schools import (
    attach_existing_teacher, attach_legacy_class, class_students, create_school,
    create_school_class, create_school_teacher, create_year, issue_teacher_invitation,
    list_school_admins, list_schools, list_teacher_invitations, move_student, revoke_teacher_invitation,
    provision_school_admin, school_admin_context, school_classes, school_legacy_classes,
    school_login, school_published_assignments, school_teachers, school_update_teacher, school_year_overview, school_years, set_school_admin_active, update_school_class,
)

from ui.assignment_schedule_ui import show_published_assignment_list
from ui.teacher import show_bank_catalog


def year_label(year):
    return f'{year["start_year"]}–{year["start_year"] + 1}'


def class_label(row):
    parts = [row["name"]]
    if row.get("school_name"):
        parts.extend((row["school_name"], year_label(row)))
    if row["archived"]:
        parts.append("Đã lưu trữ")
    return " · ".join(parts)


def system_schools():
    with st.form("new_school", clear_on_submit=True):
        name = st.text_input("Tên trường mới", max_chars=80)
        if st.form_submit_button("Tạo trường"):
            try:
                create_school(name)
                st.success("Đã tạo trường.")
            except ValueError as error:
                st.error(str(error))
    schools = {row["id"]: row["name"] for row in list_schools()}
    if not schools:
        return
    school = st.selectbox("Trường cần quản lý", list(schools), format_func=schools.__getitem__)
    with st.form("school_admin_provision", clear_on_submit=True):
        name = st.text_input("Tên quản trị trường", max_chars=32)
        password = st.text_input("Mật khẩu quản trị trường", type="password", max_chars=128, help=PASSWORD_POLICY)
        if st.form_submit_button("Cấp hoặc đặt lại tài khoản quản trị trường"):
            try:
                provision_school_admin(school, name, password)
                st.success("Đã cập nhật tài khoản quản trị trường.")
            except ValueError as error:
                st.error(str(error))
    admins = list_school_admins(school)
    if admins:
        username = st.selectbox("Tình trạng quản trị trường", list(admins),
                                format_func=lambda name: f"{name} · {'Đang hoạt động' if admins[name] else 'Đã khóa'}")
        if st.button("Khóa quản trị trường" if admins[username] else "Mở khóa quản trị trường"):
            set_school_admin_active(school, username, not admins[username])
            st.rerun()
    teachers = list(list_teachers())
    if teachers:
        teacher = st.selectbox("Giáo viên hiện có", teachers)
        if st.button("Gắn giáo viên vào trường"):
            try:
                attach_existing_teacher(school, teacher)
                st.success("Đã gắn giáo viên vào trường.")
            except ValueError as error:
                st.error(str(error))


def show_school_admin():
    identity = st.session_state.get("school_administrator")
    school = school_admin_context(identity)
    if not school:
        st.session_state.pop("school_administrator", None)
        with st.form("school_login", clear_on_submit=True):
            name = st.text_input("Tên đăng nhập quản trị trường", max_chars=32)
            password = st.text_input("Mật khẩu tài khoản trường", type="password", max_chars=128)
            if st.form_submit_button("Đăng nhập quản trị trường"):
                if identity := school_login(name, password):
                    st.session_state.school_administrator = identity
                    st.rerun()
                st.error("Không đăng nhập được. Kiểm tra thông tin hoặc thử lại sau.")
        return
    st.subheader(school["name"])
    if st.button("Đăng xuất quản trị trường"):
        st.session_state.pop("school_administrator", None)
        st.rerun()
    section = st.radio("Quản lý trường", ["Tổng quan", "Năm học và lớp", "Giáo viên", "Chuyển học sinh", "Danh sách bài"], horizontal=True)
    try:
        if section == "Tổng quan":
            show_year_overview(identity)
        elif section == "Giáo viên":
            show_teachers(identity)
        elif section == "Danh sách bài":
            show_school_assignment_list(identity)
        elif section == "Chuyển học sinh":
            show_transfer(identity)
        else:
            show_years_and_classes(identity)
    except (PermissionError, ValueError) as error:
        st.error(str(error))


def show_school_assignment_list(identity):
    section = st.radio("Nội dung danh sách bài", ["Ngân hàng bài", "Bài đã giao"], horizontal=True)
    if section == "Ngân hàng bài":
        show_bank_catalog()
        return
    years = {row["id"]: row for row in school_years(identity)}
    first, second, third = st.columns(3)
    year = first.selectbox("Năm học của bài giao", [None, *years],
                           format_func=lambda key: year_label(years[key]) if key else "Tất cả năm học")
    classes = school_classes(identity, year)
    teachers = sorted({row["teacher"] for row in classes})
    teacher = second.selectbox("Giáo viên của bài giao", [None, *teachers],
                               format_func=lambda name: name or "Tất cả giáo viên")
    classes = {row["id"]: row for row in classes if teacher is None or row["teacher"] == teacher}
    classroom = third.selectbox("Lớp của bài giao", [None, *classes],
                                format_func=lambda key: class_label(classes[key]) if key else "Tất cả lớp")
    rows = school_published_assignments(identity, year_id=year, class_id=classroom, teacher=teacher)
    show_published_assignment_list(rows)


def show_year_overview(identity):
    years = {row["id"]: row for row in school_years(identity)}
    if not years:
        st.info("Mở Năm học và lớp để tạo năm học đầu tiên.")
        return
    year = st.selectbox("Năm học tổng quan", list(years), format_func=lambda key: year_label(years[key]))
    rows = school_year_overview(identity, year)
    active = [row for row in rows if not row["archived"]]
    classes, teachers, assignments = st.columns(3)
    classes.metric("Lớp đang hoạt động", len(active))
    teachers.metric("Giáo viên phụ trách lớp đang hoạt động", len({row["teacher"] for row in active}))
    assignments.metric("Bộ bài đã giao trong năm", sum(row["assignment_count"] for row in rows))
    if not rows:
        st.caption("Năm học này chưa có lớp.")
        return
    st.dataframe([
        {"Lớp": row["name"], "Giáo viên": row["teacher"],
         "Trạng thái": "Đã lưu trữ" if row["archived"] else "Đang hoạt động",
         "Học sinh đang trong lớp": row["member_count"], "Bộ bài đã giao": row["assignment_count"]}
        for row in rows
    ], hide_index=True)


def invitation_time(timestamp):
    return datetime.fromtimestamp(timestamp, timezone(timedelta(hours=7))).strftime("%d/%m/%Y %H:%M")


def invitation_status(row, now):
    if row["consumed_at"] is not None:
        return "Đã dùng"
    if row["revoked_at"] is not None:
        return "Đã thu hồi"
    return "Còn hiệu lực" if row["expires_at"] > now else "Hết hạn"


def show_teacher_invitations(identity):
    st.subheader("Lời mời kích hoạt giáo viên")
    with st.form("issue_teacher_invitation"):
        name = st.text_input("Tên đăng nhập ghi trên lời mời", max_chars=32)
        days = st.selectbox("Thời hạn lời mời", [1, 3, 7], index=1, format_func=lambda day: f"{day} ngày")
        if st.form_submit_button("Tạo lời mời", type="primary"):
            try:
                code, expires_at = issue_teacher_invitation(identity, name, days)
            except ValueError as error:
                st.error(str(error))
            else:
                st.success(f"Đã tạo lời mời, hết hạn {invitation_time(expires_at)} (giờ Việt Nam).")
                st.caption("Sao chép mã và gửi riêng cùng tên đăng nhập cho giáo viên. Mã chỉ hiển thị ở lần tạo này.")
                st.code(code, language=None)
    invitations = list_teacher_invitations(identity)
    if not invitations:
        return
    now = int(time.time())
    st.dataframe([
        {"Tên đăng nhập": row["username"], "Hết hạn (giờ Việt Nam)": invitation_time(row["expires_at"]),
         "Trạng thái": invitation_status(row, now)}
        for row in invitations
    ], hide_index=True)
    active = {row["id"]: row["username"] for row in invitations if invitation_status(row, now) == "Còn hiệu lực"}
    if active:
        with st.form("revoke_teacher_invitation"):
            selected = st.selectbox("Lời mời cần thu hồi", list(active), format_func=active.__getitem__)
            if st.form_submit_button("Thu hồi lời mời"):
                revoke_teacher_invitation(identity, selected)
                st.rerun()


def show_teachers(identity):
    show_teacher_invitations(identity)
    with st.expander("Cấp tài khoản trực tiếp"), st.form("new_scoped_teacher", clear_on_submit=True):
        username = st.text_input("Tên đăng nhập giáo viên mới", max_chars=32)
        password = st.text_input("Mật khẩu ban đầu của giáo viên", type="password", max_chars=128, help=PASSWORD_POLICY)
        if st.form_submit_button("Tạo giáo viên của trường"):
            create_school_teacher(identity, username, password)
            st.success("Đã tạo tài khoản giáo viên.")
    teachers = school_teachers(identity)
    if not teachers:
        return
    teacher = st.selectbox("Giáo viên của trường", list(teachers),
                           format_func=lambda name: f'{name} · {"Đang hoạt động" if teachers[name] else "Đã khóa"}')
    if st.button("Khóa giáo viên" if teachers[teacher] else "Mở khóa giáo viên"):
        school_update_teacher(identity, teacher, active=not teachers[teacher])
        st.rerun()
    with st.form("school_teacher_reset", clear_on_submit=True):
        password = st.text_input("Mật khẩu thay thế", type="password", max_chars=128, help=PASSWORD_POLICY)
        if st.form_submit_button("Đặt lại mật khẩu giáo viên"):
            school_update_teacher(identity, teacher, password=password)
            st.success("Đã đặt lại mật khẩu.")


def show_years_and_classes(identity):
    with st.form("school_add_year", clear_on_submit=True):
        start = st.number_input("Năm bắt đầu", min_value=2000, max_value=2100, value=date.today().year, step=1)
        if st.form_submit_button("Tạo năm học"):
            create_year(identity, start)
            st.success("Đã tạo năm học.")
    years = {row["id"]: row for row in school_years(identity)}
    if not years:
        st.caption("Tạo năm học để mở lớp.")
        return
    year = st.selectbox("Năm học", list(years), format_func=lambda key: year_label(years[key]))
    teachers = [name for name, active in school_teachers(identity).items() if active]
    if teachers:
        with st.form("school_new_class", clear_on_submit=True):
            name = st.text_input("Tên lớp mới của trường", max_chars=80)
            teacher = st.selectbox("Giáo viên phụ trách", teachers)
            if st.form_submit_button("Tạo lớp của trường"):
                create_school_class(identity, name, year, teacher)
                st.success("Đã tạo lớp.")
    legacy = {row["id"]: row for row in school_legacy_classes(identity)}
    if legacy:
        with st.expander("Tiếp nhận lớp Mốc 45"):
            key = st.selectbox("Lớp cũ", list(legacy),
                               format_func=lambda item: f'{legacy[item]["name"]} · {legacy[item]["teacher"]}')
            if st.button("Gắn lớp cũ vào năm học"):
                attach_legacy_class(identity, key, year)
                st.rerun()
    classes = {row["id"]: row for row in school_classes(identity, year)}
    if not classes:
        return
    class_id = st.selectbox("Lớp cần quản lý", list(classes), format_func=lambda key: class_label(classes[key]))
    row = classes[class_id]
    st.caption(f'Giáo viên phụ trách · {row["teacher"]}')
    if st.button("Mở lại lớp của trường" if row["archived"] else "Lưu trữ lớp của trường"):
        update_school_class(identity, class_id, archived=not row["archived"])
        st.rerun()
    replacements = [name for name in teachers if name != row["teacher"]]
    if replacements:
        target = st.selectbox("Giáo viên phụ trách mới của lớp", replacements)
        if st.button("Chuyển giáo viên phụ trách"):
            update_school_class(identity, class_id, teacher=target)
            st.rerun()


def show_transfer(identity):
    classes = {row["id"]: row for row in school_classes(identity)}
    if len(classes) < 2:
        st.caption("Cần ít nhất hai lớp trong trường để chuyển học sinh.")
        return
    source = st.selectbox("Lớp nguồn", list(classes), format_func=lambda key: class_label(classes[key]))
    students = class_students(identity, source)
    targets = [key for key, row in classes.items() if key != source and not row["archived"]]
    if not students or not targets:
        st.caption("Cần học sinh ở lớp nguồn và một lớp đích đang mở.")
        return
    with st.form("school_move_student"):
        name = st.selectbox("Học sinh cần chuyển", students)
        target = st.selectbox("Lớp đích", targets, format_func=lambda key: class_label(classes[key]))
        if st.form_submit_button("Chuyển học sinh"):
            move_student(identity, name, source, target)
            st.success(f'Đã chuyển {name} vào {classes[target]["name"]}.')
