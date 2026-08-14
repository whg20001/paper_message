from app.tasks.celery_app import celery_app
from app.tasks.feed import materialize, materialize_due
from app.tasks.maintenance import recover_stale
from app.tasks.source import dispatch_due, poll_source
from app.tasks.subscription import match_paper_task, match_subscription
from app.tasks.system import system_ping


def test_system_ping_task() -> None:
    result = system_ping.apply().get(timeout=1)

    assert result == {"status": "ok", "service": "worker"}


def test_source_match_and_feed_tasks_are_registered_with_late_ack() -> None:
    assert dispatch_due.name == "source.dispatch_due"
    assert poll_source.name == "source.poll"
    assert poll_source.acks_late is True
    assert poll_source.reject_on_worker_lost is True
    assert match_subscription.name == "subscription.match"
    assert match_subscription.acks_late is True
    assert match_paper_task.name == "paper.match"
    assert match_paper_task.reject_on_worker_lost is True
    assert materialize.name == "feed.materialize"
    assert materialize.acks_late is True
    assert materialize_due.name == "feed.materialize_due"
    assert recover_stale.name == "source.recover_stale"
    assert celery_app.conf.broker_transport_options == {"visibility_timeout": 3600}
    assert set(celery_app.conf.beat_schedule) == {
        "dispatch-due-source-watches",
        "materialize-due-feeds",
        "recover-stale-source-watches",
    }
