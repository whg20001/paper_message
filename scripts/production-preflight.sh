#!/usr/bin/env bash
set -euo pipefail

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$repo_root"

readonly acceptance_project='paper_daily_phase04d_acceptance'
readonly acceptance_database='paper_daily_phase04d_staging'
readonly acceptance_http_port='18086'
readonly acceptance_https_port='18444'
readonly acceptance_secrets='/tmp/paper-daily-phase04d-acceptance-secrets'
readonly trivy_image='aquasec/trivy@sha256:7228e304ae0f610a1fad937baa463598cadac0c2ac4027cc68f3a8b997115689'
readonly trivy_version='0.69.3'
readonly trivy_db='ghcr.io/aquasecurity/trivy-db@sha256:8a40991c4950c8bd75b7c01514d58d5bf00fc7af526432800d7e745aa0fa1c4c'
readonly trivy_db_digest='sha256:8a40991c4950c8bd75b7c01514d58d5bf00fc7af526432800d7e745aa0fa1c4c'

usage() {
  cat <<'EOF'
Usage: ./scripts/production-preflight.sh --env-file <path> --project <name> --mode <staging|server>

Validates the independent Production Compose, exact Phase 04D staging identity,
production image/runtime inventory, Caddy wrapper build, offline scheduler registration,
scanner lock metadata and file-backed Secret metadata. Secret values are never printed.
EOF
}

env_file=""
project=""
mode=""
while (($#)); do
  case "$1" in
    --env-file) env_file="${2:-}"; shift 2 ;;
    --project) project="${2:-}"; shift 2 ;;
    --mode) mode="${2:-}"; shift 2 ;;
    --help|-h) usage; exit 0 ;;
    *) echo "Unknown option: $1" >&2; usage >&2; exit 2 ;;
  esac
done

[[ -n "$env_file" && -n "$project" && -n "$mode" ]] || { usage >&2; exit 2; }
[[ -f "$env_file" && ! -L "$env_file" ]] || { echo "Environment file is unavailable" >&2; exit 2; }
[[ "$mode" == "staging" || "$mode" == "server" ]] || { echo "Mode must be staging or server" >&2; exit 2; }
[[ "$project" =~ ^[a-zA-Z0-9][a-zA-Z0-9_-]+$ ]] || { echo "Project name is invalid" >&2; exit 2; }
case "$project" in
  paper-daily-mvp|paper_daily|paper_daily_test|default) echo "Project name is forbidden" >&2; exit 2 ;;
esac

for command in docker jq python3 sha256sum ss awk; do
  command -v "$command" >/dev/null 2>&1 || { echo "Missing preflight dependency" >&2; exit 1; }
done

read_env() {
  local key="$1"
  awk -F= -v key="$key" '$1 == key {sub(/^[^=]*=/, ""); gsub(/^[[:space:]]+|[[:space:]]+$/, ""); print; exit}' "$env_file"
}

compose_file="infra/docker-compose.prod.yml"
[[ -f "$compose_file" ]] || { echo "Production Compose is unavailable" >&2; exit 2; }
[[ "$(read_env ENVIRONMENT)" == "production" ]] || { echo "ENVIRONMENT must be production" >&2; exit 2; }
[[ "$(read_env DEPLOYMENT_MODE)" == "$mode" ]] || { echo "DEPLOYMENT_MODE does not match --mode" >&2; exit 2; }
[[ "$(read_env REQUEST_BODY_MAX_BYTES)" == "65536" ]] || { echo "REQUEST_BODY_MAX_BYTES must be 65536" >&2; exit 2; }
[[ "$(read_env ARXIV_LIVE_ENABLED)" == "false" ]] || { echo "ARXIV_LIVE_ENABLED must be false" >&2; exit 2; }
[[ "$(read_env SESSION_COOKIE_SECURE)" == "true" ]] || { echo "SESSION_COOKIE_SECURE must be true" >&2; exit 2; }

postgres_db="$(read_env POSTGRES_DB)"
case "$postgres_db" in
  paper_daily|paper_daily_test|"") echo "POSTGRES_DB is forbidden" >&2; exit 2 ;;
esac

bind_ip="$(read_env PUBLIC_BIND_IP)"
http_port="$(read_env HTTP_PORT)"
https_port="$(read_env HTTPS_PORT)"
app_domain="$(read_env APP_DOMAIN)"
caddy_file="$(read_env CADDY_CONFIG_FILE)"

