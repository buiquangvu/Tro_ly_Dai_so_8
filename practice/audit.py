"""Append an administrative action in the same database transaction."""

SCHEMA = """
CREATE TABLE IF NOT EXISTS admin_audit (
    id INTEGER PRIMARY KEY,
    timestamp_utc TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    role TEXT NOT NULL,
    actor TEXT NOT NULL,
    action TEXT NOT NULL,
    target TEXT NOT NULL,
    scope TEXT NOT NULL
)
"""

AUDIT_LABELS = {
    "timestamp_utc": "Thời điểm UTC", "role": "Vai trò", "actor": "Tài khoản thực hiện",
    "action": "Thao tác", "target": "Đối tượng", "scope": "Mã lớp hoặc trường",
}


def record_audit(db, action, target, *, role="Quản trị hệ thống", actor="Quản trị dùng chung", scope=""):
    db.execute(SCHEMA)
    db.execute(
        "INSERT INTO admin_audit(role, actor, action, target, scope) VALUES (?, ?, ?, ?, ?)",
        (role, actor, action, target, scope),
    )
