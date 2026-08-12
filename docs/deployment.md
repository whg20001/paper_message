# Single-Server Deployment

Paper Daily production runs from the independent `infra/docker-compose.prod.yml`. Do not combine it with `infra/docker-compose.yml`.

## Prerequisites

- Docker Engine and Docker Compose
- 4 CPU cores recommended, 4 GiB RAM minimum
- a writable Docker data directory
- four Secret files stored outside the repository
- for server mode: a real DNS name pointing to the server and ports 80/443 available

## Configuration

Create an ignored environment file from the production section of `.env.example`.

Staging proof uses:

```text
COMPOSE_PROJECT_NAME=paper_daily_phase04c_acceptance
DEPLOYMENT_MODE=staging
APP_DOMAIN=paper-daily.localhost
PUBLIC_BIND_IP=127.0.0.1
HTTP_PORT=18085
HTTPS_PORT=18443
CADDY_CONFIG_FILE=Caddyfile.staging
POSTGRES_DB=paper_daily_phase04c_staging
ALLOWED_ORIGINS=["https://paper-daily.localhost:18443"]
TRUSTED_HOSTS=["paper-daily.localhost","api"]
ENVIRONMENT=production
REQUEST_BODY_MAX_BYTES=65536
SESSION_COOKIE_SECURE=true
ARXIV_LIVE_ENABLED=false
```

Server mode changes the domain, bind/ports, Caddyfile and TLS contact:

```text
DEPLOYMENT_MODE=server
APP_DOMAIN=paper.example.org
PUBLIC_BIND_IP=0.0.0.0
HTTP_PORT=80
HTTPS_PORT=443
CADDY_CONFIG_FILE=Caddyfile.server
TLS_CONTACT_EMAIL=operations@example.org
ALLOWED_ORIGINS=["https://paper.example.org"]
TRUSTED_HOSTS=["paper.example.org","api"]
```

Phase 04C does not execute server mode or request a public certificate.

## Validate and Start

```bash
./scripts/production-preflight.sh \
  --env-file .env.production \
  --project paper_daily_server \
  --mode server

docker compose --env-file .env.production \
  -p paper_daily_server \
  -f infra/docker-compose.prod.yml \
  --profile scheduler up -d --build
```

The one-shot `migrate` service must complete successfully before API, Worker or Beat starts. Only Caddy publishes host ports. PostgreSQL, Redis, API and Web stay on Compose networks.

## Verify

```bash
docker compose --env-file .env.production -p paper_daily_server \
  -f infra/docker-compose.prod.yml ps
curl --fail --silent https://paper.example.org/health/live
curl --fail --silent https://paper.example.org/health/ready
```

Public `/metrics` intentionally returns 404. Metrics are available only inside the API network.

## Stop

```bash
docker compose --env-file .env.production -p paper_daily_server \
  -f infra/docker-compose.prod.yml --profile scheduler down
```

Do not add `-v` on a real server unless permanent PostgreSQL and Redis data deletion is explicitly intended.

## Data Protection Disclosure

This deployment has no backup, restore, retention, RPO or RTO guarantee. A host or volume failure can cause permanent data loss. Backup capability requires a separate approved plan.
