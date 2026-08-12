# Production Operations

## Service Inventory

The independent production stack contains PostgreSQL, Redis, one-shot migration, API, Worker, optional Beat, Web and Caddy.

Beat is in the `scheduler` profile. Omit that profile for controlled staging; include it for normal server operation.

## Status

```bash
docker compose --env-file .env.production -p paper_daily_server \
  -f infra/docker-compose.prod.yml --profile scheduler ps
```

Expected public surface: Caddy only. PostgreSQL, Redis, API and Web must not publish host ports.

## Start and Stop

```bash
# Normal server start
docker compose --env-file .env.production -p paper_daily_server \
  -f infra/docker-compose.prod.yml --profile scheduler up -d --build

# Stop without deleting persistent volumes
docker compose --env-file .env.production -p paper_daily_server \
  -f infra/docker-compose.prod.yml --profile scheduler down
```

Never use the development project name `paper-daily-mvp` for production operations.

## Health and Metrics

- `/health/live` checks the process only.
- `/health/ready` requires PostgreSQL and Redis.
- public `/metrics` returns 404.
- internal API `/metrics` exposes the existing low-cardinality Prometheus contract.

## Logs

Uvicorn access logging and Caddy access logging are disabled. Use bounded logs and scan count-only before displaying content:

```bash
docker compose --env-file .env.production -p paper_daily_server \
  -f infra/docker-compose.prod.yml logs --since 15m api worker beat reverse-proxy
```

Do not paste database URLs, Secret values, cookies, authorization headers, external request URLs or user-authored correction text into an incident report.

## Worker and Scheduler

Stopping Beat prevents new scheduled dispatch but does not stop already queued tasks. Stop Worker as well before claiming a zero-source-request observation window.

`ARXIV_LIVE_ENABLED=false` is mandatory. Crossref/OpenAlex scheduling remains governed by enabled Watches and existing source circuits.

## Incident Stop Conditions

Stop and investigate if:

- migration exits non-zero;
- Secret/config validation fails;
- public `/metrics` becomes reachable;
- an application service publishes a host port;
- request body overflow reaches a domain mutation;
- arXiv live becomes true;
- logs contain a Secret or full external query;
- cleanup/project commands could match another Compose project.

## Data Protection Disclosure

This project currently provides no backup, restore, retention, RPO or RTO capability. PostgreSQL volume loss can permanently destroy accounts, subscriptions, audit records and collected metadata. Do not describe this deployment as disaster-recovery ready.
