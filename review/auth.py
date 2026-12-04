"""课堂 SQLite 注册、密码校验，以及复盘台的角色和可撤销会话。"""
import argparse
import hashlib
import secrets
import sqlite3
import sys
import time
from getpass import getpass

from pwdlib import PasswordHash

from .settings import database


ROLE_NAMES = {"viewer": "观察员", "researcher": "研究员", "admin": "管理员"}
SESSION_SECONDS = 8 * 60 * 60
PASSWORDS = PasswordHash.recommended()
DUMMY_HASH = PASSWORDS.hash(secrets.token_urlsafe(32))


class AuthError(Exception):
    def __init__(self, status, message):
        self.status = status
        super().__init__(message)


def initialize():
    with database() as conn:
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS auth_users(
                id INTEGER PRIMARY KEY, username TEXT NOT NULL COLLATE NOCASE UNIQUE,
                password_hash TEXT NOT NULL, role TEXT NOT NULL
                CHECK(role IN ('viewer','researcher','admin')));
            CREATE TABLE IF NOT EXISTS auth_sessions(
                digest TEXT PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES auth_users(id),
                expires_at INTEGER NOT NULL);
            CREATE INDEX IF NOT EXISTS auth_sessions_user ON auth_sessions(user_id);
        """)


def _create_user(username, password, confirm_password, *, first_admin=False):
    username = username.strip()
    if not 2 <= len(username) <= 32 or not all(c.isalnum() or c in "._-" for c in username):
        raise AuthError(422, "用户名须为 2–32 个字符，可使用中英文、数字、点、下划线或短横线。")
    if password != confirm_password:
        raise AuthError(422, "两次输入的密码不一致。")
    if not 8 <= len(password) <= 128:
        raise AuthError(422, "密码长度须为 8–128 个字符。")
    hashed = PASSWORDS.hash(password)
    role = "admin" if first_admin else "viewer"
    with database() as conn:
        conn.execute("BEGIN IMMEDIATE")
        if first_admin and conn.execute("SELECT 1 FROM auth_users WHERE role='admin'").fetchone():
            raise AuthError(409, "管理员已存在。请由现有管理员在账号管理页分配角色。")
        try:
            row = conn.execute("INSERT INTO auth_users(username,password_hash,role) VALUES(?,?,?)",
                               (username, hashed, role))
        except sqlite3.IntegrityError as exc:
            raise AuthError(409, "用户名已被使用。") from exc
        return {"id": row.lastrowid, "username": username, "role": role}


def register(username, password, confirm_password):
    return _create_user(username, password, confirm_password)


def create_first_admin(username, password, confirm_password):
    return _create_user(username, password, confirm_password, first_admin=True)


def _digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def login(username, password):
    with database() as conn:
        user = conn.execute("SELECT id,username,password_hash FROM auth_users WHERE username=?",
                            (username.strip(),)).fetchone()
    if len(password) > 128 or not PASSWORDS.verify(password, user["password_hash"] if user else DUMMY_HASH) or not user:
        raise AuthError(401, "用户名或密码错误。")
    token = secrets.token_urlsafe(32)
    now = int(time.time())
    with database() as conn:
        conn.execute("DELETE FROM auth_sessions WHERE expires_at<=?", (now,))
        conn.execute("INSERT INTO auth_sessions(digest,user_id,expires_at) VALUES(?,?,?)",
                     (_digest(token), user["id"], now + SESSION_SECONDS))
        profile = conn.execute("SELECT id,username,role FROM auth_users WHERE id=?", (user["id"],)).fetchone()
    return {"access_token": token, "token_type": "bearer", "expires_at": now + SESSION_SECONDS, "user": dict(profile)}


def session_user(token):
    with database() as conn:
        row = conn.execute("""SELECT u.id,u.username,u.role FROM auth_sessions s JOIN auth_users u
            ON u.id=s.user_id WHERE s.digest=? AND s.expires_at>?""", (_digest(token), int(time.time()))).fetchone()
    if not row:
        raise AuthError(401, "请登录。会话已过期或已退出时需要重新登录。")
    return dict(row)


def logout(token):
    with database() as conn:
        conn.execute("DELETE FROM auth_sessions WHERE digest=?", (_digest(token),))


def can_research(user):
    return user["role"] in {"researcher", "admin"}


def require_research(allowed):
    if not allowed:
        raise AuthError(403, "此操作需要研究员或管理员权限。观察员可以查看已有记录。")


def users():
    with database() as conn:
        return [dict(row) for row in conn.execute("SELECT id,username,role FROM auth_users ORDER BY id")]


def change_role(actor_id, user_id, role):
    if role not in ROLE_NAMES:
        raise AuthError(422, "未知的账户角色。")
    with database() as conn:
        conn.execute("BEGIN IMMEDIATE")
        actor = conn.execute("SELECT role FROM auth_users WHERE id=?", (actor_id,)).fetchone()
        if not actor or actor["role"] != "admin":
            raise AuthError(403, "账号管理需要管理员权限。")
        user = conn.execute("SELECT id,username,role FROM auth_users WHERE id=?", (user_id,)).fetchone()
        if not user:
            raise AuthError(404, "用户不存在。")
        if user["role"] != role:
            if user["role"] == "admin" and conn.execute("SELECT count(*) FROM auth_users WHERE role='admin'").fetchone()[0] == 1:
                raise AuthError(409, "必须保留至少一名管理员。")
            conn.execute("UPDATE auth_users SET role=? WHERE id=?", (role, user_id))
            conn.execute("DELETE FROM auth_sessions WHERE user_id=?", (user_id,))
    return {**dict(user), "role": role}


def main():
    parser = argparse.ArgumentParser(description="本机初始化管理员，或为已注册用户签发 MCP 会话。")
    parser.add_argument("action", choices=("init-admin", "mcp-token"))
    parser.add_argument("username")
    args = parser.parse_args()
    initialize()
    try:
        password = getpass("密码（输入时隐藏）：")
        if args.action == "init-admin":
            create_first_admin(args.username, password, getpass("再次输入密码："))
            print("管理员已创建，请在复盘台登录。")
        else:
            print(login(args.username, password)["access_token"])
    except AuthError as exc:
        sys.exit(str(exc))


if __name__ == "__main__":
    main()
