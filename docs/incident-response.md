# Incident Response

## Safety Rules

1. Identify the exact Compose project before acting.
2. Never target `paper-daily-mvp` with production commands or a server project with Phase 04D acceptance commands.
3. Do not print or retain Secret values, paths, emails, cookies, tokens, authorization data, external URLs or query strings.
4. Do not run `docker system prune`.
5. Do not delete volumes while diagnosing.
6. Keep `ARXIV_LIVE_ENABLED=false`.

## Initial Triage

```bash
docker compose --env-file .env.production -p paper_daily_server \
  -f infra/docker-compose.prod.yml --profile scheduler ps

curl --silent --output /dev/null --write-out '%{http_code}\n' \
  https://paper.example.org/health/live
curl --silent --output /dev/null --write-out '%{http_code}\n' \
  https://paper.example.org/health/ready
```

Record only status codes, service state/health, image IDs, restart counts and timestamps.

## Containment

- **Suspected source issue:** stop Beat first; stop Worker too if a zero-new-request window is required.
- **Suspected API/Web issue:** keep PostgreSQL and Redis running; do not migrate or delete volumes.
- **Suspected dependency issue:** readiness may be 503 while liveness remains 200. Restore the dependency and require readiness 200.
- **Suspected supply-chain issue:** stop deployment changes. Re-run the pinned security scan and do not waive findings.
- **Suspected Secret exposure:** stop affected application services, rotate the external Secret through the approved provider, replace the file, and recreate only affected services. Do not paste the exposed value into an incident document.

## Bounded Logs

```bash
docker compose --env-file .env.production -p paper_daily_server \
  -f infra/docker-compose.prod.yml logs --since 15m api worker beat reverse-proxy
```

Before sharing logs, scan them count-only for email, password, cookie, authorization, CSRF, token, full URL/query and exact configured Secret values. Retain no raw external-source payload.

## Dependency Recovery

After PostgreSQL or Redis returns:

1. require its Compose health check to become healthy;
2. require API readiness 200;
3. require Worker health to recover;
4. run migration once through the dedicated `migrate` service;
5. require migration `20260801_0007`;
6. inspect duplicate/constraint counts before resuming Beat.

Do not use the Phase 04D failure-injection script on a server project.

## Migration Failure

- Stop API, Worker and Beat if migration cannot complete safely.
- Preserve PostgreSQL and Redis volumes.
- Capture only migration revision, exit status and safe exception class.
- Do not downgrade a non-disposable database.
- Return to the previous approved application images only if their schema contract is compatible; otherwise keep services stopped and return to planning/debugging.

## Source Failure

Crossref/OpenAlex/arXiv failures should remain isolated by Watch/source circuit state. Do not test recovery using live synthetic 429/503/timeout requests. Use the fixture-only integration suite in a development environment.

Continuous arXiv live operation is outside the launch boundary.

## Data Loss Disclosure

There is no backup, restore, retention, encryption, disaster-recovery, RPO or RTO capability. If a PostgreSQL volume or host is lost, permanent data loss may be unrecoverable. State this explicitly in incident communications; do not promise restoration.

## Exit Criteria

Close the incident only when:

- all required services are healthy;
- readiness is 200;
- migration is `20260801_0007`;
- no unintended service publishes a host port;
- arXiv live remains false;
- duplicate/constraint checks are zero;
- security/compliance scans are green;
- the no-backup impact has been disclosed where relevant.
