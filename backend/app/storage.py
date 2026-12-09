"""Store each uploaded document under a content hash.

Files are addressed by the SHA-256 of their bytes, so the same page sent twice
costs one file. The original filename is never used as a path, because a filename
is attacker-controlled text and a hash is not.
"""

from __future__ import annotations

import hashlib
import os
import time
from dataclasses import dataclass

EXTENSIONS = {
    "application/pdf": ".pdf",
    "image/png": ".png",
    "image/jpeg": ".jpg",
    "image/tiff": ".tif",
    "image/webp": ".webp",
}


@dataclass
class StoredFile:
    id: str
    bytes: int
    stored_at: float
    deduplicated: bool

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "bytes": self.bytes,
            "stored_at": self.stored_at,
            "deduplicated": self.deduplicated,
        }


def _path_for(directory: str, ident: str) -> str | None:
    for extension in EXTENSIONS.values():
        candidate = os.path.join(directory, ident + extension)
        if os.path.exists(candidate):
            return candidate
    return None


def save(data: bytes, mime: str, directory: str) -> StoredFile:
    ident = hashlib.sha256(data).hexdigest()[:16]
    os.makedirs(directory, exist_ok=True)
    path = os.path.join(directory, ident + EXTENSIONS.get(mime, ".bin"))
    existed = os.path.exists(path)
    if not existed:
        # Write beside the target and rename, so a crash cannot leave a
        # half-written file that later looks like a valid upload.
        temporary = f"{path}.part"
        with open(temporary, "wb") as handle:
            handle.write(data)
        os.replace(temporary, path)
    return StoredFile(
        id=ident,
        bytes=len(data),
        stored_at=time.time(),
        deduplicated=existed,
    )


def find(ident: str, directory: str) -> dict | None:
    """Metadata for a stored upload, or None when the id is unknown.

    A unique prefix is enough, so the short id the interface prints can be used
    as-is. Two files sharing a prefix is ambiguous, and ambiguity returns None.
    """
    if not ident.isalnum() or len(ident) < 4:
        return None
    path = _path_for(directory, ident)
    if path is None and os.path.isdir(directory):
        matches = [
            os.path.join(directory, name)
            for name in os.listdir(directory)
            if name.startswith(ident) and not name.endswith(".part")
        ]
        if len(matches) != 1:
            return None
        path = matches[0]
    if path is None:
        return None
    return {
        "id": os.path.splitext(os.path.basename(path))[0],
        "bytes": os.path.getsize(path),
        "stored_at": os.path.getmtime(path),
        "deduplicated": False,
    }
