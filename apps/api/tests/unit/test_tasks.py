from app.tasks.celery_app import celery_app
from app.tasks.source import dispatch_due, poll_source
from app.tasks.system import system_ping


def test_system_ping_task() -> None:
    result = system_ping.apply().get(timeout=1)

    assert result == {"status": "ok", "service": "worker"}


def test_phase01_source_tasks_are_registered_with_late_ack() -> None:
    assert dispatch_due.name == "source.dispatch_due"
    assert poll_source.name == "source.poll"
    assert poll_source.acks_late is True
    assert poll_source.reject_on_worker_lost is True
    assert set(celery_app.conf.beat_schedule) == {"dispatch-due-source-watches"}
