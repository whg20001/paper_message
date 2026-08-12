import uuid
from typing import Any, cast

import pytest
from fastapi import Request
from pydantic import ValidationError

from app.core.config import Settings
from app.schemas.correction import CorrectionCreate, CorrectionResolve
from app.services.audit import validate_safe_details
from app.services.client_identity import audit_ip_hash, canonical_client_ip


def _request(*, client: tuple[str, int] | None, forwarded: str | None = None) -> Request:
    headers = [] if forwarded is None else [(b"x-forwarded-for", forwarded.encode("ascii"))]
    return Request(
        {
            "type": "http",
            "method": "GET",
            "path": "/",
            "headers": headers,
            "client": client,
            "scheme": "http",
            "server": ("testserver", 80),
        }
    )


def _settings(**overrides: object) -> Settings:
    values: dict[str, object] = {
        "environment": "test",
        "database_url": "postgresql+psycopg://paper_daily:test@localhost/paper_daily_test",
        "redis_url": "redis://localhost:6379/3",
        "celery_broker_url": "redis://localhost:6379/4",
        "celery_result_backend": "redis://localhost:6379/5",
        "audit_ip_hash_key": "unit-test-audit-ip-key-at-least-32-bytes",
    }
    values.update(overrides)
    return Settings(**cast(Any, values))


def test_client_ip_is_canonical_and_hashed_without_raw_value() -> None:
    request = _request(client=("127.0.0.1", 1234), forwarded="invalid, 2001:0db8::1")
    assert canonical_client_ip(request) == "2001:db8::1"
    digest = audit_ip_hash(request, _settings())
    assert digest is not None and len(digest) == 64
    assert "2001" not in digest
    assert (
        audit_ip_hash(
            request, _settings(audit_ip_hash_key="different-unit-test-key-at-least-32-bytes")
        )
        != digest
    )


def test_client_ip_rejects_oversize_and_invalid_fallback() -> None:
    request = _request(client=("not-an-ip", 1234), forwarded="1" * 65)
    assert canonical_client_ip(request) is None
    assert audit_ip_hash(request, _settings()) is None


def test_audit_details_reject_unknown_keys_and_values() -> None:
    assert validate_safe_details("auth.login", {"reason_code": "invalid_credentials"}) == {
        "reason_code": "invalid_credentials"
    }
    with pytest.raises(ValueError):
        validate_safe_details("auth.login", {"email": "reader@example.test"})
    with pytest.raises(ValueError):
        validate_safe_details("auth.login", {"reason_code": "reader@example.test"})


def test_correction_schema_bounds_text_and_resolution() -> None:
    payload = CorrectionCreate(
        paper_id=1,
        field_name="author_affiliation",
        claimed_value="  Safe public institution  ",
        reason="  This public affiliation is outdated.  ",
    )
    assert payload.claimed_value == "Safe public institution"
    assert payload.reason == "This public affiliation is outdated."
    assert CorrectionResolve(status="accepted", resolution_note=None).status == "accepted"
    with pytest.raises(ValidationError):
        CorrectionResolve(status="rejected", resolution_note=None)
    with pytest.raises(ValidationError):
        CorrectionCreate(
            paper_id=1,
            field_name="title",
            claimed_value="unsafe\x00value",
            reason="This reason is long enough.",
        )


def test_audit_key_requires_at_least_32_bytes() -> None:
    with pytest.raises(ValidationError):
        _settings(audit_ip_hash_key="short")


def test_uuid_values_remain_internal_scalars() -> None:
    value = uuid.uuid4()
    assert uuid.UUID(str(value)) == value
