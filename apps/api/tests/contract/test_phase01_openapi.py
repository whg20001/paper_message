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


def test_phase01_routes_and_public_paper_contract() -> None:
    schema = create_app(_settings()).openapi()
    paths = schema["paths"]
    assert set(paths["/api/v1/auth/csrf"]) >= {"get"}
    assert set(paths["/api/v1/auth/register"]) >= {"post"}
    assert set(paths["/api/v1/auth/login"]) >= {"post"}
    assert set(paths["/api/v1/subscriptions"]) >= {"get", "post"}
    assert set(paths["/api/v1/subscriptions/{subscription_id}"]) >= {"get", "patch", "delete"}
    assert set(paths["/api/v1/subscriptions/{subscription_id}/feed"]) >= {"get"}
    assert set(paths["/api/v1/papers/{paper_id}"]) >= {"get"}
    assert set(paths["/api/v1/papers/by-doi/{doi}"]) >= {"get"}

    paper_properties = schema["components"]["schemas"]["PaperResponse"]["properties"]
    forbidden = {
        "abstract",
        "body",
        "full_text",
        "pdf",
        "figures",
        "tables",
        "raw_metadata",
        "link",
        "resource",
        "reference",
    }
    assert forbidden.isdisjoint(paper_properties)
