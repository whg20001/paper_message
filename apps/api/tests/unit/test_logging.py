from app.core.logging import redact


def test_redact_hides_url_passwords_and_tokens() -> None:
    message = (
        "database=postgresql://paper:secret@example/db "
        "authorization=Bearer-secret cookie=session-value"
    )

    redacted = redact(message)

    assert "secret" not in redacted
    assert "session-value" not in redacted
    assert "***" in redacted
