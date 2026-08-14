#!/usr/bin/env bash
set -euo pipefail

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$repo_root"

readonly expected_project='paper_daily_phase04d_acceptance'
readonly expected_database='paper_daily_phase04d_staging'
readonly expected_http_port='18086'
readonly expected_https_port='18444'
readonly expected_secrets='/tmp/paper-daily-phase04d-acceptance-secrets'
readonly task_id='phase04d-worker-redelivery-0001'
readonly subscription_id='42000000-0000-4000-8000-000000000001'
readonly lock_application='phase04d-stage3-lock-holder'

usage() {
  cat <<'EOF'
Usage:
  ./scripts/failure-injection.sh --env-file <path> --project paper_daily_phase04d_acceptance
  ./scripts/failure-injection.sh --dry-run --env-file <path> --project paper_daily_phase04d_acceptance

Runs bounded Phase 04D acceptance-only worker-loss, Redis, PostgreSQL and migration
recovery rehearsals. It refuses current-runtime identities and prints counts/status only.
EOF
}

env_file=""
project=""
dry_run=false
while (($#)); do
  case "$1" in
    --env-file) env_file="${2:-}"; shift 2 ;;
    --project) project="${2:-}"; shift 2 ;;
    --dry-run) dry_run=true; shift ;;
    --help|-h) usage; exit 0 ;;
    *) echo "Unknown option: $1" >&2; usage >&2; exit 2 ;;
  esac
done

[[ -n "$env_file" && -n "$project" ]] || { usage >&2; exit 2; }
[[ -f "$env_file" && ! -L "$env_file" ]] || { echo "Environment file is unavailable" >&2; exit 2; }
[[ "$project" == "$expected_project" ]] || { echo "Failure project is forbidden" >&2; exit 2; }
case "$project" in paper-daily-mvp|paper_daily|paper_daily_test|default) echo "Failure project is forbidden" >&2; exit 2 ;; esac

read_env() {
  local key="$1"
  awk -F= -v key="$key" '$1 == key {sub(/^[^=]*=/, ""); gsub(/^[[:space:]]+|[[:space:]]+$/, ""); print; exit}' "$env_file"
}

