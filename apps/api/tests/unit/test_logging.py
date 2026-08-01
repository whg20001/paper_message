import logging

from app.core.logging import redact, suppress_sensitive_dependency_request_logs


def test_redact_hides_url_passwords_and_tokens() -> None:
    message = (
        "database=postgresql://paper:secret@example/db "
        "authorization=Bearer-secret cookie=session-value "
        "url=https://api.crossref.org/works?mailto=contact%40mail.example "
        "api_key=openalex-fixture-secret user=researcher@mail.example"
    )

    redacted = redact(message)

    assert "secret" not in redacted
    assert "session-value" not in redacted
    assert "contact%40mail.example" not in redacted
    assert "researcher@mail.example" not in redacted
    assert "openalex-fixture-secret" not in redacted
    assert "***" in redacted


def test_sensitive_dependency_request_logs_are_suppressed() -> None:
    suppress_sensitive_dependency_request_logs()

    assert logging.getLogger("httpx").getEffectiveLevel() >= logging.WARNING
    assert logging.getLogger("httpcore").getEffectiveLevel() >= logging.WARNING
