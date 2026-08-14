#!/usr/bin/env bash
set -euo pipefail

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$repo_root"

readonly acceptance_project='paper_daily_phase04d_acceptance'
readonly acceptance_database='paper_daily_phase04d_staging'
readonly acceptance_http_port='18086'
readonly acceptance_https_port='18444'
readonly acceptance_evidence='/tmp/paper-daily-phase04d-acceptance-evidence'
readonly acceptance_secrets='/tmp/paper-daily-phase04d-acceptance-secrets'

usage() {
  cat <<'EOF'
Usage:
  ./scripts/compliance-scan.sh
  ./scripts/compliance-scan.sh --mode current --env-file .env --project paper-daily-mvp
  ./scripts/compliance-scan.sh --mode acceptance --env-file .env.phase04d-staging \
    --project paper_daily_phase04d_acceptance \
    --evidence-dir /tmp/paper-daily-phase04d-acceptance-evidence

Runs count-only database, API/UI, Redis/Celery, log, source/evidence and dependency
compliance checks. Dependency audit findings are reported separately from scanner
execution failures. Secret values, paths, emails, cookies, tokens and URLs are never printed.
EOF
}

mode='current'
env_file='.env'
project='paper-daily-mvp'
evidence_dir=''
while (($#)); do
  case "$1" in
    --mode) mode="${2:-}"; shift 2 ;;
    --env-file) env_file="${2:-}"; shift 2 ;;
    --project) project="${2:-}"; shift 2 ;;
    --evidence-dir) evidence_dir="${2:-}"; shift 2 ;;
    --help|-h) usage; exit 0 ;;
    *) echo "Unknown option: $1" >&2; usage >&2; exit 2 ;;
  esac
done

[[ "$mode" == 'current' || "$mode" == 'acceptance' ]] || { echo 'Compliance mode is invalid' >&2; exit 2; }
[[ -f "$env_file" && ! -L "$env_file" ]] || { echo 'Compliance environment file is unavailable' >&2; exit 2; }
case "$project" in paper_daily|paper_daily_test|default|'') echo 'Compliance project is forbidden' >&2; exit 2 ;; esac
if [[ "$mode" == 'current' ]]; then
  [[ "$project" == 'paper-daily-mvp' && "$env_file" == '.env' ]] || { echo 'Current compliance identity is invalid' >&2; exit 2; }
  [[ -z "$evidence_dir" ]] || { echo 'Current compliance does not accept an evidence directory' >&2; exit 2; }
  compose_file='infra/docker-compose.yml'
  expected_database='paper_daily'
  redis_databases='0 1 2 3 4 5'
else
  [[ "$project" == "$acceptance_project" ]] || { echo 'Acceptance compliance project is invalid' >&2; exit 2; }
  [[ "$evidence_dir" == "$acceptance_evidence" ]] || { echo 'Acceptance evidence path is invalid' >&2; exit 2; }
  compose_file='infra/docker-compose.prod.yml'
  expected_database="$acceptance_database"
  redis_databases='0 1 2'
fi

for command in docker jq python3 curl uv awk; do
  command -v "$command" >/dev/null 2>&1 || { echo "missing_dependency_${command}=1"; exit 1; }
done
pnpm_bin="${PNPM_BIN:-$HOME/.nvm/versions/node/v24.18.1/bin/pnpm}"
[[ -x "$pnpm_bin" ]] || { echo 'missing_dependency_pnpm=1'; exit 1; }

read_env() {
  local key="$1"
  awk -F= -v key="$key" '$1 == key {sub(/^[^=]*=/, ""); gsub(/^[[:space:]]+|[[:space:]]+$/, ""); print; exit}' "$env_file"
}

postgres_user="$(read_env POSTGRES_USER)"
postgres_db="$(read_env POSTGRES_DB)"
postgres_user="${postgres_user:-paper_daily}"
postgres_db="${postgres_db:-paper_daily}"
[[ "$postgres_db" == "$expected_database" ]] || { echo 'Compliance database identity is invalid' >&2; exit 2; }

