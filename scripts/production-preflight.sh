#!/usr/bin/env bash
set -euo pipefail

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$repo_root"

usage() {
  cat <<'EOF'
Usage: ./scripts/production-preflight.sh --env-file <path> --project <name> --mode <staging|server>

Validates the independent Production Compose, Caddy configuration, target isolation,
and file-backed Secret metadata. Secret values are never printed.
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
[[ -f "$env_file" ]] || { echo "Environment file is unavailable" >&2; exit 2; }
[[ "$mode" == "staging" || "$mode" == "server" ]] || { echo "Mode must be staging or server" >&2; exit 2; }
[[ "$project" =~ ^[a-zA-Z0-9][a-zA-Z0-9_-]+$ ]] || { echo "Project name is invalid" >&2; exit 2; }
case "$project" in
  paper-daily-mvp|paper_daily|paper_daily_test|default) echo "Project name is forbidden" >&2; exit 2 ;;
esac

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
  case "$port" in 8080|8000|3000|15432|16379) echo "Published port is forbidden" >&2; exit 2 ;; esac
done

if [[ "$mode" == "staging" ]]; then
  [[ "$project" == "paper_daily_phase04c_acceptance" ]] || { echo "Staging project is invalid" >&2; exit 2; }
  [[ "$bind_ip" == "127.0.0.1" ]] || { echo "Staging bind must be loopback" >&2; exit 2; }
  [[ "$http_port" == "18085" && "$https_port" == "18443" ]] || { echo "Staging ports are invalid" >&2; exit 2; }
  [[ "$app_domain" == "paper-daily.localhost" ]] || { echo "Staging domain is invalid" >&2; exit 2; }
  [[ "$caddy_file" == "Caddyfile.staging" ]] || { echo "Staging Caddyfile is invalid" >&2; exit 2; }
  [[ "$postgres_db" == "paper_daily_phase04c_staging" ]] || { echo "Staging database is invalid" >&2; exit 2; }
else
  [[ "$app_domain" != "localhost" && "$app_domain" != *.localhost ]] || { echo "Server domain is invalid" >&2; exit 2; }
  [[ "$app_domain" != "127.0.0.1" && "$app_domain" != "::1" ]] || { echo "Server domain is invalid" >&2; exit 2; }
  [[ "$http_port" == "80" && "$https_port" == "443" ]] || { echo "Server ports must be 80 and 443" >&2; exit 2; }
  [[ "$caddy_file" == "Caddyfile.server" ]] || { echo "Server Caddyfile is invalid" >&2; exit 2; }
  [[ -n "$(read_env TLS_CONTACT_EMAIL)" ]] || { echo "TLS_CONTACT_EMAIL is required in server mode" >&2; exit 2; }
fi

secret_count=0
for variable in POSTGRES_PASSWORD_FILE CROSSREF_CONTACT_EMAIL_FILE OPENALEX_API_KEY_FILE AUDIT_IP_HASH_KEY_FILE; do
  path="$(read_env "$variable")"
  [[ -n "$path" && "$path" == /* ]] || { echo "$variable must use an absolute host path" >&2; exit 2; }
  case "$path" in "$repo_root"/*) echo "$variable must be outside the repository" >&2; exit 2 ;; esac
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
python3 - "$config_json" <<'PY'
import json, sys
config=json.load(open(sys.argv[1]))
expected={"postgres","redis","migrate","api","worker","beat","web","reverse-proxy"}
services=config.get("services",{})
if set(services) != expected:
    raise SystemExit("Production service inventory is invalid")
for name, service in services.items():
    build=service.get("build")
    if build and build.get("target") != "production":
        raise SystemExit(f"{name} does not use the production target")
    command=" ".join(service.get("command") or [])
    if name in {"api","worker","beat"} and "alembic" in command:
        raise SystemExit(f"{name} must not run migrations")
    if name == "migrate":
        normalized=" ".join(command.split())
        if "alembic" not in normalized or "upgrade head" not in normalized:
            raise SystemExit("migrate command is invalid")
    if name not in {"migrate"}:
        for field in ("cpus","mem_limit","pids_limit"):
            if service.get(field) in (None, 0, "0"):
                raise SystemExit(f"{name} is missing {field}")
    env=service.get("environment") or {}
    forbidden={"DATABASE_URL","POSTGRES_PASSWORD","CROSSREF_CONTACT_EMAIL","OPENALEX_API_KEY","AUDIT_IP_HASH_KEY"}
    if forbidden.intersection(env):
        raise SystemExit(f"{name} renders a direct secret variable")
    for port in service.get("ports") or []:
        if name != "reverse-proxy":
            raise SystemExit(f"{name} publishes a host port")
beat=services["beat"]
if "scheduler" not in (beat.get("profiles") or []):
    raise SystemExit("Beat must use the scheduler profile")
if (services["api"].get("environment") or {}).get("ARXIV_LIVE_ENABLED") not in (False,"false"):
    raise SystemExit("arXiv live must be false")
print("compose_services=8")
print("published_services=1")
print("secret_values_rendered=0")
PY

caddy_image='caddy:2-alpine@sha256:5f5c8640aae01df9654968d946d8f1a56c497f1dd5c5cda4cf95ab7c14d58648'
docker run --rm \
  -e APP_DOMAIN="$app_domain" -e HTTPS_PORT="$https_port" \
  -e TLS_CONTACT_EMAIL="$(read_env TLS_CONTACT_EMAIL)" \
  -v "$repo_root/infra/caddy/$caddy_file:/etc/caddy/Caddyfile:ro" \
  -v "$repo_root/infra/caddy/Caddyfile.common:/etc/caddy/Caddyfile.common:ro" \
  "$caddy_image" caddy validate --config /etc/caddy/Caddyfile --adapter caddyfile >/dev/null

printf 'preflight_mode=%s\n' "$mode"
printf 'preflight_project_valid=1\n'
printf 'preflight_secret_files=%s\n' "$secret_count"
printf 'preflight_caddy_valid=1\n'
