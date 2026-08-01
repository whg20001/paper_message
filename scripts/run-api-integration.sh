#!/usr/bin/env bash
set -euo pipefail

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$repo_root"

compose=(docker compose --env-file .env -f infra/docker-compose.yml)
test_db="${POSTGRES_TEST_DB:-}"
if [[ -z "$test_db" && -f .env ]]; then
  test_db="$(awk -F= '$1 == "POSTGRES_TEST_DB" {sub(/^[^=]*=/, ""); gsub(/^[[:space:]]+|[[:space:]]+$/, ""); print; exit}' .env)"
fi
test_db="${test_db:-paper_daily_test}"

if [[ ! "$test_db" =~ ^[A-Za-z_][A-Za-z0-9_]*_test$ ]]; then
  echo "POSTGRES_TEST_DB must be an identifier ending in _test" >&2
  exit 2
fi

"${compose[@]}" exec -T postgres sh -s -- "$test_db" <<'SH'
set -eu
test_db="$1"
if [ "$test_db" = "$POSTGRES_DB" ]; then
  echo "Refusing to use the runtime PostgreSQL database for integration tests" >&2
  exit 2
fi
exists="$(psql -U "$POSTGRES_USER" -d postgres -tAc "SELECT 1 FROM pg_database WHERE datname = '$test_db'")"
if [ "$exists" != "1" ]; then
  createdb -U "$POSTGRES_USER" "$test_db"
fi
SH

for redis_db in 3 4 5; do
  "${compose[@]}" exec -T redis redis-cli -n "$redis_db" FLUSHDB >/dev/null
done

"${compose[@]}" run --rm --build \
  -e ENVIRONMENT=test \
  -e POSTGRES_TEST_DB="$test_db" \
  -e REDIS_URL=redis://redis:6379/3 \
  -e CELERY_BROKER_URL=redis://redis:6379/4 \
  -e CELERY_RESULT_BACKEND=redis://redis:6379/5 \
  -e CROSSREF_CONTACT_EMAIL= \
  -e OPENALEX_API_KEY= \
  api sh -euc '
    export DATABASE_URL="${DATABASE_URL%/*}/${POSTGRES_TEST_DB}"
    python -m app.validate_config
    alembic upgrade head
    pytest -m integration "$@"
  ' sh "$@"
