"""Teacher, administrator and student classroom panels."""

from collections import defaultdict
from functools import partial

import streamlit as st

from practice.student_accounts import PASSWORD_POLICY

from algebra.exercise_catalog import CATALOG, CATALOG_MODULES, CATALOG_SKILLS, catalog_filter, skills_for_module
from algebra.fraction_practice import DIFFICULTY as FRACTION_DIFFICULTY
from algebra.fraction_independent import PAIRS as FRACTION_PAIRS
from algebra.fractions import BY_CODE as FRACTION_CODES, SKILL_NAMES as FRACTION_SKILLS, FractionExpression, FractionFoundation, FractionOperation
from algebra.problems import MODULE_NAMES, PROBLEMS, SKILL_NAMES, problem_skill
from algebra.recommendations import LEVELS, difficulty
from practice.classrooms import (
    RESULT_LABELS, admin_classes, archive_class, assignment_drafts, assignment_results, class_assignments, copy_assignment,
    class_roster, create_class, create_teacher, join_class, list_teachers, publish_assignment,
    register_independent_teacher, set_membership, student_assignments, student_classes,
    teacher_classes, teacher_display_name, teacher_login, teacher_published_assignments,
    teacher_valid, teacher_school_years, transfer_class, update_assignment_draft, update_teacher,
)
from practice.class_reviews import (
    ALL_REVIEW_NAMES, EVIDENCE_LABELS, FRACTION_REASONS, FRACTION_REVIEW_NAMES, REVIEW_RESULT_LABELS, class_error_review, class_review_results, publish_review,
)
from practice.followup import TAG_REASONS
from practice.practice_summary import display_rows, summary_csv
from ui.assignment_schedule_ui import (
    PROGRESS, describe_schedule, parse_schedule, progress_label, show_published_assignment_list, show_schedule_fields,
)
from reports.fraction_hint_comparison import LABELS as FRACTION_HINT_LABELS, fraction_hint_comparison
from ui.feedback_review_ui import show_feedback_reviews
from ui.teacher import show_bank_catalog, show_trials
from practice.schools import activate_teacher_invitation
from ui.school_ui import class_label, year_label


def open_teacher_section(section):
    st.session_state.teacher_class_section = section


def show_teacher_activation():
    st.subheader("Kích hoạt tài khoản giáo viên")
    with st.form("teacher_activate"):
        code = st.text_input("Mã mời giáo viên", type="password", max_chars=64)
        username = st.text_input("Tên đăng nhập ghi trên lời mời", max_chars=32)
        password = st.text_input("Đặt mật khẩu giáo viên", type="password", max_chars=128, help=PASSWORD_POLICY)
        confirmation = st.text_input("Nhập lại mật khẩu giáo viên", type="password", max_chars=128)
        if st.form_submit_button("Xác nhận kích hoạt", type="primary"):
            try:
                if password != confirmation:
                    raise ValueError("Hai lần nhập mật khẩu chưa khớp.")
                identity, school = activate_teacher_invitation(code, username, password)
            except ValueError as error:
                st.error(str(error))
            else:
                st.session_state.class_teacher = identity
                st.session_state.teacher_class_section = "Lớp của tôi"
                st.session_state.pop("teacher_selected_class", None)
                st.session_state.pop("teacher_class_picker", None)
                st.session_state.pop("teacher_activation_open", None)
                st.session_state.teacher_activation_school = school
                st.rerun()
    if st.button("Về đăng nhập giáo viên"):
        st.session_state.pop("teacher_activation_open", None)
        st.rerun()


def show_independent_teacher_registration():
    st.subheader("Đăng ký giáo viên độc lập")
    st.caption("Dùng tài khoản này để mở lớp riêng và giao bài cho học sinh tham gia bằng mã lớp.")
    with st.form("teacher_independent_registration"):
        name = st.text_input("Tên hiển thị giáo viên", max_chars=60)
        username = st.text_input("Tên đăng nhập mới của giáo viên", max_chars=32)
        password = st.text_input("Đặt mật khẩu giáo viên", type="password", max_chars=128, help=PASSWORD_POLICY)
        confirmation = st.text_input("Nhập lại mật khẩu giáo viên", type="password", max_chars=128)
        if st.form_submit_button("Tạo tài khoản giáo viên độc lập", type="primary"):
            try:
                if password != confirmation:
                    raise ValueError("Hai lần nhập mật khẩu chưa khớp.")
                identity = register_independent_teacher(username, name, password)
            except ValueError as error:
                st.error(str(error))
            else:
                st.session_state.class_teacher = identity
                st.session_state.teacher_class_section = "Lớp của tôi"
                st.session_state.pop("teacher_selected_class", None)
                st.session_state.pop("teacher_class_picker", None)
                st.session_state.pop("teacher_independent_registration_open", None)
                st.session_state.review_notice = "Đã tạo tài khoản. Hãy tạo lớp đầu tiên bên dưới."
                st.rerun()
    if st.button("Về đăng nhập giáo viên"):
        st.session_state.pop("teacher_independent_registration_open", None)
        st.rerun()


