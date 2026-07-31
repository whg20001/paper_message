# Paper Daily

面向科研人员的个性化论文日报平台。MVP 只聚合公开书目元数据，不采集或展示摘要、正文、图表及 PDF。

当前已验证实现范围为 **Phase 01：Crossref 核心垂直链路**：数据库会话认证、CSRF、按 ISSN 订阅、共享监控项、可重放 Crossref 增量轮询和当前期刊记录页面。下一候选为 Phase 02 RESEARCH；OpenAlex、匹配评分、物化日报与 arXiv 尚未实现。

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
# Example-domain addresses are accepted by fixtures only and rejected for live calls.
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
pnpm api:test:integration
pnpm test:e2e --grep @crossref
pnpm test:e2e --grep @foundation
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

Tasks are named `system.ping`, `source.dispatch_due`, and `source.poll`. `source.poll` carries only a watch ID, uses late acknowledgement and replays a fixed update-time window after failures. Redis databases are separated: broker `/0`, result backend `/1`, application pre-session/rate/pacing state `/2`.

## Security and Compliance Defaults

- `.env` is ignored and must never be committed.
- Required configuration is validated before service startup.
- API logs are JSON-formatted and redact common secret patterns.
- Database and Redis are not published to the host by the base Compose file.
- The application boundary forbids abstracts, full text, PDF data and authentication material.
- Crossref work requests use an explicit field projection plus recursive sanitizer; public links are generated from normalized DOI values.
- Local HTTP explicitly uses `SESSION_COOKIE_SECURE=false`; production refuses that value and requires HTTPS cookie configuration.
- Container images and application dependencies are lockfile/digest pinned.

## Plans and Context

- Architecture: `paper_daily_mvp_architecture.md`
- Program plan: `process/features/paper-daily-mvp/active/paper_daily_mvp_PROGRAM_PLAN_31-07-26.md`
- Completed Phase 00: `process/features/paper-daily-mvp/completed/completed_phase_00_foundation_PLAN_31-07-26.md`
- Completed Phase 01: `process/features/paper-daily-mvp/completed/completed_phase_01_crossref_vertical_slice_PLAN_31-07-26.md`
- Next research plan: `process/features/paper-daily-mvp/active/phase_02_openalex_matching_feeds_PLAN_31-07-26.md`
- Approach A decision record: `PHASE_01_APPROACH_A_DECISIONS.md`
- Context router: `process/context/all-context.md`
