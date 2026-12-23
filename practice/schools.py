"""School administration with per-school authorization."""

import hashlib
import secrets
import sqlite3
import time
from contextlib import nullcontext
from uuid import uuid4

from practice.audit import record_audit
from practice.classroom_schema import CLASS_CONTEXT, CONTEXT_FIELDS, TEACHER_INVITE_SCHEMA
from practice.classrooms import change_class_owner, classroom_db, insert_class, published_assignment_rows, title_value
from practice.student_accounts import clean_username, clear_attempts, dummy_hash, hash_password, reserve_attempt, verify_password


def create_school(name):
    school_id = uuid4().hex
    try:
        with classroom_db(write=True) as db:
            db.execute("INSERT INTO schools VALUES (?, ?)", (school_id, title_value(name)))
            record_audit(db, "Tạo trường", school_id, scope=school_id)
    except sqlite3.IntegrityError as error:
        raise ValueError("Tên trường đã được sử dụng.") from error
    return school_id


def list_schools():
    with classroom_db() as db:
        return [dict(row) for row in db.execute("SELECT * FROM schools ORDER BY name")]


def provision_school_admin(school_id, username, password):
    name, encoded = clean_username(username), hash_password(password)
    with classroom_db(write=True) as db:
        if not db.execute("SELECT 1 FROM schools WHERE id = ?", (school_id,)).fetchone():
            raise ValueError("Trường không tồn tại.")
        existing = db.execute("SELECT school_id FROM school_admins WHERE username = ?", (name,)).fetchone()
        if existing and existing["school_id"] != school_id:
            raise ValueError("Tên này đã thuộc trường khác.")
        db.execute(
            """INSERT INTO school_admins(username, school_id, password_hash) VALUES (?, ?, ?)
               ON CONFLICT(username) DO UPDATE SET password_hash = excluded.password_hash, revision = revision + 1""",
            (name, school_id, encoded),
        )
        record_audit(db, "Đặt lại mật khẩu quản trị trường" if existing else "Cấp quản trị trường", name, scope=school_id)
    clear_attempts(f"school:{name}")


def list_school_admins(school_id):
    with classroom_db() as db:
        return {row["username"]: bool(row["active"]) for row in db.execute(
            "SELECT username, active FROM school_admins WHERE school_id = ? ORDER BY username", (school_id,),
        )}


def set_school_admin_active(school_id, username, active):
    with classroom_db(write=True) as db:
        changed = db.execute(
            """UPDATE school_admins SET active = ?, revision = revision + 1
               WHERE school_id = ? AND username = ? AND active <> ?""",
            (int(active), school_id, username, int(active)),
        )
        if changed.rowcount:
            record_audit(db, "Mở khóa quản trị trường" if active else "Khóa quản trị trường", username, scope=school_id)
    if active:
        clear_attempts(f"school:{username}")


def school_admin_context(identity, db=None):
    if not identity:
        return None
    with (classroom_db() if db is None else nullcontext(db)) as connection:
        row = connection.execute(
            """SELECT s.* FROM school_admins a JOIN schools s ON s.id = a.school_id
               WHERE a.username = ? AND a.revision = ? AND a.active = 1""", identity,
        ).fetchone()
        return dict(row) if row else None


def school_login(username, password):
    try:
        name = clean_username(username)
    except ValueError:
        name = ""
    with classroom_db() as db:
        row = db.execute("SELECT * FROM school_admins WHERE username = ?", (name,)).fetchone()
    bucket = f"school:{name}" if row else "school:unknown"
    if not reserve_attempt(bucket) or not verify_password(row["password_hash"] if row else dummy_hash(), password) or not row:
        return None
    identity = name, row["revision"]
    if school_admin_context(identity):
        clear_attempts(bucket)
        return identity
    return None


def scope(db, identity):
    school = school_admin_context(identity, db)
    if not school:
        raise PermissionError("Phiên quản trị trường đã hết hiệu lực.")
    return school["id"]


def require_teacher(db, school_id, username, *, active=False):
    row = db.execute(
        """SELECT a.active FROM teacher_accounts a JOIN school_teachers t USING(username)
           WHERE a.username = ? AND t.school_id = ?""", (username, school_id),
    ).fetchone()
    if not row or (active and not row["active"]):
        raise PermissionError("Giáo viên không thuộc phạm vi thao tác của trường.")
    return row


def school_teachers(identity):
    with classroom_db() as db:
        school_id = scope(db, identity)
        return {row["username"]: bool(row["active"]) for row in db.execute(
            """SELECT a.username, a.active FROM teacher_accounts a JOIN school_teachers t USING(username)
               WHERE t.school_id = ? ORDER BY a.username""", (school_id,),
        )}


