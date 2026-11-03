"""
Settings, read from environment variables (guardrail 7: no secrets in the repo).

See .env.example for every variable with a placeholder value.
"""

import os
from dataclasses import dataclass, field
from pathlib import Path


def _bool(name: str, default: bool) -> bool:
    return os.environ.get(name, str(default)).strip().lower() in ("1", "true", "yes")


@dataclass
class Settings:
    database_url: str = field(
        default_factory=lambda: os.environ.get("DATABASE_URL", "sqlite:///data/lintel-dev.db")
    )
    storage_dir: Path = field(
        default_factory=lambda: Path(os.environ.get("STORAGE_DIR", "data/uploads"))
    )
    # Signs the caseworker session cookie. Must be set to a long random value outside dev.
    session_secret: str = field(
        default_factory=lambda: os.environ.get("SESSION_SECRET", "dev-only-change-me")
    )
    cookie_secure: bool = field(default_factory=lambda: _bool("COOKIE_SECURE", False))
    # Which checker runs at upload (fast tier) and, optionally, in the background (thorough).
    fast_backend: str = field(default_factory=lambda: os.environ.get("FAST_BACKEND", "rules"))
    thorough_backend: str = field(default_factory=lambda: os.environ.get("THOROUGH_BACKEND", ""))
    max_upload_mb: int = field(default_factory=lambda: int(os.environ.get("MAX_UPLOAD_MB", "15")))
    max_files_per_upload: int = 10
    # Batch upload (decision 62): which page classifier sorts the pages ("rules" or
    # "vlm:<ollama model>"), and how many files one batch may hold.
    batch_backend: str = field(default_factory=lambda: os.environ.get("BATCH_BACKEND", "rules"))
    max_files_per_batch: int = 20
    batch_keep_days: int = 7  # an unconfirmed batch is deleted after this (decision 66)
    ollama_url: str | None = field(default_factory=lambda: os.environ.get("OLLAMA_URL"))
    # Only for a server that wants one, like the Spark's Open WebUI (never commit a real key).
    ollama_api_key: str | None = field(
        default_factory=lambda: os.environ.get("OLLAMA_API_KEY") or None
    )


def get_settings() -> Settings:
    return Settings()
