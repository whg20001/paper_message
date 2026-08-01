from app.core.config import Settings
from app.main import create_app


def _settings() -> Settings:
    return Settings(
        environment="test",
        database_url="postgresql+psycopg://test:test@localhost/test",
        redis_url="redis://localhost:6379/2",
        celery_broker_url="memory://",
        celery_result_backend="cache+memory://",
    )


def test_phase02_journal_preview_matching_and_feed_contracts() -> None:
    schema = create_app(_settings()).openapi()
    paths = schema["paths"]
    assert "get" in paths["/api/v1/catalog/topics"]
    assert "post" in paths["/api/v1/subscriptions/preview"]
    assert "get" in paths["/api/v1/subscriptions/{subscription_id}/records"]
    assert "get" in paths["/api/v1/feeds/latest"]
    assert "get" in paths["/api/v1/feeds/{feed_date}"]

    paper = schema["components"]["schemas"]["PaperResponse"]
    assert paper["properties"]["doi"]["anyOf"][1] == {"type": "null"}
    assert {"keywords", "topics", "sources"}.issubset(paper["properties"])
    serialized = str(schema).casefold()
    for forbidden in ("abstract_inverted_index", "raw_metadata", "pdf_url", "locations"):
        assert forbidden not in serialized