def show_teacher_classes():
    identity = st.session_state.get("class_teacher")
    if identity and not teacher_valid(identity):
        st.session_state.pop("class_teacher", None)
        identity = None
    if not identity:
        if st.session_state.get("teacher_independent_registration_open"):
            show_independent_teacher_registration()
            return
        if st.session_state.get("teacher_activation_open"):
            show_teacher_activation()
            return
        st.subheader("Đăng nhập giáo viên")
        with st.form("class_teacher_login", clear_on_submit=True):
            name = st.text_input("Tên đăng nhập giáo viên", max_chars=32)
            password = st.text_input("Mật khẩu tài khoản giáo viên", type="password", max_chars=128)
            if st.form_submit_button("Đăng nhập giáo viên"):
                if identity := teacher_login(name, password):
                    st.session_state.class_teacher = identity
                    st.rerun()
                st.error("Không đăng nhập được. Kiểm tra thông tin hoặc thử lại sau.")
        if st.button("Đăng ký giáo viên độc lập"):
            st.session_state.teacher_independent_registration_open = True
            st.rerun()
        if st.button("Kích hoạt bằng mã mời"):
            st.session_state.teacher_activation_open = True
            st.rerun()
        return
    st.text(f"Đã đăng nhập · {teacher_display_name(identity) or identity[0]}")
    if school := st.session_state.pop("teacher_activation_school", None):
        st.success(f"Đã kích hoạt tài khoản giáo viên tại {school}.")
    if notice := st.session_state.pop("review_notice", None):
        st.success(notice)
    if st.button("Đăng xuất tài khoản giáo viên"):
        st.session_state.pop("class_teacher", None)
        st.session_state.pop("teacher_selected_class", None)
        st.rerun()
    section = st.sidebar.selectbox("Góc giáo viên", ["Lớp của tôi", "Giao bài", "Danh sách bài", "Tiến độ & giao ôn", "Đợt thử nghiệm"],
                                   key="teacher_class_section")
    school, years = teacher_school_years(identity)
    year_map = {row["id"]: row for row in years}
    if school:
        st.caption(f'Trường phụ trách · {school["name"]}')
    else:
        st.caption("Giáo viên độc lập")
    classes = {row["id"]: row for row in teacher_classes(identity)}
    first_independent_class = not school and not classes
    dashboard = st.container()
    new_class_slot = st.container()
    if section == "Lớp của tôi" and (not school or years):
        with new_class_slot.expander("Tạo lớp mới", expanded=first_independent_class), st.form("new_class", clear_on_submit=True):
            name = st.text_input("Tên lớp mới", max_chars=80)
            year = st.selectbox("Năm học của lớp", list(year_map),
                                format_func=lambda key: year_label(year_map[key])) if school else None
            if st.form_submit_button("Tạo lớp"):
                try:
                    create_class(identity, name, year)
                    classes = {row["id"]: row for row in teacher_classes(identity)}
                    st.success(f"Đã tạo lớp {name.strip()}.")
                except (PermissionError, ValueError) as error:
                    st.error(str(error))
    elif section == "Lớp của tôi":
        new_class_slot.info("Quản trị trường cần tạo năm học trước khi mở lớp.")

    if not classes:
        if section == "Danh sách bài":
            show_teacher_assignment_list(identity)
            return
        if section == "Lớp của tôi":
            st.info("Chưa có lớp phụ trách. Mở mục Tạo lớp mới hoặc liên hệ quản trị trường để được phân công.")
        else:
            st.info("Chưa có lớp phụ trách. Chuyển sang Lớp của tôi để tạo lớp hoặc liên hệ quản trị trường.")
        return
    year_filter = st.selectbox("Lọc lớp theo năm học", [None, *year_map],
                               format_func=lambda key: year_label(year_map[key]) if key else "Tất cả năm học") if years else None
    visible = [key for key, row in classes.items() if not year_filter or row["year_id"] == year_filter]
    if not visible:
        st.caption("Chưa có lớp phụ trách trong năm học đã chọn.")
        return
    selected = st.session_state.get("teacher_selected_class")
    class_id = st.selectbox("Lớp phụ trách", visible, index=visible.index(selected) if selected in visible else 0,
                            format_func=lambda key: class_label(classes[key]), key="teacher_class_picker")
    st.session_state.teacher_selected_class = class_id
    row = classes[class_id]
    with dashboard:
        st.subheader(class_label(row))
        published = st.session_state.pop("teacher_published_notice", None)
        if published and published[:2] == (identity, class_id):
            _, _, assignment_id, title, codes = published
            st.success("Đã giao bài cho lớp.")
            st.text(f'{row["name"]} · {title} · {", ".join(codes)}')
            st.button("Xem bài vừa giao", on_click=open_teacher_report, args=(assignment_id,))
        if section == "Lớp của tôi":
            with st.container(key="teacher_actions"):
                for column, destination in zip(
                    st.columns(3), ("Giao bài", "Tiến độ & giao ôn", "Đợt thử nghiệm"),
                ):
                    column.button(destination, key=f"open_teacher_{destination}",
                                  on_click=open_teacher_section, args=(destination,))
    try:
        if section == "Lớp của tôi":
            show_recent_assignment(identity, class_id)
            show_class_roster(identity, row)
        elif section == "Giao bài":
            if row["archived"]:
                st.info("Lớp đã lưu trữ. Có thể xem báo cáo tại Tiến độ & giao ôn.")
            else:
                show_assignment_form(identity, class_id, bool(row["school_id"]))
                show_drafts(identity, class_id, bool(row["school_id"]))
            show_assignment_copy(identity, row, classes)
        elif section == "Danh sách bài":
            show_teacher_assignment_list(identity, row)
        elif section == "Đợt thử nghiệm":
            show_trials(teacher=identity, classroom=row)
        else:
            show_class_results(identity, row)
    except PermissionError as error:
        st.warning(str(error))


