"""Shared schedule fields displayed in Vietnam time."""

from datetime import datetime, timedelta, timezone

import streamlit as st

from practice.classrooms import AssignmentSchedule

LOCAL_ZONE = timezone(timedelta(hours=7))
INPUT_FORMAT = "%d/%m/%Y %H:%M"
PROGRESS = ("Tất cả", "Chưa làm", "Đang làm", "Hoàn thành", "Quá hạn", "Sắp mở")


def local_time(value):
    return datetime.fromisoformat(value).astimezone(LOCAL_ZONE).strftime(INPUT_FORMAT) if value else ""


def show_schedule_fields(default=None, *, remedial=False):
    draft = default or {}
    required = False if remedial else st.checkbox("Bài bắt buộc", value=bool(draft.get("required", True)))
    left, right = st.columns(2)
    opens = left.text_input("Thời điểm mở", value=local_time(draft.get("opens_at")), placeholder="25/12/2026 07:30")
    due = right.text_input("Hạn nộp", value=local_time(draft.get("due_at")), placeholder="25/12/2026 21:00")
    st.caption("Giờ Việt Nam (UTC+7), nhập ngày/tháng/năm giờ:phút. Bỏ trống để mở ngay hoặc không đặt hạn.")
    return required, opens, due


def parse_schedule(fields):
    required, opens, due = fields

    def parse(value):
        return datetime.strptime(value.strip(), INPUT_FORMAT).replace(tzinfo=LOCAL_ZONE) if value.strip() else None

    try:
        return AssignmentSchedule(required, parse(opens), parse(due))
    except ValueError as error:
        raise ValueError("Nhập thời điểm theo dạng ngày/tháng/năm giờ:phút.") from error


def progress_label(value):
    return "Chưa làm" if value == "Chưa mở" else value


def describe_schedule(row):
    parts = ["Bắt buộc" if row["required"] else "Bài ôn"]
    if row["opens_at"]:
        parts.append(f'Mở {local_time(row["opens_at"])}')
    if row["due_at"]:
        parts.append(f'Hạn {local_time(row["due_at"])}')
    if row["phase"] != "Đang mở":
        parts.append(row["phase"])
    return " · ".join(parts)


def show_published_assignment_list(rows):
    if not rows:
        st.info("Chưa có bài đã giao trong phạm vi đang xem.")
        return
    st.caption("Lượt hoàn thành tính theo từng học sinh và từng mã bài.")
    st.dataframe([
        {"Tên bộ bài": row["title"], "Lớp": row["classroom"], "Giáo viên": row["teacher"],
         "Năm học": f'{row["start_year"]}–{row["start_year"] + 1}' if row["start_year"] else "Lớp độc lập",
         "Học kỳ": row["term"], "Mã bài": row["problem_codes"], "Trạng thái": row["phase"],
         "Hạn nộp": local_time(row["due_at"]), "Lượt hoàn thành": row["completed"]}
        for row in rows
    ], hide_index=True)
