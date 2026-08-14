# Production Operations

## Service Inventory

The independent production stack contains PostgreSQL, Redis, one-shot migration, API, Worker, optional Beat, Web and Caddy. Beat is isolated behind the `scheduler` profile.

Only Caddy may publish host ports. PostgreSQL, Redis, API and Web remain on Compose networks.

## Status

```bash
docker compose --env-file .env.production -p paper_daily_server \
  -f infra/docker-compose.prod.yml --profile scheduler ps
```

Require migration `20260801_0007`, healthy PostgreSQL/Redis/API/Worker/Web, running Caddy and the expected Beat state.

## Health and Metrics

- `/health/live` checks the API process.
- `/health/ready` requires PostgreSQL and Redis.
- public `/metrics` returns 404.
- internal API `/metrics` exposes the low-cardinality Prometheus contract.
- production API docs return 404.

A dependency incident should produce bounded readiness degradation to 503 and recovery to 200 after the dependency returns.

## Logs

Uvicorn access logs and Caddy access logs are disabled. Production Uvicorn runs at warning level so its local startup URL is not retained. Caddy strips incoming `Referer` before proxying.

Collect only bounded logs:

```bash
docker compose --env-file .env.production -p paper_daily_server \
  -f infra/docker-compose.prod.yml logs --since 15m api worker beat reverse-proxy
```

Do not paste database URLs, Secret values or paths, emails, cookies, authorization headers, CSRF values, tokens, external request URLs, query strings or user-authored correction text into reports. Run count-only compliance scanning before retaining evidence.

## Worker and Scheduler

Stopping Beat prevents new scheduled dispatch but does not stop queued tasks. Stop Worker as well before claiming a zero-source-request observation window.

Production Celery visibility timeout is 3600 seconds. The 10-second value in `.env.phase04d-staging` is acceptance-only and must never be copied to server mode.

`ARXIV_LIVE_ENABLED=false` is mandatory. Continuous arXiv ingestion is not authorized by this launch plan. Crossref/OpenAlex polling remains governed by enabled Watches and existing source circuits.

## Migration

`migrate` is the only migration writer:

```bash
docker compose --env-file .env.production -p paper_daily_server \
  -f infra/docker-compose.prod.yml run --rm --no-deps migrate
```

Repeated `upgrade head` must remain idempotent and end at `20260801_0007`. Do not run downgrade against a non-disposable server database.

## Security and Compliance

```bash
pnpm security:scan
./scripts/compliance-scan.sh --mode current --env-file .env --project paper-daily-mvp
```

The current-mode compliance form is for the local development runtime. Server evidence should use a separately approved server-mode scanner extension; do not point acceptance or failure scripts at a server project.

All dependency/image Critical and High counts must remain zero. There is no approved ignore, waiver, VEX or severity-downgrade path.

## Failure Rehearsal Boundary

`scripts/failure-injection.sh` accepts only the canonical disposable Phase 04D project:

```text
paper_daily_phase04d_acceptance
```

It must never be used against `paper-daily-mvp`, `paper_daily_server`, `paper_daily` or `paper_daily_test`. It sends SIGKILL only after exact project-label validation, uses the existing `subscription.match` task and advisory lock, and restores services through traps.

Do not improvise equivalent kill/restart commands on a real server. A production incident is handled using `docs/incident-response.md`, not the acceptance harness.

## Stop Conditions

Stop and investigate if:

- migration exits non-zero;
- Secret/config validation fails;
- public `/metrics` becomes reachable;
- an application service publishes a host port;
- request-body overflow reaches a domain mutation;
- arXiv live becomes true;
- logs/evidence contain Secret or prohibited data;
- dependency/image Critical or High count is non-zero;
- Caddy build-info or exact module inventory differs;
- cleanup/project commands could match another Compose project;
- PostgreSQL/Redis recovery loses data or readiness does not recover.

## Data Protection Disclosure

Paper Daily currently provides no backup, restore, retention, encryption, disaster-recovery, RPO or RTO capability. PostgreSQL volume loss can permanently destroy accounts, subscriptions, audit records and collected metadata. Do not describe this deployment as disaster-recovery ready.
