"""Notifications for the two roles.

An applicant's submission creates a note for every admin. An admin's decision
creates a note for that applicant. Nothing is sent by email or SMS, so no
external service and no cost are involved.
"""

from __future__ import annotations

import json
import os
import threading
import time
import uuid

from .accounts import User
from .config import get_settings

settings = get_settings()
KEEP = 500
_LOCK = threading.Lock()


def _path() -> str:
    os.makedirs(settings.accounts_dir, exist_ok=True)
    return os.path.join(settings.accounts_dir, "notifications.json")


def _load() -> list[dict]:
    path = _path()
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def _save(items: list[dict]) -> None:
    path = _path()
    temporary = f"{path}.part"
    with open(temporary, "w", encoding="utf-8") as handle:
        json.dump(items[-KEEP:], handle, indent=2)
    for attempt in range(5):
        try:
            os.replace(temporary, path)
            return
        except OSError:
            if attempt == 4:
                raise
            time.sleep(0.05)


def notify(
    *,
    role: str | None = None,
    username: str | None = None,
    title: str,
    body: str,
    kind: str,
    application_id: str | None = None,
) -> dict:
    item = {
        "id": uuid.uuid4().hex[:12],
        "role": role,
        "username": username,
        "title": title,
        "body": body,
        "kind": kind,
        "application_id": application_id,
        "created_at": time.time(),
        "read_by": [],
    }
    with _LOCK:
        items = _load()
        items.append(item)
        _save(items)
    return item


def _visible(item: dict, user: User) -> bool:
    if item.get("username"):
        return item["username"] == user.username
    return item.get("role") == user.role


def for_user(user: User, limit: int = 30) -> dict:
    items = [item for item in _load() if _visible(item, user)]
    items.sort(key=lambda entry: entry["created_at"], reverse=True)
    listed = [
        {
            "id": item["id"],
            "title": item["title"],
            "body": item["body"],
            "kind": item["kind"],
            "application_id": item["application_id"],
            "created_at": item["created_at"],
            "read": user.username in item.get("read_by", []),
        }
        for item in items[: max(1, min(limit, 100))]
    ]
    unread = sum(1 for item in items if user.username not in item.get("read_by", []))
    return {"unread": unread, "notifications": listed}


def mark_read(user: User, notification_id: str) -> bool:
    with _LOCK:
        items = _load()
        found = False
        for item in items:
            if item["id"] == notification_id and _visible(item, user):
                if user.username not in item.setdefault("read_by", []):
                    item["read_by"].append(user.username)
                found = True
        if found:
            _save(items)
    return found


def mark_all_read(user: User) -> int:
    with _LOCK:
        items = _load()
        changed = 0
        for item in items:
            if _visible(item, user) and user.username not in item.setdefault("read_by", []):
                item["read_by"].append(user.username)
                changed += 1
        if changed:
            _save(items)
    return changed
