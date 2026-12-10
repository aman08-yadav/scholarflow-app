from __future__ import annotations

import json
from functools import lru_cache

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="SF_", env_file=".env", extra="ignore")

    # "tesseract" is the only engine that ships in the base image; "rapidocr"
    # becomes selectable once requirements-fallback.txt is installed.
    ocr_engine: str = "tesseract"
    ocr_fallback_engine: str = "rapidocr"
    ocr_languages: str = "eng+hin+pan"
    ocr_psm_candidates: str = "3,4,6"

    max_file_bytes: int = 5 * 1024 * 1024
    max_pages: int = 10
    # A whole request budget. Ten photo pages at ~6 s each stays inside this;
    # past it the request stops and reports what it managed to read.
    ocr_timeout_seconds: float = 90.0
    # Below this word-confidence average a document is not silently accepted.
    review_confidence: float = 60.0
    # Below this image-quality score the page is flagged for a retake.
    review_quality: float = 0.45

    # Uploads are kept on disk under a content hash so a reviewer can ask for the
    # same page again. Set SF_STORE_UPLOADS=0 to keep nothing.
    store_uploads: bool = True
    storage_dir: str = "/data/uploads"

    # Versioned rule sets and evaluation records. Both live on the mounted data
    # volume so a container restart does not lose a scheme version.
    rules_dir: str = "/data/schemes"
    applications_dir: str = "/data/applications"
    # Users, sessions and notifications for the applicant and admin roles.
    accounts_dir: str = "/data/accounts"
    # The built web app. The image puts it at /app/web; empty means API only.
    web_dir: str = "web"
    # A value read below this confidence cannot decide a rule.
    rule_min_confidence: float = 60.0
    # A rule may only make someone ineligible above this confidence.
    rule_decisive_confidence: float = 70.0

    cors_origins: list[str] = ["http://localhost:3000"]

    @field_validator("cors_origins", mode="before")
    @classmethod
    def _parse_origins(cls, value: object) -> object:
        """Accept a JSON array, or a comma-separated string, or a Python list.

        A plain JSON parse of `http://a,http://b` throws, which is the failure
        that broke the earlier build; parse CSV as a fallback instead of crashing.
        """
        if isinstance(value, str):
            raw = value.strip()
            if not raw:
                return []
            if raw.startswith("["):
                return json.loads(raw)
            return [part.strip() for part in raw.split(",") if part.strip()]
        return value

    @field_validator("ocr_engine", "ocr_fallback_engine")
    @classmethod
    def _known_engine(cls, value: str) -> str:
        """Fail at startup on a typo, not silently on every page."""
        known = {"tesseract", "rapidocr"}
        if value not in known:
            raise ValueError(f"unknown OCR engine {value!r}; use one of {sorted(known)}")
        return value

    @property
    def psm_candidates(self) -> list[int]:
        return [int(part) for part in self.ocr_psm_candidates.split(",") if part.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
