import hashlib
from pathlib import Path
from typing import Any, cast

import pytest
from pydantic import ValidationError

from app.core.config import Settings

REPO_ROOT = Path(__file__).parents[4]
CADDY_MODULE_SHA256 = "a1c284daaf8de92b91c54b8fbe2f7fc4c2ce5ed810d1405b28cc6bf27a5db722"
TRIVY_DIGEST = "sha256:7228e304ae0f610a1fad937baa463598cadac0c2ac4027cc68f3a8b997115689"
TRIVY_DB_DIGEST = "sha256:8a40991c4950c8bd75b7c01514d58d5bf00fc7af526432800d7e745aa0fa1c4c"


def _read(path: str) -> str:
    return (REPO_ROOT / path).read_text(encoding="utf-8")


def _production_settings(monkeypatch: pytest.MonkeyPatch, **overrides: object) -> Settings:
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("POSTGRES_PASSWORD", raising=False)
    monkeypatch.delenv("CROSSREF_CONTACT_EMAIL", raising=False)
    monkeypatch.delenv("OPENALEX_API_KEY", raising=False)
    monkeypatch.delenv("AUDIT_IP_HASH_KEY", raising=False)

    def fixed_secret(variable_name: str, path: str | None, **_: Any) -> str:
        assert path == f"/run/secrets/{variable_name.removesuffix('_FILE').lower()}"
        return {
            "POSTGRES_PASSWORD_FILE": "phase04d-database-password",
            "CROSSREF_CONTACT_EMAIL_FILE": "ops@example.com",
            "OPENALEX_API_KEY_FILE": "phase04d-openalex-key",
            "AUDIT_IP_HASH_KEY_FILE": "phase04d-audit-key-at-least-32-bytes",
        }[variable_name]

    monkeypatch.setattr("app.core.config.read_secret_file", fixed_secret)
    values: dict[str, object] = {
        "environment": "production",
        "deployment_mode": "staging",
        "app_domain": "paper-daily.localhost",
        "https_port": 18444,
        "allowed_origins": ["https://paper-daily.localhost:18444"],
        "trusted_hosts": ["paper-daily.localhost", "api"],
        "session_cookie_secure": True,
        "redis_url": "redis://redis:6379/2",
        "celery_broker_url": "redis://redis:6379/0",
        "celery_result_backend": "redis://redis:6379/1",
        "postgres_password_file": "/run/secrets/postgres_password",
        "crossref_contact_email_file": "/run/secrets/crossref_contact_email",
        "openalex_api_key_file": "/run/secrets/openalex_api_key",
        "audit_ip_hash_key_file": "/run/secrets/audit_ip_hash_key",
    }
    values.update(overrides)
    return Settings(**cast(Any, values))


def test_phase04d_caddy_wrapper_build_is_fully_pinned() -> None:
    dockerfile = _read("infra/caddy/Dockerfile")
    required = {
        "e2eee6a7fce366321294c9c2a79f3146891dcbdf",
        "a593bd7077c76102ca76d19287a5e247d4e359dd67eddbc933f865afd3c131eb",
        "ac320c3ac47ad8abed7a0d2595639d78f9ff55cf1dba8494a66cd8851c5d076e",
        "207228f0ff1537602d5e1ba12e91d48928c2e91d808df0c418267c10137602d1",
        "paper-daily.local/caddy-build",
        "github.com/caddyserver/caddy/v2@${CADDY_VERSION}",
        "golang.org/x/net@${X_NET_VERSION}",
        "golang.org/x/text@${X_TEXT_VERSION}",
        "google.golang.org/grpc@${GRPC_VERSION}",
        "go build -trimpath -buildvcs=false",
        "-o /out/caddy .",
        "cmp /expected-modules.txt /actual-modules.txt",
    }
    assert not {item for item in required if item not in dockerfile}
    assert "GOPROXY=https://proxy.golang.org" in dockerfile
    assert "GOSUMDB=sum.golang.org" in dockerfile
    assert "GOPROXY=direct" not in dockerfile
    assert "go build ./cmd/caddy" not in dockerfile
    assert "go build -trimpath -buildvcs=false" in dockerfile
    assert " replace " not in dockerfile
    assert " go.work" in dockerfile
    assert " vendor" in dockerfile
    assert dockerfile.count("go get ") == 2


def test_phase04d_caddy_module_inventory_is_exact() -> None:
    inventory = (REPO_ROOT / "infra/caddy/modules-v2.11.4.txt").read_bytes()
    lines = inventory.decode("utf-8").splitlines()
    assert len(lines) == 134
    assert hashlib.sha256(inventory).hexdigest() == CADDY_MODULE_SHA256
    assert "  Standard modules: 132" in lines
    assert not any("Non-standard modules:" in line for line in lines)
    assert not any("Unknown modules:" in line for line in lines)
    module_lines = [line for line in lines if line and not line.startswith("  Standard modules:")]
    assert len(module_lines) == 132
    assert all(line.endswith(" github.com/caddyserver/caddy/v2") for line in module_lines)


