#!/usr/bin/env bash
set -euo pipefail

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$repo_root"

usage() {
  cat <<'EOF'
Usage:
  ./scripts/smoke-production.sh --env-file <path> --project paper_daily_phase04c_acceptance
  ./scripts/smoke-production.sh --cleanup --env-file <path> --project paper_daily_phase04c_acceptance

Runs or cleans the isolated Phase 04C production staging project. Beat is never enabled.
EOF
}

env_file=""
project=""
cleanup=false
while (($#)); do
  case "$1" in
    --env-file) env_file="${2:-}"; shift 2 ;;
    --project) project="${2:-}"; shift 2 ;;
    --cleanup) cleanup=true; shift ;;
    --help|-h) usage; exit 0 ;;
    *) echo "Unknown option: $1" >&2; usage >&2; exit 2 ;;
  esac
done

[[ -n "$env_file" && -n "$project" ]] || { usage >&2; exit 2; }
[[ "$project" == "paper_daily_phase04c_acceptance" ]] || { echo "Smoke project is forbidden" >&2; exit 2; }
[[ -f "$env_file" ]] || { echo "Environment file is unavailable" >&2; exit 2; }

compose=(docker compose --env-file "$env_file" -p "$project" -f infra/docker-compose.prod.yml)
evidence_dir="/tmp/paper-daily-phase04c-acceptance-evidence"
secrets_dir="/tmp/paper-daily-phase04c-acceptance-secrets"

read_env() {
  local key="$1"
  awk -F= -v key="$key" '$1 == key {sub(/^[^=]*=/, ""); gsub(/^[[:space:]]+|[[:space:]]+$/, ""); print; exit}' "$env_file"
}

