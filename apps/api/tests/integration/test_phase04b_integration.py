import asyncio
import uuid
from datetime import timedelta

import pytest
from httpx import ASGITransport, AsyncClient
from redis.asyncio import Redis
from sqlalchemy import func, select, text

from app.core.config import Settings
from app.core.database import create_database_engine, create_session_factory
from app.main import create_app
from app.models.admin_command import AdminCommand
from app.models.audit_log import AuditLog
from app.models.correction_request import CorrectionRequest
from app.models.journal import Journal
from app.models.paper import Paper
from app.models.recovery_request import RecoveryRequest
from app.models.source_run_failure import SourceRunFailure
from app.models.source_watch import SourceCheckpoint, SourceWatch, SubscriptionWatch
from app.models.subscription import Subscription, SubscriptionJournal
from app.models.user import User, UserSession
from app.repositories.source_failures import get_active_recovery_request
from app.repositories.watches import (
    claim_due_source_dispatches,
    complete_window,
    get_watch_context,
    prepare_window,
)
from app.security.sessions import utc_now
from app.services.metrics import render_prometheus_metrics
from app.tasks import source as source_tasks

pytestmark = pytest.mark.integration
PASSWORD = "A sufficiently long Phase 04B phrase 42!"  # noqa: S105


async def _reset(settings: Settings) -> None:
    engine = create_database_engine(settings.database_url)
    try:
        async with engine.begin() as connection:
            await connection.execute(
                text(
                    "TRUNCATE recovery_requests, source_run_failures, admin_commands, "
                    "audit_logs, correction_requests, feed_items, daily_feeds, "
                    "subscription_matches, subscription_taxonomy_filters, subscription_filters, "
                    "paper_topics, taxonomy_nodes, paper_id_aliases, paper_identifiers, "
                    "journal_source_identifiers, task_failures, paper_keywords, paper_authors, "
                    "paper_source_records, papers, source_checkpoints, subscription_watches, "
                    "source_watches, subscription_journals, subscription_sources, subscriptions, "
                    "journal_issns, journals, user_sessions, users RESTART IDENTITY CASCADE"
                )
            )
    finally:
        await engine.dispose()
    redis = Redis.from_url(settings.redis_url, decode_responses=True)
    try:
        await redis.flushdb()
    finally:
        await redis.aclose()


async def _register(client: AsyncClient, email: str) -> None:
    csrf = (await client.get("/api/v1/auth/csrf")).json()["csrf_token"]
    response = await client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": PASSWORD},
        headers={"x-csrf-token": csrf},
    )
    assert response.status_code == 202, response.text


async def _login(client: AsyncClient, email: str) -> str:
    csrf = (await client.get("/api/v1/auth/csrf")).json()["csrf_token"]
    response = await client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": PASSWORD},
        headers={"x-csrf-token": csrf},
    )
    assert response.status_code == 200
    return str(response.json()["csrf_token"])


async def _csrf(client: AsyncClient) -> str:
    response = await client.get("/api/v1/auth/csrf")
    assert response.status_code == 200
    return str(response.json()["csrf_token"])


