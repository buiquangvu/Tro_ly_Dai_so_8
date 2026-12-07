"""Giao diện chung cho học sinh và giáo viên."""

import hmac
import os
from html import escape

import streamlit as st

STYLE = """
<style>
.block-container {max-width: 1140px; padding-top: 2rem; padding-bottom: 3rem;}
.algebra-header {
  background: linear-gradient(115deg, #142b49 0%, #204465 66%, #14665d 100%);
  color: #fff;
  padding: clamp(1.25rem, 3.3vw, 2.15rem);
  border-radius: 1.15rem;
  margin-bottom: 1.3rem;
}
.algebra-header h1 {
  color: inherit; font-size: clamp(1.6rem, 3.4vw, 2.5rem);
  line-height: 1.16; letter-spacing: -.025em; margin: 0;
}
.algebra-header p {color: #e3eff4; margin: .5rem 0 0; line-height: 1.5;}
.algebra-context {
  display: flex; flex-wrap: wrap; gap: .45rem .75rem; align-items: center;
  padding: .68rem .85rem; border-radius: .7rem; margin: .2rem 0 .6rem;
  border: 1px solid #78a4ac60; background: #3985820e;
  line-height: 1.35;
}
.algebra-context strong {font-variant-numeric: tabular-nums; overflow-wrap: anywhere;}
.algebra-context span {overflow-wrap: anywhere;}
.algebra-context .algebra-chip {
  border-radius: .65rem; padding: .23rem .56rem; font-weight: 650;
  background: #d9eeea; color: #16483e;
}
.algebra-context .algebra-chip--done {background: #dceacf; color: #23451b;}
.algebra-context .algebra-chip--waiting {background: #f8edd0; color: #654812;}
.algebra-mobile-note {display: none;}
div[data-testid="stMetric"] {
  border: 1px solid #6faaa866; border-radius: .75rem; padding: .65rem .9rem;
  background: #39858209; min-width: 0;
}
div[data-testid="stMetricLabel"] {white-space: normal;}
div[data-testid="stExpander"] details > summary {font-weight: 550;}
div[data-testid="stSidebar"] div[data-testid="stExpander"] details > summary {line-height: 1.35;}
div[data-testid="stForm"] button:focus-visible, div[data-testid="stButton"] button:focus-visible {
  outline: 2px solid #228f80; outline-offset: 3px;
}
div[data-testid="stForm"] div[data-baseweb="input"] input {font-size: 1rem;}
@media (max-width: 640px) {
  .block-container {padding: 1rem .9rem 3rem;}
  .algebra-header {padding: 1.15rem; margin-bottom: .85rem;}
  .algebra-mobile-note {display: block; font-size: .9rem; margin-bottom: .7rem;}
  div[data-testid="stForm"] button, div[data-testid="stButton"] button {min-height: 2.75rem;}
  div[data-testid="stMetric"] {padding: .5rem .65rem;}
}
</style>
"""


def header(title, caption):
    st.markdown(
        f'<div class="algebra-header"><h1>{escape(title)}</h1><p>{escape(caption)}</p></div>',
        unsafe_allow_html=True,
    )


def lesson_context(code, detail, status, tone="waiting"):
    chip_class = "algebra-chip--done" if tone == "done" else "algebra-chip--waiting"
    st.markdown(
        f'<div class="algebra-context"><strong>{escape(code)}</strong>'
        f'<span>{escape(detail)}</span>'
        f'<span class="algebra-chip {chip_class}">{escape(status)}</span></div>',
        unsafe_allow_html=True,
    )


def teacher_access():
    password = os.environ.get("TEACHER_PASSWORD", "").strip()
    if not password:
        st.info("Đặt TEACHER_PASSWORD trên máy chạy ứng dụng để mở khu vực giáo viên.")
        return False
    if st.session_state.get("teacher_access"):
        if st.sidebar.button("Đăng xuất giáo viên"):
            st.session_state.pop("teacher_access", None)
            st.rerun()
        return True

    with st.form("teacher_sign_in", clear_on_submit=True):
        entered = st.text_input("Mật khẩu giáo viên", type="password")
        if st.form_submit_button("Mở trang giáo viên"):
            if hmac.compare_digest(entered.encode(), password.encode()):
                st.session_state.teacher_access = True
                st.rerun()
            st.error("Mật khẩu chưa đúng.")
    return False
