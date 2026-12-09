"""Login, notifications, the applicant's own list and the admin's queue.

The engine only suggests an outcome. This module is where a person with the
admin role records the real decision, with a reason, and where both sides are
told about it.
"""

from __future__ import annotations

import json
import os
import time

from fastapi import APIRouter, Body, Depends, HTTPException, Request

from . import notifications as notify_store
from .accounts import AccountError, User, authenticate, issue_token, register, revoke, user_from_token
from .api_rules import _application_path, _load_index, _save_index

router = APIRouter()

DECISIONS = {"APPROVED", "REJECTED", "NEEDS_DOCUMENTS"}
DECISION_TEXT = {
    "APPROVED": "Scholarship approved",
    "REJECTED": "Scholarship not approved",
    "NEEDS_DOCUMENTS": "More documents needed",
}


def _bearer(request: Request) -> str | None:
    header = request.headers.get("authorization", "")
    if header.lower().startswith("bearer "):
        return header[7:].strip()
    return None


def current_user(request: Request) -> User:
    user = user_from_token(_bearer(request))
    if user is None:
        raise HTTPException(status_code=401, detail="Log in first.")
    return user


def admin_user(user: User = Depends(current_user)) -> User:
    if user.role != "admin":
        raise HTTPException(status_code=403, detail="Only an admin can do this.")
    return user


# --------------------------------------------------------------------- login


@router.post("/auth/register")
def register_account(payload: dict = Body(...)) -> dict:
    try:
        user = register(
            str(payload.get("username", "")),
            str(payload.get("password", "")),
            str(payload.get("display_name", "")),
        )
    except AccountError as error:
        raise HTTPException(status_code=error.status, detail=error.message) from error
    return {"token": issue_token(user), "user": user.to_dict()}


@router.post("/auth/login")
def login(payload: dict = Body(...)) -> dict:
    try:
        user = authenticate(str(payload.get("username", "")), str(payload.get("password", "")))
    except AccountError as error:
        raise HTTPException(status_code=error.status, detail=error.message) from error
    return {"token": issue_token(user), "user": user.to_dict()}


@router.post("/auth/logout")
def logout(request: Request) -> dict:
    token = _bearer(request)
    if token:
        revoke(token)
    return {"ok": True}


@router.get("/auth/me")
def me(user: User = Depends(current_user)) -> dict:
    return {"user": user.to_dict()}


# -------------------------------------------------------------- notifications


@router.get("/notifications")
def list_notifications(user: User = Depends(current_user), limit: int = 30) -> dict:
    return notify_store.for_user(user, limit)


@router.post("/notifications/{notification_id}/read")
def read_notification(notification_id: str, user: User = Depends(current_user)) -> dict:
    if not notify_store.mark_read(user, notification_id):
        raise HTTPException(status_code=404, detail="No notification with that id.")
    return {"ok": True}


@router.post("/notifications/read-all")
def read_all(user: User = Depends(current_user)) -> dict:
    return {"marked": notify_store.mark_all_read(user)}


# --------------------------------------------------------- applicant records


def _record(application_id: str) -> dict | None:
    if not application_id.isalnum():
        return None
    path = _application_path(application_id)
    if not os.path.exists(path):
        return None
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def _summary(entry: dict, record: dict | None) -> dict:
    record = record or {}
    decision = record.get("decision") or {}
    return {
        "id": entry.get("id"),
        "scheme": entry.get("scheme"),
        "scheme_name": record.get("scheme_name") or entry.get("scheme"),
        "scheme_version": entry.get("scheme_version"),
        "outcome": entry.get("outcome"),
        "status": record.get("status") or "PENDING",
        "owner": record.get("owner"),
        "created_at": entry.get("created_at"),
        "decided_at": decision.get("at"),
        "decision": decision or None,
        "report_url": f"/applications/{entry.get('id')}/report.pdf",
    }


@router.get("/my/applications")
def my_applications(user: User = Depends(current_user)) -> dict:
    entries = [entry for entry in _load_index() if entry.get("owner") == user.username]
    entries.sort(key=lambda item: item.get("created_at", 0), reverse=True)
    return {"applications": [_summary(entry, _record(str(entry.get("id")))) for entry in entries]}


# --------------------------------------------------------------- admin queue


@router.get("/admin/applications")
def admin_applications(user: User = Depends(admin_user), limit: int = 100) -> dict:
    entries = sorted(_load_index(), key=lambda item: item.get("created_at", 0), reverse=True)
    listed = [_summary(entry, _record(str(entry.get("id")))) for entry in entries[: max(1, min(limit, 200))]]
    pending = sum(1 for item in listed if item["status"] == "PENDING")
    return {"applications": listed, "pending": pending}


@router.post("/admin/applications/{application_id}/decision")
def decide(
    application_id: str,
    payload: dict = Body(...),
    user: User = Depends(admin_user),
) -> dict:
    decision = str(payload.get("decision", "")).upper()
    reason = str(payload.get("reason", "")).strip()
    if decision not in DECISIONS:
        raise HTTPException(status_code=422, detail=f"decision must be one of {sorted(DECISIONS)}")
    if len(reason) < 5:
        raise HTTPException(status_code=422, detail="A reason of at least 5 characters is required.")
    record = _record(application_id)
    if record is None:
        raise HTTPException(status_code=404, detail="No application with that id.")

    entry = {
        "decision": decision,
        "reason": reason,
        "admin": user.username,
        "at": time.time(),
        "engine_outcome": record.get("outcome"),
    }
    record["status"] = decision
    record["decision"] = entry
    record.setdefault("decisions", []).append(entry)
    with open(_application_path(application_id), "w", encoding="utf-8") as handle:
        json.dump(record, handle, ensure_ascii=False, indent=2)

    index = _load_index()
    for item in index:
        if item.get("id") == application_id:
            item["status"] = decision
    _save_index(index)

    owner = record.get("owner")
    if owner:
        notify_store.notify(
            username=owner,
            title=DECISION_TEXT[decision],
            body=f"Application {application_id}: {reason}",
            kind="decision",
            application_id=application_id,
        )
    return {"application": _summary({"id": application_id, "created_at": record.get("created_at")}, record)}