async def _seed_product_state(
    settings: Settings,
    *,
    admin_email: str,
    user_email: str,
) -> tuple[uuid.UUID, uuid.UUID, int, int]:
    engine = create_database_engine(settings.database_url)
    session_factory = create_session_factory(engine)
    try:
        async with session_factory() as db:
            admin = await db.scalar(select(User).where(User.email == admin_email))
            user = await db.scalar(select(User).where(User.email == user_email))
            assert admin is not None and user is not None
            admin.role = "admin"
            journal = Journal(
                display_name="Phase 04B Journal",
                publisher="Fixture Publisher",
                canonical_issn="1234-5679",
            )
            db.add(journal)
            await db.flush()
            watch = SourceWatch(
                source_platform="crossref",
                watch_type="journal",
                condition_key=f"journal:{journal.id}",
                journal_id=journal.id,
                poll_interval_seconds=3600,
                next_run_at=utc_now() - timedelta(minutes=1),
                enabled=True,
            )
            db.add(watch)
            await db.flush()
            db.add(
                SourceCheckpoint(
                    source_watch_id=watch.id,
                    high_water_updated_at=utc_now() - timedelta(days=1),
                )
            )
            for owner, name in ((admin, "Admin Journal"), (user, "Reader Journal")):
                subscription = Subscription(
                    user_id=owner.id,
                    name=name,
                    subscription_type="journal",
                    configuration_status="ready",
                    enabled=True,
                )
                db.add(subscription)
                await db.flush()
                db.add_all(
                    [
                        SubscriptionJournal(
                            subscription_id=subscription.id,
                            journal_id=journal.id,
                        ),
                        SubscriptionWatch(
                            subscription_id=subscription.id,
                            source_watch_id=watch.id,
                        ),
                    ]
                )
            paper = Paper(
                title="Phase 04B visible paper",
                normalized_title="phase 04b visible paper",
                journal_id=journal.id,
                container_title=journal.display_name,
                official_url="https://doi.org/10.1000/phase04b",
                doi="10.1000/phase04b",
                record_kind="journal_article",
            )
            db.add(paper)
            await db.commit()
            return admin.id, user.id, watch.id, paper.id
    finally:
        await engine.dispose()