def show_teacher_assignment_list(identity, classroom=None):
    section = st.radio("Nội dung danh sách bài", ["Ngân hàng bài", "Bài đã giao"], horizontal=True)
    if section == "Ngân hàng bài":
        if classroom and not classroom["archived"]:
            show_bank_catalog(partial(choose_catalog_assignment, classroom["id"]))
        else:
            st.caption("Chọn một lớp đang hoạt động để giao bài từ ngân hàng.")
            show_bank_catalog()
        return
    rows = teacher_published_assignments(identity, classroom["id"]) if classroom else []
    show_published_assignment_list(rows)
    if rows:
        labels = {row["id"]: row["title"] for row in rows}
        assignment = st.selectbox("Chọn bộ bài để mở báo cáo", list(labels), format_func=labels.__getitem__)
        st.button("Mở báo cáo bộ bài", on_click=open_teacher_report, args=(assignment,))


def choose_catalog_assignment(class_id, code):
    open_assignment_bank(class_id, [code])


def show_class_roster(identity, row):
    if not row["archived"]:
        st.caption("Mã tham gia lớp · Dùng khi đăng ký học sinh hoặc tại Bài được giao")
        st.code(row["join_code"], language=None)
    roster = {item["username"]: item["active"] for item in class_roster(identity, row["id"])}
    with st.expander("Danh sách học sinh"):
        if not roster:
            st.caption("Lớp chưa có học sinh.")
            return
        student = st.selectbox(
            "Học sinh trong lớp", list(roster),
            format_func=lambda name: f"{name} · {'Đang trong lớp' if roster[name] else 'Đã rời lớp'}",
        )
        if not row["archived"] and st.button("Cho rời lớp" if roster[student] else "Đưa trở lại lớp"):
            set_membership(identity, row["id"], student, not roster[student])
            st.rerun()


def classroom_problem_label(code):
    if code in FRACTION_CODES:
        return f"{code} · {FRACTION_SKILLS[FRACTION_CODES[code].skill]} · {FRACTION_DIFFICULTY[code]}"
    return f"{code} · {SKILL_NAMES[problem_skill(code)]} · {difficulty(code)}"


