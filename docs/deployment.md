# Single-Server Deployment

Paper Daily production runs only from the independent `infra/docker-compose.prod.yml`. Do not combine it with the development Compose file or reuse the `paper-daily-mvp` project identity.

## Launch Boundary

The supported launch shape is one Docker host running PostgreSQL 16, Redis 7.4, API/Worker on Python 3.12, Web on Node 24, and Caddy 2.11.4. Beat is optional through the `scheduler` profile.

The release gate requires:

- official npm registry full and production audits at zero Critical/High;
- Python lock audit at zero known vulnerabilities;
- API, Web, PostgreSQL, Redis and Caddy images at zero Critical/High under the pinned Trivy scanner and database;
- Caddy wrapper-module build-info and exact 134-line standard-module inventory;
- `ARXIV_LIVE_ENABLED=false`;
- file-backed Secrets only;
- explicit acceptance of the no-backup boundary below.

Do not replace these gates with VEX, ignore files, severity changes or risk acceptance.

## Prerequisites

- Docker Engine and Docker Compose
- 4 CPU cores recommended and 4 GiB RAM minimum
- writable Docker storage
- four non-empty Secret files outside the repository
- a real DNS name pointing to the server
- host ports 80 and 443 available
- prebuilt, scanned production images using the exact tags in `infra/docker-compose.prod.yml`

## Configuration

Create an ignored server environment file from the production section of `.env.example`.

Server mode requires:

```text
ENVIRONMENT=production
DEPLOYMENT_MODE=server
APP_DOMAIN=paper.example.org
PUBLIC_BIND_IP=0.0.0.0
HTTP_PORT=80
HTTPS_PORT=443
CADDY_CONFIG_FILE=Caddyfile.server
TLS_CONTACT_EMAIL=operations@example.org
ALLOWED_ORIGINS=["https://paper.example.org"]
TRUSTED_HOSTS=["paper.example.org","api"]
REQUEST_BODY_MAX_BYTES=65536
SESSION_COOKIE_SECURE=true
CELERY_VISIBILITY_TIMEOUT_SECONDS=3600
ARXIV_LIVE_ENABLED=false
```

All four `*_FILE` variables must point to regular, non-symlink Secret files outside the repository. Direct `DATABASE_URL`, password, contact, API-key or audit-key environment variables fail closed in production.

The canonical local acceptance identity is reserved for Phase 04D only:

```text
project=paper_daily_phase04d_acceptance
database=paper_daily_phase04d_staging
http=127.0.0.1:18086
https=127.0.0.1:18444
CELERY_VISIBILITY_TIMEOUT_SECONDS=10
```

The 10-second value exists only for bounded acceptance redelivery proof. Server mode must use 3600 seconds.

## Validate Supply Chain

Run before creating or changing the server project:

```bash
pnpm install --frozen-lockfile
pnpm security:scan
```

All reported Critical and High counts must be zero. Record the pinned Trivy scanner digest, database digest and freshness metadata with the release evidence.

## Validate Configuration

```bash
./scripts/production-preflight.sh \
  --env-file .env.production \
  --project paper_daily_server \
  --mode server
```

Preflight verifies service/image inventory, file-backed Secret metadata, only-Caddy publication, Caddy build/module identity, scheduler registration, runtime versions and scanner lock metadata without printing Secret values.

## Start

Use the already built and scanned images:

```bash
docker compose --env-file .env.production \
  -p paper_daily_server \
  -f infra/docker-compose.prod.yml \
  --profile scheduler up -d --no-build
```

The one-shot `migrate` service is the only migration writer and must complete before API, Worker or Beat starts. Only Caddy publishes host ports.

## Verify

```bash
docker compose --env-file .env.production -p paper_daily_server \
  -f infra/docker-compose.prod.yml --profile scheduler ps

curl --fail --silent https://paper.example.org/health/live
curl --fail --silent https://paper.example.org/health/ready
```

Expected contracts:

- six long-running services plus Beat in normal server mode;
- migration at `20260801_0007`;
- public `/metrics` returns 404;
- internal API `/metrics` returns 200;
- production API docs return 404;
- request bodies above 65536 bytes return 413;
- client-provided `X-Request-ID` is replaced;
- secure host-only Session Cookies;
- no application service other than Caddy publishes a host port.

## Stop

```bash
docker compose --env-file .env.production -p paper_daily_server \
  -f infra/docker-compose.prod.yml --profile scheduler down
```

Never add `-v` for a real server unless permanent PostgreSQL, Redis and Caddy data deletion is explicitly intended. Never run `docker system prune` as a Paper Daily procedure.

## Data Protection Disclosure

This deployment has no backup, restore, retention, encryption, disaster-recovery, RPO or RTO capability or guarantee. Host or volume failure can cause permanent loss of accounts, subscriptions, audit records and collected metadata. Backup and restore require a separate approved plan before this deployment can be described as disaster-recovery ready.
