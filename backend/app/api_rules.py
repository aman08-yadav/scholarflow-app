"""Scheme administration, application evaluation and the PDF report."""

from __future__ import annotations

import hashlib
import json
import os
import time
import uuid
from datetime import date

from fastapi import APIRouter, Body, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import Response
from starlette.concurrency import run_in_threadpool

from . import notifications
from .accounts import user_from_token

from .config import get_settings
from .consistency import ConsistencyReport
from .consistency import check as check_consistency
from .extraction import DocFacts, extract
from .ocr import OcrError, ocr_bytes
from .ocr.pipeline import detect_mime
from .reports import evaluation_pdf
from .rules import SchemeError, SchemeStore
from .rules.engine import add_consistency_facts, build_facts, evaluate
from .rules.seeds import SEEDS
from .storage import save

settings = get_settings()
router = APIRouter()
store = SchemeStore(settings.rules_dir)

# Seeding runs on import. A restart must not wipe an admin's versions, so an
# existing directory is left alone.
store.seed_if_empty(SEEDS)


# --------------------------------------------------------------- applications


def _application_path(application_id: str) -> str:
    return os.path.join(settings.applications_dir, f"{application_id}.json")


def _load_index() -> list[dict]:
    path = os.path.join(settings.applications_dir, "index.json")
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def _save_index(entries: list[dict]) -> None:
    os.makedirs(settings.applications_dir, exist_ok=True)
    path = os.path.join(settings.applications_dir, "index.json")
    temporary = f"{path}.part"
    with open(temporary, "w", encoding="utf-8") as handle:
        json.dump(entries, handle, indent=2)
    os.replace(temporary, path)


def _masked_identity_hash(docs: list[DocFacts], applicant_ref: str) -> str | None:
    """A hash of the identity evidence, so a repeat application can be spotted.

    Only a hash is stored. The numbers behind it are never written to the index.
    """
    parts: list[str] = []
    for doc in docs:
        for key in ("name", "dob", "aadhaar_last4", "pan"):
            value = doc.fields.get(key)
            if value is not None and value.value not in (None, ""):
                parts.append(f"{key}={value.value}")
    if applicant_ref.strip():
        parts.append(f"ref={applicant_ref.strip().lower()}")
    if not parts:
        return None
    return hashlib.sha256("|".join(sorted(parts)).encode()).hexdigest()[:16]


def _find_duplicate(scheme_id: str, identity_hash: str | None) -> dict | None:
    if not identity_hash:
        return None
    for entry in _load_index():
        if entry.get("scheme") == scheme_id and entry.get("identity_hash") == identity_hash:
            return entry
    return None


def _cutoff_from(scheme) -> str:
    for rule in scheme.walk():
        if getattr(rule, "cutoff", None):
            return rule.cutoff
    return "07-01"


def _doc_from_ocr(pages, doc_id: str) -> DocFacts:
    """Extract fields from every page and keep the strongest read of each."""
    merged = DocFacts(doc_id=doc_id, doc_type="unknown", type_confidence=0.0, text="")
    for page in pages:
        facts = extract(
            page.text,
            [word.to_dict() for word in page.words],
            doc_id=doc_id,
            page=page.index,
            page_confidence=page.confidence,
            doc_issues=[issue.value if hasattr(issue, "value") else str(issue) for issue in page.warnings],
        )
        if facts.type_confidence > merged.type_confidence:
            merged.doc_type = facts.doc_type
            merged.type_confidence = facts.type_confidence
        merged.text = f"{merged.text}\n{facts.text}".strip()
        merged.issues.extend(facts.issues)
        for name, value in facts.fields.items():
            existing = merged.fields.get(name)
            if existing is None or value.confidence > existing.confidence:
                merged.fields[name] = value
    return merged


# --------------------------------------------------------------- admin: schemes