def show_assignment_form(identity, class_id, scoped):
    with st.expander("Giao bài", expanded=True):
        module = st.selectbox("Mô đun giao bài", [None, *CATALOG_MODULES],
                              format_func=lambda key: CATALOG_MODULES.get(key, "Tất cả mô đun"))
        skill = st.selectbox("Kỹ năng giao bài", [None, *skills_for_module(module)],
                             format_func=lambda key: CATALOG_SKILLS.get(key, "Tất cả kỹ năng"))
        level = st.selectbox("Mức độ giao bài", [None, *LEVELS],
                             format_func=lambda key: key or "Tất cả mức độ")
        query = st.text_input("Tìm mã bài giao", max_chars=30, placeholder="Ví dụ P28 hoặc P28-I")
        paired_only = st.checkbox("Chỉ bài có đề độc lập", key="assignment_paired_only")
        visible = catalog_filter(module, skill, level, query, paired_only)
        st.caption(f"{len(visible)} bài phù hợp. Các bài đã chọn được giữ khi đổi bộ lọc.")
        selection_key = f"assignment_bank_codes_{class_id}"
        selected = st.session_state.get(selection_key, [])
        options = list(dict.fromkeys([*visible, *selected]))
        codes = st.multiselect("Bài trong ngân hàng", options, key=selection_key,
                               format_func=classroom_problem_label)
        if options:
            preview = st.selectbox("Xem đề trước khi giao", options, index=None, format_func=classroom_problem_label)
            if preview:
                row = CATALOG[preview]
                st.text(row["practice"])
                st.caption(f'{row["module"]} · {row["level"]} · {row["difficulty"]}')
                if row["independent_id"]:
                    st.caption(f'Đề độc lập · {row["independent_id"]}')
                    st.text(row["independent"])
        with st.form(f"publish_class_assignment_{class_id}", clear_on_submit=True):
            title = st.text_input("Tên bài giao", max_chars=80)
            term = st.selectbox("Học kỳ giao bài", [1, 2] if scoped else [None, 1, 2],
                                format_func=lambda value: f"Học kỳ {value}" if value else "Chưa phân kỳ")
            fields = show_schedule_fields()
            publish = st.form_submit_button("Giao bài cho lớp")
            draft = st.form_submit_button("Lưu bản nháp")
            if publish or draft:
                try:
                    assignment_id = publish_assignment(identity, class_id, title, codes, term,
                                                       schedule=parse_schedule(fields), draft=draft)
                    st.session_state.pop(selection_key, None)
                    if draft:
                        st.session_state.review_notice = "Đã lưu bản nháp."
                    else:
                        st.session_state.teacher_published_notice = (identity, class_id, assignment_id, title.strip(), codes)
                    st.rerun()
                except (PermissionError, ValueError) as error:
                    st.error(str(error))


def show_drafts(identity, class_id, scoped):
    drafts = {row["id"]: row for row in assignment_drafts(identity, class_id)}
    if not drafts:
        return
    with st.expander("Bản nháp bài giao"):
        draft_id = st.selectbox("Chọn bản nháp", list(drafts), format_func=lambda key: drafts[key]["title"])
        row = drafts[draft_id]
        with st.form(f"edit_assignment_draft_{draft_id}"):
            title = st.text_input("Tên bản nháp", value=row["title"], max_chars=80)
            terms = [1, 2] if scoped else [None, 1, 2]
            term = st.selectbox("Học kỳ bản nháp", terms, index=terms.index(row["term"]) if row["term"] in terms else 0,
                                format_func=lambda value: f"Học kỳ {value}" if value else "Chưa phân kỳ")
            codes = st.multiselect(
                "Danh sách bài trong bản nháp", [code for code, *_ in PROBLEMS] + list(FRACTION_CODES),
                default=row["codes"], format_func=classroom_problem_label,
            )
            fields = show_schedule_fields(row)
            save = st.form_submit_button("Cập nhật bản nháp")
            publish = st.form_submit_button("Xuất bản bài giao")
            if save or publish:
                try:
                    update_assignment_draft(identity, class_id, draft_id, title, codes, term,
                                            parse_schedule(fields), publish=publish)
                    st.session_state.review_notice = "Đã xuất bản bài giao." if publish else "Đã cập nhật bản nháp."
                    st.rerun()
                except (PermissionError, ValueError) as error:
                    st.error(str(error))


