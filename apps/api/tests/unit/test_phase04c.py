import os
import subprocess
import sys
import uuid
from pathlib import Path
from typing import Any, cast

import pytest
from httpx import ASGITransport, AsyncClient
from pydantic import ValidationError
from starlette.types import Message, Scope

from app.core.config import Settings
from app.core.middleware import RequestBodyLimitMiddleware, RequestIdContextMiddleware
from app.core.secret_files import SecretFileError, build_postgres_url, read_secret_file
from app.main import create_app

TEST_AUDIT_KEY = "phase04c-test-audit-key-at-least-32-bytes"


def _test_settings(**overrides: object) -> Settings:
    values: dict[str, object] = {
        "environment": "test",
        "database_url": "postgresql+psycopg://paper:test@127.0.0.1:1/paper_daily_test",
        "redis_url": "redis://127.0.0.1:1/3",
        "celery_broker_url": "memory://",
        "celery_result_backend": "cache+memory://",
        "audit_ip_hash_key": TEST_AUDIT_KEY,
        "metrics_enabled": False,
    }
    values.update(overrides)
    return Settings(**cast(Any, values))


def _write_secret(path: Path, value: str) -> str:
    path.write_text(value, encoding="utf-8")
    path.chmod(0o640)
    return str(path)


def test_secret_file_reader_rejects_unsafe_inputs(tmp_path: Path) -> None:
    secret = tmp_path / "secret"
    assert read_secret_file("TEST_FILE", _write_secret(secret, "  safe value\n")) == "safe value"
    secret.write_bytes(b"unsafe\x00value")
    with pytest.raises(SecretFileError, match="TEST_FILE"):
        read_secret_file("TEST_FILE", str(secret))
    secret.write_bytes(b"x" * 4097)
    with pytest.raises(SecretFileError, match="TEST_FILE"):
        read_secret_file("TEST_FILE", str(secret))
    link = tmp_path / "link"
    link.symlink_to(secret)
    with pytest.raises(SecretFileError, match="TEST_FILE"):
        read_secret_file("TEST_FILE", str(link))


def test_postgres_url_escapes_password_without_repr_leak() -> None:
    url = build_postgres_url(
        host="postgres",
        port=5432,
        database="paper_daily",
        user="paper",
        password="p@ss:/word",  # noqa: S106
    )
    assert url == "postgresql+psycopg://paper:p%40ss%3A%2Fword@postgres:5432/paper_daily"


def test_production_rejects_direct_secrets_and_unsafe_modes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("AUDIT_IP_HASH_KEY", raising=False)
    base: dict[str, object] = {
        "environment": "production",
        "deployment_mode": "staging",
        "app_domain": "paper-daily.localhost",
        "allowed_origins": ["https://paper-daily.localhost:18443"],
        "trusted_hosts": ["paper-daily.localhost", "api"],
        "session_cookie_secure": True,
        "redis_url": "redis://redis:6379/2",
        "celery_broker_url": "redis://redis:6379/0",
        "celery_result_backend": "redis://redis:6379/1",
        "postgres_password_file": "/run/secrets/postgres_password",
        "crossref_contact_email_file": "/run/secrets/crossref_contact_email",
        "openalex_api_key_file": "/run/secrets/openalex_api_key",
        "audit_ip_hash_key_file": "/run/secrets/audit_ip_hash_key",
    }
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://unsafe")
    with pytest.raises(ValidationError, match="DATABASE_URL"):
        Settings(**cast(Any, base))
    monkeypatch.delenv("DATABASE_URL")
    with pytest.raises(ValidationError, match="ARXIV_LIVE_ENABLED"):
        Settings(**cast(Any, base), arxiv_live_enabled=True)
    with pytest.raises(ValidationError, match="REQUEST_BODY_MAX_BYTES"):
        Settings(**cast(Any, base), request_body_max_bytes=65535)
    other_domain = {**base, "app_domain": "other.localhost"}
    with pytest.raises(ValidationError, match="APP_DOMAIN"):
        Settings(**cast(Any, other_domain))