@router.get("/schemes")
def list_schemes() -> dict:
    return {
        "schemes": store.list(),
        "label": "SAMPLE SCHEME - illustrative thresholds",
        "note": "Thresholds are sample values. Copy them from the official guidelines before use.",
    }


@router.get("/schemes/{scheme_id}")
def get_scheme(scheme_id: str, version: int | None = None) -> dict:
    try:
        scheme = store.get(scheme_id, version)
    except SchemeError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    return {"scheme": scheme.to_dict(), "history": store.history(scheme_id)}


@router.post("/schemes/{scheme_id}/versions", status_code=201)
def create_version(scheme_id: str, payload: dict = Body(...)) -> dict:
    try:
        scheme = store.create_version(scheme_id, payload)
    except SchemeError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    return {
        "scheme": scheme.to_dict(),
        "version": scheme.version,
        "history": store.history(scheme_id),
    }


@router.post("/schemes/{scheme_id}/activate")
def activate_version(scheme_id: str, payload: dict = Body(...)) -> dict:
    version = payload.get("version")
    if not isinstance(version, int):
        raise HTTPException(status_code=422, detail="version must be a whole number")
    try:
        store.activate(scheme_id, version)
    except SchemeError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    return {"scheme": scheme_id, "active_version": version, "history": store.history(scheme_id)}


@router.get("/schemes/{scheme_id}/diff")
def diff_versions(scheme_id: str, from_version: int, to_version: int) -> dict:
    try:
        changes = store.diff(scheme_id, from_version, to_version)
    except SchemeError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    return {
        "scheme": scheme_id,
        "from_version": from_version,
        "to_version": to_version,
        "changes": changes,
    }


@router.post("/schemes/{scheme_id}/test-run")
def test_run(scheme_id: str, payload: dict = Body(...)) -> dict:
    """Try a scheme against typed values, without any document or record."""
    try:
        scheme = store.get(scheme_id, payload.get("version"))
    except SchemeError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error

    values = payload.get("values") or {}
    facts = build_facts([], values, cutoff=_cutoff_from(scheme))
    consistency_data = payload.get("consistency") or {}
    report = ConsistencyReport(
        passed=bool(consistency_data.get("passed", False)),
        name_score=consistency_data.get("name_score"),
        dob_match=consistency_data.get("dob_match"),
        guardian_score=None,
        issues=consistency_data.get("issues", []),
    )
    add_consistency_facts(facts, report)
    evaluation = evaluate(
        scheme,
        facts,
        report,
        min_confidence=settings.rule_min_confidence,
        decisive_confidence=settings.rule_decisive_confidence,
        self_reported=True,
    )
    result = evaluation.to_dict()
    result["self_reported"] = True
    result["note"] = "Typed values only. No document was read."
    return result


# --------------------------------------------------------------- evaluate