async def test_admin_audit_pause_recovery_and_correction_contracts() -> None:
    settings = Settings()
    await _reset(settings)
    app = create_app(settings)
    admin_email = "phase04b-admin@example.com"
    user_email = "phase04b-reader@example.com"

    async with app.router.lifespan_context(app):
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://api"
        ) as bootstrap:
            await _register(bootstrap, admin_email)
            await _register(bootstrap, user_email)
        admin_id, user_id, watch_id, paper_id = await _seed_product_state(
            settings, admin_email=admin_email, user_email=user_email
        )
        async with (
            AsyncClient(transport=ASGITransport(app=app), base_url="http://api") as admin_client,
            AsyncClient(transport=ASGITransport(app=app), base_url="http://api") as user_client,
        ):
            await _login(admin_client, admin_email)
            await _login(user_client, user_email)

            user_denied = await user_client.get("/api/v1/admin/source-watches")
            assert user_denied.status_code == 404
            admin_list = await admin_client.get("/api/v1/admin/source-watches")
            assert admin_list.status_code == 200
            assert admin_list.json()["items"][0]["scope_label"] == "Phase 04B Journal"
            assert "condition_key" not in admin_list.text

            engine = create_database_engine(settings.database_url)
            session_factory = create_session_factory(engine)
            async with session_factory() as in_flight_db:
                context = await get_watch_context(in_flight_db, watch_id)
                assert context is not None
                original_high_water = context.checkpoint.high_water_updated_at
                window_end = await prepare_window(in_flight_db, context.checkpoint)

                pause_key = str(uuid.uuid4())
                pause = await admin_client.post(
                    f"/api/v1/admin/source-watches/{watch_id}/pause",
                    headers={
                        "x-csrf-token": await _csrf(admin_client),
                        "Idempotency-Key": pause_key,
                    },
                )
                replay = await admin_client.post(
                    f"/api/v1/admin/source-watches/{watch_id}/pause",
                    headers={
                        "x-csrf-token": await _csrf(admin_client),
                        "Idempotency-Key": pause_key,
                    },
                )
                assert pause.status_code == replay.status_code == 200
                assert pause.json() == replay.json()
                await complete_window(in_flight_db, context=context, window_end=window_end)

            async with session_factory() as db:
                watch = await db.get(SourceWatch, watch_id)
                checkpoint = await db.get(SourceCheckpoint, watch_id)
                assert watch is not None and watch.pause_reason_code == "admin_manual"
                assert watch.resume_at is None
                assert checkpoint is not None
                assert checkpoint.high_water_updated_at == window_end
                assert checkpoint.high_water_updated_at != original_high_water
                assert await db.scalar(select(func.count()).select_from(AdminCommand)) == 1
                assert (
                    await db.scalar(
                        select(func.count())
                        .select_from(AuditLog)
                        .where(AuditLog.event_type == "admin.source_watch.pause")
                    )
                    == 1
                )
                command = await db.scalar(select(AdminCommand))
                assert command is not None and command.replay_count == 1

                source_failure = SourceRunFailure(
                    source_watch_id=watch_id,
                    source_platform="crossref",
                    error_code="crossref_retryable",
                    status="open",
                    retryable=True,
                    attempt_count=5,
                    first_failed_at=utc_now(),
                    last_failed_at=utc_now(),
                )
                db.add(source_failure)
                await db.commit()
                failure_id = source_failure.id

            retry_key = str(uuid.uuid4())
            retry = await admin_client.post(
                f"/api/v1/admin/source-run-failures/{failure_id}/retry",
                headers={
                    "x-csrf-token": await _csrf(admin_client),
                    "Idempotency-Key": retry_key,
                },
            )
            retry_replay = await admin_client.post(
                f"/api/v1/admin/source-run-failures/{failure_id}/retry",
                headers={
                    "x-csrf-token": await _csrf(admin_client),
                    "Idempotency-Key": retry_key,
                },
            )
            assert retry.status_code == retry_replay.status_code == 202
            assert retry.json() == retry_replay.json()
            recovery_id = uuid.UUID(retry.json()["recovery_request_id"])
            different_intent = await admin_client.post(
                f"/api/v1/admin/source-run-failures/{failure_id}/retry",
                headers={
                    "x-csrf-token": await _csrf(admin_client),
                    "Idempotency-Key": str(uuid.uuid4()),
                },
            )
            assert different_intent.status_code == 200
            assert different_intent.json()["status"] == "retry_already_pending"
            assert uuid.UUID(different_intent.json()["recovery_request_id"]) == recovery_id
            assert retry.json()["blocked_reason"] == "manual_pause"

            resume = await admin_client.post(
                f"/api/v1/admin/source-watches/{watch_id}/resume",
                headers={
                    "x-csrf-token": await _csrf(admin_client),
                    "Idempotency-Key": str(uuid.uuid4()),
                },
            )
            assert resume.status_code == 200
            assert resume.json()["status"] == "resumed"

            async with session_factory() as db:
                claims = await claim_due_source_dispatches(db)
                recovery_claim = next(claim for claim in claims if claim.watch_id == watch_id)
                assert recovery_claim.recovery_request_id == recovery_id
                recovery = await get_active_recovery_request(
                    db, recovery_request_id=recovery_id, watch_id=watch_id
                )
                assert recovery is not None and recovery.status == "dispatched"
                context = await get_watch_context(db, watch_id)
                assert context is not None
                if context.checkpoint.pending_window_end is None:
                    await prepare_window(db, context.checkpoint)
                await db.refresh(context.checkpoint)
                assert context.checkpoint.pending_window_end is not None
                await complete_window(
                    db,
                    context=context,
                    window_end=context.checkpoint.pending_window_end,
                )

            inactive = await source_tasks._poll_source(watch_id, recovery_id)
            assert inactive == {"status": "recovery_inactive", "watch_id": watch_id}

            inaccessible = await user_client.post(
                "/api/v1/corrections",
                json={
                    "paper_id": 999999,
                    "field_name": "title",
                    "claimed_value": "A different title",
                    "reason": "This paper is outside the caller visibility boundary.",
                },
                headers={"x-csrf-token": await _csrf(user_client)},
            )
            assert inaccessible.status_code == 404

            correction = await user_client.post(
                "/api/v1/corrections",
                json={
                    "paper_id": paper_id,
                    "field_name": "title",
                    "claimed_value": "<img src=x onerror=alert(1)>",
                    "reason": "The public title contains a visible metadata error.",
                },
                headers={"x-csrf-token": await _csrf(user_client)},
            )
            assert correction.status_code == 201
            correction_id = correction.json()["id"]
            own_list = await user_client.get("/api/v1/corrections")
            assert own_list.status_code == 200
            assert "<img src=x onerror=alert(1)>" in own_list.text

            admin_corrections = await admin_client.get("/api/v1/admin/corrections")
            assert admin_corrections.status_code == 200
            resolved = await admin_client.post(
                f"/api/v1/admin/corrections/{correction_id}/resolve",
                json={"status": "accepted", "resolution_note": None},
                headers={
                    "x-csrf-token": await _csrf(admin_client),
                    "Idempotency-Key": str(uuid.uuid4()),
                },
            )
            assert resolved.status_code == 200
            assert resolved.json()["status"] == "correction_accepted"

            concurrent_key = str(uuid.uuid4())
            concurrent_headers = {
                "x-csrf-token": await _csrf(admin_client),
                "Idempotency-Key": concurrent_key,
            }
            concurrent_responses = await asyncio.gather(
                *(
                    admin_client.post(
                        f"/api/v1/admin/source-watches/{watch_id}/pause",
                        headers=concurrent_headers,
                    )
                    for _ in range(20)
                )
            )
            assert {response.status_code for response in concurrent_responses} == {200}
            assert len({response.text for response in concurrent_responses}) == 1

            async with session_factory() as db:
                loaded_failure = await db.get(SourceRunFailure, failure_id)
                recovery = await db.get(RecoveryRequest, recovery_id)
                correction_row = await db.get(CorrectionRequest, uuid.UUID(correction_id))
                paper = await db.get(Paper, paper_id)
                assert loaded_failure is not None and loaded_failure.status == "resolved"
                assert recovery is not None and recovery.status == "completed"
                assert correction_row is not None and correction_row.status == "accepted"
                assert paper is not None and paper.title == "Phase 04B visible paper"
                audit_text = " ".join(
                    str(value) for value in (await db.scalars(select(AuditLog.safe_details))).all()
                ).lower()
                assert admin_email not in audit_text
                assert user_email not in audit_text
                redis = Redis.from_url(settings.redis_url, decode_responses=True)
                try:
                    metrics = await render_prometheus_metrics(db, redis)
                finally:
                    await redis.aclose()
                assert "# TYPE paper_daily_source_circuit_open gauge" in metrics
                assert 'paper_daily_source_circuit_open{source="crossref"}' not in metrics
                assert (
                    'paper_daily_source_watch_state{source="crossref",state="paused"} 1' in metrics
                )
                assert str(admin_id) not in metrics and str(user_id) not in metrics
                concurrent_command = await db.scalar(
                    select(AdminCommand).where(AdminCommand.idempotency_key == concurrent_key)
                )
                assert concurrent_command is not None and concurrent_command.replay_count == 19
                concurrent_audit_count = int(
                    await db.scalar(
                        select(func.count())
                        .select_from(AuditLog)
                        .where(AuditLog.event_type == "admin.source_watch.pause")
                    )
                    or 0
                )
                assert concurrent_audit_count == 2
            await engine.dispose()