def insert_school_teacher(db, school_id, username, encoded):
    result = db.execute(
        """INSERT INTO teacher_accounts(username, password_hash) VALUES (?, ?)
           ON CONFLICT(username) DO NOTHING""", (username, encoded),
    )
    if result.rowcount != 1:
        raise ValueError("Tên đăng nhập giáo viên đã được sử dụng.")
    db.execute("INSERT INTO school_teachers VALUES (?, ?)", (username, school_id))


def create_school_teacher(identity, username, password):
    name, encoded = clean_username(username), hash_password(password)
    with classroom_db(write=True) as db:
        school_id = scope(db, identity)
        insert_school_teacher(db, school_id, name, encoded)
        record_audit(db, "Tạo giáo viên của trường", name, role="Quản trị trường", actor=identity[0], scope=school_id)


def issue_teacher_invitation(identity, username, days=3):
    name = clean_username(username)
    if type(days) is not int or days not in (1, 3, 7):
        raise ValueError("Chọn thời hạn 1, 3 hoặc 7 ngày.")
    code = secrets.token_urlsafe(24)
    digest = hashlib.sha256(code.encode()).hexdigest()
    with classroom_db(write=True) as db:
        school_id = scope(db, identity)
        db.execute(TEACHER_INVITE_SCHEMA)
        if db.execute("SELECT 1 FROM teacher_accounts WHERE username = ?", (name,)).fetchone():
            raise ValueError("Tên đăng nhập giáo viên đã được sử dụng.")
        now = int(time.time())
        expires_at = now + days * 86400
        db.execute(
            """UPDATE teacher_invitations SET revoked_at = ?
               WHERE school_id = ? AND username = ? AND expires_at > ?
                     AND consumed_at IS NULL AND revoked_at IS NULL""",
            (now, school_id, name, now),
        )
        invitation_id = uuid4().hex
        db.execute(
            """INSERT INTO teacher_invitations(id, code_digest, school_id, username, expires_at)
               VALUES (?, ?, ?, ?, ?)""",
            (invitation_id, digest, school_id, name, expires_at),
        )
        record_audit(db, "Cấp lời mời giáo viên", invitation_id,
                     role="Quản trị trường", actor=identity[0], scope=school_id)
    return code, expires_at


def list_teacher_invitations(identity):
    with classroom_db() as db:
        school_id = scope(db, identity)
        db.execute(TEACHER_INVITE_SCHEMA)
        return [dict(row) for row in db.execute(
            """SELECT id, username, expires_at, consumed_at, revoked_at FROM teacher_invitations
               WHERE school_id = ? ORDER BY rowid DESC""", (school_id,),
        )]


def revoke_teacher_invitation(identity, invitation_id):
    with classroom_db(write=True) as db:
        school_id = scope(db, identity)
        db.execute(TEACHER_INVITE_SCHEMA)
        now = int(time.time())
        result = db.execute(
            """UPDATE teacher_invitations SET revoked_at = ?
               WHERE id = ? AND school_id = ? AND consumed_at IS NULL AND revoked_at IS NULL AND expires_at > ?""",
            (now, invitation_id, school_id, now),
        )
        if result.rowcount != 1:
            raise ValueError("Lời mời không còn hiệu lực trong trường này.")
        record_audit(db, "Thu hồi lời mời giáo viên", invitation_id,
                     role="Quản trị trường", actor=identity[0], scope=school_id)


def activate_teacher_invitation(code, username, password):
    name = clean_username(username)
    value = code.strip()
    invalid = "Mã mời hoặc tên đăng nhập không hợp lệ, hoặc lời mời đã hết hiệu lực."
    if len(value) != 32:
        raise ValueError(invalid)
    digest = hashlib.sha256(value.encode()).hexdigest()
    with classroom_db(write=True) as db:
        db.execute(TEACHER_INVITE_SCHEMA)
        invitation = db.execute(
            """SELECT i.id, i.school_id, s.name AS school_name
               FROM teacher_invitations i JOIN schools s ON s.id = i.school_id
               WHERE i.code_digest = ? AND i.username = ? AND i.expires_at > ?
                     AND i.consumed_at IS NULL AND i.revoked_at IS NULL""",
            (digest, name, int(time.time())),
        ).fetchone()
        if not invitation:
            raise ValueError(invalid)
        insert_school_teacher(db, invitation["school_id"], name, hash_password(password))
        now = int(time.time())
        result = db.execute(
            "UPDATE teacher_invitations SET consumed_at = ? WHERE id = ? AND expires_at > ?",
            (now, invitation["id"], now),
        )
        if result.rowcount != 1:
            raise ValueError(invalid)
        record_audit(db, "Kích hoạt tài khoản giáo viên", name,
                     role="Giáo viên", actor=name, scope=invitation["school_id"])
    return (name, 1), invitation["school_name"]