prepare_staging_secrets() {
  local expected
  expected="$(read_env POSTGRES_PASSWORD_FILE) $(read_env CROSSREF_CONTACT_EMAIL_FILE) $(read_env OPENALEX_API_KEY_FILE) $(read_env AUDIT_IP_HASH_KEY_FILE)"
  for path in $expected; do
    [[ "$path" == "$secrets_dir"/* ]] || { echo "Staging Secret path is invalid" >&2; exit 2; }
  done
  if [[ ! -d "$secrets_dir" ]]; then
    mkdir -p "$secrets_dir"
    chmod 700 "$secrets_dir"
  fi
  if [[ ! -s "$(read_env POSTGRES_PASSWORD_FILE)" ]]; then
    umask 077
    python3 - "$secrets_dir" <<'PY'
from pathlib import Path
import secrets, sys
root=Path(sys.argv[1])
(root/'postgres_password').write_text(secrets.token_urlsafe(36))
(root/'crossref_contact_email').write_text('staging-contact@example.com')
(root/'openalex_api_key').write_text('phase04c-fixture-openalex-key')
(root/'audit_ip_hash_key').write_text(secrets.token_hex(32))
PY
  fi
  docker run --rm \
    -v "$secrets_dir:/secrets" \
    postgres:16-alpine@sha256:57c72fd2a128e416c7fcc499958864df5301e940bca0a56f58fddf30ffc07777 \
    sh -c 'chown 10001:0 /secrets/* && chmod 640 /secrets/*'
  for path in $expected; do
    [[ "$(stat -c %u:%g "$path")" == "10001:0" ]] || { echo "Staging Secret ownership is invalid" >&2; exit 2; }
  done
}

safe_cleanup() {
  [[ "$project" == "paper_daily_phase04c_acceptance" ]] || return 2
  "${compose[@]}" down -v --remove-orphans
  rm -rf -- "$evidence_dir" "$secrets_dir"
}

if [[ "$cleanup" == true ]]; then
  safe_cleanup
  echo "cleanup_project_removed=1"
  exit 0
fi

prepare_staging_secrets
./scripts/production-preflight.sh --env-file "$env_file" --project "$project" --mode staging
mkdir -p "$evidence_dir"
chmod 700 "$evidence_dir"

"${compose[@]}" up -d --build

services="$(${compose[@]} ps --status running --services | sort)"
for required in api postgres redis reverse-proxy web worker; do
  grep -qx "$required" <<<"$services" || { echo "Required staging service is not running" >&2; exit 1; }
done
if grep -qx beat <<<"$services"; then
  echo "Beat must not run in staging" >&2
  exit 1
fi

"${compose[@]}" run --rm migrate >/dev/null
migration="$(${compose[@]} exec -T postgres sh -lc 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Atc "SELECT version_num FROM alembic_version"')"
enabled_watches="$(${compose[@]} exec -T postgres sh -lc 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Atc "SELECT count(*) FROM source_watches WHERE enabled"')"
active_arxiv="$(${compose[@]} exec -T postgres sh -lc 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Atc "SELECT count(*) FROM source_watches WHERE enabled AND source_platform='"'"'arxiv'"'"'"')"
[[ "$enabled_watches" == "0" && "$active_arxiv" == "0" ]] || { echo "Staging source Watch state is unsafe" >&2; exit 1; }

"${compose[@]}" cp reverse-proxy:/data/caddy/pki/authorities/local/root.crt "$evidence_dir/caddy-root.crt" >/dev/null
chmod 600 "$evidence_dir/caddy-root.crt"

http_status="$(curl -sS --resolve paper-daily.localhost:18085:127.0.0.1 -o /dev/null -w '%{http_code}' http://paper-daily.localhost:18085/)"
[[ "$http_status" =~ ^30[1278]$ ]] || { echo "HTTP redirect failed" >&2; exit 1; }

headers_file="$evidence_dir/headers.txt"
curl -sS --cacert "$evidence_dir/caddy-root.crt" \
  --resolve paper-daily.localhost:18443:127.0.0.1 \
  -D "$headers_file" -o /dev/null https://paper-daily.localhost:18443/
for header in strict-transport-security content-security-policy permissions-policy x-content-type-options x-frame-options referrer-policy x-request-id; do
  grep -qi "^${header}:" "$headers_file" || { echo "Required security header is missing" >&2; exit 1; }
done

public_metrics="$(curl -sS --cacert "$evidence_dir/caddy-root.crt" --resolve paper-daily.localhost:18443:127.0.0.1 -o /dev/null -w '%{http_code}' https://paper-daily.localhost:18443/metrics)"
internal_metrics="$(${compose[@]} exec -T api python -c "import urllib.request; request=urllib.request.Request('http://127.0.0.1:8000/metrics', headers={'Host':'api'}); print(urllib.request.urlopen(request, timeout=3).status)")"
production_docs="$(curl -sS --cacert "$evidence_dir/caddy-root.crt" --resolve paper-daily.localhost:18443:127.0.0.1 -o /dev/null -w '%{http_code}' https://paper-daily.localhost:18443/api/docs)"
[[ "$public_metrics" == "404" && "$internal_metrics" == "200" && "$production_docs" == "404" ]] || { echo "Production route exposure is invalid" >&2; exit 1; }

client_request_id="attacker@example.test"
returned_request_id="$(curl -sS --cacert "$evidence_dir/caddy-root.crt" --resolve paper-daily.localhost:18443:127.0.0.1 -H "X-Request-ID: $client_request_id" -D - -o /dev/null https://paper-daily.localhost:18443/health/live | awk 'BEGIN{IGNORECASE=1} /^x-request-id:/ {gsub(/\r/,""); print $2; exit}')"
[[ "$returned_request_id" =~ ^[0-9a-f-]{36}$ && "$returned_request_id" != "$client_request_id" ]] || { echo "Request ID replacement failed" >&2; exit 1; }

large_body="$evidence_dir/large-body.bin"
head -c 65537 /dev/zero > "$large_body"
overflow_status="$(curl -sS --cacert "$evidence_dir/caddy-root.crt" --resolve paper-daily.localhost:18443:127.0.0.1 -o "$evidence_dir/overflow.json" -w '%{http_code}' -H 'Content-Type: application/json' --data-binary @"$large_body" https://paper-daily.localhost:18443/api/v1/auth/register)"
[[ "$overflow_status" == "413" ]] || { echo "Request body cap failed" >&2; exit 1; }
python3 - "$evidence_dir/overflow.json" <<'PY'
import json, sys, uuid
payload=json.load(open(sys.argv[1]))
assert payload["error"]["code"] == "request_too_large"
uuid.UUID(payload["error"]["request_id"])
PY

log_file="$evidence_dir/services.log"
"${compose[@]}" logs --no-color api worker reverse-proxy > "$log_file"
source_poll_count="$(grep -Eci 'source\.poll.*(received|succeeded|failed|retry)|task.*source\.poll|source_poll.*(completed|failed|retry)' "$log_file" || true)"
traceback_count="$(grep -Eci 'traceback' "$log_file" || true)"
[[ "$source_poll_count" == "0" && "$traceback_count" == "0" ]] || { echo "Controlled staging log window is not clean" >&2; exit 1; }

printf 'smoke_migration=%s\n' "$migration"
printf 'smoke_services_running=6\n'
printf 'smoke_beat_running=0\n'
printf 'smoke_enabled_watches=%s\n' "$enabled_watches"
printf 'smoke_active_arxiv_watches=%s\n' "$active_arxiv"
printf 'smoke_http_redirect=%s\n' "$http_status"
printf 'smoke_public_metrics=%s\n' "$public_metrics"
printf 'smoke_internal_metrics=%s\n' "$internal_metrics"
printf 'smoke_production_docs=%s\n' "$production_docs"
printf 'smoke_body_overflow=%s\n' "$overflow_status"
printf 'smoke_source_poll_lines=%s\n' "$source_poll_count"