for port in "$http_port" "$https_port"; do
  [[ "$port" =~ ^[0-9]+$ ]] || { echo "Published port is invalid" >&2; exit 2; }
  case "$port" in 8000|8080|15432|16379) echo "Published port is forbidden" >&2; exit 2 ;; esac
done

visibility_timeout="$(read_env CELERY_VISIBILITY_TIMEOUT_SECONDS)"
if [[ "$mode" == "staging" ]]; then
  [[ "$project" == "$acceptance_project" ]] || { echo "Staging project is invalid" >&2; exit 2; }
  [[ "$bind_ip" == "127.0.0.1" ]] || { echo "Staging bind must be loopback" >&2; exit 2; }
  [[ "$http_port" == "$acceptance_http_port" && "$https_port" == "$acceptance_https_port" ]] || { echo "Staging ports are invalid" >&2; exit 2; }
  [[ "$app_domain" == "paper-daily.localhost" ]] || { echo "Staging domain is invalid" >&2; exit 2; }
  [[ "$caddy_file" == "Caddyfile.staging" ]] || { echo "Staging Caddyfile is invalid" >&2; exit 2; }
  [[ "$postgres_db" == "$acceptance_database" ]] || { echo "Staging database is invalid" >&2; exit 2; }
  [[ "$visibility_timeout" == "10" ]] || { echo "Staging Celery visibility timeout is invalid" >&2; exit 2; }
else
  [[ "$app_domain" != "localhost" && "$app_domain" != *.localhost ]] || { echo "Server domain is invalid" >&2; exit 2; }
  [[ "$app_domain" != "127.0.0.1" && "$app_domain" != "::1" ]] || { echo "Server domain is invalid" >&2; exit 2; }
  [[ "$http_port" == "80" && "$https_port" == "443" ]] || { echo "Server ports must be 80 and 443" >&2; exit 2; }
  [[ "$caddy_file" == "Caddyfile.server" ]] || { echo "Server Caddyfile is invalid" >&2; exit 2; }
  [[ -n "$(read_env TLS_CONTACT_EMAIL)" ]] || { echo "TLS_CONTACT_EMAIL is required in server mode" >&2; exit 2; }
  [[ "$visibility_timeout" == "3600" ]] || { echo "Server Celery visibility timeout is invalid" >&2; exit 2; }
fi