def test_phase04d_runtime_dockerfiles_and_compose_are_locked() -> None:
    api = _read("apps/api/Dockerfile")
    web = _read("apps/web/Dockerfile")
    postgres = _read("infra/postgres/Dockerfile")
    compose = _read("infra/docker-compose.prod.yml")
    assert "python:3.12.13-alpine3.24@sha256:" in api
    assert "USER app" in api
    for tool in ("npm", "npx", "corepack", "pnpm", "yarn", "yarnpkg"):
        assert f"/usr/local/bin/{tool}" in web or tool == "corepack"
    assert "FROM scratch AS production" in postgres
    assert "cp /sbin/su-exec /usr/local/bin/gosu" in postgres
    assert 'ENTRYPOINT ["docker-entrypoint.sh"]' in postgres
    expected_images = {
        "phase04d-api:stage1": 4,
        "phase04d-web:stage1": 1,
        "phase04d-postgres:stage1": 1,
        "phase04d-caddy:stage1": 1,
    }
    for image, count in expected_images.items():
        assert compose.count(f"image: {image}") == count
    assert "profiles: [scheduler]" in compose
    assert "HTTPS_PORT: ${HTTPS_PORT:?Set HTTPS_PORT}" in compose
    assert (
        "CELERY_VISIBILITY_TIMEOUT_SECONDS: ${CELERY_VISIBILITY_TIMEOUT_SECONDS:-3600}" in compose
    )


def test_phase04d_security_scanner_has_no_waiver_surface() -> None:
    script = _read("scripts/security-scan.sh")
    assert TRIVY_DIGEST in script
    assert TRIVY_DB_DIGEST in script
    assert "--offline-scan" in script
    assert "--skip-db-update" in script
    assert "paper-daily-db-lock.json" in script
    assert "XDG_CACHE_HOME" in script
    assert '"$repo_root"/*|/tmp|/tmp/*' in script
    for forbidden in (
        ".trivyignore",
        "--ignorefile",
        "--ignore-unfixed",
        "--vex",
        "--severity UNKNOWN",
    ):
        assert forbidden not in script
    assert "VulnerabilityID" in script
    assert "security_scan_failures" in script


def test_phase04d_preflight_uses_exact_identity_and_scheduler_contract() -> None:
    script = _read("scripts/production-preflight.sh")
    for value in (
        "paper_daily_phase04d_acceptance",
        "paper_daily_phase04d_staging",
        "18086",
        "18444",
        "/tmp/paper-daily-phase04d-acceptance-secrets",  # noqa: S108
        "dispatch-due-source-watches",
        "materialize-due-feeds",
        "recover-stale-source-watches",
        "scheduler_entries=3",
        "preflight_caddy_modules=134",
        "preflight_scanner_lock_valid=1",
        '"$visibility_timeout" == "10"',
        '"$visibility_timeout" == "3600"',
    ):
        assert value in script
    for forbidden in ("paper_daily_phase04c_acceptance", "18085", "18443"):
        assert forbidden not in script
    assert "Secret values are never printed" in script


def test_phase04d_smoke_failure_and_compliance_are_guarded() -> None:
    smoke = _read("scripts/smoke-production.sh")
    failure = _read("scripts/failure-injection.sh")
    compliance = _read("scripts/compliance-scan.sh")
    caddy = _read("infra/caddy/Caddyfile.common")

    for script in (smoke, failure):
        assert "paper_daily_phase04d_acceptance" in script
        assert "paper_daily_phase04d_staging" in script
        assert "18086" in script and "18444" in script
        assert "paper-daily-mvp" in script
    assert "--no-build" in smoke
    assert "profiles" not in smoke.split("compose=(docker compose", 1)[-1].splitlines()[0]
    assert 'CELERY_VISIBILITY_TIMEOUT_SECONDS)" == "10"' in failure
    assert "task_id='phase04d-worker-redelivery-0001'" in failure
    assert "subscription.match" in failure
    assert 'docker kill --signal KILL "$worker_id"' in failure
    assert 'exit_code" == "137"' in failure
    assert "pg_advisory_xact_lock(hashtextextended" in failure
    assert "paper_daily_test" in failure
    assert "docker system prune" not in failure
    assert "_kombu.binding.celery.pidbox" in compliance
    assert "Uvicorn local startup banner" in compliance
    assert "dependency_scanner_execution_failures" in compliance
    assert "node_full_high_advisories" in compliance
    assert "node_production_high_advisories" in compliance
    assert "request_header -Referer" in caddy


def test_phase04d_staging_authority_is_configurable_and_exact(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = _production_settings(monkeypatch, celery_visibility_timeout_seconds=10)
    assert settings.https_port == 18444
    assert settings.celery_visibility_timeout_seconds == 10
    assert settings.allowed_origins == ["https://paper-daily.localhost:18444"]
    with pytest.raises(ValidationError, match="ALLOWED_ORIGINS"):
        _production_settings(
            monkeypatch,
            allowed_origins=["https://paper-daily.localhost:18443"],
        )


def test_phase04d_server_requires_standard_https_port(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    values = {
        "deployment_mode": "server",
        "app_domain": "papers.example.org",
        "https_port": 443,
        "allowed_origins": ["https://papers.example.org"],
        "trusted_hosts": ["papers.example.org", "api"],
    }
    settings = _production_settings(monkeypatch, **values)
    assert settings.https_port == 443
    assert settings.celery_visibility_timeout_seconds == 3600
    with pytest.raises(ValidationError, match="CELERY_VISIBILITY_TIMEOUT_SECONDS"):
        _production_settings(monkeypatch, **{**values, "celery_visibility_timeout_seconds": 10})
    with pytest.raises(ValidationError, match="HTTPS_PORT"):
        _production_settings(monkeypatch, **{**values, "https_port": 8443})
