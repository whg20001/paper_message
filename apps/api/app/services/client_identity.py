import hashlib
import hmac
import ipaddress

from fastapi import Request

from app.core.config import Settings


def canonical_client_ip(request: Request) -> str | None:
    forwarded = request.headers.get("x-forwarded-for", "")
    for raw_candidate in forwarded.split(","):
        candidate = raw_candidate.strip()
        parsed = _parse_ip(candidate)
        if parsed is not None:
            return parsed
    fallback = request.client.host if request.client is not None else ""
    return _parse_ip(fallback)


def audit_ip_hash(request: Request, settings: Settings) -> str | None:
    client_ip = canonical_client_ip(request)
    if client_ip is None:
        return None
    key = settings.audit_ip_hash_key.get_secret_value().encode("utf-8")
    return hmac.new(key, client_ip.encode("ascii"), hashlib.sha256).hexdigest()


def _parse_ip(value: str) -> str | None:
    if not value or len(value) > 64 or not value.isascii():
        return None
    try:
        return ipaddress.ip_address(value).compressed
    except ValueError:
        return None
