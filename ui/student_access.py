"""Lối vào cho học sinh và màn hình quản trị tài khoản."""

import hmac
import os

import streamlit as st

from practice.classrooms import register_student
from practice.student_accounts import (
    PASSWORD_POLICY, valid_new_password, authenticate, change_student_password, clear_attempts, create_student, reserve_attempt,
    reset_student_password, set_student_active, student_display_name, student_valid, students,
)


def apply_student_transition():
    """Dọn trạng thái luyện tập và phân quyền khi thay danh tính."""
    transition = "student_transition" in st.session_state
    identity = st.session_state.pop("student_transition", None) if transition else st.session_state.get("student_identity")
    registration_notice = st.session_state.pop("student_registration_notice", None)
    expired = identity is not None and not student_valid(identity)
    if transition or expired:
        for key in list(st.session_state):
            if key != "workspace_role":
                del st.session_state[key]
        if identity and not expired:
            st.session_state.student_identity = identity
            if registration_notice:
                st.session_state.student_auth_notice = registration_notice
        if expired:
            st.session_state.student_auth_notice = "Phiên tài khoản đã hết hiệu lực. Em hãy đăng nhập lại."
        elif not identity:
            st.session_state.student_auth_notice = "Đã trở về chế độ luyện ngay."
    return st.session_state.get("student_identity")


def show_student_access(identity):
    if notice := st.session_state.pop("student_auth_notice", None):
        st.info(notice)
    if identity:
        st.text(f"Đã đăng nhập · {student_display_name(identity) or identity[0]}")
        if st.sidebar.button("Đăng xuất học sinh"):
            st.session_state.student_transition = None
            st.rerun()
        with st.sidebar.expander("Đổi mật khẩu học sinh"):
            with st.form("change_student_password", clear_on_submit=True):
                current = st.text_input("Mật khẩu hiện tại", type="password", max_chars=128)
                password = st.text_input("Mật khẩu mới", type="password", max_chars=128, help=PASSWORD_POLICY)
                confirm = st.text_input("Nhập lại mật khẩu mới", type="password", max_chars=128)
                if st.form_submit_button("Lưu mật khẩu mới"):
                    try:
                        if password != confirm:
                            st.error("Hai lần nhập mật khẩu mới chưa khớp.")
                        elif change_student_password(identity, current, password):
                            st.session_state.student_transition = None
                            st.rerun()
                        else:
                            st.error("Chưa đổi được mật khẩu. Kiểm tra mật khẩu hiện tại hoặc thử lại sau.")
                    except ValueError as error:
                        st.error(str(error))
        return True

    if st.session_state.get("show_student_registration"):
        show_student_registration()
        return False

    if not st.session_state.get("show_student_sign_in"):
        if not st.session_state.get("guest_started"):
            with st.container(key="entry_actions"):
                free, login, register = st.columns(3)
                if free.button("Luyện ngay", type="primary"):
                    st.session_state.guest_started = True
                    st.rerun()
                if login.button("Đăng nhập học sinh"):
                    st.session_state.show_student_sign_in = True
                    st.rerun()
                if register.button("Tạo tài khoản"):
                    st.session_state.show_student_registration = True
                    st.rerun()
        else:
            login, register = st.columns(2)
            if login.button("Đăng nhập học sinh"):
                st.session_state.show_student_sign_in = True
                st.rerun()
            if register.button("Tạo tài khoản"):
                st.session_state.show_student_registration = True
                st.rerun()
        return True

    with st.form("student_sign_in", clear_on_submit=True):
        username = st.text_input("Tên đăng nhập học sinh", max_chars=32)
        password = st.text_input("Mật khẩu học sinh", type="password", max_chars=128)
        if st.form_submit_button("Đăng nhập"):
            identity = authenticate(username, password)
            if identity:
                st.session_state.student_transition = identity
                st.rerun()
            st.error("Không đăng nhập được. Kiểm tra thông tin hoặc thử lại sau.")
    register, guest = st.columns(2)
    if register.button("Tạo tài khoản"):
        st.session_state.show_student_sign_in = False
        st.session_state.show_student_registration = True
        st.rerun()
    if guest.button("Luyện ngay"):
        st.session_state.show_student_sign_in = False
        st.session_state.guest_started = True
        st.rerun()
    return False