secret_count=0
for variable in POSTGRES_PASSWORD_FILE CROSSREF_CONTACT_EMAIL_FILE OPENALEX_API_KEY_FILE AUDIT_IP_HASH_KEY_FILE; do
  path="$(read_env "$variable")"
  [[ -n "$path" && "$path" == /* ]] || { echo "$variable must use an absolute host path" >&2; exit 2; }
  case "$path" in "$repo_root"/*) echo "$variable must be outside the repository" >&2; exit 2 ;; esac
  if [[ "$mode" == "staging" ]]; then
    [[ "$path" == "$acceptance_secrets"/* ]] || { echo "$variable uses an invalid staging path" >&2; exit 2; }
  fi
  [[ -f "$path" && ! -L "$path" && -r "$path" && -s "$path" ]] || { echo "$variable is unavailable" >&2; exit 2; }
  size="$(stat -c %s "$path")"
  mode_bits=$((8#$(stat -c %a "$path")))
  (( size <= 4096 )) || { echo "$variable exceeds the size limit" >&2; exit 2; }
  (( (mode_bits & 0007) == 0 )) || { echo "$variable must not be world-readable" >&2; exit 2; }
  secret_count=$((secret_count + 1))
done

project_running="$(docker compose ls --format json | jq -r --arg project "$project" '.[] | select(.Name == $project) | .Name' | head -n 1)"
for port in "$http_port" "$https_port"; do
  if ss -ltnH | awk '{print $4}' | grep -Eq "(^|:)${port}$" && [[ "$project_running" != "$project" ]]; then
    echo "Published port is already in use" >&2
    exit 2
  fi
done

config_json="$(mktemp)"
trap 'rm -f "$config_json"' EXIT
docker compose --profile '*' --env-file "$env_file" -p "$project" -f "$compose_file" config --format json > "$config_json"
python3 - "$config_json" "$mode" <<'PY'
import json
import sys
config=json.load(open(sys.argv[1]))
mode=sys.argv[2]
expected={"postgres","redis","migrate","api","worker","beat","web","reverse-proxy"}
services=config.get("services",{})
if set(services) != expected:
    raise SystemExit("Production service inventory is invalid")
expected_images={
    "postgres":"phase04d-postgres:stage1",
    "redis":"redis:7.4-alpine@sha256:e7723ff73d963f5cc6d9c4643ea3d989527a402a319239054e9472a7fb9219a2",
    "migrate":"phase04d-api:stage1",
    "api":"phase04d-api:stage1",
    "worker":"phase04d-api:stage1",
    "beat":"phase04d-api:stage1",
    "web":"phase04d-web:stage1",
    "reverse-proxy":"phase04d-caddy:stage1",
}
for name, service in services.items():
    if service.get("image") != expected_images[name]:
        raise SystemExit(f"{name} image is invalid")
    build=service.get("build")
    if build and build.get("target") != "production":
        raise SystemExit(f"{name} does not use the production target")
    command=" ".join(service.get("command") or [])
    if name in {"api","worker","beat"} and "alembic" in command:
        raise SystemExit(f"{name} must not run migrations")
    if name == "migrate" and ("alembic" not in command or "upgrade head" not in command):
        raise SystemExit("migrate command is invalid")
    if name != "migrate":
        for field in ("cpus","mem_limit","pids_limit"):
            if service.get(field) in (None,0,"0"):
                raise SystemExit(f"{name} is missing {field}")
    env=service.get("environment") or {}
    forbidden={"DATABASE_URL","POSTGRES_PASSWORD","CROSSREF_CONTACT_EMAIL","OPENALEX_API_KEY","AUDIT_IP_HASH_KEY"}
    if forbidden.intersection(env):
        raise SystemExit(f"{name} renders a direct secret variable")
    for port in service.get("ports") or []:
        if name != "reverse-proxy":
            raise SystemExit(f"{name} publishes a host port")
beat=services["beat"]
if beat.get("profiles") != ["scheduler"]:
    raise SystemExit("Beat must use only the scheduler profile")
api_env=services["api"].get("environment") or {}
if api_env.get("ARXIV_LIVE_ENABLED") not in (False,"false"):
    raise SystemExit("arXiv live must be false")
expected_https_port="18444" if mode == "staging" else "443"
if str(api_env.get("HTTPS_PORT")) != expected_https_port:
    raise SystemExit("API HTTPS port is invalid")
expected_visibility="10" if mode == "staging" else "3600"
if str(api_env.get("CELERY_VISIBILITY_TIMEOUT_SECONDS")) != expected_visibility:
    raise SystemExit("Celery visibility timeout is invalid")
print("compose_services=8")
print("compose_image_contracts=8")
print("published_services=1")
print("secret_values_rendered=0")
print("scheduler_profile_registered=1")
PY

for image in phase04d-api:stage1 phase04d-web:stage1 phase04d-postgres:stage1 phase04d-caddy:stage1; do
  docker image inspect "$image" >/dev/null 2>&1 || { echo "Required production image is unavailable" >&2; exit 1; }
done

docker run --rm --entrypoint /workspace/apps/api/.venv/bin/python phase04d-api:stage1 -c 'import alembic, celery, psycopg, uvicorn' >/dev/null
python_version="$(docker run --rm --entrypoint /workspace/apps/api/.venv/bin/python phase04d-api:stage1 --version | awk '{print $2}')"
node_version="$(docker run --rm --entrypoint node phase04d-web:stage1 --version)"
postgres_version="$(docker run --rm --entrypoint postgres phase04d-postgres:stage1 --version | awk '{print $3}')"
caddy_version="$(docker run --rm phase04d-caddy:stage1 caddy version | awk '{print $1}')"
[[ "$python_version" == 3.12.* ]] || { echo "Python version is invalid" >&2; exit 1; }
[[ "$node_version" == "v24.18.1" ]] || { echo "Node version is invalid" >&2; exit 1; }
[[ "$postgres_version" == 16.* ]] || { echo "PostgreSQL version is invalid" >&2; exit 1; }
[[ "$caddy_version" == "v2.11.4" ]] || { echo "Caddy version is invalid" >&2; exit 1; }

docker run --rm --entrypoint sh phase04d-web:stage1 -c '
  for tool in npm npx corepack pnpm pnpx yarn yarnpkg; do
    command -v "$tool" >/dev/null 2>&1 && exit 1
  done
  exit 0
' || { echo "Web runtime contains a package manager" >&2; exit 1; }

docker run --rm phase04d-caddy:stage1 caddy list-modules --packages | LC_ALL=C sort > "$config_json.modules"
cmp infra/caddy/modules-v2.11.4.txt "$config_json.modules" >/dev/null
[[ "$(wc -l < "$config_json.modules")" == "134" ]] || { echo "Caddy module count is invalid" >&2; exit 1; }

caddy_build_info="$(docker run --rm phase04d-caddy:stage1 caddy build-info)"
grep -Fq $'go\tgo1.26.5' <<<"$caddy_build_info"
grep -Fq $'path\tpaper-daily.local/caddy-build' <<<"$caddy_build_info"
grep -Fq $'dep\tgithub.com/caddyserver/caddy/v2\tv2.11.4' <<<"$caddy_build_info"
grep -Fq $'dep\tgolang.org/x/net\tv0.56.0' <<<"$caddy_build_info"
grep -Fq $'dep\tgolang.org/x/text\tv0.39.0' <<<"$caddy_build_info"
grep -Fq $'dep\tgoogle.golang.org/grpc\tv1.82.1' <<<"$caddy_build_info"

docker run --rm \
  -e ENVIRONMENT=test \
  -e DATABASE_URL=postgresql+psycopg://paper:test@127.0.0.1:1/paper_daily_test \
  -e REDIS_URL=redis://127.0.0.1:1/3 \
  -e CELERY_BROKER_URL=memory:// \
  -e CELERY_RESULT_BACKEND=cache+memory:// \
  -e AUDIT_IP_HASH_KEY=phase04d-preflight-audit-key-at-least-32-bytes \
  --entrypoint /workspace/apps/api/.venv/bin/python \
  phase04d-api:stage1 -c '
from app.tasks.celery_app import celery_app
expected={
 "dispatch-due-source-watches":("source.dispatch_due",60.0),
 "materialize-due-feeds":("feed.materialize_due",900.0),
 "recover-stale-source-watches":("source.recover_stale",300.0),
}
actual={name:(item["task"],float(item["schedule"])) for name,item in celery_app.conf.beat_schedule.items()}
assert actual == expected
print("scheduler_entries=3")
' > "$config_json.schedule"

selected_caddy="$repo_root/infra/caddy/$caddy_file"
docker run --rm \
  -e APP_DOMAIN="$app_domain" -e HTTPS_PORT="$https_port" \
  -e TLS_CONTACT_EMAIL="$(read_env TLS_CONTACT_EMAIL)" \
  -v "$selected_caddy:/etc/caddy/Caddyfile:ro" \
  -v "$repo_root/infra/caddy/Caddyfile.common:/etc/caddy/Caddyfile.common:ro" \
  phase04d-caddy:stage1 caddy validate --config /etc/caddy/Caddyfile --adapter caddyfile >/dev/null

cache_key="${trivy_db_digest#sha256:}"
cache_dir="${XDG_CACHE_HOME:-$HOME/.cache}/paper-daily/trivy/$cache_key"
marker="$cache_dir/paper-daily-db-lock.json"
[[ -f "$cache_dir/db/trivy.db" && -f "$cache_dir/db/metadata.json" && -f "$marker" ]] || { echo "Scanner lock cache is unavailable" >&2; exit 1; }
jq -e --arg scanner "$trivy_image" --arg version "$trivy_version" --arg repository "$trivy_db" --arg digest "$trivy_db_digest" \
  '.scannerImage==$scanner and .scannerVersion==$version and .databaseRepository==$repository and .databaseDigest==$digest and .schemaVersion==2' "$marker" >/dev/null
[[ "$(sha256sum "$cache_dir/db/trivy.db" | cut -d' ' -f1)" == "$(jq -r .databaseSha256 "$marker")" ]]
[[ "$(sha256sum "$cache_dir/db/metadata.json" | cut -d' ' -f1)" == "$(jq -r .metadataSha256 "$marker")" ]]
python3 - "$cache_dir/db/metadata.json" <<'PY'
import datetime as dt
import json
import pathlib
import sys
metadata=json.loads(pathlib.Path(sys.argv[1]).read_text())
assert metadata["Version"] == 2
assert dt.datetime.fromisoformat(metadata["NextUpdate"].replace("Z","+00:00")) > dt.datetime.now(dt.timezone.utc)
PY

rm -f "$config_json.modules" "$config_json.schedule"
printf 'preflight_mode=%s\n' "$mode"
printf 'preflight_project_valid=1\n'
printf 'preflight_secret_files=%s\n' "$secret_count"
printf 'preflight_image_versions=4\n'
printf 'preflight_web_package_managers=0\n'
printf 'preflight_caddy_modules=134\n'
printf 'preflight_scheduler_entries=3\n'
printf 'preflight_scanner_lock_valid=1\n'
printf 'preflight_caddy_valid=1\n'
