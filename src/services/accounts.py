"""Local per-user sessions and access audit for the operator API."""

import argparse
import hashlib
import hmac
import re
import secrets
import sqlite3
import time
from contextlib import closing, contextmanager
from getpass import getpass
from pathlib import Path

from fastapi import HTTPException, Request
from pydantic import BaseModel, Field, SecretStr

DB = Path(__file__).resolve().parents[2] / "data/private/accounts.sqlite"
ROLES = ("viewer", "operator", "admin")


@contextmanager
def connection():
    DB.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(DB, timeout=5)) as db, db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS users(name TEXT PRIMARY KEY, salt BLOB, digest BLOB, role TEXT);
        CREATE TABLE IF NOT EXISTS sessions(id TEXT PRIMARY KEY, name TEXT, expires INTEGER);
        CREATE TABLE IF NOT EXISTS audit(stamp INTEGER, actor TEXT, action TEXT, status INTEGER);
        CREATE INDEX IF NOT EXISTS audit_time ON audit(stamp);
        """)
        yield db


def derive(password, salt):
    return hashlib.scrypt(
        password.encode(), salt=salt, n=32768, r=8, p=1, maxmem=67108864
    )


def set_user(name, role, password):
    if (
        not re.fullmatch(r"[a-zA-Z0-9_.-]{1,48}", name)
        or role not in ROLES
        or not 12 <= len(password) <= 256
    ):
        raise ValueError(
            "Use a simple username, a valid role and a password of 12–256 characters"
        )
    salt = secrets.token_bytes(16)
    with connection() as db:
        db.execute(
            "INSERT OR REPLACE INTO users VALUES (?,?,?,?)",
            (name, salt, derive(password, salt), role),
        )
        db.execute("DELETE FROM sessions WHERE name=?", (name,))


def fingerprint(token):
    return hashlib.sha256(token.encode()).hexdigest()


def identity(token):
    if not isinstance(token, str) or not token.startswith("ts.") or not DB.exists():
        return None
    with connection() as db:
        return db.execute(
            "SELECT name,role FROM sessions JOIN users USING(name) WHERE id=? AND expires>?",
            (fingerprint(token), time.time()),
        ).fetchone()


class Login(BaseModel):
    name: str = Field(max_length=48)
    password: SecretStr = Field(max_length=256)


def login(body: Login, request: Request):
    with connection() as db:
        row = db.execute(
            "SELECT salt,digest,role FROM users WHERE name=?", (body.name,)
        ).fetchone()
        digest = derive(body.password.get_secret_value(), row[0] if row else bytes(16))
        if not row or not hmac.compare_digest(row[1], digest):
            raise HTTPException(401, "Invalid username or password")
        token = "ts." + secrets.token_urlsafe(36)
        expires = int(time.time()) + 3600
        db.execute("DELETE FROM sessions WHERE expires<=?", (time.time(),))
        db.execute(
            "INSERT INTO sessions VALUES (?,?,?)",
            (fingerprint(token), body.name, expires),
        )
        request.state.actor = body.name
        return dict(token=token, role=row[2], expires=expires)


def logout(request: Request):
    token = request.headers.get("authorization", "").partition(" ")[2]
    with connection() as db:
        db.execute("DELETE FROM sessions WHERE id=?", (fingerprint(token),))
    return {"signed_out": True}


def record(actor, action, status):
    with connection() as db:
        db.execute(
            "INSERT INTO audit VALUES (?,?,?,?)",
            (int(time.time()), actor, action, status),
        )


def history(request: Request):
    if getattr(request.state, "authenticated_role", None) != "admin":
        raise HTTPException(403, "Admin account required")
    with connection() as db:
        return db.execute(
            "SELECT * FROM audit ORDER BY rowid DESC LIMIT 200"
        ).fetchall()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("name")
    parser.add_argument("role", choices=ROLES)
    args = parser.parse_args()
    password = getpass("New password: ")
    if password != getpass("Repeat password: "):
        raise SystemExit("Passwords differ")
    set_user(args.name, args.role, password)