def attach_existing_teacher(school_id, username):
    """System administrator enrolls a legacy teacher once."""
    with classroom_db(write=True) as db:
        if not db.execute("SELECT 1 FROM schools WHERE id = ?", (school_id,)).fetchone():
            raise ValueError("Trường không tồn tại.")
        if not db.execute("SELECT 1 FROM teacher_accounts WHERE username = ?", (username,)).fetchone():
            raise ValueError("Giáo viên không tồn tại.")
        row = db.execute("SELECT school_id FROM school_teachers WHERE username = ?", (username,)).fetchone()
        if row and row["school_id"] != school_id:
            raise ValueError("Giáo viên đã thuộc trường khác.")
        changed = db.execute("INSERT OR IGNORE INTO school_teachers VALUES (?, ?)", (username, school_id))
        if changed.rowcount:
            record_audit(db, "Gắn giáo viên vào trường", username, scope=school_id)


def school_update_teacher(identity, username, *, password=None, active=None):
    encoded = hash_password(password) if password is not None else None
    with classroom_db(write=True) as db:
        school_id = scope(db, identity)
        require_teacher(db, school_id, username)
        if db.execute(
            """SELECT 1 FROM classrooms c WHERE c.teacher = ?
               AND NOT EXISTS(SELECT 1 FROM school_classes WHERE class_id = c.id)""", (username,),
        ).fetchone():
            raise ValueError("Hãy tiếp nhận các lớp cũ của giáo viên trước khi thay đổi quyền tài khoản.")
        if encoded is not None:
            db.execute("UPDATE teacher_accounts SET password_hash = ?, revision = revision+1 WHERE username = ?",
                       (encoded, username))
            record_audit(db, "Đặt lại mật khẩu giáo viên", username,
                         role="Quản trị trường", actor=identity[0], scope=school_id)
        if active is not None:
            changed = db.execute("UPDATE teacher_accounts SET active = ?, revision = revision+1 WHERE username = ? AND active<>?",
                       (int(active), username, int(active)))
            if changed.rowcount:
                record_audit(db, "Mở khóa giáo viên" if active else "Khóa giáo viên", username,
                             role="Quản trị trường", actor=identity[0], scope=school_id)
    if encoded is not None or active:
        clear_attempts(f"teacher:{username}")


def school_years(identity):
    with classroom_db() as db:
        school_id = scope(db, identity)
        return [dict(row) for row in db.execute(
            "SELECT * FROM school_years WHERE school_id = ? ORDER BY start_year DESC", (school_id,),
        )]


def create_year(identity, start_year):
    if type(start_year) is not int or not 2000 <= start_year <= 2100:
        raise ValueError("Nhập năm bắt đầu trong khoảng 2000–2100.")
    year_id = uuid4().hex
    try:
        with classroom_db(write=True) as db:
            school_id = scope(db, identity)
            db.execute("INSERT INTO school_years VALUES (?, ?, ?)", (year_id, school_id, start_year))
            record_audit(db, "Tạo năm học", year_id, role="Quản trị trường", actor=identity[0], scope=school_id)
    except sqlite3.IntegrityError as error:
        raise ValueError("Năm học đã tồn tại.") from error
    return year_id


def attach_legacy_class(identity, class_id, year_id):
    """Enroll the original class without rekeying rosters, assignments or runs."""
    with classroom_db(write=True) as db:
        school_id = scope(db, identity)
        eligible = db.execute(
            """SELECT 1 FROM classrooms c JOIN school_teachers t ON t.username = c.teacher
               JOIN school_years y ON y.school_id = t.school_id WHERE c.id = ? AND y.id = ?
               AND t.school_id = ? AND NOT EXISTS(SELECT 1 FROM school_classes WHERE class_id = c.id)""",
            (class_id, year_id, school_id),
        ).fetchone()
        if not eligible:
            raise PermissionError("Lớp cũ hoặc năm học không đủ điều kiện tiếp nhận.")
        db.execute("INSERT INTO school_classes VALUES (?, ?)", (class_id, year_id))
        record_audit(db, "Tiếp nhận lớp cũ", class_id, role="Quản trị trường", actor=identity[0], scope=school_id)


def school_legacy_classes(identity):
    with classroom_db() as db:
        return [dict(row) for row in db.execute(
            """SELECT c.id, c.name, c.teacher FROM classrooms c
               JOIN school_teachers t ON c.teacher = t.username
               WHERE t.school_id = ? AND NOT EXISTS(SELECT 1 FROM school_classes WHERE class_id = c.id)
               ORDER BY c.name""", (scope(db, identity),),
        )]