@router.post("/applications/evaluate")
async def evaluate_application(
    request: Request,
    scheme_id: str = Form(...),
    files: list[UploadFile] = File(...),
    version: int | None = Form(None),
    manual: str = Form("{}"),
    applicant_ref: str = Form(""),
) -> dict:
    header = request.headers.get("authorization", "")
    user = user_from_token(header[7:].strip()) if header.lower().startswith("bearer ") else None
    if user is not None:
        applicant_ref = applicant_ref or user.username
    try:
        scheme = store.get(scheme_id, version)
    except SchemeError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error

    try:
        typed = json.loads(manual or "{}")
    except json.JSONDecodeError:
        raise HTTPException(status_code=422, detail="manual must be a JSON object") from None
    if not isinstance(typed, dict):
        raise HTTPException(status_code=422, detail="manual must be a JSON object")

    docs: list[DocFacts] = []
    stored_ids: list[str] = []
    for upload in files:
        data = await upload.read()
        mime = detect_mime(data)
        if mime is None:
            raise HTTPException(
                status_code=415,
                detail=f"{upload.filename}: unsupported file type. Send a PDF, JPG, PNG, TIFF or WEBP.",
            )
        stored = save(data, mime, settings.storage_dir) if settings.store_uploads else None
        if stored:
            stored_ids.append(stored.id)
        try:
            result = await run_in_threadpool(ocr_bytes, data, upload.filename or "upload")
        except OcrError as error:
            raise HTTPException(status_code=422, detail=error.message) from error
        docs.append(_doc_from_ocr(result.pages, stored.id if stored else (upload.filename or "upload")))

    report = check_consistency(docs)
    facts = build_facts(docs, typed, cutoff=_cutoff_from(scheme))
    add_consistency_facts(facts, report)

    identity_hash = _masked_identity_hash(docs, applicant_ref)
    duplicate = _find_duplicate(scheme.scheme, identity_hash)
    if duplicate:
        return {
            "application_id": duplicate["id"],
            "duplicate": True,
            "error": "DUPLICATE_APPLICATION",
            "message": (
                "This student already has an application for this scheme. "
                f"Existing application: {duplicate['id']}."
            ),
            "existing_outcome": duplicate.get("outcome"),
        }

    evaluation = evaluate(
        scheme,
        facts,
        report,
        min_confidence=settings.rule_min_confidence,
        decisive_confidence=settings.rule_decisive_confidence,
        documents=docs,
        duplicate_hash=None,
    )

    application_id = uuid.uuid4().hex[:12]
    record = {
        "id": application_id,
        "scheme": scheme.scheme,
        "scheme_version": scheme.version,
        "scheme_name": scheme.name,
        "label": scheme.label,
        "identity_hash": identity_hash,
        "outcome": evaluation.outcome,
        "score": evaluation.score,
        "created_at": time.time(),
        "owner": user.username if user else None,
        "applicant_name": user.display_name if user else None,
        "status": "PENDING",
        "decision": None,
        "decisions": [],
        "documents": [doc.doc_id for doc in docs],
        "stored_uploads": stored_ids,
        "evaluation": evaluation.to_dict(),
    }
    os.makedirs(settings.applications_dir, exist_ok=True)
    with open(_application_path(application_id), "w", encoding="utf-8") as handle:
        json.dump(record, handle, ensure_ascii=False, indent=2)
    index = _load_index()
    index.append(
        {
            "id": application_id,
            "scheme": scheme.scheme,
            "scheme_version": scheme.version,
            "identity_hash": identity_hash,
            "outcome": evaluation.outcome,
            "owner": user.username if user else None,
            "created_at": record["created_at"],
        }
    )
    _save_index(index)

    if user is not None:
        notifications.notify(
            role="admin",
            title="New application to review",
            body=f"{user.display_name} ({user.username}) applied to {scheme.name}. "
            f"Application {application_id}.",
            kind="new_application",
            application_id=application_id,
        )

    return {
        "application_id": application_id,
        "duplicate": False,
        "scheme": scheme.scheme,
        "scheme_version": scheme.version,
        "outcome": evaluation.outcome,
        "score": evaluation.score,
        "report_url": f"/applications/{application_id}/report.pdf",
        "evaluation": evaluation.to_dict(),
    }


@router.get("/applications/{application_id}")
def get_application(application_id: str) -> dict:
    if not application_id.isalnum():
        raise HTTPException(status_code=400, detail="invalid application id")
    path = _application_path(application_id)
    if not os.path.exists(path):
        raise HTTPException(status_code=404, detail="no application with that id")
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


@router.get("/applications/{application_id}/report.pdf")
def application_report(application_id: str) -> Response:
    record = get_application(application_id)
    payload = evaluation_pdf(record["evaluation"], application_id)
    return Response(
        content=payload,
        media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="scholarflow-{application_id}.pdf"'},
    )


@router.get("/applications")
def list_applications(limit: int = 25) -> dict:
    entries = sorted(_load_index(), key=lambda item: item.get("created_at", 0), reverse=True)
    return {"applications": entries[: max(1, min(limit, 200))], "today": date.today().isoformat()}
