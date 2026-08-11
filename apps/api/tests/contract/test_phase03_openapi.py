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


def test_phase03_preprint_category_revision_and_relation_contracts() -> None:
    schema = create_app(_settings()).openapi()
    paths = schema["paths"]
    assert "get" in paths["/api/v1/catalog/arxiv-categories"]
    assert "post" in paths["/api/v1/catalog/arxiv-topic-suggestions"]
    assert "post" in paths["/api/v1/subscriptions/preprints/preview"]
    assert "post" in paths["/api/v1/subscriptions/preprints"]

    paper = schema["components"]["schemas"]["PaperResponse"]
    assert {
        "record_kind",
        "arxiv_id",
        "current_revision",
        "first_submitted_at",
        "latest_revision_at",
        "categories",
        "relations",
    }.issubset(paper["properties"])
    subscription = schema["components"]["schemas"]["SubscriptionResponse"]
    assert {"subscription_type", "match_mode"}.issubset(subscription["properties"])
    suggestion = schema["components"]["schemas"]["ArxivTopicSuggestionResponse"]
    assert "query" not in suggestion["properties"]
    assert {
        "recommendation_version",
        "category_catalog_version",
        "items",
        "direct_categories",
    } == set(suggestion["properties"])
    feed_item = schema["components"]["schemas"]["MaterializedFeedItemResponse"]
    assert "selected_revision" in feed_item["properties"]

    serialized = str(schema).casefold()
    for forbidden in (
        "raw_metadata",
        "raw_xml",
        "submitter",
        "journal-ref",
        "pdf_url",
        "source_type",
        "comments",
    ):
        assert forbidden not in serialized
