"""Tài khoản học sinh và hồ sơ hiển thị lưu cùng SQLite luyện tập."""

import re
import time
from contextlib import closing, contextmanager
from functools import lru_cache
from uuid import uuid4

from argon2 import PasswordHasher
from argon2.exceptions import VerificationError

from practice.audit import record_audit
from practice.session_log import ACCOUNTS_SCHEMA, connect

PASSWORDS = PasswordHasher(time_cost=2, memory_cost=19456, parallelism=1)
ATTEMPTS_SCHEMA = """
CREATE TABLE IF NOT EXISTS login_attempts (
    bucket TEXT PRIMARY KEY,
    count INTEGER NOT NULL,
    expires REAL NOT NULL
)
"""

PROFILE_SCHEMA = """
CREATE TABLE IF NOT EXISTS student_profiles (
    username TEXT PRIMARY KEY REFERENCES student_accounts(username),
    display_name TEXT NOT NULL
)
"""


@contextmanager
def accounts_db():
    with closing(connect()) as db, db:
        db.execute(ACCOUNTS_SCHEMA)
        yield db


def clean_username(username):
    value = username.strip().lower()
    if not re.fullmatch(r"[a-z0-9][a-z0-9._-]{2,31}", value):
        raise ValueError("Tên đăng nhập cần 3–32 ký tự, dùng chữ không dấu, số, dấu chấm, gạch dưới hoặc gạch nối.")
    return value


PASSWORD_POLICY = "Mật khẩu cần 6–18 ký tự."


def valid_new_password(password):
    return 6 <= len(password) <= 18 and bool(password.strip())


def hash_password(password):
    if not valid_new_password(password):
        raise ValueError(PASSWORD_POLICY)
    return PASSWORDS.hash(password)


@lru_cache(maxsize=1)
def dummy_hash():
    return PASSWORDS.hash(uuid4().hex)


def verify_password(encoded, password):
    if not password or len(password) > 128:
        return False
    try:
        return PASSWORDS.verify(encoded, password)
    except VerificationError:
        return False


def reserve_attempt(bucket):
    now = time.time()
    with closing(connect()) as db, db:
        db.execute(ATTEMPTS_SCHEMA)
        cursor = db.execute(
            """INSERT INTO login_attempts VALUES (?, 1, ?)
               ON CONFLICT(bucket) DO UPDATE SET
                   count = CASE WHEN expires <= ? THEN 1 ELSE count + 1 END,
                   expires = CASE WHEN expires <= ? THEN excluded.expires ELSE expires END
               WHERE expires <= ? OR count < 5""",
            (bucket, now + 60, now, now, now),
        )
        return cursor.rowcount == 1


def clear_attempts(bucket):
    with closing(connect()) as db, db:
        db.execute(ATTEMPTS_SCHEMA)
        db.execute("DELETE FROM login_attempts WHERE bucket = ?", (bucket,))


def insert_student(db, username, encoded):
    history_id = uuid4().hex
    result = db.execute(
        """INSERT INTO student_accounts(username, history_id, password_hash) VALUES (?, ?, ?)
           ON CONFLICT(username) DO NOTHING""",
        (username, history_id, encoded),
    )
    if result.rowcount != 1:
        raise ValueError("Tên đăng nhập đã được sử dụng.")
    return username, history_id, 1


def create_student(username, password):
    username = clean_username(username)
    encoded = hash_password(password)
    with accounts_db() as db:
        insert_student(db, username, encoded)
        record_audit(db, "Tạo tài khoản học sinh", username)
    return username


def student_display_name(identity):
    username, history_id, revision = identity
    with accounts_db() as db:
        db.execute(PROFILE_SCHEMA)
        row = db.execute(
            """SELECT p.display_name FROM student_profiles p JOIN student_accounts s USING(username)
               WHERE s.username = ? AND s.history_id = ? AND s.revision = ? AND s.active = 1""",
            (username, history_id, revision),
        ).fetchone()
    return row[0] if row else None


def students():
    with accounts_db() as db:
        return list(db.execute("SELECT username, active FROM student_accounts ORDER BY username"))


def authenticate(username, password):
    try:
        username = clean_username(username)
    except ValueError:
        username = ""
    with accounts_db() as db:
        row = db.execute(
            "SELECT history_id, password_hash, revision, active FROM student_accounts WHERE username = ?",
            (username,),
        ).fetchone()
    bucket = f"student:{username}" if row else "student:unknown"
    if not reserve_attempt(bucket):
        return None
    encoded = row[1] if row else dummy_hash()
    if not verify_password(encoded, password) or not row or not row[3]:
        return None
    identity = (username, row[0], row[2])
    if student_valid(identity):
        clear_attempts(bucket)
        return identity
    return None


def student_valid(identity):
    username, history_id, revision = identity
    with accounts_db() as db:
        row = db.execute(
            "SELECT revision, active FROM student_accounts WHERE username = ? AND history_id = ?",
            (username, history_id),
        ).fetchone()
    return row == (revision, 1)


def is_guest_history(history_id):
    with accounts_db() as db:
        row = db.execute("SELECT 1 FROM student_accounts WHERE history_id = ?", (history_id,)).fetchone()
    return row is None


def set_student_active(username, active):
    with accounts_db() as db:
        changed = db.execute(
            "UPDATE student_accounts SET active = ?, revision = revision + 1 WHERE username = ? AND active <> ?",
            (int(active), username, int(active)),
        )
        if changed.rowcount:
            record_audit(db, "Mở khóa học sinh" if active else "Khóa học sinh", username)
    if active:
        clear_attempts(f"student:{username}")


def reset_student_password(username, password):
    encoded = hash_password(password)
    with accounts_db() as db:
        changed = db.execute(
            "UPDATE student_accounts SET password_hash = ?, revision = revision + 1 WHERE username = ?",
            (encoded, username),
        )
        if changed.rowcount:
            record_audit(db, "Đặt lại mật khẩu học sinh", username)
    clear_attempts(f"student:{username}")


def change_student_password(identity, current, password):
    username, history_id, revision = identity
    if not authenticate(username, current):
        return False
    encoded = hash_password(password)
    with accounts_db() as db:
        cursor = db.execute(
            """UPDATE student_accounts SET password_hash = ?, revision = revision + 1
               WHERE username = ? AND history_id = ? AND revision = ? AND active = 1""",
            (encoded, username, history_id, revision),
        )
        return cursor.rowcount == 1
