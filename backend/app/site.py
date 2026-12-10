"""Serve the built web app from the same origin as the API.

The browser sends every call to `/api/...`. In development Vite removes that
prefix. In a deployment this one process serves both the page and the API, so
this module removes the prefix and hands every other path to the single-page
app.
"""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from starlette.types import ASGIApp, Receive, Scope, Send


class StripApiPrefix:
    """Turns `/api/auth/login` into `/auth/login` before routing."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http":
            path = scope["path"]
            if path == "/api" or path.startswith("/api/"):
                scope["path"] = path[4:] or "/"
                scope["raw_path"] = scope["path"].encode()
                scope["sf_was_api"] = True
        await self.app(scope, receive, send)


def mount_web(app: FastAPI, web_dir: Path) -> bool:
    """Serve `web_dir` at the root. Returns False when there is no build."""
    index = web_dir / "index.html"
    if not index.is_file():
        return False

    assets = web_dir / "assets"
    if assets.is_dir():
        app.mount("/assets", StaticFiles(directory=assets), name="assets")

    root = web_dir.resolve()

    @app.get("/", include_in_schema=False)
    def _index() -> FileResponse:
        return FileResponse(index)

    @app.get("/{path:path}", include_in_schema=False)
    def _spa(path: str, request: Request):
        # An unknown API path is a mistake, not a page. Say so instead of
        # answering with the app shell and a 200.
        if request.scope.get("sf_was_api"):
            raise HTTPException(status_code=404, detail="No API route matches this path.")
        candidate = (root / path).resolve()
        if root in candidate.parents and candidate.is_file():
            return FileResponse(candidate)
        return FileResponse(index)

    return True
