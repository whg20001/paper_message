# Paper Daily

面向科研人员的个性化论文日报平台。MVP 只聚合公开书目元数据，不采集或展示摘要、正文、图表及 PDF。

Phase 00–04D 和 scoped Paper Daily MVP Program 已完成、验证并归档。供应链、独立 HTTPS acceptance、完整 Chromium、无障碍/键盘、fixture-only 来源故障、worker SIGKILL 同任务重投、Redis/PostgreSQL `503→200`、migration replay、合规和用户批准全部通过。最终 Runtime Option A 使用不可变 `B0`、Celery parent/children、checkpoint/row timestamps 与 `O0→O1` bounded observation 关闭独立 scheduler drift，未 rebaseline 或修改 current runtime。arXiv 持续 live 默认关闭，且当前仍无 backup/restore/retention/encryption/RPO/RTO 能力。

## Stack

- Next.js 16 + React 19 + TypeScript 5
- FastAPI + SQLAlchemy 2 + Alembic + Psycopg 3
- PostgreSQL 16
- Redis 7.4 + Celery 5.6
- pnpm workspace + Python `uv`
- Docker Compose + Caddy
- Vitest、Pytest、Playwright

## Prerequisites

- Node.js `24.18.1` (`.nvmrc`)
- pnpm `11.18.0`
- Python `3.12`
- uv `0.11.28` or compatible locked resolver
- Docker Engine and Docker Compose

```bash
source "$HOME/.nvm/nvm.sh"
nvm use
pnpm --version
python3 --version
uv --version
docker compose version
```

## First Run

```bash
cp .env.example .env
# Replace POSTGRES_PASSWORD and the matching password inside DATABASE_URL.
# Before live Crossref use, set CROSSREF_CONTACT_EMAIL to a real monitored address.
# Before live OpenAlex use, set OPENALEX_API_KEY locally.
# Keep ARXIV_LIVE_ENABLED=false unless a separately approved bounded gate or future plan authorizes live access.
# Example-domain contacts and fixture keys must never be used for live calls.
chmod 600 .env

pnpm install --frozen-lockfile
uv sync --project apps/api --all-groups --frozen
pnpm openapi:check
pnpm compose:up
```

Open <http://127.0.0.1:8080>. Only Caddy binds a host port. PostgreSQL, Redis, API, Web, worker and beat remain on the isolated Compose network.

Check runtime state:

```bash
pnpm compose:ps
curl http://127.0.0.1:8080/health/live
curl http://127.0.0.1:8080/health/ready
curl http://127.0.0.1:8080/api/v1/system/info
# Host /metrics intentionally remains 404. Inspect internal metrics only from the API network:
docker compose --env-file .env -f infra/docker-compose.yml exec -T api \
  python -c 'import urllib.request; print(urllib.request.urlopen("http://127.0.0.1:8000/metrics").status)'
```

Stop without deleting data:

```bash
pnpm compose:down
```

To remove local database and Redis volumes deliberately:

```bash
docker compose --env-file .env -f infra/docker-compose.yml down --volumes
```

## Development

The base Compose file exposes only `127.0.0.1:8080`. If host debugging is needed, add the development override:

```bash
docker compose --env-file .env \
  -f infra/docker-compose.yml \
  -f infra/docker-compose.dev.yml up -d --build
```

Optional host ports are `3000`, `8000`, `15432`, and `16379`; they intentionally avoid the existing `5432/6379/80/443` services on this workstation.

## Quality Gates

```bash
pnpm install --frozen-lockfile
pnpm lint
pnpm typecheck
pnpm test
pnpm api:test
pnpm openapi:check
pnpm build
pnpm api:test:integration   # guarded paper_daily_test + Redis 3/4/5
pnpm security:scan         # pinned Trivy/DB + dependency Critical/High-zero gate
pnpm compliance:scan       # count-only DB/OpenAPI/Redis/log/secret/dependency checks
pnpm production:config:check
pnpm production:smoke
pnpm production:failure-injection  # canonical disposable acceptance project only
pnpm test:a11y
pnpm test:e2e --grep @crossref
pnpm test:e2e --grep @matching
pnpm test:e2e --grep @feeds
pnpm test:e2e --grep @arxiv
pnpm test:e2e --grep @foundation
pnpm test:e2e --grep @phase04b
pnpm test:e2e --grep @phase04d
```

See `process/context/tests/all-tests.md` for runner mapping, migration checks, failure injection and debugging.

## API Contract

FastAPI OpenAPI is the source of truth. Generated artifacts:

- `packages/api-client/openapi/openapi.json`
- `packages/api-client/src/schema.d.ts`

After changing routes or schemas:

```bash
pnpm openapi:generate
pnpm openapi:check
```

Do not duplicate backend response DTOs manually in the Web app.

## Migrations

```bash
docker compose --env-file .env -f infra/docker-compose.yml exec api alembic current
docker compose --env-file .env -f infra/docker-compose.yml exec api alembic upgrade head
```