async def test_admin_command_negative_matrix_and_login_audit_privacy() -> None:
    settings = Settings()
    await _reset(settings)
    app = create_app(settings)
    email = "phase04b-negative@example.com"
    async with app.router.lifespan_context(app):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://api") as client:
            csrf = (await client.get("/api/v1/auth/csrf")).json()["csrf_token"]
            failed = await client.post(
                "/api/v1/auth/login",
                json={"email": email, "password": PASSWORD},
                headers={"x-csrf-token": csrf, "x-forwarded-for": "203.0.113.9"},
            )
            assert failed.status_code == 401
            await _register(client, email)

        engine = create_database_engine(settings.database_url)
        session_factory = create_session_factory(engine)
        async with session_factory() as db:
            user = await db.scalar(select(User).where(User.email == email))
            assert user is not None
            user.role = "admin"
            await db.commit()
            user_id = user.id

        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://api") as admin:
            await _login(admin, email)
            missing_csrf = await admin.post(
                "/api/v1/admin/source-watches/999/pause",
                headers={"Idempotency-Key": str(uuid.uuid4())},
            )
            assert missing_csrf.status_code == 403
            invalid_key = await admin.post(
                "/api/v1/admin/source-watches/999/pause",
                headers={"x-csrf-token": await _csrf(admin), "Idempotency-Key": "bad"},
            )
            assert invalid_key.status_code == 400
            key = str(uuid.uuid4())
            missing = await admin.post(
                "/api/v1/admin/source-watches/999/pause",
                headers={"x-csrf-token": await _csrf(admin), "Idempotency-Key": key},
            )
            assert missing.status_code == 404
            assert missing.headers["x-audit-event-id"].isdigit()
            mismatch = await admin.post(
                "/api/v1/admin/source-watches/999/resume",
                headers={"x-csrf-token": await _csrf(admin), "Idempotency-Key": key},
            )
            assert mismatch.status_code == 409

        async with session_factory() as db:
            failed_login = await db.scalar(
                select(AuditLog).where(
                    AuditLog.event_type == "auth.login",
                    AuditLog.outcome == "failure",
                )
            )
            assert failed_login is not None
            assert failed_login.actor_user_id is None
            assert failed_login.ip_hash is not None and len(failed_login.ip_hash) == 64
            assert email not in str(failed_login.safe_details)
            assert await db.scalar(select(func.count()).select_from(AdminCommand)) == 1
            actor_audit_count = int(
                await db.scalar(
                    select(func.count())
                    .select_from(AuditLog)
                    .where(AuditLog.actor_user_id == user_id)
                )
                or 0
            )
            assert actor_audit_count >= 4
        await engine.dispose()