def open_assignment_bank(class_id, codes):
    key = f"assignment_bank_codes_{class_id}"
    st.session_state[key] = list(dict.fromkeys([*st.session_state.get(key, []), *codes]))
    st.session_state.teacher_class_section = "Giao bài"


def open_teacher_report(assignment_id):
    st.session_state.teacher_class_section = "Tiến độ & giao ôn"
    st.session_state.teacher_report_target = assignment_id
    st.session_state.pop("teacher_report_term", None)
    st.session_state.pop("teacher_report_assignment", None)


def show_recent_assignment(identity, class_id):
    assignments = {row["id"]: row["title"] for row in class_assignments(identity, class_id)[:5]}
    if assignments:
        assignment_id = st.selectbox("Bài giao gần đây", list(assignments), format_func=assignments.__getitem__)
        st.button("Mở báo cáo bài giao", on_click=open_teacher_report, args=(assignment_id,))


def show_class_results(identity, classroom):
    class_id = classroom["id"]
    requested = st.session_state.pop("teacher_report_target", None)
    term = st.selectbox("Học kỳ báo cáo", [None, 1, 2], key="teacher_report_term",
                        format_func=lambda value: f"Học kỳ {value}" if value else "Tất cả học kỳ")
    assignments = {row["id"]: row for row in class_assignments(identity, class_id, term)}
    if not assignments:
        return
    if requested in assignments:
        st.session_state.teacher_report_assignment = requested
    assignment_id = st.selectbox(
        "Bài giao cần xem", list(assignments), key="teacher_report_assignment",
        format_func=lambda key: assignments[key]["title"] + (
            f' · Học kỳ {assignments[key]["term"]}' if assignments[key]["term"] else " · Chưa phân kỳ"
        ),
    )
    st.caption(describe_schedule(assignments[assignment_id]))
    progress = st.selectbox("Lọc tiến độ báo cáo", PROGRESS)
    rows = assignment_results(identity, class_id, assignment_id)
    if rows:
        if not classroom["archived"] and not assignments[assignment_id]["review_tag"]:
            codes = list(dict.fromkeys(row["problem_id"] for row in rows))
            st.button("Chọn các bài này trong ngân hàng", on_click=open_assignment_bank, args=(class_id, codes))
        finished = sum(row["status"] == "Hoàn thành" for row in rows)
        st.caption(f"{finished}/{len(rows)} lượt học sinh–bài đã hoàn thành")
        visible = [
            {**row, "status": progress_label(row["status"])} for row in rows
            if progress == "Tất cả" or progress_label(row["status"]) == progress
        ]
        if visible:
            labels = RESULT_LABELS
            if any(row["problem_id"] in FRACTION_CODES for row in rows):
                labels = {**labels, "domain_errors": "Sai điều kiện xác định", "simplify_errors": "Sai bước rút gọn",
                          "repaired_alone": "Tự sửa phân thức", "repaired_after_hint": "Sửa phân thức sau gợi ý"}
                st.caption("Hai cột sửa lỗi phân thức dựa trên các lượt được ghi nhận từ Mốc 64.")
            if any(isinstance(FRACTION_CODES.get(row["problem_id"]), FractionOperation) for row in rows):
                labels = {**labels, "common_errors": "Sai bước quy đồng", "combine_errors": "Sai bước thực hiện phép tính"}
            if any(isinstance(FRACTION_CODES.get(row["problem_id"]), FractionFoundation) for row in rows):
                labels = {**labels, "foundation_errors": "Sai bước kiến thức nền"}
            if any(isinstance(FRACTION_CODES.get(row["problem_id"]), FractionExpression) for row in rows):
                labels = {**labels, "expression_errors": "Sai bước biến đổi biểu thức"}
            if any(row["problem_id"] in FRACTION_PAIRS for row in rows):
                labels = {**labels, "independent_domain": "Độc lập · Điều kiện xác định",
                          "independent_result": "Độc lập · Kết quả cuối"}
            if "repaired_alone" in labels:
                for row in visible:
                    if row["problem_id"] not in FRACTION_CODES:
                        row["repaired_alone"] = row["repaired_after_hint"] = None
            st.dataframe(display_rows(visible, labels), hide_index=True)
            st.download_button(
                "Tải CSV tiến độ lớp", summary_csv(visible, labels),
                file_name=f"tien_do_lop_{assignment_id[:8]}.csv", mime="text/csv",
            )
        else:
            st.caption("Không có kết quả ở trạng thái đã chọn.")
    else:
        st.caption("Chưa có học sinh trong phạm vi báo cáo.")

    if assignments[assignment_id]["review_tag"]:
        show_review_results(identity, class_id, assignment_id)
    elif rows:
        show_class_error_review(identity, classroom, assignments[assignment_id])
    if any(row["problem_id"] in FRACTION_CODES for row in rows):
        with st.expander("Đối chiếu gợi ý phân thức"):
            results = fraction_hint_comparison(identity, class_id, assignment_id)
            if results:
                st.caption("Theo nguồn gợi ý đầu tiên sau mỗi lỗi. Bài ôn ghép theo nhóm lỗi và lượt gợi ý gần nhất trước khi làm bài ôn. Học sinh tự chọn nguồn gợi ý.")
                st.dataframe(display_rows(results, FRACTION_HINT_LABELS), hide_index=True)
                st.download_button("Tải CSV đối chiếu gợi ý", summary_csv(results, FRACTION_HINT_LABELS),
                                   file_name=f"goi_y_phan_thuc_{assignment_id[:8]}.csv", mime="text/csv")
            else:
                st.caption("Chưa có lượt mở gợi ý thuộc đợt đối chiếu.")
    show_feedback_reviews(identity, class_id, assignment_id)


