import asyncio
import unicodedata

from argon2 import PasswordHasher, Type
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from email_validator import EmailNotValidError, validate_email

PASSWORD_MIN_LENGTH = 15
PASSWORD_MAX_LENGTH = 256
_COMMON_PASSWORDS = frozenset(
    {
        "123456789012345",
        "correcthorsebatterystaple",
        "iloveyouiloveyou",
        "letmeinletmeinletmein",
        "passwordpassword",
        "password123456",
        "qwertyqwertyqwerty",
        "paperdailypaperdaily",
        "papermessagespapermessages",
    }
)

_password_hasher = PasswordHasher(
    time_cost=2,
    memory_cost=19456,
    parallelism=1,
    hash_len=32,
    salt_len=16,
    type=Type.ID,
)
_DUMMY_HASH = _password_hasher.hash("paper-daily-dummy-password-not-an-account")


class PasswordRejectedError(ValueError):
    """Raised when a password does not meet the public policy."""


def normalize_email(value: str) -> str:
    try:
        normalized = validate_email(value.strip(), check_deliverability=False).normalized
    except EmailNotValidError as exc:
        raise ValueError("Enter a valid email address") from exc
    return normalized.casefold()


def validate_password(value: str, *, email: str | None = None) -> str:
    normalized = unicodedata.normalize("NFC", value)
    if not PASSWORD_MIN_LENGTH <= len(normalized) <= PASSWORD_MAX_LENGTH:
        raise PasswordRejectedError(
            f"Password must contain {PASSWORD_MIN_LENGTH} to {PASSWORD_MAX_LENGTH} characters"
        )
    folded = normalized.casefold()
    contextual = {"paper daily", "paper-daily", "paper_daily"}
    if email:
        contextual.add(email.partition("@")[0].casefold())
    if folded in _COMMON_PASSWORDS or any(term and term in folded for term in contextual):
        raise PasswordRejectedError("Choose a less common password")
    return normalized


def hash_password(value: str, *, email: str | None = None) -> str:
    return _password_hasher.hash(validate_password(value, email=email))


def verify_password(password_hash: str | None, candidate: str) -> bool:
    target = password_hash or _DUMMY_HASH
    try:
        verified = _password_hasher.verify(target, unicodedata.normalize("NFC", candidate))
    except (InvalidHashError, VerificationError, VerifyMismatchError):
        return False
    return bool(verified and password_hash is not None)


async def hash_password_async(value: str, *, email: str | None = None) -> str:
    return await asyncio.to_thread(hash_password, value, email=email)


async def verify_password_async(password_hash: str | None, candidate: str) -> bool:
    return await asyncio.to_thread(verify_password, password_hash, candidate)
