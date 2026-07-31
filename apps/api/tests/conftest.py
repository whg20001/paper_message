import os

os.environ.setdefault(
    "DATABASE_URL", "postgresql+psycopg://paper_daily:test-only@127.0.0.1:1/paper_daily"
)
os.environ.setdefault("REDIS_URL", "redis://127.0.0.1:1/2")
os.environ.setdefault("CELERY_BROKER_URL", "memory://")
os.environ.setdefault("CELERY_RESULT_BACKEND", "cache+memory://")
os.environ.setdefault("ENVIRONMENT", "test")
os.environ.setdefault("DEPENDENCY_TIMEOUT_SECONDS", "0.1")
