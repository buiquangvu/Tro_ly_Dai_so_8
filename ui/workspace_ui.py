"""Giao diện chung cho học sinh và giáo viên."""

import hmac
import os
from html import escape

import streamlit as st

from practice.student_accounts import PASSWORD_POLICY, valid_new_password

STYLE = """
<style>
.block-container {max-width: 1080px; padding-top: 2rem; padding-bottom: 3rem;}
.algebra-header {
  background: linear-gradient(112deg, #142b49 0%, #19535c 72%, #176b60 100%);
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
div[data-testid="stVerticalBlockBorderWrapper"] {border-radius: .9rem;}
[data-testid="stForm"] {border-color: #c9dedc; border-radius: .9rem;}
.st-key-practice_filters, .st-key-practice_filters_fraction, .st-key-teacher_actions, .st-key-entry_actions {
  background: #f0f6f5; border: 1px solid #d5e6e3; border-radius: .85rem; padding: .75rem .9rem;
}
[data-testid="stRadio"] [role="radiogroup"] label {min-height: 2.1rem;}
.algebra-context .algebra-chip--active {background: #dfebf8; color: #1f4673;}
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
[data-testid="stLatex"] {max-width: 100%; overflow-x: auto;}
[data-testid="stRadio"] [role="radiogroup"] {flex-wrap: wrap;}
@media (max-width: 900px) {
  .block-container {padding-left: 1.1rem; padding-right: 1.1rem;}
  [data-testid="stMainBlockContainer"] [data-testid="stHorizontalBlock"] {flex-wrap: wrap;}
  [data-testid="stMainBlockContainer"] [data-testid="stHorizontalBlock"] > [data-testid="stColumn"] {
    flex: 1 1 13rem; width: auto; min-width: 0;
  }
  [data-testid="stForm"] [data-testid="stExpander"] [data-testid="stHorizontalBlock"] > [data-testid="stColumn"] {
    flex: 1 1 0; width: auto; min-width: 0;
  }
  [data-testid="stHorizontalBlock"] :is([data-testid="stButton"], [data-testid="stDownloadButton"]) button,
  [data-testid="stFormSubmitButton"] button {width: 100%; white-space: normal;}
}
@media (max-width: 640px) {
  .block-container {padding: 1rem .9rem 3rem;}
  .algebra-header {padding: 1.15rem; margin-bottom: .85rem;}
  :is(.st-key-entry_actions, .st-key-teacher_actions, .st-key-practice_filters, .st-key-practice_filters_fraction, .st-key-step_actions)
  [data-testid="stHorizontalBlock"] > [data-testid="stColumn"] {flex: 1 1 100%;}
  .st-key-entry_actions, .st-key-teacher_actions, .st-key-practice_filters, .st-key-practice_filters_fraction {padding: .65rem;}
  :is([data-testid="stFormSubmitButton"], [data-testid="stButton"], [data-testid="stDownloadButton"]) button {
    min-height: 2.75rem;
  }
  [data-testid="stRadio"] [role="radiogroup"] {gap: .4rem .85rem;}
  [data-testid="stRadio"] label {white-space: normal;}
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
    chip_class = f"algebra-chip--{tone}"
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
    if not valid_new_password(password):
        st.error(f"TEACHER_PASSWORD cần từ 6 đến 18 ký tự.")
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
