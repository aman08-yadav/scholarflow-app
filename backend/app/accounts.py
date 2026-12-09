"""Accounts, roles and sessions.

Two roles only: an applicant, who sends an application, and an admin, who reads
it and decides. Passwords are stored as salted PBKDF2 hashes, never as text.
This is a small local login, not a replacement for a real identity provider.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import secrets
import threading
import time
from dataclasses import dataclass

from .config import get_settings

settings = get_settings()

ROLES = {"applicant", "admin"}

# One process serves every request, so a thread lock is enough to stop two
# logins from writing the session file at the same moment.
_LOCK = threading.Lock()
SESSION_SECONDS = 7 * 24 * 3600
ITERATIONS = 200_000


class AccountError(Exception):
    """A message safe to show to the person using the form."""

    def __init__(self, message: str, status: int = 422):
        super().__init__(message)
        self.message = message
        self.status = status


@dataclass
class User:
    username: str
    role: str
    display_name: str

    def to_dict(self) -> dict:
        return {"username": self.username, "role": self.role, "display_name": self.display_name}


def _dir() -> str:
    os.makedirs(settings.accounts_dir, exist_ok=True)
    return settings.accounts_dir


def _read(name: str, default):
    path = os.path.join(_dir(), name)
    if not os.path.exists(path):
        return default
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def _write(name: str, value) -> None:
    path = os.path.join(_dir(), name)
    temporary = f"{path}.part"
    with open(temporary, "w", encoding="utf-8") as handle:
        json.dump(value, handle, indent=2)
    # A bind mount on Windows can refuse the replace for a moment.
    for attempt in range(5):
        try:
            os.replace(temporary, path)
            return
        except OSError:
            if attempt == 4:
                raise
            time.sleep(0.05)


def _hash_password(password: str, salt: str | None = None) -> str:
    salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), ITERATIONS)
    return f"pbkdf2_sha256${ITERATIONS}${salt}${digest.hex()}"


def _check_password(password: str, stored: str) -> bool:
    try:
        _scheme, iterations, salt, expected = stored.split("$")
    except ValueError:
        return False
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), int(iterations))
    return hmac.compare_digest(digest.hex(), expected)


def _clean_username(username: str) -> str:
    name = username.strip().lower()
    if not (3 <= len(name) <= 32) or not all(char.isalnum() or char in "._-" for char in name):
        raise AccountError("Use 3 to 32 characters: letters, numbers, dot, dash or underscore.")
    return name


def _require_password(password: str) -> None:
    if len(password) < 8:
        raise AccountError("Use a password of at least 8 characters.")


def _find(username: str) -> dict | None:
    for record in _read("users.json", []):
        if record["username"] == username:
            return record
    return None


def register(username: str, password: str, display_name: str) -> User:
    """Self-registration always creates an applicant. Admins are seeded only."""
    name = _clean_username(username)
    _require_password(password)
    with _LOCK:
        if _find(name):
            raise AccountError("That username is already taken.", status=409)
        users = _read("users.json", [])
        users.append(
            {
                "username": name,
                "role": "applicant",
                "display_name": (display_name.strip() or name)[:60],
                "password": _hash_password(password),
                "created_at": time.time(),
            }
        )
        _write("users.json", users)
    return User(name, "applicant", (display_name.strip() or name)[:60])


def create_user(username: str, password: str, display_name: str, role: str) -> User:
    if role not in ROLES:
        raise AccountError("Unknown role.")
    user = register(username, password, display_name)
    with _LOCK:
        users = _read("users.json", [])
        for record in users:
            if record["username"] == user.username:
                record["role"] = role
        _write("users.json", users)
    return User(user.username, role, user.display_name)


def authenticate(username: str, password: str) -> User:
    record = _find(_clean_username(username))
    # One message for both cases: a wrong password must not confirm a username.
    if record is None or not _check_password(password, record["password"]):
        raise AccountError("That username and password do not match an account.", status=401)
    return User(record["username"], record["role"], record["display_name"])


def issue_token(user: User) -> str:
    token = secrets.token_urlsafe(32)
    with _LOCK:
        sessions = _read("sessions.json", {})
        now = time.time()
        sessions = {
            key: value for key, value in sessions.items() if now - value["created_at"] < SESSION_SECONDS
        }
        sessions[token] = {"username": user.username, "role": user.role, "created_at": now}
        _write("sessions.json", sessions)
    return token


def revoke(token: str) -> None:
    with _LOCK:
        sessions = _read("sessions.json", {})
        if sessions.pop(token, None) is not None:
            _write("sessions.json", sessions)


def user_from_token(token: str | None) -> User | None:
    if not token:
        return None
    session = _read("sessions.json", {}).get(token)
    if session is None or time.time() - session["created_at"] >= SESSION_SECONDS:
        return None
    record = _find(session["username"])
    if record is None:
        return None
    return User(record["username"], record["role"], record["display_name"])


def ensure_seeded() -> None:
    """One admin and one applicant for a demo. Set a real password with env vars.

    SF_ADMIN_PASSWORD and SF_DEMO_PASSWORD change these before first start. The
    values below are public demo values and must not be used for real data.
    """
    if _find("admin") is None:
        create_user("admin", os.environ.get("SF_ADMIN_PASSWORD", "admin-demo-pass"), "Scheme Administrator", "admin")
    if _find("aman") is None:
        create_user("aman", os.environ.get("SF_DEMO_PASSWORD", "aman-demo-pass"), "Aman Kumar", "applicant")


ensure_seeded()
