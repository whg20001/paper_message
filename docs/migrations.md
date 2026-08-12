# Production Migrations

Production schema changes are owned by the one-shot `migrate` Compose service.

## Contract

- API, Worker and Beat never run Alembic.
- Application services depend on `migrate` completing successfully.
- `alembic upgrade head` is forward-only and safe to repeat.
- A failed migration prevents application startup.
- Automated production downgrade is not supported.

## Run or Repeat

```bash
docker compose --env-file .env.production -p paper_daily_server \
  -f infra/docker-compose.prod.yml run --rm migrate
```

Check the current head without printing credentials:

```bash
docker compose --env-file .env.production -p paper_daily_server \
  -f infra/docker-compose.prod.yml run --rm migrate alembic current
```

## Failure Handling

1. Keep API, Worker and Beat stopped.
2. Capture only the migration revision and safe error class; do not paste the database URL.
3. Correct the application image, Secret file or migration issue.
4. Re-run `migrate`.
5. Start application services only after exit status 0.

Application rollback is permitted only when the current database schema is forward-compatible with the previous application image. Never run a downgrade against shared production data without a separate reviewed data-migration plan.

## Data Protection Disclosure

No backup is created before migration by this project. There is no automatic restore path. If migration rollback or disaster recovery is required, stop and establish a separate approved backup plan before operating on production data.