def school_classes(identity, year_id=None):
    with classroom_db() as db:
        return [dict(row) for row in db.execute(
            f"""SELECT c.id, c.name, c.teacher, c.archived, {CONTEXT_FIELDS}
                FROM classrooms c {CLASS_CONTEXT}
                WHERE s.id = ? AND (? IS NULL OR y.id = ?)
                ORDER BY y.start_year DESC, c.archived, c.name""", (scope(db, identity), year_id, year_id),
        )]


def school_published_assignments(identity, *, year_id=None, class_id=None, teacher=None):
    with classroom_db() as db:
        school_id = scope(db, identity)
        if class_id is not None:
            require_school_class(db, school_id, class_id)
        return published_assignment_rows(
            db, school_id=school_id, class_id=class_id, year_id=year_id, teacher=teacher,
        )


def school_year_overview(identity, year_id):
    with classroom_db() as db:
        return [dict(row) for row in db.execute(
            f"""SELECT c.name, c.teacher, c.archived,
                       (SELECT COUNT(*) FROM class_members m WHERE m.class_id = c.id AND m.active = 1)
                           AS member_count,
                       (SELECT COUNT(*) FROM assignments a
                        LEFT JOIN assignment_schedule q ON q.assignment_id = a.id
                        WHERE a.class_id = c.id AND COALESCE(q.draft, 0) = 0) AS assignment_count
                FROM classrooms c {CLASS_CONTEXT}
                WHERE s.id = ? AND y.id = ?
                ORDER BY c.archived, c.name""", (scope(db, identity), year_id),
        )]


def require_school_class(db, school_id, class_id):
    row = db.execute(
        f"SELECT c.* FROM classrooms c {CLASS_CONTEXT} WHERE c.id = ? AND s.id = ?", (class_id, school_id),
    ).fetchone()
    if not row:
        raise PermissionError("Lớp không thuộc trường này.")
    return row


def create_school_class(identity, name, year_id, teacher):
    with classroom_db(write=True) as db:
        school_id = scope(db, identity)
        require_teacher(db, school_id, teacher, active=True)
        if not year_id:
            raise ValueError("Chọn năm học của lớp.")
        class_id = insert_class(db, teacher, name, year_id)
        record_audit(db, "Tạo lớp của trường", class_id, role="Quản trị trường", actor=identity[0], scope=school_id)
        return class_id


def update_school_class(identity, class_id, *, teacher=None, archived=None):
    with classroom_db(write=True) as db:
        school_id = scope(db, identity)
        require_school_class(db, school_id, class_id)
        if teacher is not None:
            change_class_owner(db, class_id, teacher)
            record_audit(db, "Chuyển giáo viên phụ trách", teacher,
                         role="Quản trị trường", actor=identity[0], scope=class_id)
        if archived is not None:
            changed = db.execute("UPDATE classrooms SET archived = ? WHERE id = ? AND archived <> ?",
                                 (int(archived), class_id, int(archived)))
            if changed.rowcount:
                record_audit(db, "Lưu trữ lớp" if archived else "Mở lại lớp", class_id,
                             role="Quản trị trường", actor=identity[0], scope=school_id)


def class_students(identity, class_id):
    with classroom_db() as db:
        require_school_class(db, scope(db, identity), class_id)
        return [row["username"] for row in db.execute(
            """SELECT s.username FROM class_members m JOIN student_accounts s USING(history_id)
               WHERE m.class_id = ? AND m.active = 1 ORDER BY s.username""", (class_id,),
        )]


def move_student(identity, username, source_id, target_id):
    with classroom_db(write=True) as db:
        school_id = scope(db, identity)
        require_school_class(db, school_id, source_id)
        target = require_school_class(db, school_id, target_id)
        if source_id == target_id or target["archived"]:
            raise ValueError("Chọn lớp đích khác lớp nguồn và đang mở.")
        row = db.execute(
            """SELECT s.history_id FROM student_accounts s JOIN class_members m USING(history_id)
               WHERE s.username = ? AND m.class_id = ? AND m.active = 1""", (username, source_id),
        ).fetchone()
        if not row:
            raise ValueError("Học sinh không còn trong lớp nguồn.")
        db.execute(
            "UPDATE class_members SET active = 0 WHERE class_id = ? AND history_id = ?",
            (source_id, row["history_id"]),
        )
        db.execute(
            """INSERT INTO class_members(class_id, history_id, active) VALUES (?, ?, 1)
               ON CONFLICT(class_id, history_id) DO UPDATE SET active = 1""", (target_id, row["history_id"]),
        )
        record_audit(db, "Chuyển học sinh", username,
                     role="Quản trị trường", actor=identity[0], scope=f"{source_id} → {target_id}")
