import hashlib
from collections.abc import Awaitable
from typing import Any, cast

from fastapi import HTTPException
from redis.asyncio import Redis

_RATE_SCRIPT = """
local current = redis.call('INCR', KEYS[1])
if current == 1 then redis.call('EXPIRE', KEYS[1], ARGV[1]) end
local ttl = redis.call('TTL', KEYS[1])
return {current, ttl}
"""


def opaque_rate_key(kind: str, value: str) -> str:
    digest = hashlib.sha256(value.encode("utf-8")).hexdigest()
    return f"rate:{kind}:{digest}"


async def enforce_rate_limit(
    redis: Redis,
    *,
    key: str,
    limit: int,
    window_seconds: int,
) -> None:
    pending = cast(Awaitable[Any], redis.eval(_RATE_SCRIPT, 1, key, str(window_seconds)))
    result = await pending
    count, ttl = int(result[0]), max(1, int(result[1]))
    if count > limit:
        raise HTTPException(
            status_code=429,
            detail="Too many requests",
            headers={"Retry-After": str(ttl)},
        )
