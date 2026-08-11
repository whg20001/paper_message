from celery import Celery

from app.core.config import get_settings

settings = get_settings()
celery_app = Celery(
    "paper_daily",
    broker=settings.celery_broker_url,
    backend=settings.celery_result_backend,
    include=[
        "app.tasks.system",
        "app.tasks.source",
        "app.tasks.subscription",
        "app.tasks.feed",
        "app.tasks.paper",
    ],
)
celery_app.conf.update(
    accept_content=["json"],
    broker_connection_retry_on_startup=True,
    broker_transport_options={"visibility_timeout": 3600},
    result_accept_content=["json"],
    result_expires=3600,
    task_serializer="json",
    result_serializer="json",
    task_soft_time_limit=300,
    task_time_limit=330,
    timezone="UTC",
    enable_utc=True,
    beat_schedule={
        "dispatch-due-source-watches": {
            "task": "source.dispatch_due",
            "schedule": 60.0,
        },
        "materialize-due-feeds": {
            "task": "feed.materialize_due",
            "schedule": 900.0,
        },
    },
)
