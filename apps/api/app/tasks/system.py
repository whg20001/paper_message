from typing import TypedDict

from app.tasks.celery_app import celery_app


class PingResult(TypedDict):
    status: str
    service: str


@celery_app.task(name="system.ping")  # type: ignore[untyped-decorator]
def system_ping() -> PingResult:
    return {"status": "ok", "service": "worker"}
