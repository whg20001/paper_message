# Paper Daily Repository Context

Last updated: 2026-07-31
**Scanned**: 2026-07-31T18:20:02+08:00
**Mode**: UPDATE PROCESS reconciliation
**Repository state**: Git repository with a committed, verified Phase 00 baseline
**Current program**: `paper-daily-mvp`
**Current phase**: Phase 01 is the planned RESEARCH candidate; no EXECUTE approval exists

## Routing Table

This file, `process/context/all-context.md`, is the repository context router.

| Need | Read first | Then inspect |
|---|---|---|
| Product scope and compliance | `paper_daily_mvp_architecture.md` | Program/phase plans under `process/features/paper-daily-mvp/active/` |
| Current phase research | `process/features/paper-daily-mvp/active/phase_01_crossref_vertical_slice_PLAN_31-07-26.md` | Phase 00 completed plan and report under the same feature |
| Tests and verification commands | `process/context/tests/all-tests.md` | Package test files and root `package.json` scripts |
| Frontend | This file | `apps/web/`, `packages/api-client/` |
| API/data/tasks | This file | `apps/api/app/`, `apps/api/alembic/`, `apps/api/tests/` |
| Containers/runtime | This file | `infra/docker-compose.yml`, `infra/caddy/Caddyfile`, Dockerfiles |
| API contract changes | `process/context/tests/all-tests.md` | `scripts/export-openapi.py`, `scripts/check-openapi.sh` |

`all-*.md` files are routers. Follow the relevant row to source files before changing operational behavior.

## Context Group Lifecycle

Create a dedicated context group only when a durable topic has at least three focused documents, one document grows beyond roughly 800 lines with separable concerns, or repeated work needs only one slice of broad context. Every group must expose an `all-{group}.md` router and be added to the routing table above. Run the context validators after routing changes.

## Current Features

- `paper-daily-mvp` — active five-stage MVP program; Phase 00 is archived and Phase 01 is the next research candidate.

## Harness Applicability

This application repository does not vendor local `AGENTS.md`, `CLAUDE.md`, `.agents/`, `.claude/`, or `.codex/` harness surfaces. `validate-all-context.mjs --strict` is the applicable project-context gate. Full harness discovery, skill-catalog, and Claude/Codex parity validators apply only if those surfaces are added locally; their absence is not an application failure.

## 1. Product and PRD Context

Paper Daily is a personalized research-paper daily feed. MVP aggregates public bibliographic metadata only. It must not collect or display abstracts, full text, figures, tables, PDFs, institutional credentials, authentication cookies, or paywalled content.

Selected product stack and source roadmap:

- Frontend: Next.js + TypeScript.
- Backend: FastAPI + PostgreSQL + Redis + Celery.
- Sources: Crossref, OpenAlex, then arXiv.
- Deployment: single-host Docker Compose behind Caddy.
- Current implementation is foundation-only; no source adapters, auth endpoints, subscriptions, paper records, or feeds exist yet.

## Technology Stack

| Layer | Technology |
|---|---|
| JavaScript runtime/package manager | Node 24.18.1, pnpm 11.18.0 |
| Web | Next.js 16.2.12, React 19.2.8, Tailwind CSS 4.3.3 |
| Web tests | Vitest 4.1.10, Testing Library, Playwright 1.62.1 |
| Python | Python 3.12, uv with `apps/api/uv.lock` |
| API | FastAPI 0.141.1, Pydantic Settings 2.14.2, Uvicorn 0.52.0 |
| Data | PostgreSQL 16, SQLAlchemy 2.0.51, Psycopg 3.3.4, Alembic 1.18.5 |
| Queue/cache | Redis 7.4, Celery 5.6.3, redis-py 6.4.0 |
| Proxy | Caddy 2 |
| Contract | FastAPI OpenAPI -> openapi-typescript -> openapi-fetch |

Do not upgrade redis-py beyond the `<6.5` constraint required by Celery/Kombu without compatibility research.

## Repository Structure

