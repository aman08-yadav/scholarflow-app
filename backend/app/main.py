from __future__ import annotations

import logging
import time
from pathlib import Path

import cv2
import numpy as np
from fastapi import FastAPI, File, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool

from .api_portal import router as portal_router
from .api_rules import router as rules_router
from .config import get_settings
from .ocr import OcrError, ocr_bytes
from .ocr.pipeline import build_providers, detect_mime
from .site import StripApiPrefix, mount_web
from .storage import find, save

settings = get_settings()
logger = logging.getLogger("scholarflow")

# A rejected upload is a client problem, so it gets a client status code rather
# than a blanket 422 or a 500 a person cannot act on.
HTTP_STATUS: dict[str, int] = {
    "FILE_TOO_LARGE": 413,
    "UNSUPPORTED_TYPE": 415,
    "OCR_TIMEOUT": 504,
}

app = FastAPI(
    title="ScholarFlow OCR",
    version="0.1.0",
    description="Document OCR with per-word boxes, quality scoring and honest failure states.",
)

app.include_router(rules_router)
app.include_router(portal_router)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)
# Added last, so it runs first: `/api/health` reaches the `/health` route.
app.add_middleware(StripApiPrefix)


def _self_test_note() -> np.ndarray:
    """A page we can read from memory, so health reflects the engine, not disk."""
    image = np.full((320, 1100, 3), 255, dtype=np.uint8)
    cv2.putText(
        image, "SCHOLARFLOW SELF TEST", (40, 130), cv2.FONT_HERSHEY_SIMPLEX, 2.2, (0, 0, 0), 6
    )
    cv2.putText(
        image, "ROLL 2024/117  MARKS 478", (40, 240), cv2.FONT_HERSHEY_SIMPLEX, 1.5, (0, 0, 0), 4
    )
    return image


@app.get("/health/live")
def live() -> dict:
    return {"status": "alive"}


@app.get("/health")
def health() -> dict:
    primary, fallback = build_providers(settings)
    primary_ok, primary_detail = primary.available()
    fallback_ok, fallback_detail = fallback.available()

    self_test: dict = {"ran": False}
    if primary_ok:
        started = time.perf_counter()
        output = primary.read(_self_test_note(), "eng")
        self_test = {
            "ran": True,
            "ok": "SCHOLARFLOW" in output.text.upper() and "478" in output.text,
            "text": output.text.strip(),
            "confidence": round(output.confidence, 2),
            "elapsed_ms": int((time.perf_counter() - started) * 1000),
        }

    healthy = primary_ok and bool(self_test.get("ok"))
    payload = {
        "status": "ok" if healthy else "degraded",
        "engines": [
            {
                "name": primary.name,
                "available": primary_ok,
                "detail": primary_detail,
                "languages": sorted(primary.supported_languages),
            },
            {
                "name": fallback.name,
                "available": fallback_ok,
                "detail": fallback_detail,
                "languages": sorted(fallback.supported_languages),
            },
        ],
        "selected_engine": settings.ocr_engine,
        "languages": settings.ocr_languages,
        "self_test": self_test,
        "limits": {
            "max_file_bytes": settings.max_file_bytes,
            "max_pages": settings.max_pages,
            "timeout_seconds": settings.ocr_timeout_seconds,
            "review_confidence": settings.review_confidence,
            "review_quality": settings.review_quality,
            "store_uploads": settings.store_uploads,
            "rule_min_confidence": settings.rule_min_confidence,
            "rule_decisive_confidence": settings.rule_decisive_confidence,
        },
    }
    return JSONResponse(payload, status_code=200 if healthy else 503)


@app.post("/ocr")
async def ocr(file: UploadFile = File(...)):
    data = await file.read()
    mime = detect_mime(data)
    stored = None
    if settings.store_uploads and mime is not None:
        stored = save(data, mime, settings.storage_dir)

    try:
        result = await run_in_threadpool(ocr_bytes, data, file.filename or "upload")
    except OcrError as error:
        return JSONResponse(
            status_code=HTTP_STATUS.get(error.code, 422), content=error.to_dict()
        )
    except Exception:  # noqa: BLE001 - never hand the caller a bare stack trace
        logger.exception("ocr failed for %r (%d bytes)", file.filename, len(data))
        return JSONResponse(
            status_code=500,
            content={
                "error": "INTERNAL",
                "message": "This file could not be processed because of an unexpected problem.",
                "guidance": "Try the file again. If it keeps failing, send a photo of the page instead.",
            },
        )
    payload = result.to_dict()
    payload["storage"] = stored.to_dict() if stored else None
    return payload


@app.get("/uploads/{upload_id}")
def upload_info(upload_id: str) -> JSONResponse:
    """Metadata for a stored upload. The file itself is not served back."""
    metadata = find(upload_id, settings.storage_dir)
    if metadata is None:
        return JSONResponse(
            status_code=404,
            content={"error": "NOT_FOUND", "message": "No stored upload has that id."},
        )
    return JSONResponse(metadata)


# The built web app, served last so every API route is matched first. Without a
# build (a bare API checkout) this is skipped and the service stays API-only.
_web_dir = Path(settings.web_dir)
if not mount_web(app, _web_dir):
    logger.info("no web build at %s; serving the API only", _web_dir.resolve())