async def test_pause_resume_state_matrix_preserves_user_intent_and_checkpoint() -> None:
    settings = Settings()
    await _reset(settings)
    app = create_app(settings)
    admin_email = "phase04b-state-admin@example.com"
    user_email = "phase04b-state-user@example.com"
    async with app.router.lifespan_context(app):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://api") as client:
            await _register(client, admin_email)
            await _register(client, user_email)
        _, _, watch_id, _ = await _seed_product_state(
            settings, admin_email=admin_email, user_email=user_email
        )
        engine = create_database_engine(settings.database_url)
        session_factory = create_session_factory(engine)
        async with session_factory() as db:
            checkpoint = await db.get(SourceCheckpoint, watch_id)
            assert checkpoint is not None
            original_high_water = checkpoint.high_water_updated_at

        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://api") as admin:
            await _login(admin, admin_email)
            already_active = await admin.post(
                f"/api/v1/admin/source-watches/{watch_id}/resume",
                headers={
                    "x-csrf-token": await _csrf(admin),
                    "Idempotency-Key": str(uuid.uuid4()),
                },
            )
            assert already_active.status_code == 200
            assert already_active.json()["status"] == "already_active"

            async with session_factory() as db:
                watch = await db.get(SourceWatch, watch_id)
                assert watch is not None
                watch.paused_at = utc_now()
                watch.resume_at = utc_now() + timedelta(minutes=15)
                watch.pause_reason_code = "watch_error_threshold"
                await db.commit()
            automatic_to_manual = await admin.post(
                f"/api/v1/admin/source-watches/{watch_id}/pause",
                headers={
                    "x-csrf-token": await _csrf(admin),
                    "Idempotency-Key": str(uuid.uuid4()),
                },
            )
            assert automatic_to_manual.status_code == 200
            assert automatic_to_manual.json()["status"] == "paused"
            already_manual = await admin.post(
                f"/api/v1/admin/source-watches/{watch_id}/pause",
                headers={
                    "x-csrf-token": await _csrf(admin),
                    "Idempotency-Key": str(uuid.uuid4()),
                },
            )
            assert already_manual.status_code == 200
            assert already_manual.json()["status"] == "already_paused"

            async with session_factory() as db:
                watch = await db.get(SourceWatch, watch_id)
                assert watch is not None
                assert watch.pause_reason_code == "admin_manual"
                assert watch.resume_at is None
                watch.enabled = False
                await db.commit()
            disabled_resume = await admin.post(
                f"/api/v1/admin/source-watches/{watch_id}/resume",
                headers={
                    "x-csrf-token": await _csrf(admin),
                    "Idempotency-Key": str(uuid.uuid4()),
                },
            )
            assert disabled_resume.status_code == 200
            assert disabled_resume.json()["status"] == "resumed"
            disabled_pause = await admin.post(
                f"/api/v1/admin/source-watches/{watch_id}/pause",
                headers={
                    "x-csrf-token": await _csrf(admin),
                    "Idempotency-Key": str(uuid.uuid4()),
                },
            )
            assert disabled_pause.status_code == 200
            assert disabled_pause.json()["status"] == "paused"

        async with session_factory() as db:
            watch = await db.get(SourceWatch, watch_id)
            checkpoint = await db.get(SourceCheckpoint, watch_id)
            assert watch is not None and watch.enabled is False
            assert watch.pause_reason_code == "admin_manual"
            assert checkpoint is not None
            assert checkpoint.high_water_updated_at == original_high_water
        await engine.dispose()