def show_student_registration():
    st.subheader("Tạo tài khoản học sinh")
    with st.form("student_registration"):
        name = st.text_input("Tên hiển thị", max_chars=60)
        username = st.text_input(
            "Tên đăng nhập mới", max_chars=32,
            help="Dùng 3–32 ký tự gồm chữ không dấu, số, dấu chấm, gạch dưới hoặc gạch nối.",
        )
        password = st.text_input("Mật khẩu mới", type="password", max_chars=128, help=PASSWORD_POLICY)
        confirmation = st.text_input("Nhập lại mật khẩu mới", type="password", max_chars=128)
        code = st.text_input(
            "Mã mời vào lớp (không bắt buộc)", max_chars=10,
            help="Nếu chưa có mã, em có thể để trống và tham gia lớp sau tại Bài được giao.",
        )
        if st.form_submit_button("Đăng ký học sinh", type="primary"):
            try:
                if password != confirmation:
                    raise ValueError("Hai lần nhập mật khẩu mới chưa khớp.")
                identity, classroom = register_student(username, name, password, code)
            except ValueError as error:
                st.error(str(error))
            else:
                st.session_state.student_transition = identity
                st.session_state.student_registration_notice = (
                    f"Đã tạo tài khoản và tham gia lớp {classroom}." if classroom else "Đã tạo tài khoản học sinh."
                )
                st.rerun()
    login, guest = st.columns(2)
    if login.button("Đăng nhập học sinh"):
        st.session_state.show_student_registration = False
        st.session_state.show_student_sign_in = True
        st.rerun()
    if guest.button("Luyện ngay"):
        st.session_state.show_student_registration = False
        st.session_state.guest_started = True
        st.rerun()


def administrator_access():
    password = os.environ.get("ADMIN_PASSWORD", "").strip()
    if not password:
        st.info("Cấu hình ADMIN_PASSWORD trên máy chủ để mở trang quản trị.")
        return False
    if not valid_new_password(password):
        st.error(f"ADMIN_PASSWORD cần từ 6 đến 18 ký tự.")
        return False
    if st.session_state.get("account_admin_access"):
        if st.sidebar.button("Đăng xuất quản trị"):
            st.session_state.pop("account_admin_access", None)
            st.rerun()
        return True
    with st.form("account_admin_sign_in", clear_on_submit=True):
        entered = st.text_input("Mật khẩu quản trị", type="password", max_chars=256)
        if st.form_submit_button("Mở trang quản trị"):
            if reserve_attempt("admin") and hmac.compare_digest(entered.encode(), password.encode()):
                clear_attempts("admin")
                st.session_state.account_admin_access = True
                st.rerun()
            st.error("Không đăng nhập được. Kiểm tra thông tin hoặc thử lại sau.")
    return False


def show_account_admin():
    if notice := st.session_state.pop("account_admin_notice", None):
        st.success(notice)
    st.subheader("Tạo tài khoản học sinh")
    with st.form("new_student_account", clear_on_submit=True):
        username = st.text_input("Tên đăng nhập mới", max_chars=32)
        password = st.text_input("Mật khẩu ban đầu", type="password", max_chars=128, help=PASSWORD_POLICY)
        if st.form_submit_button("Tạo tài khoản"):
            try:
                created = create_student(username, password)
                st.session_state.account_admin_notice = f"Đã tạo tài khoản {created}."
                st.rerun()
            except ValueError as error:
                st.error(str(error))

    accounts = dict(students())
    if not accounts:
        return
    st.subheader("Quản lý tài khoản")
    selected = st.selectbox(
        "Tài khoản học sinh", list(accounts),
        format_func=lambda name: f"{name} · {'Đang hoạt động' if accounts[name] else 'Đã khóa'}",
    )
    active = accounts[selected]
    if st.button("Khóa tài khoản" if active else "Mở khóa tài khoản"):
        set_student_active(selected, not active)
        st.session_state.account_admin_notice = f"Đã {'khóa' if active else 'mở khóa'} tài khoản {selected}."
        st.rerun()
    with st.form("reset_student_password", clear_on_submit=True):
        password = st.text_input("Mật khẩu thay thế", type="password", max_chars=128, help=PASSWORD_POLICY)
        if st.form_submit_button("Đặt lại mật khẩu"):
            try:
                reset_student_password(selected, password)
                st.session_state.account_admin_notice = f"Đã đặt lại mật khẩu cho {selected}."
                st.rerun()
            except ValueError as error:
                st.error(str(error))