def show_class_error_review(identity, classroom, assignment):
    class_id, assignment_id = classroom["id"], assignment["id"]
    with st.expander("Phân tích lỗi và giao bài ôn"):
        views = class_error_review(identity, class_id, assignment_id)
        if not views:
            st.caption("Chưa ghi nhận nhóm lỗi có bài ôn trong bài giao này.")
            return
        totals = [{
            "Nhóm lỗi": ALL_REVIEW_NAMES[tag], "Đã gặp": len(view["students"]),
            "Còn bước sai chưa sửa": sum(bool(row["open_runs"]) for row in view["students"]),
            "Đã sửa các bước sai": sum(not row["open_runs"] for row in view["students"]),
            "Gặp ở nhiều bài": sum(len(row["codes"]) > 1 for row in view["students"]),
        } for tag, view in views.items()]
        st.dataframe(totals, hide_index=True)

        tag = st.selectbox("Nhóm lỗi cần xem", list(views), format_func=ALL_REVIEW_NAMES.__getitem__,
                           key=f"review_tag_{assignment_id}")
        view = views[tag]
        st.dataframe([{
            "Học sinh": row["username"],
            "Sửa lỗi": "Chưa sửa hết" if row["open_runs"] else "Đã sửa",
            "Gặp ở nhiều bài": "Có" if len(row["codes"]) > 1 else "Chưa ghi nhận",
            "Bài ôn": "Đã giao" if row["already"] else "Chưa giao" if row["eligible"] else "Ngoài danh sách giao",
        } for row in view["students"]], hide_index=True)
        if st.checkbox("Xem các bước sai", key=f"review_steps_{assignment_id}_{tag}"):
            st.dataframe(display_rows(view["evidence"], EVIDENCE_LABELS), hide_index=True)

        eligible = [row["username"] for row in view["students"] if row["eligible"]]
        if not eligible or not view["candidates"] or classroom["archived"]:
            st.caption("Hiện không có học sinh đủ điều kiện hoặc bài khác phù hợp để giao ôn.")
            return
        defaults = [row["username"] for row in view["students"] if row["eligible"] and row["open_runs"]]
        candidates = view["candidates"]
        term_options = [1, 2] if classroom["school_id"] else [None, 1, 2]
        term_index = term_options.index(assignment["term"]) if assignment["term"] in term_options else 0
        st.caption(FRACTION_REASONS[tag] if tag in FRACTION_REASONS else TAG_REASONS[tag])
        with st.form(f"publish_review_{assignment_id}_{tag}"):
            learners = st.multiselect("Học sinh nhận bài ôn", eligible, default=defaults)
            code = st.selectbox("Bài ôn đề xuất", candidates, index=candidates.index(view["suggested"]),
                                format_func=classroom_problem_label)
            term = st.selectbox("Học kỳ bài ôn", term_options, index=term_index,
                                format_func=lambda value: f"Học kỳ {value}" if value else "Chưa phân kỳ")
            fields = show_schedule_fields(remedial=True)
            if st.form_submit_button("Giao bài ôn cho nhóm đã chọn"):
                try:
                    publish_review(identity, class_id, assignment_id, tag, learners, code, term,
                                   schedule=parse_schedule(fields))
                    st.session_state.review_notice = f"Đã giao {code} cho {len(learners)} học sinh."
                    st.rerun()
                except (PermissionError, ValueError) as error:
                    st.error(str(error))