async def test_recovery_blockers_stale_reset_and_terminal_failure() -> None:
    settings = Settings()
    await _reset(settings)
    app = create_app(settings)
    admin_email = "phase04b-blocker-admin@example.com"
    user_email = "phase04b-blocker-user@example.com"
    async with app.router.lifespan_context(app):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://api") as client:
            await _register(client, admin_email)
            await _register(client, user_email)
        admin_id, _, watch_id, _ = await _seed_product_state(
            settings, admin_email=admin_email, user_email=user_email
        )
        engine = create_database_engine(settings.database_url)
        session_factory = create_session_factory(engine)
        async with session_factory() as db:
            seeded_failure = SourceRunFailure(
                source_watch_id=watch_id,
                source_platform="crossref",
                error_code="crossref_retryable",
                status="recovery_requested",
                retryable=True,
                attempt_count=5,
                first_failed_at=utc_now(),
                last_failed_at=utc_now(),
            )
            db.add(seeded_failure)
            await db.flush()
            audit = AuditLog(
                event_type="admin.source_failure.retry",
                actor_user_id=admin_id,
                actor_role="admin",
                target_type="source_run_failure",
                target_id=str(seeded_failure.id),
                outcome="accepted",
                idempotency_key=uuid.uuid4(),
                safe_details={
                    "result_status": "retry_accepted",
                    "source": "crossref",
                    "failure_kind": "source_run",
                    "recovery_status": "pending",
                },
            )
            db.add(audit)
            await db.flush()
            command = AdminCommand(
                actor_user_id=admin_id,
                command_type="source_failure.retry",
                target_type="source_run_failure",
                target_id=str(seeded_failure.id),
                idempotency_key=audit.idempotency_key,
                request_fingerprint="0" * 64,
                result_status="retry_accepted",
                http_status=202,
                audit_log_id=audit.id,
            )
            db.add(command)
            await db.flush()
            seeded_recovery = RecoveryRequest(
                source_run_failure_id=seeded_failure.id,
                source_watch_id=watch_id,
                requested_by=admin_id,
                admin_command_id=command.id,
                status="dispatched",
                dispatch_attempt_count=1,
                last_task_id=str(uuid.uuid4()),
                last_dispatched_at=utc_now() - timedelta(minutes=20),
            )
            db.add(seeded_recovery)
            await db.commit()
            failure_id = seeded_failure.id
            recovery_id = seeded_recovery.id

        from app.repositories.source_failures import (
            record_terminal_source_failure,
            reset_stale_recovery_requests,
        )

        async with session_factory() as db:
            reset_count = await reset_stale_recovery_requests(db, stale_after_seconds=600)
            await db.commit()
            assert reset_count == 1
            reset_recovery = await db.get(RecoveryRequest, recovery_id)
            checkpoint = await db.get(SourceCheckpoint, watch_id)
            assert reset_recovery is not None and reset_recovery.status == "pending"
            assert reset_recovery.blocked_reason == "claim_lease"
            assert checkpoint is not None and checkpoint.pending_window_end is None

        redis = Redis.from_url(settings.redis_url, decode_responses=True)
        try:
            await redis.set("source-policy:circuit:crossref", "open", ex=60)
            async with session_factory() as db:
                watch = await db.get(SourceWatch, watch_id)
                assert watch is not None
                watch.enabled = True
                watch.paused_at = None
                watch.resume_at = None
                watch.pause_reason_code = None
                watch.next_run_at = utc_now() - timedelta(seconds=1)
                await db.commit()
                claims = await claim_due_source_dispatches(db)
                assert any(claim.recovery_request_id == recovery_id for claim in claims)
            circuit_result = await source_tasks._poll_source(watch_id, recovery_id)
            assert circuit_result["status"] == "paused"

            async with session_factory() as db:
                circuit_recovery = await db.get(RecoveryRequest, recovery_id)
                watch = await db.get(SourceWatch, watch_id)
                assert circuit_recovery is not None and circuit_recovery.status == "pending"
                assert circuit_recovery.blocked_reason == "source_circuit"
                assert watch is not None and watch.pause_reason_code == "source_global_circuit"
                watch.paused_at = utc_now()
                watch.resume_at = None
                watch.pause_reason_code = "admin_manual"
                circuit_recovery.blocked_reason = "manual_pause"
                await db.commit()
            await redis.delete("source-policy:circuit:crossref")
            manual_result = await source_tasks._poll_source(watch_id, recovery_id)
            assert manual_result == {"status": "inactive", "watch_id": watch_id}

            async with session_factory() as db:
                manual_recovery = await db.get(RecoveryRequest, recovery_id)
                watch = await db.get(SourceWatch, watch_id)
                assert manual_recovery is not None
                assert manual_recovery.blocked_reason == "manual_pause"
                assert watch is not None
                watch.enabled = False
                watch.paused_at = None
                watch.resume_at = None
                watch.pause_reason_code = None
                manual_recovery.blocked_reason = "watch_disabled"
                await db.commit()
            disabled_result = await source_tasks._poll_source(watch_id, recovery_id)
            assert disabled_result == {"status": "inactive", "watch_id": watch_id}

            async with session_factory() as db:
                terminal_recovery = await db.get(RecoveryRequest, recovery_id)
                assert terminal_recovery is not None
                terminal_recovery.status = "dispatched"
                terminal_recovery.blocked_reason = None
                terminal_recovery.last_task_id = str(uuid.uuid4())
                terminal_recovery.last_dispatched_at = utc_now()
                await db.commit()
                await record_terminal_source_failure(
                    db,
                    watch_id=watch_id,
                    error_code="crossref_retryable",
                    recovery_request_id=recovery_id,
                )
                failed_recovery = await db.get(RecoveryRequest, recovery_id)
                failed_source = await db.get(SourceRunFailure, failure_id)
                assert failed_recovery is not None and failed_recovery.status == "failed"
                assert failed_source is not None and failed_source.status == "open"
        finally:
            await redis.aclose()
            await engine.dispose()


