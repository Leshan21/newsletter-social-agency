"""Application configuration loader and validator."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
import os
from pathlib import Path
from urllib.parse import urlparse

VALID_PUBLISH_MODES = ("manual", "auto")
PLACEHOLDER_GEMINI_KEY = "your_google_ai_studio_api_key_here"

DEFAULT_PUBLISH_MODE = "manual"
DEFAULT_POSTIZ_API_URL = "http://localhost:5000/api"
DEFAULT_VECTOR_DB_PATH = "./data/lancedb"
DEFAULT_SQLITE_DB_PATH = "./data/app.db"


class ConfigError(ValueError):
    """Raised when configuration values are missing or invalid."""


@dataclass(frozen=True)
class Config:
    """Validated application settings."""

    gemini_api_key: str
    publish_mode: str = DEFAULT_PUBLISH_MODE
    postiz_api_url: str = DEFAULT_POSTIZ_API_URL
    postiz_api_key: str = ""
    slack_webhook_url: str = ""
    resend_api_key: str = ""
    vector_db_path: Path = Path(DEFAULT_VECTOR_DB_PATH)
    sqlite_db_path: Path = Path(DEFAULT_SQLITE_DB_PATH)

    @property
    def is_manual_mode(self) -> bool:
        """Return True when publishing is restricted to safe manual mode."""
        return self.publish_mode == "manual"


def parse_env_file(path: Path) -> dict[str, str]:
    """Parse a .env file into a dictionary of key-value pairs."""
    values: dict[str, str] = {}
    for line_number, raw_line in enumerate(
        path.read_text(encoding="utf-8").splitlines(), start=1
    ):
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[len("export ") :].strip()
        if "=" not in line:
            raise ConfigError(
                f"Invalid syntax in {path} on line {line_number}: "
                f"expected KEY=VALUE, got {raw_line!r}"
            )

        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip()

        if not key:
            raise ConfigError(
                f"Invalid syntax in {path} on line {line_number}: empty variable name."
            )

        if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"'}:
            value = value[1:-1]
        elif " #" in value:
            value = value.split(" #", 1)[0].rstrip()

        values[key] = value
    return values


def _is_valid_http_url(url: str) -> bool:
    parsed = urlparse(url)
    return parsed.scheme in {"http", "https"} and bool(parsed.netloc)


def load_config(
    env_file: str | Path | None = ".env",
    environ: Mapping[str, str] | None = None,
    *,
    override: bool = False,
) -> Config:
    """Load and validate configuration from a .env file and environment variables.

    Environment variables take precedence over .env entries unless ``override=True``.
    """
    file_values: dict[str, str] = {}
    if env_file is not None:
        env_path = Path(env_file)
        if env_path.is_file():
            file_values = parse_env_file(env_path)

    env_source = os.environ if environ is None else environ
    merged: dict[str, str] = {}
    if override:
        merged.update(env_source)
        merged.update(file_values)
    else:
        merged.update(file_values)
        merged.update(env_source)

    def get_value(name: str, default: str = "") -> str:
        raw = merged.get(name)
        if raw is None:
            return default
        stripped = raw.strip()
        return stripped if stripped else default

    errors: list[str] = []

    gemini_api_key = get_value("GEMINI_API_KEY")
    if not gemini_api_key or gemini_api_key == PLACEHOLDER_GEMINI_KEY:
        errors.append(
            "GEMINI_API_KEY is required and must not be left as the example placeholder. "
            "Set a valid or dummy GEMINI_API_KEY in your .env file or environment."
        )

    publish_mode = get_value("PUBLISH_MODE", DEFAULT_PUBLISH_MODE).lower()
    if publish_mode not in VALID_PUBLISH_MODES:
        allowed = ", ".join(VALID_PUBLISH_MODES)
        errors.append(
            f"Invalid PUBLISH_MODE {publish_mode!r}. Expected one of: {allowed}."
        )

    postiz_api_url = get_value("POSTIZ_API_URL", DEFAULT_POSTIZ_API_URL)
    if not _is_valid_http_url(postiz_api_url):
        errors.append(
            f"Invalid POSTIZ_API_URL {postiz_api_url!r}. "
            "Expected a valid http:// or https:// URL."
        )

    postiz_api_key = get_value("POSTIZ_API_KEY")
    if publish_mode == "auto" and not postiz_api_key:
        errors.append(
            "POSTIZ_API_KEY is required when PUBLISH_MODE='auto'. "
            "Use PUBLISH_MODE='manual' for local/free testing without publishing credentials."
        )

    slack_webhook_url = get_value("SLACK_WEBHOOK_URL")
    if slack_webhook_url and not _is_valid_http_url(slack_webhook_url):
        errors.append(
            f"Invalid SLACK_WEBHOOK_URL {slack_webhook_url!r}. "
            "Expected a valid http:// or https:// URL."
        )

    resend_api_key = get_value("RESEND_API_KEY")
    vector_db_path = Path(get_value("VECTOR_DB_PATH", DEFAULT_VECTOR_DB_PATH))
    sqlite_db_path = Path(get_value("SQLITE_DB_PATH", DEFAULT_SQLITE_DB_PATH))

    if errors:
        bullet_list = "\n".join(f"- {err}" for err in errors)
        raise ConfigError(f"Configuration validation failed:\n{bullet_list}")

    return Config(
        gemini_api_key=gemini_api_key,
        publish_mode=publish_mode,
        postiz_api_url=postiz_api_url,
        postiz_api_key=postiz_api_key,
        slack_webhook_url=slack_webhook_url,
        resend_api_key=resend_api_key,
        vector_db_path=vector_db_path,
        sqlite_db_path=sqlite_db_path,
    )