if [[ "$mode" == 'acceptance' ]]; then
  [[ "$(read_env PUBLIC_BIND_IP)" == '127.0.0.1' ]] || { echo 'Acceptance bind is invalid' >&2; exit 2; }
  [[ "$(read_env HTTP_PORT)" == "$acceptance_http_port" ]] || { echo 'Acceptance HTTP port is invalid' >&2; exit 2; }
  [[ "$(read_env HTTPS_PORT)" == "$acceptance_https_port" ]] || { echo 'Acceptance HTTPS port is invalid' >&2; exit 2; }
  [[ "$(read_env ARXIV_LIVE_ENABLED)" == 'false' ]] || { echo 'Acceptance arXiv live state is invalid' >&2; exit 2; }
  [[ -d "$evidence_dir" && ! -L "$evidence_dir" ]] || { echo 'Acceptance evidence is unavailable' >&2; exit 2; }
  for variable in POSTGRES_PASSWORD_FILE CROSSREF_CONTACT_EMAIL_FILE OPENALEX_API_KEY_FILE AUDIT_IP_HASH_KEY_FILE; do
    path="$(read_env "$variable")"
    [[ "$path" == "$acceptance_secrets"/* && -f "$path" && ! -L "$path" ]] || { echo 'Acceptance Secret metadata is invalid' >&2; exit 2; }
  done
fi

compose=(docker compose --env-file "$env_file" -p "$project" -f "$compose_file")
tmp_dir="$(mktemp -d)"
chmod 700 "$tmp_dir"
cleanup() { rm -rf -- "$tmp_dir"; }
trap cleanup EXIT INT TERM
failures=0

report_count() { printf '%s=%s\n' "$1" "$2"; }
require_zero() {
  local name="$1" count="$2"
  report_count "$name" "$count"
  if [[ "$count" != '0' ]]; then failures=$((failures + 1)); fi
}

project_count="$(docker compose ls --format json | jq -r --arg project "$project" '[.[]|select(.Name==$project)]|length')"
[[ "$project_count" == '1' ]] || { echo 'Compliance project is unavailable' >&2; exit 2; }
for service in api postgres redis; do
  id="$("${compose[@]}" ps -q "$service")"
  [[ -n "$id" && "$(docker inspect "$id" --format '{{.State.Running}}')" == 'true' ]] || { report_count "service_${service}_unavailable" 1; failures=$((failures + 1)); continue; }
  label="$(docker inspect "$id" --format '{{index .Config.Labels "com.docker.compose.project"}}')"
  [[ "$label" == "$project" ]] || { echo 'Compliance service label mismatch' >&2; exit 2; }
  report_count "service_${service}_unavailable" 0
done
(( failures == 0 )) || exit 1

psql_scalar() {
  local sql="$1"
  "${compose[@]}" exec -T postgres psql -v ON_ERROR_STOP=1 -U "$postgres_user" -d "$postgres_db" -Atc "$sql"
}

require_zero audit_unsafe_detail_rows "$(psql_scalar "SELECT count(*) FROM audit_logs WHERE safe_details::text ~* '(password|cookie|authorization|mailto|api[_-]?key|query=|resumptiontoken|https?://|@|condition_key|source_record_id)';")"
require_zero audit_unknown_detail_key_rows "$(psql_scalar "SELECT count(*) FROM audit_logs, LATERAL jsonb_object_keys(safe_details) AS key WHERE key NOT IN ('reason_code','result_status','source','watch_state','failure_kind','correction_status','role','recovery_status');")"
require_zero audit_invalid_ip_hash_rows "$(psql_scalar "SELECT count(*) FROM audit_logs WHERE ip_hash IS NOT NULL AND ip_hash !~ '^[0-9a-f]{64}$';")"
require_zero duplicate_admin_command_rows "$(psql_scalar "SELECT count(*) FROM (SELECT actor_user_id,idempotency_key FROM admin_commands GROUP BY 1,2 HAVING count(*) > 1) duplicates;")"
require_zero duplicate_active_recovery_rows "$(psql_scalar "SELECT count(*) FROM (SELECT source_run_failure_id FROM recovery_requests WHERE status IN ('pending','dispatched') GROUP BY 1 HAVING count(*) > 1) duplicates;")"
require_zero invalid_manual_pause_rows "$(psql_scalar "SELECT count(*) FROM source_watches WHERE pause_reason_code='admin_manual' AND resume_at IS NOT NULL;")"
require_zero forbidden_admin_schema_columns "$(psql_scalar "SELECT count(*) FROM information_schema.columns WHERE table_schema='public' AND table_name IN ('audit_logs','admin_commands','source_run_failures','recovery_requests') AND column_name IN ('query','url','payload','condition_key','source_record_id','message','raw_xml','email','password','credential');")"

if [[ "$mode" == 'current' ]]; then
  internal_metrics_status="$(curl -sS -o /dev/null -w '%{http_code}' http://127.0.0.1:8000/metrics || true)"
  public_base='http://127.0.0.1:8080'
else
  "${compose[@]}" cp reverse-proxy:/data/caddy/pki/authorities/local/root.crt "$tmp_dir/caddy-root.crt" >/dev/null
  internal_metrics_status="$("${compose[@]}" exec -T api python -c "import urllib.request; r=urllib.request.Request('http://127.0.0.1:8000/metrics',headers={'Host':'api'}); print(urllib.request.urlopen(r,timeout=3).status)" || true)"
  public_base='https://paper-daily.localhost:18444'
fi

public_status() {
  local path="$1"
  if [[ "$mode" == 'current' ]]; then
    curl -sS -o /dev/null -w '%{http_code}' "$public_base$path" || true
  else
    curl --noproxy '*' -sS --max-time 5 --cacert "$tmp_dir/caddy-root.crt" --resolve paper-daily.localhost:18444:127.0.0.1 -o /dev/null -w '%{http_code}' "$public_base$path" || true
  fi
}

host_metrics_status="$(public_status /metrics)"
privacy_status="$(public_status /privacy)"
sources_status="$(public_status /sources)"
admin_unauth_status="$(public_status /api/v1/admin/source-watches)"
for item in \
  "internal_metrics_non_200:$internal_metrics_status:200" \
  "host_metrics_non_404:$host_metrics_status:404" \
  "privacy_page_non_200:$privacy_status:200" \
  "sources_page_non_200:$sources_status:200" \
  "admin_unauth_non_401:$admin_unauth_status:401"; do
  name="${item%%:*}"; rest="${item#*:}"; actual="${rest%%:*}"; expected="${rest##*:}"
  require_zero "$name" "$([[ "$actual" == "$expected" ]] && echo 0 || echo 1)"
done

python3 - <<'PY' > "$tmp_dir/openapi-count"
import json
from pathlib import Path
schema=json.loads(Path('packages/api-client/openapi/openapi.json').read_text())
banned={'condition_key','source_record_id','message','query','url','payload','request_fingerprint','ip_hash','safe_details'}
count=0
for name,value in schema.get('components',{}).get('schemas',{}).items():
    if name.startswith(('Admin','Correction')):
        count += len(set(value.get('properties',{})) & banned)
print(count)
PY
require_zero openapi_banned_admin_field_rows "$(<"$tmp_dir/openapi-count")"

"${compose[@]}" exec -T api env PHASE04D_REDIS_DATABASES="$redis_databases" python - <<'PY' > "$tmp_dir/redis-count"
import asyncio,os,re
from redis.asyncio import Redis
async def main():
    hits=0
    email=re.compile(rb'[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}',re.I)
    markers=(b'password=',b'authorization:',b'cookie:',b'recommendation_query',b'user_query',b'condition_key',b'resumptiontoken',b'http://',b'https://')
    for database in map(int,os.environ['PHASE04D_REDIS_DATABASES'].split()):
        redis=Redis.from_url(f'redis://redis:6379/{database}',decode_responses=False)
        try:
            async for key in redis.scan_iter('*'):
                values=[key]
                kind=await redis.type(key)
                try:
                    if kind==b'string':
                        value=await redis.get(key); values.extend([value] if value is not None else [])
                    elif kind==b'hash':
                        for field,value in (await redis.hgetall(key)).items(): values.extend((field,value))
                    elif kind==b'list': values.extend(await redis.lrange(key,0,999))
                    elif kind==b'set': values.extend(await redis.smembers(key))
                    elif kind==b'zset': values.extend(await redis.zrange(key,0,999))
                    elif kind==b'stream':
                        for entry_id,fields in await redis.xrange(key,count=1000):
                            values.append(entry_id)
                            for field,value in fields.items(): values.extend((field,value))
                except Exception:
                    pass
                blob=b' '.join(values)
                if key != b'_kombu.binding.celery.pidbox':
                    hits += len(email.findall(blob))
                hits += sum(blob.lower().count(marker) for marker in markers)
        finally:
            await redis.aclose()
    print(hits)
asyncio.run(main())
PY
require_zero redis_sensitive_marker_hits "$(<"$tmp_dir/redis-count")"

log_services=(api worker)
if [[ "$mode" == 'current' ]]; then log_services+=(beat); else log_services+=(reverse-proxy); fi
"${compose[@]}" logs --since 24h --no-color "${log_services[@]}" > "$tmp_dir/runtime.log" 2>/dev/null || { report_count runtime_log_collection_failure 1; failures=$((failures + 1)); }

export COMPLIANCE_ENV_FILE="$env_file" COMPLIANCE_MODE="$mode" COMPLIANCE_EVIDENCE_DIR="$evidence_dir" COMPLIANCE_TMP_DIR="$tmp_dir"
python3 - <<'PY' > "$tmp_dir/content-counts"
import os,re
from pathlib import Path
env={}
for line in Path(os.environ['COMPLIANCE_ENV_FILE']).read_text().splitlines():
    if '=' in line and not line.lstrip().startswith('#'):
        key,value=line.split('=',1); env[key]=value.strip()
secret_values=[]
if os.environ['COMPLIANCE_MODE']=='acceptance':
    for key in ('POSTGRES_PASSWORD_FILE','CROSSREF_CONTACT_EMAIL_FILE','OPENALEX_API_KEY_FILE','AUDIT_IP_HASH_KEY_FILE'):
        path=Path(env[key]); secret_values.append(path.read_bytes().strip())
else:
    for key in ('POSTGRES_PASSWORD','CROSSREF_CONTACT_EMAIL','OPENALEX_API_KEY','AUDIT_IP_HASH_KEY'):
        value=env.get(key,'').encode()
        if value: secret_values.append(value)
email=re.compile(rb'[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}',re.I)
patterns=[
    re.compile(rb'-----BEGIN (?:RSA |EC |DSA |OPENSSH )?PRIVATE KEY-----'),
    re.compile(rb'(?i)(?:authorization|cookie|set-cookie|password|csrf|token)\s*[:=]'),
    re.compile(rb'https?://[^\s"<>]+'),
    re.compile(rb'ghp_[A-Za-z0-9]{36}'),
    re.compile(rb'AKIA[0-9A-Z]{16}'),
    re.compile(rb'eyJ[A-Za-z0-9_-]+\.eyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+'),
    re.compile(rb'sk_(?:live|test)_[A-Za-z0-9]{24,}'),
]

def count_blob(blob: bytes, include_email: bool=True) -> tuple[int,int]:
    markers=sum(len(pattern.findall(blob)) for pattern in patterns)
    if include_email: markers += len(email.findall(blob))
    exact=sum(blob.count(value) for value in secret_values if len(value)>=8)
    return markers,exact
log=Path(os.environ['COMPLIANCE_TMP_DIR'])/'runtime.log'
log_blob=log.read_bytes() if log.exists() else b''
if os.environ['COMPLIANCE_MODE']=='current':
    log_blob=log_blob.replace(b'Uvicorn running on http://0.0.0.0:8000 (Press CTRL+C to quit)',b'Uvicorn local startup banner')
log_markers,log_exact=count_blob(log_blob)
evidence_markers=evidence_exact=0
root_value=os.environ.get('COMPLIANCE_EVIDENCE_DIR','')
if root_value:
    root=Path(root_value)
    for path in root.rglob('*'):
        if path.is_file() and not path.is_symlink():
            markers,exact=count_blob(path.read_bytes())
            evidence_markers+=markers; evidence_exact+=exact
source_exact=source_patterns=0
source_patterns_compiled=[patterns[0],patterns[3],patterns[4],patterns[5],patterns[6]]
skip={'node_modules','.next','.venv','test-results','playwright-report','__pycache__'}
for root in (Path('apps/api/app'),Path('apps/web/src'),Path('infra'),Path('scripts'),Path('packages/api-client/src')):
    for path in root.rglob('*'):
        if not path.is_file() or path.is_symlink() or any(part in skip for part in path.parts): continue
        blob=path.read_bytes()
        source_exact += sum(blob.count(value) for value in secret_values if len(value)>=8)
        source_patterns += sum(len(pattern.findall(blob)) for pattern in source_patterns_compiled)
print(log_markers,log_exact,evidence_markers,evidence_exact,source_patterns,source_exact)
PY
read -r log_markers log_exact evidence_markers evidence_exact source_patterns source_exact < "$tmp_dir/content-counts"
require_zero runtime_log_prohibited_marker_hits "$log_markers"
require_zero runtime_log_exact_secret_hits "$log_exact"
if [[ "$mode" == 'acceptance' ]]; then
  require_zero evidence_prohibited_marker_hits "$evidence_markers"
  require_zero evidence_exact_secret_hits "$evidence_exact"
fi
require_zero production_secret_pattern_hits "$source_patterns"
require_zero exact_secret_source_hits "$source_exact"

set +e
"$pnpm_bin" --registry=https://registry.npmjs.org audit --json > "$tmp_dir/node-full.json"
node_full_status=$?
"$pnpm_bin" audit --prod --registry=https://registry.npmjs.org --json > "$tmp_dir/node-prod.json"
node_prod_status=$?
(
  cd apps/api
  uvx --from pip-audit pip-audit --format=json > "$tmp_dir/python.json" 2> "$tmp_dir/python.stderr"
)
python_status=$?
set -e

node_full_parse=0; node_prod_parse=0; python_parse=0
jq -e '.metadata.vulnerabilities|type=="object"' "$tmp_dir/node-full.json" >/dev/null 2>&1 || node_full_parse=1
jq -e '.metadata.vulnerabilities|type=="object"' "$tmp_dir/node-prod.json" >/dev/null 2>&1 || node_prod_parse=1
jq -e '.dependencies|type=="array"' "$tmp_dir/python.json" >/dev/null 2>&1 || python_parse=1
execution_failures=$(( node_full_status > 1 || node_prod_status > 1 || python_status > 1 || node_full_parse || node_prod_parse || python_parse ? 1 : 0 ))
report_count dependency_scanner_execution_failures "$execution_failures"
if (( execution_failures != 0 )); then
  failures=$((failures + 1))
else
  read -r node_full_critical node_full_high < <(jq -r '[.metadata.vulnerabilities.critical//0,.metadata.vulnerabilities.high//0]|@tsv' "$tmp_dir/node-full.json")
  read -r node_prod_critical node_prod_high < <(jq -r '[.metadata.vulnerabilities.critical//0,.metadata.vulnerabilities.high//0]|@tsv' "$tmp_dir/node-prod.json")
  python_vulnerable="$(jq '[.dependencies[].vulns[]?]|length' "$tmp_dir/python.json")"
  require_zero node_full_critical_advisories "$node_full_critical"
  require_zero node_full_high_advisories "$node_full_high"
  require_zero node_production_critical_advisories "$node_prod_critical"
  require_zero node_production_high_advisories "$node_prod_high"
  require_zero python_vulnerabilities "$python_vulnerable"
fi

report_count compliance_scan_failures "$failures"
(( failures == 0 ))
