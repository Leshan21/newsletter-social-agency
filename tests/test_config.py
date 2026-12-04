"""Tests for src.config."""

from pathlib import Path
import pytest

from src.config import (
    DEFAULT_POSTIZ_API_URL,
    DEFAULT_PUBLISH_MODE,
    DEFAULT_SQLITE_DB_PATH,
    DEFAULT_VECTOR_DB_PATH,
    PLACEHOLDER_GEMINI_KEY,
    ConfigError,
    load_config,
)


def test_load_config_with_dummy_env_vars_and_safe_defaults(monkeypatch: pytest.MonkeyPatch) -> None:
    """Config loads with only a dummy GEMINI_API_KEY and no paid API keys."""
    for key in (
        "GEMINI_API_KEY",
        "PUBLISH_MODE",
        "POSTIZ_API_URL",
        "POSTIZ_API_KEY",
        "SLACK_WEBHOOK_URL",
        "RESEND_API_KEY",
        "VECTOR_DB_PATH",
        "SQLITE_DB_PATH",
    ):
        monkeypatch.delenv(key, raising=False)

    monkeypatch.setenv("GEMINI_API_KEY", "dummy-local-key")

    config = load_config(env_file=None)

    assert config.gemini_api_key == "dummy-local-key"
    assert config.publish_mode == DEFAULT_PUBLISH_MODE == "manual"
    assert config.is_manual_mode is True
    assert config.postiz_api_url == DEFAULT_POSTIZ_API_URL
    assert config.postiz_api_key == ""
    assert config.slack_webhook_url == ""
    assert config.resend_api_key == ""
    assert config.vector_db_path == Path(DEFAULT_VECTOR_DB_PATH)
    assert config.sqlite_db_path == Path(DEFAULT_SQLITE_DB_PATH)


def test_load_config_from_dotenv_file(tmp_path: Path) -> None:
    """Config reads values, quotes, comments, and exports from a .env file."""
    env_file = tmp_path / ".env"
    env_file.write_text(
        "\n".join(
            [
                "# Local test configuration",
                'GEMINI_API_KEY="dummy-file-key"',
                "export PUBLISH_MODE=manual",
                "POSTIZ_API_URL=http://localhost:5000/api # local Postiz",
                "POSTIZ_API_KEY=",
                "SLACK_WEBHOOK_URL=",
                "RESEND_API_KEY=",
                "VECTOR_DB_PATH='./custom/lancedb'",
                "SQLITE_DB_PATH=./custom/app.db",
            ]
        ),
        encoding="utf-8",
    )

    config = load_config(env_file=env_file, environ={})

    assert config.gemini_api_key == "dummy-file-key"
    assert config.publish_mode == "manual"
    assert config.postiz_api_url == "http://localhost:5000/api"
    assert config.vector_db_path == Path("./custom/lancedb")
    assert config.sqlite_db_path == Path("./custom/app.db")


def test_env_vars_take_precedence_over_dotenv(tmp_path: Path) -> None:
    """Environment variables override .env values unless override=True."""
    env_file = tmp_path / ".env"
    env_file.write_text(
        "GEMINI_API_KEY=from-file\nVECTOR_DB_PATH=./from-file\n",
        encoding="utf-8",
    )

    config = load_config(
        env_file=env_file,
        environ={"GEMINI_API_KEY": "from-env"},
    )
    assert config.gemini_api_key == "from-env"
    assert config.vector_db_path == Path("./from-file")

    overridden = load_config(
        env_file=env_file,
        environ={"GEMINI_API_KEY": "from-env"},
        override=True,
    )
    assert overridden.gemini_api_key == "from-file"


def test_missing_or_placeholder_gemini_key_raises_clear_error() -> None:
    """Missing or placeholder GEMINI_API_KEY fails with an actionable message."""
    with pytest.raises(ConfigError, match="GEMINI_API_KEY"):
        load_config(env_file=None, environ={})

    with pytest.raises(ConfigError, match="GEMINI_API_KEY"):
        load_config(
            env_file=None,
            environ={"GEMINI_API_KEY": PLACEHOLDER_GEMINI_KEY},
        )


def test_invalid_publish_mode_raises_clear_error() -> None:
    """Unsupported PUBLISH_MODE values fail validation."""
    with pytest.raises(ConfigError, match="Invalid PUBLISH_MODE"):
        load_config(
            env_file=None,
            environ={"GEMINI_API_KEY": "dummy-key", "PUBLISH_MODE": "yolo"},
        )


def test_auto_mode_requires_postiz_api_key() -> None:
    """Auto publish mode requires POSTIZ_API_KEY, while manual mode does not."""
    with pytest.raises(ConfigError, match="POSTIZ_API_KEY"):
        load_config(
            env_file=None,
            environ={"GEMINI_API_KEY": "dummy-key", "PUBLISH_MODE": "auto"},
        )

    config = load_config(
        env_file=None,
        environ={
            "GEMINI_API_KEY": "dummy-key",
            "PUBLISH_MODE": "auto",
            "POSTIZ_API_KEY": "dummy-postiz-key",
        },
    )
    assert config.publish_mode == "auto"
    assert config.is_manual_mode is False
    assert config.postiz_api_key == "dummy-postiz-key"


def test_invalid_urls_raise_clear_errors() -> None:
    """Invalid POSTIZ_API_URL or SLACK_WEBHOOK_URL fails validation."""
    with pytest.raises(ConfigError) as exc_info:
        load_config(
            env_file=None,
            environ={
                "GEMINI_API_KEY": "dummy-key",
                "POSTIZ_API_URL": "not-a-url",
                "SLACK_WEBHOOK_URL": "ftp://invalid.example.com",
            },
        )

    message = str(exc_info.value)
    assert "POSTIZ_API_URL" in message
    assert "SLACK_WEBHOOK_URL" in message


def test_malformed_dotenv_line_raises_clear_error(tmp_path: Path) -> None:
    """Malformed .env lines report the line number."""
    env_file = tmp_path / ".env"
    env_file.write_text("GEMINI_API_KEY=dummy\nBROKEN_LINE_WITHOUT_EQUALS\n", encoding="utf-8")

    with pytest.raises(ConfigError, match="line 2"):
        load_config(env_file=env_file, environ={})
