"""System administration view for the operational journal."""

import sqlite3
from contextlib import closing

import streamlit as st

from practice.audit import AUDIT_LABELS, SCHEMA
from practice.practice_summary import display_rows, summary_csv
from practice.session_log import connect


def show_operations():
    st.subheader("Nhật ký quản trị")
    role = st.selectbox("Vai trò thực hiện", ["Tất cả", "Quản trị hệ thống", "Quản trị trường", "Giáo viên", "Học sinh"])
    with closing(connect()) as db:
        db.row_factory = sqlite3.Row
        db.execute(SCHEMA)
        rows = [dict(row) for row in db.execute(
            """SELECT * FROM admin_audit WHERE (? = 'Tất cả' OR role = ?) ORDER BY id DESC LIMIT 1000""",
            (role, role),
        )]
    if rows:
        st.caption("Tối đa 1.000 thao tác gần nhất theo bộ lọc.")
        st.dataframe(display_rows(rows, AUDIT_LABELS), hide_index=True)
        st.download_button("Tải CSV nhật ký quản trị", summary_csv(rows, AUDIT_LABELS),
                           file_name="nhat_ky_quan_tri.csv", mime="text/csv")
    else:
        st.caption("Chưa có thao tác trong phạm vi đang xem.")
    st.caption("Công cụ sao lưu và phục hồi chạy tại máy chủ. Xem hướng dẫn trong nhật ký Mốc 80.")