async def test_admin_audit_failure_rolls_back_domain_mutation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = Settings()
    await _reset(settings)
    app = create_app(settings)
    admin_email = "phase04b-command-atomic@example.com"
    user_email = "phase04b-command-reader@example.com"
    async with app.router.lifespan_context(app):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://api") as client:
            await _register(client, admin_email)
            await _register(client, user_email)
        _, _, watch_id, _ = await _seed_product_state(
            settings, admin_email=admin_email, user_email=user_email
        )

        from app.services import admin_commands as command_service

        async def fail_audit(*args: object, **kwargs: object) -> None:
            raise RuntimeError("simulated command audit persistence failure")

        monkeypatch.setattr(command_service, "record_audit_event", fail_audit)
        async with AsyncClient(
            transport=ASGITransport(app=app, raise_app_exceptions=False),
            base_url="http://api",
        ) as admin:
            await _login(admin, admin_email)
            response = await admin.post(
                f"/api/v1/admin/source-watches/{watch_id}/pause",
                headers={
                    "x-csrf-token": await _csrf(admin),
                    "Idempotency-Key": str(uuid.uuid4()),
                },
            )
            assert response.status_code == 500

        engine = create_database_engine(settings.database_url)
        session_factory = create_session_factory(engine)
        async with session_factory() as db:
            watch = await db.get(SourceWatch, watch_id)
            assert watch is not None and watch.paused_at is None
            assert await db.scalar(select(func.count()).select_from(AdminCommand)) == 0
            assert (
                await db.scalar(
                    select(func.count())
                    .select_from(AuditLog)
                    .where(AuditLog.event_type == "admin.source_watch.pause")
                )
                == 0
            )
        await engine.dispose()


