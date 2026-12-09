"""Versioned rule storage.

A scheme is a directory of numbered JSON files plus an `active` marker. Editing
a scheme writes a new version; nothing old is overwritten, so an evaluation made
last month can still be read with the rules it used.
"""

from __future__ import annotations

import copy
import json
import os
import time
from typing import Any

from .model import Scheme, SchemeError, parse_scheme

VERSION_FILE = "v{version}.json"
ACTIVE_FILE = "active.json"


def _scheme_dir(root: str, scheme_id: str) -> str:
    if not scheme_id.replace("-", "").replace("_", "").isalnum():
        raise SchemeError(f"scheme id {scheme_id!r} may contain only letters, digits, - and _")
    return os.path.join(root, scheme_id)


def _read_json(path: str) -> Any:
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def _write_json(path: str, payload: Any) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    temporary = f"{path}.part"
    with open(temporary, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, ensure_ascii=False, indent=2)
    os.replace(temporary, path)


class SchemeStore:
    def __init__(self, root: str) -> None:
        self.root = root

    def seed_if_empty(self, seeds: list[dict]) -> list[str]:
        os.makedirs(self.root, exist_ok=True)
        written: list[str] = []
        for seed in seeds:
            directory = _scheme_dir(self.root, seed["scheme"])
            if os.path.isdir(directory) and any(
                name.startswith("v") for name in os.listdir(directory)
            ):
                continue
            scheme = parse_scheme(copy.deepcopy(seed), version=1)
            self._save(scheme)
            written.append(scheme.scheme)
        return written

    def _save(self, scheme: Scheme) -> None:
        directory = _scheme_dir(self.root, scheme.scheme)
        payload = scheme.to_dict()
        payload["created_at"] = time.time()
        _write_json(os.path.join(directory, VERSION_FILE.format(version=scheme.version)), payload)
        active_path = os.path.join(directory, ACTIVE_FILE)
        if not os.path.exists(active_path):
            _write_json(active_path, {"active": scheme.version})

    def list(self) -> list[dict]:
        if not os.path.isdir(self.root):
            return []
        summaries: list[dict] = []
        for scheme_id in sorted(os.listdir(self.root)):
            directory = os.path.join(self.root, scheme_id)
            if not os.path.isdir(directory):
                continue
            versions = sorted(self._versions_on_disk(directory))
            if not versions:
                continue
            active = self.active_version(scheme_id)
            raw = _read_json(os.path.join(directory, VERSION_FILE.format(version=versions[-1])))
            count = len(list(parse_scheme(raw, version=versions[-1]).rules))
            summaries.append(
                {
                    "scheme": scheme_id,
                    "name": raw.get("name"),
                    "label": raw.get("label"),
                    "active_version": active,
                    "latest_version": versions[-1],
                    "versions": versions,
                    "top_level_rules": count,
                }
            )
        return summaries

    def _versions_on_disk(self, directory: str) -> list[int]:
        versions: list[int] = []
        for name in os.listdir(directory):
            if name.startswith("v") and name.endswith(".json"):
                try:
                    versions.append(int(name[1:-5]))
                except ValueError:
                    continue
        return versions

    def active_version(self, scheme_id: str) -> int:
        directory = _scheme_dir(self.root, scheme_id)
        path = os.path.join(directory, ACTIVE_FILE)
        if os.path.exists(path):
            return int(_read_json(path).get("active", 1))
        versions = self._versions_on_disk(directory)
        return versions[-1] if versions else 1

    def get(self, scheme_id: str, version: int | None = None) -> Scheme:
        directory = _scheme_dir(self.root, scheme_id)
        version = version if version is not None else self.active_version(scheme_id)
        path = os.path.join(directory, VERSION_FILE.format(version=version))
        if not os.path.exists(path):
            raise SchemeError(f"{scheme_id} has no version {version}")
        return parse_scheme(_read_json(path), version=version)

    def history(self, scheme_id: str) -> list[dict]:
        directory = _scheme_dir(self.root, scheme_id)
        active = self.active_version(scheme_id)
        entries: list[dict] = []
        for version in sorted(self._versions_on_disk(directory)):
            raw = _read_json(os.path.join(directory, VERSION_FILE.format(version=version)))
            entries.append(
                {
                    "version": version,
                    "name": raw.get("name"),
                    "created_at": raw.get("created_at"),
                    "active": version == active,
                    "rule_count": len(raw.get("rules", [])),
                }
            )
        return entries

    def create_version(self, scheme_id: str, payload: dict) -> Scheme:
        """Validate and store a new version. The previous one stays untouched."""
        directory = _scheme_dir(self.root, scheme_id)
        versions = self._versions_on_disk(directory) if os.path.isdir(directory) else []
        next_version = (max(versions) + 1) if versions else 1
        candidate = {**payload, "scheme": scheme_id}
        scheme = parse_scheme(candidate, version=next_version)
        self._save(scheme)
        return scheme

    def activate(self, scheme_id: str, version: int) -> int:
        directory = _scheme_dir(self.root, scheme_id)
        path = os.path.join(directory, VERSION_FILE.format(version=version))
        if not os.path.exists(path):
            raise SchemeError(f"{scheme_id} has no version {version}")
        _write_json(os.path.join(directory, ACTIVE_FILE), {"active": version, "at": time.time()})
        return version

    def diff(self, scheme_id: str, from_version: int, to_version: int) -> list[dict]:
        before = {rule.id: rule.to_dict() for rule in self.get(scheme_id, from_version).walk()}
        after = {rule.id: rule.to_dict() for rule in self.get(scheme_id, to_version).walk()}
        changes: list[dict] = []
        for rule_id in sorted(set(before) | set(after)):
            old, new = before.get(rule_id), after.get(rule_id)
            if old is None:
                changes.append({"rule_id": rule_id, "change": "added", "after": new})
                continue
            if new is None:
                changes.append({"rule_id": rule_id, "change": "removed", "before": old})
                continue
            fields = [key for key in old if old.get(key) != new.get(key)]
            if fields:
                changes.append(
                    {
                        "rule_id": rule_id,
                        "change": "changed",
                        "fields": fields,
                        "before": {key: old.get(key) for key in fields},
                        "after": {key: new.get(key) for key in fields},
                    }
                )
        return changes


SEEDS_IMPORT = "app.rules.seeds"