```text
apps/web/                 Next.js UI, unit tests, browser E2E, Web Dockerfile
apps/api/                 FastAPI, models, migrations, tasks, tests, API Dockerfile
packages/api-client/      Generated OpenAPI schema and typed client factory
infra/                    Compose definitions and Caddy config
scripts/                  OpenAPI export/drift scripts
process/context/          Durable repository and testing knowledge
process/features/         Program plans, reports, references and archives
```

The root is a pnpm workspace. Python remains an independent uv project under `apps/api/` and is invoked from root scripts.

## 4. Package Manager and Scripts

Use pnpm, not npm, for repository dependencies. Activate the pinned Node version first:

```bash
source "$HOME/.nvm/nvm.sh"
nvm use
pnpm install --frozen-lockfile
```

Root scripts:

- `pnpm lint`: ESLint plus Ruff lint/format check.
- `pnpm typecheck`: TypeScript plus strict Mypy.
- `pnpm test`: workspace JavaScript tests.
- `pnpm api:test`: Python unit tests excluding integration.
- `pnpm api:test:integration`: Pytest in the API development image.
- `pnpm openapi:generate` / `pnpm openapi:check`: generated contract lifecycle.
- `pnpm build`: production Web build.
- `pnpm compose:up`, `compose:ps`, `compose:down`: isolated runtime.
- `pnpm test:e2e --grep @foundation`: foundation browser path.

## 5. TypeScript and Module Resolution

- Shared strict defaults live in `tsconfig.base.json`.
- `noUncheckedIndexedAccess` and `exactOptionalPropertyTypes` are enabled.
- Web alias `@/*` maps to `apps/web/src/*`.
- `@paper-daily/api-client` is a workspace package transpiled by Next.js.
- TypeScript is deliberately pinned to 5.9.3 because openapi-typescript 7 declares TypeScript 5 compatibility.
- Next.js uses App Router and standalone output for its runtime image.

## 6. API and Backend

Application factory: `apps/api/app/main.py`.

Current public routes:

- `GET /health/live`: process-only liveness.
- `GET /health/ready`: database and Redis readiness with safe component status.
- `GET /api/v1/system/info`: non-sensitive name, version and environment.
- Development OpenAPI: `/api/openapi.json`; docs: `/api/docs`.

Cross-cutting behavior:

- Required settings are declared in `app/core/config.py`.
- `python -m app.validate_config` reports missing variable names without values.
- Request IDs are accepted only when ASCII/length-safe; otherwise generated.
- Exception responses use a stable error envelope and request ID.
- Logs are JSON formatted and redact common secret forms and URL passwords.
- CORS origins and trusted hosts are explicit configuration arrays.

## 7. Database and Data Layer

- SQLAlchemy uses async engines with `postgresql+psycopg://`.
- `Base.metadata` defines deterministic constraint/index naming.
- Session factories use `expire_on_commit=False`.
- Alembic async environment reads the validated database URL.
- Revision `20260731_0001` creates `users` and `user_sessions`.
- User IDs/session IDs are PostgreSQL UUIDs; session token material is represented only by a hash column.
- Phase 00 does not expose auth behavior; Phase 01 owns password/session logic and endpoints.

## 8. Auth, Payments, and Integrations

- No authentication endpoints or UI exist yet.
- No billing/payment integration exists in MVP.
- No Crossref/OpenAlex/arXiv network adapters exist yet.
- Phase 01 will implement email/password auth, Argon2id, revocable sessions, CSRF and Crossref.
- Never infer ownership authorization from the Phase 00 schema alone.

## 9. UI and Styling

- Web App Router source is under `apps/web/src/app/`.
- The only page is a Chinese foundation status page.
- `SystemStatus` calls generated API paths for system info and readiness, with loading/error/retry states.
- Styling is local CSS plus Tailwind import; no external font fetch occurs at build/runtime.
- Responsive layout collapses status cards to one column below 640px.
- No subscription/feed design exists yet; use `vc-frontend-design` when those product surfaces enter execution.

## 10. Environment Variables

Documented names are in `.env.example`:

- App: `APP_NAME`, `APP_VERSION`, `ENVIRONMENT`, `LOG_LEVEL`.
- PostgreSQL: `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `DATABASE_URL`.
- Redis/Celery: `REDIS_URL`, `CELERY_BROKER_URL`, `CELERY_RESULT_BACKEND`.
- HTTP/runtime: `ALLOWED_ORIGINS`, `TRUSTED_HOSTS`, `DEPENDENCY_TIMEOUT_SECONDS`, `API_INTERNAL_URL`, `PROXY_PORT`.

`.env` is ignored, mode 0600 locally, and must never be read into reports or committed. Base Compose publishes only Caddy on `127.0.0.1:8080`.

## 11. Linting, Formatting, and Quality

Read `process/context/tests/all-tests.md` for exact runner commands.

- ESLint applies Next.js core web vitals and TypeScript rules.
- Ruff checks imports, correctness, async and basic security rules; Ruff format is authoritative for Python.
- Mypy runs strict over `app` and `tests`.
- OpenAPI JSON and generated TypeScript declarations are committed artifacts; drift is a failure.
- External API tests in future phases must default to fixtures/mocks; live smoke requires explicit opt-in.

## 12. Conventions and Rules

- Keep TypeScript/Python modules focused and roughly below 200 lines when practical.
- Prefer explicit result/error handling and deterministic contracts.
- Do not create microservices for source adapters; they share the modular monolith and Celery worker.
- Database schema changes require Alembic migrations plus upgrade/downgrade/data checks.
- New API response types originate in FastAPI and are generated for Web.
- One phase plan is the execute anchor; do not widen into later source/feature phases.

## 13. Security Posture

- PostgreSQL and Redis have no host-published ports in base Compose.
- Runtime application containers use UID/GID 10001.
- Base images use recorded multi-architecture digests.
- Caddy sends `nosniff`, `DENY` frame and strict referrer headers.
- Configuration validation, request IDs, safe errors and log redaction are foundation controls.
- `.env`, test traces, caches, virtual environments and build output are ignored.
- Authentication, CSRF and user ownership are not complete until Phase 01.

## 14. Monitoring and Operations

Compose project name is `paper-daily-mvp`; no fixed container names are used. Services:

- `postgres`, `redis`, `api`, `worker`, `beat`, `web`, `reverse-proxy`.
- Redis DB `/0`: Celery broker; `/1`: result backend; `/2`: app readiness/future cache.
- API startup validates config, applies migrations, then starts Uvicorn.
- Worker registers `system.ping`; beat is intentionally idle in Phase 00.
- Liveness does not depend on downstream services; readiness does.
- Phase 04 owns TLS/domain, backups, production read-only filesystems, metrics and operational admin.

## 15. References and Key Files

- `paper_daily_mvp_architecture.md`
- `package.json`, `pnpm-workspace.yaml`, `pnpm-lock.yaml`
- `apps/api/pyproject.toml`, `apps/api/uv.lock`
- `apps/api/app/main.py`, `apps/api/app/core/`, `apps/api/app/api/health.py`
- `apps/api/alembic/versions/20260731_0001_foundation.py`
- `apps/web/src/app/page.tsx`, `apps/web/src/components/system-status.tsx`
- `packages/api-client/openapi/openapi.json`, `packages/api-client/src/schema.d.ts`
- `infra/docker-compose.yml`, `infra/docker-compose.dev.yml`, `infra/caddy/Caddyfile`
- `process/context/tests/all-tests.md`
- `process/features/paper-daily-mvp/active/paper_daily_mvp_PROGRAM_PLAN_31-07-26.md`
- `process/features/paper-daily-mvp/completed/completed_phase_00_foundation_PLAN_31-07-26.md`
- `process/features/paper-daily-mvp/active/phase_01_crossref_vertical_slice_PLAN_31-07-26.md`
- `process/features/paper-daily-mvp/reports/phase-00-foundation_REPORT_31-07-26.md`

## 16. Open Questions

- CI provider and remote Git hosting are not selected.
- Production domain, TLS contact, deployment host and backup destination are not selected.
- Phase 01 must obtain a Crossref contact email and confirm auth/session details before execution.
- Phase 00 clean-run evidence, user confirmation, execution commit, and UPDATE PROCESS archival completed on 2026-07-31.
- Phase 01 must obtain a fresh RESEARCH decision before any authentication or Crossref implementation begins.