async def test_auth_audit_failure_rolls_back_session_and_logout(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = Settings()
    await _reset(settings)
    app = create_app(settings)
    email = "phase04b-atomic@example.com"
    async with app.router.lifespan_context(app):
        async with AsyncClient(
            transport=ASGITransport(app=app, raise_app_exceptions=False),
            base_url="http://api",
        ) as client:
            await _register(client, email)
            await _login(client, email)

            engine = create_database_engine(settings.database_url)
            session_factory = create_session_factory(engine)
            async with session_factory() as db:
                user = await db.scalar(select(User).where(User.email == email))
                assert user is not None
                user_id = user.id
                before_sessions = int(
                    await db.scalar(
                        select(func.count())
                        .select_from(UserSession)
                        .where(UserSession.user_id == user_id, UserSession.revoked_at.is_(None))
                    )
                    or 0
                )
                assert before_sessions == 1

            from app.api.v1 import auth as auth_routes

            async def fail_audit(*args: object, **kwargs: object) -> None:
                raise RuntimeError("simulated audit persistence failure")

            monkeypatch.setattr(auth_routes, "record_audit_event", fail_audit)
            isolated = ASGITransport(app=app, raise_app_exceptions=False)
            async with AsyncClient(transport=isolated, base_url="http://api") as second:
                csrf = (await second.get("/api/v1/auth/csrf")).json()["csrf_token"]
                failed_login = await second.post(
                    "/api/v1/auth/login",
                    json={"email": email, "password": PASSWORD},
                    headers={"x-csrf-token": csrf},
                )
                assert failed_login.status_code == 500

            failed_logout = await client.post(
                "/api/v1/auth/logout",
                headers={"x-csrf-token": await _csrf(client)},
            )
            assert failed_logout.status_code == 500

            async with session_factory() as db:
                active_sessions = int(
                    await db.scalar(
                        select(func.count())
                        .select_from(UserSession)
                        .where(UserSession.user_id == user_id, UserSession.revoked_at.is_(None))
                    )
                    or 0
                )
                assert active_sessions == 1
            await engine.dispose()


async def test_role_change_revokes_existing_sessions(
    capsys: pytest.CaptureFixture[str],
) -> None:
    settings = Settings()
    await _reset(settings)
    app = create_app(settings)
    email = "phase04b-role@example.com"
    async with app.router.lifespan_context(app):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://api") as client:
            await _register(client, email)
            await _login(client, email)

        engine = create_database_engine(settings.database_url)
        session_factory = create_session_factory(engine)
        async with session_factory() as db:
            user = await db.scalar(select(User).where(User.email == email))
            assert user is not None
            user_id = user.id
            session = await db.scalar(
                select(UserSession).where(
                    UserSession.user_id == user_id,
                    UserSession.revoked_at.is_(None),
                )
            )
            assert session is not None
        await engine.dispose()

        from app.cli import admin as admin_cli

        assert await admin_cli._set_role(user_id, "admin") == 0
        first_output = capsys.readouterr()
        combined_output = f"{first_output.out} {first_output.err}".lower()
        assert email not in combined_output
        assert "password" not in combined_output
        assert "postgresql" not in combined_output
        assert "audit_ip_hash_key" not in combined_output
        assert await admin_cli._set_role(user_id, "admin") == 0
        second_output = capsys.readouterr()
        assert email not in f"{second_output.out} {second_output.err}".lower()

        engine = create_database_engine(settings.database_url)
        session_factory = create_session_factory(engine)
        async with session_factory() as db:
            user = await db.get(User, user_id)
            active_sessions = int(
                await db.scalar(
                    select(func.count())
                    .select_from(UserSession)
                    .where(
                        UserSession.user_id == user_id,
                        UserSession.revoked_at.is_(None),
                    )
                )
                or 0
            )
            assert user is not None and user.role == "admin"
            assert active_sessions == 0
            audit = await db.scalar(select(AuditLog).where(AuditLog.event_type == "admin.role.set"))
            assert audit is not None and audit.actor_role == "system"
        await engine.dispose()