def show_review_results(identity, class_id, assignment_id):
    report = class_review_results(identity, class_id, assignment_id)
    if not report:
        return
    rows = report["rows"]
    st.subheader("Kết quả ôn theo nhóm")
    st.caption(f'{ALL_REVIEW_NAMES[report["tag"]]} · Bài giao gốc {report["source"]}')
    labels = REVIEW_RESULT_LABELS
    if report["tag"] in FRACTION_REVIEW_NAMES:
        labels = {**labels, "same_code_errors": "Số lần lặp lại mã lỗi của bài gốc"}
        st.caption("Cột gặp lại lỗi xét cả nhóm lỗi. Cột số lần lặp chỉ đếm các mã lỗi học sinh đã gặp ở bài giao gốc.")
    correct = sum(row["first"] in ("Bước đúng", "Hoàn thành") for row in rows)
    repeated = sum(row["repeated"] == "Có" for row in rows)
    unchecked = sum(row["first"] == "Chưa kiểm tra" for row in rows)
    st.write(f"{correct} em đúng lần đầu · {repeated} em gặp lại lỗi · {unchecked} em chưa kiểm tra")
    st.dataframe(display_rows(rows, labels), hide_index=True)
    st.download_button(
        "Tải CSV kết quả ôn", summary_csv(rows, labels),
        file_name=f"ket_qua_on_{assignment_id[:8]}.csv", mime="text/csv",
    )


def show_assignment_copy(identity, source, classes):
    targets = {key: item for key, item in classes.items() if key != source["id"]
               and not item["archived"] and item["school_id"] == source["school_id"]}
    if not targets:
        return
    assignments = {row["id"]: row for row in class_assignments(identity, source["id"]) if not row["review_tag"]}
    if not assignments:
        return
    with st.expander("Sao chép bộ bài sang lớp khác"):
        assignment = st.selectbox("Bộ bài gốc", list(assignments), format_func=lambda key: assignments[key]["title"])
        with st.form("copy_class_assignment"):
            target = st.selectbox("Lớp nhận bộ bài", list(targets),
                                  format_func=lambda key: class_label(targets[key]))
            title = st.text_input("Tên bộ bài ở lớp nhận", value=assignments[assignment]["title"], max_chars=80)
            term = st.selectbox("Học kỳ của bản sao", [1, 2] if source["school_id"] else [None, 1, 2],
                                format_func=lambda value: f"Học kỳ {value}" if value else "Chưa phân kỳ")
            fields = show_schedule_fields({"required": assignments[assignment]["required"]})
            if st.form_submit_button("Sao chép bộ bài"):
                try:
                    copy_assignment(identity, assignment, target, title, term, schedule=parse_schedule(fields))
                    st.success("Đã sao chép danh sách bài sang lớp nhận.")
                except (ValueError, PermissionError) as error:
                    st.error(str(error))