[[ "$(read_env POSTGRES_DB)" == "$expected_database" ]] || { echo "Failure database is forbidden" >&2; exit 2; }
[[ "$(read_env PUBLIC_BIND_IP)" == "127.0.0.1" ]] || { echo "Failure bind is forbidden" >&2; exit 2; }
[[ "$(read_env HTTP_PORT)" == "$expected_http_port" ]] || { echo "Failure HTTP port is forbidden" >&2; exit 2; }
[[ "$(read_env HTTPS_PORT)" == "$expected_https_port" ]] || { echo "Failure HTTPS port is forbidden" >&2; exit 2; }
[[ "$(read_env ARXIV_LIVE_ENABLED)" == "false" ]] || { echo "arXiv live must remain disabled" >&2; exit 2; }
[[ "$(read_env CELERY_VISIBILITY_TIMEOUT_SECONDS)" == "10" ]] || { echo "Failure visibility timeout is invalid" >&2; exit 2; }
for variable in POSTGRES_PASSWORD_FILE CROSSREF_CONTACT_EMAIL_FILE OPENALEX_API_KEY_FILE AUDIT_IP_HASH_KEY_FILE; do
  path="$(read_env "$variable")"
  [[ "$path" == "$expected_secrets"/* ]] || { echo "Failure Secret path is forbidden" >&2; exit 2; }
done

if [[ "$dry_run" == true ]]; then
  printf 'dry_run_project_valid=1\n'
  printf 'dry_run_database_valid=1\n'
  printf 'dry_run_worker_task=subscription.match\n'
  printf 'dry_run_worker_signal=SIGKILL\n'
  printf 'dry_run_dependency_restarts=2\n'
  exit 0
fi

compose=(docker compose --env-file "$env_file" -p "$project" -f infra/docker-compose.prod.yml)
work="$(mktemp -d)"
chmod 700 "$work"
lock_active=false
cleanup() {
  if [[ "$lock_active" == true ]]; then
    psql_scalar "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE application_name='$lock_application' AND pid <> pg_backend_pid();" >/dev/null 2>&1 || true
  fi
  "${compose[@]}" start redis postgres worker >/dev/null 2>&1 || true
  rm -rf -- "$work"
}
trap cleanup EXIT INT TERM

project_count="$(docker compose ls --format json | jq -r --arg project "$project" '[.[]|select(.Name==$project)]|length')"
[[ "$project_count" == "1" ]] || { echo "Acceptance project is unavailable" >&2; exit 2; }
for service in postgres redis api worker web reverse-proxy; do
  id="$("${compose[@]}" ps -q "$service")"
  [[ -n "$id" ]] || { echo "Acceptance service is unavailable" >&2; exit 2; }
  label="$(docker inspect "$id" --format '{{index .Config.Labels "com.docker.compose.project"}}')"
  [[ "$label" == "$expected_project" ]] || { echo "Acceptance service label mismatch" >&2; exit 2; }
done
[[ -z "$("${compose[@]}" ps -q beat)" ]] || { echo "Beat must not run during failure rehearsal" >&2; exit 2; }

psql_scalar() {
  local sql="$1"
  "${compose[@]}" exec -T postgres sh -c 'psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Atc "$1"' sh "$sql"
}

snapshot() {
  local destination="$1"
  psql_scalar "SELECT json_build_object(
    'migration',(SELECT version_num FROM alembic_version),
    'users',(SELECT count(*) FROM users),
    'subscriptions',(SELECT count(*) FROM subscriptions),
    'papers',(SELECT count(*) FROM papers),
    'paper_source_records',(SELECT count(*) FROM paper_source_records),
    'paper_versions',(SELECT count(*) FROM paper_versions),
    'paper_relations',(SELECT count(*) FROM paper_relations),
    'subscription_matches',(SELECT count(*) FROM subscription_matches),
    'daily_feeds',(SELECT count(*) FROM daily_feeds),
    'feed_items',(SELECT count(*) FROM feed_items),
    'source_watches',(SELECT count(*) FROM source_watches),
    'source_checkpoints',(SELECT count(*) FROM source_checkpoints),
    'audit_logs',(SELECT count(*) FROM audit_logs),
    'correction_requests',(SELECT count(*) FROM correction_requests),
    'source_run_failures',(SELECT count(*) FROM source_run_failures),
    'recovery_requests',(SELECT count(*) FROM recovery_requests),
    'admin_commands',(SELECT count(*) FROM admin_commands)
  );" > "$destination"
}

snapshot "$work/before.json"
duplicates_before="$(psql_scalar "SELECT
  (SELECT count(*) FROM (SELECT subscription_id,paper_id,filter_version,classifier_version FROM subscription_matches GROUP BY 1,2,3,4 HAVING count(*)>1) d) +
  (SELECT count(*) FROM (SELECT subscription_id,feed_date FROM daily_feeds GROUP BY 1,2 HAVING count(*)>1) d) +
  (SELECT count(*) FROM (SELECT daily_feed_id,paper_id FROM feed_items GROUP BY 1,2 HAVING count(*)>1) d) +
  (SELECT count(*) FROM (SELECT daily_feed_id,rank FROM feed_items GROUP BY 1,2 HAVING count(*)>1) d);" )"
[[ "$duplicates_before" == "0" ]] || { echo "Acceptance state has duplicate rows" >&2; exit 1; }

# Hold the same transaction advisory key used by recompute_subscription_matches.
lock_sql="BEGIN; SELECT pg_advisory_xact_lock(hashtextextended('$subscription_id',0)); SELECT pg_sleep(600); COMMIT;"
"${compose[@]}" exec -T postgres sh -c '
  PGAPPNAME="$1" exec psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "$2"
' sh "$lock_application" "$lock_sql" >"$work/lock-holder.log" 2>&1 &
lock_client_pid=$!
lock_active=true
for _ in $(seq 1 30); do
  held="$(psql_scalar "SELECT count(*) FROM pg_locks l JOIN pg_stat_activity a ON a.pid=l.pid WHERE a.application_name='$lock_application' AND l.locktype='advisory' AND l.granted;")"
  [[ "$held" == "1" ]] && break
  kill -0 "$lock_client_pid" >/dev/null 2>&1 || break
  sleep 1
done
[[ "${held:-0}" == "1" ]] || { echo "Acceptance advisory lock was not acquired" >&2; exit 1; }

"${compose[@]}" exec -T api /workspace/apps/api/.venv/bin/python - <<PY >/dev/null
from app.tasks.celery_app import dispatch_task
dispatch_task("subscription.match", args=["$subscription_id"], task_id="$task_id")
PY

for _ in $(seq 1 60); do
  received_count="$("${compose[@]}" logs --no-color worker 2>/dev/null | grep -F "$task_id" | grep -Eci 'received' || true)"
  active_count="$("${compose[@]}" exec -T worker celery -A app.tasks.celery_app:celery_app inspect active --timeout 3 2>/dev/null | grep -Fc "$task_id" || true)"
  [[ "$received_count" -ge 1 && "$active_count" -ge 1 ]] && break
  sleep 1
done
[[ "${received_count:-0}" -ge 1 && "${active_count:-0}" -ge 1 ]] || { echo "Worker task did not block on the advisory lock" >&2; exit 1; }

worker_id="$("${compose[@]}" ps -q worker)"
worker_label="$(docker inspect "$worker_id" --format '{{index .Config.Labels "com.docker.compose.project"}}')"
[[ "$worker_label" == "$expected_project" ]] || { echo "Worker label mismatch" >&2; exit 2; }
restart_before="$(docker inspect "$worker_id" --format '{{.RestartCount}}')"
docker kill --signal KILL "$worker_id" >/dev/null
for _ in $(seq 1 30); do
  running="$(docker inspect "$worker_id" --format '{{.State.Running}}')"
  exit_code="$(docker inspect "$worker_id" --format '{{.State.ExitCode}}')"
  [[ "$running" == "false" && "$exit_code" == "137" ]] && break
  sleep 1
done
[[ "${running:-true}" == "false" && "${exit_code:-0}" == "137" ]] || { echo "Acceptance worker SIGKILL exit was not observed" >&2; exit 1; }
"${compose[@]}" start worker >/dev/null
for _ in $(seq 1 60); do
  running="$(docker inspect "$worker_id" --format '{{.State.Running}}')"
  [[ "$running" == "true" ]] && break
  sleep 1
done
[[ "${running:-false}" == "true" ]] || { echo "Acceptance worker did not restart" >&2; exit 1; }
restart_after="$(docker inspect "$worker_id" --format '{{.RestartCount}}')"

psql_scalar "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE application_name='$lock_application' AND pid <> pg_backend_pid();" >/dev/null
wait "$lock_client_pid" >/dev/null 2>&1 || true
lock_active=false
for _ in $(seq 1 180); do
  received_count="$("${compose[@]}" logs --no-color worker 2>/dev/null | grep -F "$task_id" | grep -Eci 'received' || true)"
  state="$("${compose[@]}" exec -T api /workspace/apps/api/.venv/bin/python - <<PY 2>/dev/null || true
from app.tasks.celery_app import celery_app
print(celery_app.AsyncResult("$task_id").state)
PY
)"
  [[ "$received_count" -ge 2 && "$state" == "SUCCESS" ]] && break
  sleep 1
done
[[ "${received_count:-0}" -ge 2 && "${state:-}" == "SUCCESS" ]] || { echo "Same task was not redelivered and completed" >&2; exit 1; }

duplicate_after_worker="$(psql_scalar "SELECT
  (SELECT count(*) FROM (SELECT subscription_id,paper_id,filter_version,classifier_version FROM subscription_matches GROUP BY 1,2,3,4 HAVING count(*)>1) d) +
  (SELECT count(*) FROM (SELECT subscription_id,feed_date FROM daily_feeds GROUP BY 1,2 HAVING count(*)>1) d) +
  (SELECT count(*) FROM (SELECT daily_feed_id,paper_id FROM feed_items GROUP BY 1,2 HAVING count(*)>1) d) +
  (SELECT count(*) FROM (SELECT daily_feed_id,rank FROM feed_items GROUP BY 1,2 HAVING count(*)>1) d);" )"
[[ "$duplicate_after_worker" == "0" ]] || { echo "Worker redelivery created duplicates" >&2; exit 1; }

"${compose[@]}" cp reverse-proxy:/data/caddy/pki/authorities/local/root.crt "$work/caddy-root.crt" >/dev/null
ready_status() {
  curl --noproxy '*' -sS --max-time 5 --cacert "$work/caddy-root.crt" --resolve paper-daily.localhost:18444:127.0.0.1 -o /dev/null -w '%{http_code}' https://paper-daily.localhost:18444/health/ready || true
}

redis_id="$("${compose[@]}" ps -q redis)"
[[ "$(docker inspect "$redis_id" --format '{{index .Config.Labels "com.docker.compose.project"}}')" == "$expected_project" ]]
"${compose[@]}" stop -t 1 redis >/dev/null
redis_503=0
for _ in $(seq 1 30); do [[ "$(ready_status)" == "503" ]] && { redis_503=1; break; }; sleep 1; done
[[ "$redis_503" == "1" ]] || { echo "Redis readiness degradation was not observed" >&2; exit 1; }
"${compose[@]}" start redis >/dev/null
redis_200=0
for _ in $(seq 1 60); do [[ "$(ready_status)" == "200" ]] && { redis_200=1; break; }; sleep 1; done
[[ "$redis_200" == "1" ]] || { echo "Redis readiness did not recover" >&2; exit 1; }

postgres_id="$("${compose[@]}" ps -q postgres)"
[[ "$(docker inspect "$postgres_id" --format '{{index .Config.Labels "com.docker.compose.project"}}')" == "$expected_project" ]]
"${compose[@]}" stop -t 1 postgres >/dev/null
postgres_503=0
for _ in $(seq 1 30); do [[ "$(ready_status)" == "503" ]] && { postgres_503=1; break; }; sleep 1; done
[[ "$postgres_503" == "1" ]] || { echo "PostgreSQL readiness degradation was not observed" >&2; exit 1; }
"${compose[@]}" start postgres >/dev/null
postgres_200=0
for _ in $(seq 1 60); do [[ "$(ready_status)" == "200" ]] && { postgres_200=1; break; }; sleep 1; done
[[ "$postgres_200" == "1" ]] || { echo "PostgreSQL readiness did not recover" >&2; exit 1; }

"${compose[@]}" run --rm --no-deps migrate >/dev/null
"${compose[@]}" run --rm --no-deps migrate >/dev/null
migration="$(psql_scalar 'SELECT version_num FROM alembic_version;')"
[[ "$migration" == "20260801_0007" ]] || { echo "Migration replay did not reach head" >&2; exit 1; }

snapshot "$work/after.json"
python3 - "$work/before.json" "$work/after.json" <<'PY'
import json,sys
before=json.load(open(sys.argv[1]))
after=json.load(open(sys.argv[2]))
assert before == after, {key:(before.get(key),after.get(key)) for key in before if before.get(key)!=after.get(key)}
PY

worker_health=0
for _ in $(seq 1 60); do
  status="$(docker inspect "$worker_id" --format '{{if .State.Health}}{{.State.Health.Status}}{{else}}none{{end}}')"
  [[ "$status" == "healthy" ]] && { worker_health=1; break; }
  sleep 1
done
[[ "$worker_health" == "1" ]] || { echo "Worker health did not recover" >&2; exit 1; }

printf 'failure_worker_first_receive=1\n'
printf 'failure_worker_sigkill_exit=137\n'
printf 'failure_worker_restart_count_delta=%s\n' "$((restart_after-restart_before))"
printf 'failure_worker_same_task_receives=%s\n' "$received_count"
printf 'failure_worker_final_state=SUCCESS\n'
printf 'failure_worker_duplicate_rows=%s\n' "$duplicate_after_worker"
printf 'failure_redis_observed_503=%s\n' "$redis_503"
printf 'failure_redis_recovered_200=%s\n' "$redis_200"
printf 'failure_postgres_observed_503=%s\n' "$postgres_503"
printf 'failure_postgres_recovered_200=%s\n' "$postgres_200"
printf 'failure_migration=%s\n' "$migration"
printf 'failure_acceptance_counts_equal=1\n'