Downgrades are local/testing operations only. Never run destructive migration commands against shared state without an approved plan and backup.

## Celery

Control-plane ping:

```bash
docker compose --env-file .env -f infra/docker-compose.yml exec worker \
  celery -A app.tasks.celery_app:celery_app inspect ping
```

Tasks include `system.ping`, `source.dispatch_due`, `source.poll`, `source.recover_stale`, `paper.match`, `paper.relate`, `subscription.match`, `feed.materialize_due`, and `feed.materialize`. Source/feed tasks use late acknowledgement and idempotent database paths. Due source claims use a bounded lease；durable Recovery Requests attach only scalar internal IDs and continue through advisory lock、manual/automatic pause and per-source circuit checks. Runtime Redis databases are broker `/0`, result backend `/1`, application/session/rate/preview/source-circuit/metrics state `/2`; API integration tests use isolated `/3`, `/4`, `/5`.

## Security and Compliance Defaults

- `.env` is ignored and must never be committed.
- Required configuration is validated before service startup.
- API logs are JSON-formatted, redact common secret patterns and carry allowlisted request/task/correlation IDs; container Uvicorn raw access logs are disabled.
- Database and Redis are not published to the host by the base Compose file.
- The application boundary forbids abstracts, full text, PDF data and authentication material.
- Crossref/OpenAlex/arXiv requests use explicit projections plus nested sanitizers; public links are generated only from normalized DOI, validated OpenAlex IDs or validated versionless arXiv IDs.
- arXiv OAI uses exact `/oai`, catalog-derived SetSpecs, fixed windows, task-local resumption tokens, one global connection and at least three-second pacing; continuous live remains fail closed.
- Local HTTP explicitly uses `SESSION_COOKIE_SECURE=false`; production refuses that value and requires HTTPS cookie configuration.
- Internal `/metrics` uses low-cardinality route/source/outcome/state labels; base Caddy does not expose it.
- Automatic source recovery never advances/erases checkpoint high-water or pending windows.
- Admin mutations require authenticated admin、CSRF and UUID `Idempotency-Key`; non-admin access returns stable 404 and command/audit/domain changes are atomic.
- Audit details are fixed allowlists；failed login stores no email/raw IP，and IP uses HMAC-SHA256 with required local `AUDIT_IP_HASH_KEY`.
- Correction resolution changes request state only；user text renders as inert escaped text and never edits bibliographic truth.
- Container images and application dependencies are lockfile/digest pinned；release evidence requires 0 Critical / 0 High with no waiver/ignore/VEX path.
- Production Web contains no npm/npx/Corepack/pnpm/Yarn；PostgreSQL 16 uses a flattened `su-exec` runtime；Caddy 2.11.4 uses the pinned unchanged-entrypoint wrapper module and exact 134-line standard-module inventory.
- Production uses file-backed Secrets, only Caddy publishes ports, request bodies are capped at 65536 bytes, incoming Referer is stripped, and Uvicorn access/startup URL logging is suppressed.
- Current deployment has no backup, restore, retention, encryption, disaster-recovery, RPO or RTO capability.

## Plans and Context

- Architecture: `paper_daily_mvp_architecture.md`
- Completed Program: `process/features/paper-daily-mvp/completed/completed_paper_daily_mvp_PROGRAM_PLAN_31-07-26.md`
- Completed Phase 00: `process/features/paper-daily-mvp/completed/completed_phase_00_foundation_PLAN_31-07-26.md`
- Completed Phase 01: `process/features/paper-daily-mvp/completed/completed_phase_01_crossref_vertical_slice_PLAN_31-07-26.md`
- Completed Phase 02: `process/features/paper-daily-mvp/completed/completed_phase_02_openalex_matching_feeds_PLAN_31-07-26.md`
- Completed Phase 03: `process/features/paper-daily-mvp/completed/completed_phase_03_arxiv_preprints_PLAN_31-07-26.md`
- Completed Phase 04A: `process/features/paper-daily-mvp/completed/completed_phase_04a_resilience_observability_PLAN_11-08-26.md`
- Completed Phase 04B: `process/features/paper-daily-mvp/completed/completed_phase_04b_admin_audit_compliance_PLAN_11-08-26.md`
- Completed Phase 04C: `process/features/paper-daily-mvp/completed/completed_phase_04c_production_deployment_backup_PLAN_11-08-26.md`
- Completed Phase 04 umbrella: `process/features/paper-daily-mvp/completed/completed_phase_04_production_readiness_PLAN_31-07-26.md`
- Completed Phase 04D: `process/features/paper-daily-mvp/completed/completed_phase_04d_launch_validation_PLAN_11-08-26.md`
- Final Phase 04 report: `process/features/paper-daily-mvp/reports/phase-04-production_REPORT_31-07-26.md`
- Feature status/backlog routing: `process/features/paper-daily-mvp/README.md`
- Approach A decision record: `PHASE_01_APPROACH_A_DECISIONS.md`
- Context router: `process/context/all-context.md`