def show_class_admin():
    st.subheader("Tài khoản giáo viên")
    with st.form("new_class_teacher", clear_on_submit=True):
        username = st.text_input("Tên đăng nhập giáo viên mới", max_chars=32)
        password = st.text_input("Mật khẩu ban đầu của giáo viên", type="password", max_chars=128, help=PASSWORD_POLICY)
        if st.form_submit_button("Tạo tài khoản giáo viên"):
            try:
                create_teacher(username, password)
                st.success("Đã tạo tài khoản giáo viên.")
            except ValueError as error:
                st.error(str(error))
    teachers = list_teachers()
    if teachers:
        name = st.selectbox(
            "Quản lý giáo viên", list(teachers),
            format_func=lambda key: f"{key} · {'Đang hoạt động' if teachers[key] else 'Đã khóa'}",
        )
        if st.button("Khóa giáo viên" if teachers[name] else "Mở khóa giáo viên"):
            update_teacher(name, active=not teachers[name])
            st.rerun()
        with st.form("reset_class_teacher", clear_on_submit=True):
            new_password = st.text_input("Mật khẩu thay thế của giáo viên", type="password", max_chars=128, help=PASSWORD_POLICY)
            if st.form_submit_button("Đặt lại mật khẩu giáo viên"):
                try:
                    update_teacher(name, password=new_password)
                    st.success("Đã đặt lại mật khẩu giáo viên.")
                except ValueError as error:
                    st.error(str(error))
    classes = {row["id"]: row for row in admin_classes()}
    if classes:
        st.subheader("Quản lý lớp")
        class_id = st.selectbox(
            "Lớp cần quản lý", list(classes),
            format_func=lambda key: f'{classes[key]["name"]} · {classes[key]["teacher"]}',
        )
        row = classes[class_id]
        st.caption("Đã lưu trữ" if row["archived"] else "Đang mở")
        if st.button("Mở lại lớp" if row["archived"] else "Lưu trữ lớp"):
            archive_class(class_id, not row["archived"])
            st.rerun()
        available = [name for name, active in teachers.items() if active and name != row["teacher"]]
        if available:
            replacement = st.selectbox("Giáo viên phụ trách mới", available)
            if st.button("Chuyển người phụ trách"):
                transfer_class(class_id, replacement)
                st.rerun()


def show_student_classes(identity):
    with st.form("join_classroom", clear_on_submit=True):
        code = st.text_input("Mã tham gia lớp", max_chars=10)
        if st.form_submit_button("Tham gia lớp"):
            try:
                st.success(f"Đã vào lớp {join_class(identity, code)}.")
            except (PermissionError, ValueError) as error:
                st.error(str(error))
    classes = {row["id"]: row for row in student_classes(identity)}
    if not classes:
        st.caption("Nhập mã do giáo viên cung cấp để thấy bài được giao.")
        return None
    requested = st.session_state.pop("today_task", None)
    if requested and requested[0] in classes:
        for key in ("student_class", "student_assignment", "student_task", "student_kind", "student_progress"):
            st.session_state.pop(key, None)
        st.session_state.student_class = requested[0]
    class_id = st.selectbox(
        "Lớp của em", list(classes), key="student_class",
        format_func=lambda key: class_label(classes[key]),
    )
    assignments = defaultdict(list)
    rows = student_assignments(identity, class_id)
    if not rows:
        st.caption("Lớp chưa có bài được giao.")
        return None
    kind = st.selectbox("Loại bài cần xem", ["Tất cả", "Bắt buộc", "Bài ôn"], key="student_kind")
    progress = st.selectbox("Tiến độ của em", PROGRESS, key="student_progress")
    for row in sorted(rows, key=lambda item: not item["required"]):
        if kind != "Tất cả" and row["required"] != (kind == "Bắt buộc"):
            continue
        if progress != "Tất cả" and progress_label(row["status"]) != progress:
            continue
        assignments[row["id"]].append(row)
    if not assignments:
        st.caption("Chưa có bài phù hợp với bộ lọc.")
        return None
    if requested and requested[1] in assignments:
        st.session_state.student_assignment = requested[1]
    assignment_id = st.selectbox(
        "Bài được giao", list(assignments), key="student_assignment",
        format_func=lambda key: assignments[key][0]["title"],
    )
    st.caption(describe_schedule(assignments[assignment_id][0]))
    tasks = {row["problem_id"]: row for row in assignments[assignment_id]}
    if requested and requested[2] in tasks:
        st.session_state.student_task = requested[2]
    code = st.selectbox(
        "Bài trong danh sách giao", list(tasks), key="student_task",
        format_func=lambda item: (
            f'{item} · {"Phân thức đại số" if item in FRACTION_CODES else MODULE_NAMES[item[0]]}'
        ),
    )
    st.caption(f'Tiến độ bài đang chọn · {progress_label(tasks[code]["status"])}')
    if classes[class_id]["archived"]:
        st.info("Lớp đã lưu trữ. Em vẫn xem được tiến độ đã ghi.")
        return None
    if tasks[code]["phase"] != "Đang mở":
        st.info("Bài chưa đến giờ mở." if tasks[code]["phase"] == "Sắp mở" else "Bài đã đến hạn dừng nộp.")
        return None
    target = (assignment_id, code)
    if st.button("Mở bài được giao") or requested == (class_id, assignment_id, code):
        st.session_state.class_target = target
    return target if st.session_state.get("class_target") == target else None