def test_production_loads_fixed_secret_files(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("AUDIT_IP_HASH_KEY", raising=False)
    paths = {
        "/run/secrets/postgres_password": _write_secret(tmp_path / "password", "p@ss:/word"),
        "/run/secrets/crossref_contact_email": _write_secret(
            tmp_path / "contact", "ops@example.com"
        ),
        "/run/secrets/openalex_api_key": _write_secret(tmp_path / "openalex", "fixture-key"),
        "/run/secrets/audit_ip_hash_key": _write_secret(tmp_path / "audit", TEST_AUDIT_KEY),
    }
    original = read_secret_file

    def mapped_reader(variable_name: str, path_value: str | None, **kwargs: Any) -> str | None:
        assert path_value is not None
        return original(variable_name, paths[path_value], **kwargs)

    monkeypatch.setattr("app.core.config.read_secret_file", mapped_reader)
    settings = Settings(
        environment="production",
        deployment_mode="staging",
        app_domain="paper-daily.localhost",
        allowed_origins=["https://paper-daily.localhost:18443"],
        trusted_hosts=["paper-daily.localhost", "api"],
        session_cookie_secure=True,
        redis_url="redis://redis:6379/2",
        celery_broker_url="redis://redis:6379/0",
        celery_result_backend="redis://redis:6379/1",
        postgres_password_file="/run/secrets/postgres_password",  # noqa: S106
        crossref_contact_email_file="/run/secrets/crossref_contact_email",
        openalex_api_key_file="/run/secrets/openalex_api_key",
        audit_ip_hash_key_file="/run/secrets/audit_ip_hash_key",
    )
    assert "p%40ss%3A%2Fword" in settings.database_url
    assert settings.crossref_contact_email == "ops@example.com"
    assert settings.openalex_api_key == "fixture-key"
    assert settings.audit_ip_hash_key.get_secret_value() == TEST_AUDIT_KEY
    assert "p@ss" not in repr(settings)


async def _invoke_asgi(
    app: Any,
    *,
    body_chunks: list[bytes],
    content_length: str | None = None,
    request_id: str | None = None,
) -> list[Message]:
    headers: list[tuple[bytes, bytes]] = []
    if content_length is not None:
        headers.append((b"content-length", content_length.encode("ascii")))
    if request_id is not None:
        headers.append((b"x-request-id", request_id.encode("ascii")))
    scope: Scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": "POST",
        "scheme": "http",
        "path": "/consume",
        "raw_path": b"/consume",
        "query_string": b"",
        "headers": headers,
        "client": ("127.0.0.1", 1234),
        "server": ("testserver", 80),
        "root_path": "",
        "state": {},
    }
    pending = [
        {
            "type": "http.request",
            "body": chunk,
            "more_body": index < len(body_chunks) - 1,
        }
        for index, chunk in enumerate(body_chunks)
    ]

    async def receive() -> Message:
        if pending:
            return pending.pop(0)
        return {"type": "http.request", "body": b"", "more_body": False}

    messages: list[Message] = []

    async def send(message: Message) -> None:
        messages.append(message)

    await app(scope, receive, send)
    return messages


async def test_streaming_body_limit_accepts_boundary_and_rejects_overflow() -> None:
    consumed = 0

    async def consumer(scope: Scope, receive: Any, send: Any) -> None:
        nonlocal consumed
        while True:
            message = await receive()
            consumed += len(message.get("body", b""))
            if not message.get("more_body", False):
                break
        await send({"type": "http.response.start", "status": 204, "headers": []})
        await send({"type": "http.response.body", "body": b""})

    app = RequestIdContextMiddleware(RequestBodyLimitMiddleware(consumer, maximum_bytes=65536))
    accepted = await _invoke_asgi(app, body_chunks=[b"x" * 65536], content_length="65536")
    assert accepted[0]["status"] == 204
    assert consumed == 65536

    consumed = 0
    overflow = await _invoke_asgi(app, body_chunks=[b"x" * 32768, b"x" * 32769])
    assert overflow[0]["status"] == 413
    assert consumed == 32768
    body = overflow[1]["body"].decode()
    assert "request_too_large" in body
    assert "x" * 10 not in body


async def test_body_limit_rejects_invalid_length_with_request_id() -> None:
    async def unreachable(scope: Scope, receive: Any, send: Any) -> None:
        raise AssertionError("downstream must not run")

    app = RequestIdContextMiddleware(RequestBodyLimitMiddleware(unreachable, maximum_bytes=65536))
    messages = await _invoke_asgi(
        app,
        body_chunks=[],
        content_length="invalid",
        request_id="known-request-id",
    )
    assert messages[0]["status"] == 400
    headers = dict(messages[0]["headers"])
    assert headers[b"x-request-id"] == b"known-request-id"
    assert "known-request-id" in messages[1]["body"].decode()


async def test_application_rejects_oversize_before_route_dependencies() -> None:
    app = create_app(_test_settings(request_body_max_bytes=65536))
    async with app.router.lifespan_context(app):
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://testserver"
        ) as client:
            response = await client.post(
                "/api/v1/auth/register",
                content=b"x" * 65537,
                headers={"content-type": "application/json"},
            )
    assert response.status_code == 413
    assert response.json()["error"]["code"] == "request_too_large"
    assert uuid.UUID(response.headers["x-request-id"])


def test_validate_config_never_prints_secret_values() -> None:
    secret = "do-not-print-phase04c-secret"  # noqa: S105
    env = {
        **os.environ,
        "ENVIRONMENT": "production",
        "DEPLOYMENT_MODE": "staging",
        "APP_DOMAIN": "paper-daily.localhost",
        "ALLOWED_ORIGINS": '["https://paper-daily.localhost:18443"]',
        "TRUSTED_HOSTS": '["paper-daily.localhost","api"]',
        "SESSION_COOKIE_SECURE": "true",
        "REDIS_URL": "redis://redis:6379/2",
        "CELERY_BROKER_URL": "redis://redis:6379/0",
        "CELERY_RESULT_BACKEND": "redis://redis:6379/1",
        "POSTGRES_PASSWORD": secret,
        "POSTGRES_PASSWORD_FILE": "/run/secrets/postgres_password",
        "CROSSREF_CONTACT_EMAIL_FILE": "/run/secrets/crossref_contact_email",
        "OPENALEX_API_KEY_FILE": "/run/secrets/openalex_api_key",
        "AUDIT_IP_HASH_KEY_FILE": "/run/secrets/audit_ip_hash_key",
    }
    result = subprocess.run(  # noqa: S603
        [os.fsdecode(Path(sys.executable)), "-m", "app.validate_config"],
        cwd=Path(__file__).parents[2],
        env=env,
        capture_output=True,
        check=False,
    )
    output = (result.stdout + result.stderr).decode()
    assert result.returncode == 1
    assert secret not in output
