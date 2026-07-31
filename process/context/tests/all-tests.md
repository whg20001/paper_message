# Testing Context

## Scope

Authoritative runner and command map for the Paper Daily monorepo. Read this file before changing tests, CI, Docker health checks, migrations, or generated API contracts.

## Prerequisites

```bash
source "$HOME/.nvm/nvm.sh"
nvm use
cp .env.example .env   # first run only; replace the local password placeholder
pnpm install --frozen-lockfile
uv sync --project apps/api --all-groups --frozen
```

Never commit `.env`. All Docker tests use the isolated Compose project `paper-daily-mvp`.

## Runner Map

| Surface | Runner | Locations |
|---|---|---|
| Web unit/component | Vitest + Testing Library + jsdom | `apps/web/tests/unit/` |
| Browser E2E | Playwright Chromium | `apps/web/tests/e2e/` |
| API unit | Pytest | `apps/api/tests/unit/` |
| API integration | Pytest inside API development image | `apps/api/tests/integration/` |
| Python lint/format | Ruff | `apps/api/` |
| Python types | Mypy strict | `apps/api/app/`, `apps/api/tests/` |
| TypeScript lint | ESLint | `apps/web/` |
| TypeScript types | `tsc --noEmit` | `apps/web/`, `packages/api-client/` |
| Contract drift | FastAPI OpenAPI + openapi-typescript + diff | `scripts/check-openapi.sh` |

## Quick Commands

```bash
pnpm lint
pnpm typecheck
pnpm test
pnpm api:test
pnpm openapi:check
pnpm build
```

All six must pass before container/E2E validation.

## Container Integration

```bash
pnpm compose:up
pnpm api:test:integration
pnpm test:e2e --grep @foundation
pnpm compose:ps
```

Foundation E2E expects `http://127.0.0.1:8080`. Install the matching browser once with:

```bash
pnpm --filter @paper-daily/web exec playwright install chromium
```

## Migration Verification

Run only against the local `paper-daily-mvp` database:

```bash
docker compose --env-file .env -f infra/docker-compose.yml exec api alembic current
docker compose --env-file .env -f infra/docker-compose.yml exec api alembic downgrade base
docker compose --env-file .env -f infra/docker-compose.yml exec api alembic upgrade head
```

Never run downgrade commands against shared or production databases. After the round trip, verify `/health/ready` and the `users`, `user_sessions`, and `alembic_version` tables.

## Error-Path Checks

- Stop only `paper-daily-mvp-postgres-1`: liveness stays 200; readiness becomes 503 with database unavailable.
- Stop only `paper-daily-mvp-redis-1`: liveness stays 200; readiness becomes 503 with Redis unavailable.
- Restore each dependency and require readiness 200 before continuing.
- Missing required environment variables must fail through `python -m app.validate_config` without displaying values.

## Contract Updates

After changing FastAPI routes or response models:

```bash
pnpm openapi:generate
pnpm openapi:check
pnpm typecheck
```

Commit both `packages/api-client/openapi/openapi.json` and `packages/api-client/src/schema.d.ts` with the API change.

## Debugging

```bash
docker compose --env-file .env -f infra/docker-compose.yml logs --tail 200 api worker beat web reverse-proxy
pnpm --filter @paper-daily/web test:e2e -- --trace on
```

Do not paste `.env`, database URLs containing passwords, authentication headers, or cookies into reports. Playwright artifacts live in ignored `test-results/` and `playwright-report/` directories.
