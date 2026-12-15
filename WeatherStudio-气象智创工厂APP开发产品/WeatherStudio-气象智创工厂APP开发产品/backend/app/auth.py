"""账号与会话：注册、登录、Cookie 会话、首用户接管旧数据。"""

from __future__ import annotations

import hashlib
import hmac
import os
import re
import secrets as pysecrets
import threading
from datetime import datetime, timedelta

import datasets
import db

ITERATIONS = 200_000
SESSION_DAYS = 30
USERNAME_RE = re.compile(r"^[\w\u4e00-\u9fa5.\-]{3,24}$")
COOKIE_NAME = "ws_session"
MAX_PASSWORD = 256
_owner_lock = threading.Lock()


class AuthError(Exception):
    def __init__(self, message: str, code: str = "auth_error"):
        super().__init__(message)
        self.message = message
        self.code = code


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, ITERATIONS)
    return "pbkdf2_sha256$%d$%s$%s" % (ITERATIONS, salt.hex(), digest.hex())


def verify_password(password: str, stored: str) -> bool:
    try:
        scheme, iterations, salt_hex, digest_hex = stored.split("$")
        if scheme != "pbkdf2_sha256":
            return False
        digest = hashlib.pbkdf2_hmac(
            "sha256", password.encode("utf-8"), bytes.fromhex(salt_hex), int(iterations)
        )
        return hmac.compare_digest(digest.hex(), digest_hex)
    except (ValueError, TypeError):
        return False


def public_user(row) -> dict:
    return {
        "id": row["id"],
        "username": row["username"],
        "role": row["role"],
        "created_at": row["created_at"],
    }


def user_count() -> int:
    row = db.query_one("SELECT COUNT(*) AS n FROM users")
    return row["n"] if row else 0


def find_by_username(username: str):
    return db.query_one("SELECT * FROM users WHERE username = ?", (username,))


def claim_local_data(user_id: str) -> None:
    """把升级前 user_id='local' 的数据归到第一个注册用户。"""
    for table in ("datasets", "plans", "apps", "workflows", "chats", "messages", "logs"):
        try:
            db.execute("UPDATE %s SET user_id = ? WHERE user_id = 'local'" % table, (user_id,))
        except Exception:
            pass
    try:
        db.execute("UPDATE settings SET user_id = ? WHERE user_id = 'local'", (user_id,))
    except Exception:
        pass
    try:
        db.execute("UPDATE recent SET user_id = ? WHERE user_id = 'local'", (user_id,))
    except Exception:
        pass


def create_user(username: str, password: str) -> dict:
    username = (username or "").strip()
    if not USERNAME_RE.match(username):
        raise AuthError("用户名 3–24 位，可用中文、字母、数字、点、下划线、短横线")
    if len(password or "") < 6:
        raise AuthError("密码至少 6 位")
    if len(password or "") > MAX_PASSWORD:
        raise AuthError("密码不能超过 %d 位" % MAX_PASSWORD)
    digest = hash_password(password)
    with _owner_lock:
        first = user_count() == 0
        user_id = db.new_id("usr")
        db.execute(
            "INSERT INTO users(id, username, password_hash, role, created_at) VALUES(?,?,?,?,?) "
            "ON CONFLICT(username) DO NOTHING",
            (user_id, username, digest, "owner" if first else "user", db.now()),
        )
        row = find_by_username(username)
        if row["id"] != user_id:
            raise AuthError("用户名已被占用", "username_taken")
        if first:
            claim_local_data(user_id)
            try:
                import keystore
                keystore.claim_local(user_id)
            except Exception:
                pass
    db.set_current_user(user_id)
    try:
        datasets.restore_builtin()
    except Exception as exc:  # 内置数据失败不应阻断注册
        db.log("WARN", "auth", "初始化内置数据失败", "fail", 0, str(exc))
    db.log("INFO", "auth", "注册", "ok", 0, username)
    return public_user(row)


def authenticate(username: str, password: str) -> dict:
    if len(password or "") > MAX_PASSWORD:
        raise AuthError("用户名或密码不正确", "bad_credentials")
    row = find_by_username((username or "").strip())
    if not row or not verify_password(password or "", row["password_hash"]):
        raise AuthError("用户名或密码不正确", "bad_credentials")
    db.log("INFO", "auth", "登录", "ok", 0, row["username"])
    return row


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def create_session(user_id: str) -> str:
    token = pysecrets.token_urlsafe(32)
    expires = (datetime.now() + timedelta(days=SESSION_DAYS)).isoformat(timespec="seconds")
    db.execute(
        "INSERT INTO sessions(token, user_id, expires_at, created_at) VALUES(?,?,?,?)",
        (_token_hash(token), user_id, expires, db.now()),
    )
    return token


def session_user(token: str):
    if not token:
        return None
    row = db.query_one(
        "SELECT u.* FROM sessions s JOIN users u ON u.id = s.user_id "
        "WHERE s.token = ? AND s.expires_at > ?",
        (_token_hash(token), db.now()),
    )
    return row


def delete_session(token: str) -> None:
    if token:
        db.execute("DELETE FROM sessions WHERE token = ?", (_token_hash(token),))


def create_challenge(user_id: str) -> str:
    token = pysecrets.token_urlsafe(24)
    expires = (datetime.now() + timedelta(minutes=5)).isoformat(timespec="seconds")
    db.execute(
        "INSERT INTO login_challenges(token, user_id, expires_at, created_at) VALUES(?,?,?,?)",
        (_token_hash(token), user_id, expires, db.now()),
    )
    return token


def consume_challenge(token: str):
    if not token:
        return None
    digest = _token_hash(token)
    row = db.query_one(
        "SELECT user_id, expires_at FROM login_challenges WHERE token = ?", (digest,))
    if not row:
        return None
    db.execute("DELETE FROM login_challenges WHERE token = ?", (digest,))
    if row["expires_at"] <= db.now():
        return None
    return db.query_one("SELECT * FROM users WHERE id = ?", (row["user_id"],))


def cleanup_sessions() -> None:
    db.execute("DELETE FROM login_challenges WHERE expires_at <= ?", (db.now(),))
    db.execute("DELETE FROM sessions WHERE expires_at <= ?", (db.now(),))