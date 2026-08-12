#!/usr/bin/env bash
set -euo pipefail

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$repo_root"

tmp_dir="$(mktemp -d)"
export COMPLIANCE_TMP_DIR="$tmp_dir"
trap 'rm -rf "$tmp_dir"' EXIT
failures=0

report_count() {
  local name="$1" count="$2"
  printf '%s=%s\n' "$name" "$count"
}

require_zero() {
  local name="$1" count="$2"
  report_count "$name" "$count"
  if [[ "$count" != "0" ]]; then
    failures=$((failures + 1))
  fi
}

for command in docker jq python3 curl git pnpm uv; do
  if ! command -v "$command" >/dev/null 2>&1; then
    report_count "missing_dependency_${command}" 1
    failures=$((failures + 1))
  else
    report_count "missing_dependency_${command}" 0
  fi
done
if (( failures > 0 )); then
  exit 1
fi
if [[ ! -f .env ]]; then
  report_count missing_local_env 1
  exit 1
fi
report_count missing_local_env 0

compose=(docker compose --env-file .env -f infra/docker-compose.yml)
postgres_user="$(awk -F= '$1 == "POSTGRES_USER" {print $2; exit}' .env)"
postgres_db="$(awk -F= '$1 == "POSTGRES_DB" {print $2; exit}' .env)"
postgres_user="${postgres_user:-paper_daily}"
postgres_db="${postgres_db:-paper_daily}"

for service in api postgres redis; do
  running="$(${compose[@]} ps --status running --services | awk -v target="$service" '$0 == target {count++} END {print count+0}')"
  if [[ "$running" != "1" ]]; then
    report_count "service_${service}_unavailable" 1
    failures=$((failures + 1))
  else
    report_count "service_${service}_unavailable" 0
  fi
done
if (( failures > 0 )); then
  exit 1
fi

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

internal_metrics_status="$(curl --silent --output /dev/null --write-out '%{http_code}' http://127.0.0.1:8000/metrics || true)"
host_metrics_status="$(curl --silent --output /dev/null --write-out '%{http_code}' http://127.0.0.1:8080/metrics || true)"
privacy_status="$(curl --silent --output /dev/null --write-out '%{http_code}' http://127.0.0.1:8080/privacy || true)"
sources_status="$(curl --silent --output /dev/null --write-out '%{http_code}' http://127.0.0.1:8080/sources || true)"
admin_unauth_status="$(curl --silent --output /dev/null --write-out '%{http_code}' http://127.0.0.1:8080/api/v1/admin/source-watches || true)"
report_count internal_metrics_non_200 "$([[ "$internal_metrics_status" == 200 ]] && echo 0 || echo 1)"
report_count host_metrics_non_404 "$([[ "$host_metrics_status" == 404 ]] && echo 0 || echo 1)"
report_count privacy_page_non_200 "$([[ "$privacy_status" == 200 ]] && echo 0 || echo 1)"
report_count sources_page_non_200 "$([[ "$sources_status" == 200 ]] && echo 0 || echo 1)"
report_count admin_unauth_non_401 "$([[ "$admin_unauth_status" == 401 ]] && echo 0 || echo 1)"
for status in "$internal_metrics_status:200" "$host_metrics_status:404" "$privacy_status:200" "$sources_status:200" "$admin_unauth_status:401"; do
  [[ "${status%%:*}" == "${status##*:}" ]] || failures=$((failures + 1))
done

python3 - <<'PY' > "$tmp_dir/openapi-count"
import json
from pathlib import Path
schema = json.loads(Path("packages/api-client/openapi/openapi.json").read_text())
banned = {"condition_key", "source_record_id", "message", "query", "url", "payload", "request_fingerprint", "ip_hash", "safe_details"}
count = 0
for name, value in schema.get("components", {}).get("schemas", {}).items():
    if name.startswith(("Admin", "Correction")):
        count += len(set(value.get("properties", {})) & banned)
print(count)
PY
require_zero openapi_banned_admin_field_rows "$(cat "$tmp_dir/openapi-count")"

"${compose[@]}" exec -T api python - <<'PY' > "$tmp_dir/redis-count"
import asyncio
from redis.asyncio import Redis

async def main() -> None:
    hits = 0
    for database in range(6):
        redis = Redis.from_url(f"redis://redis:6379/{database}", decode_responses=False)
        try:
            async for key in redis.scan_iter("*"):
                values = [key]
                key_type = await redis.type(key)
                try:
                    if key_type == b"string":
                        value = await redis.get(key)
                        if value is not None:
                            values.append(value)
                    elif key_type == b"hash":
                        for field, value in (await redis.hgetall(key)).items():
                            values.extend((field, value))
                    elif key_type == b"list":
                        values.extend(await redis.lrange(key, 0, 999))
                    elif key_type == b"set":
                        values.extend(await redis.smembers(key))
                    elif key_type == b"zset":
                        values.extend(await redis.zrange(key, 0, 999))
                    elif key_type == b"stream":
                        for entry_id, fields in await redis.xrange(key, count=1000):
                            values.append(entry_id)
                            for field, value in fields.items():
                                values.extend((field, value))
                except Exception:
                    pass
                blob = b" ".join(values).lower()
                hits += blob.count(b"@example.com")
                hits += blob.count(b"@example.test")
                hits += blob.count(b"recommendation_query")
                hits += blob.count(b"user_query")
                hits += blob.count(b"condition_key")
        finally:
            await redis.aclose()
    print(hits)

asyncio.run(main())
PY
require_zero redis_sensitive_marker_hits "$(cat "$tmp_dir/redis-count")"

for service in api worker beat; do
  docker logs --since 24h "paper-daily-mvp-${service}-1" >> "$tmp_dir/runtime.log" 2>&1 || failures=$((failures + 1))
done
python3 - <<'PY' > "$tmp_dir/log-count"
import os
from pathlib import Path
values = {}
for line in Path(".env").read_text().splitlines():
    if "=" in line and not line.lstrip().startswith("#"):
        key, value = line.split("=", 1)
        values[key] = value
secret = values.get("AUDIT_IP_HASH_KEY", "")
text = (Path(os.environ["COMPLIANCE_TMP_DIR"]) / "runtime.log").read_text(errors="ignore").lower()
hits = text.count("@example.com") + text.count("@example.test")
hits += text.count("password=") + text.count("authorization:")
if secret:
    hits += text.count(secret.lower())
print(hits)
PY
require_zero runtime_log_sensitive_marker_hits "$(cat "$tmp_dir/log-count")"

python3 - <<'PY' > "$tmp_dir/secret-counts"
import re
from pathlib import Path
values = {}
for line in Path(".env").read_text().splitlines():
    if "=" in line and not line.lstrip().startswith("#"):
        key, value = line.split("=", 1)
        values[key] = value
secret = values.get("AUDIT_IP_HASH_KEY", "")
secret_hits = 0
pattern_hits = 0
patterns = [
    re.compile(r"-----BEGIN (?:RSA |EC |DSA |OPENSSH )?PRIVATE KEY-----"),
    re.compile(r"ghp_[A-Za-z0-9]{36}"),
    re.compile(r"AKIA[0-9A-Z]{16}"),
    re.compile(r"eyJ[A-Za-z0-9_-]+\.eyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+"),
    re.compile(r"sk_(?:live|test)_[A-Za-z0-9]{24,}"),
]
skip = {"node_modules", ".next", ".venv", "test-results", "playwright-report", "__pycache__"}
for root in (Path("apps/api/app"), Path("apps/web/src"), Path("infra"), Path("scripts"), Path("packages/api-client/src")):
    for path in root.rglob("*"):
        if not path.is_file() or any(part in skip for part in path.parts):
            continue
        try:
            text = path.read_text()
        except (UnicodeDecodeError, OSError):
            continue
        if secret and secret in text:
            secret_hits += 1
        pattern_hits += sum(len(pattern.findall(text)) for pattern in patterns)
print(f"{len(secret.encode())} {secret_hits} {pattern_hits}")
PY
read -r audit_key_bytes exact_key_hits secret_pattern_hits < "$tmp_dir/secret-counts"
report_count audit_key_too_short "$(( audit_key_bytes < 32 ? 1 : 0 ))"
(( audit_key_bytes >= 32 )) || failures=$((failures + 1))
require_zero exact_audit_key_source_hits "$exact_key_hits"
require_zero production_secret_pattern_hits "$secret_pattern_hits"

set +e
pnpm --registry=https://registry.npmjs.org audit --audit-level=critical --json > "$tmp_dir/pnpm-audit.json"
pnpm_status=$?
(
  cd apps/api
  uvx --from pip-audit pip-audit --format=json > "$tmp_dir/pip-audit.json" 2> "$tmp_dir/pip-audit.stderr"
)
pip_status=$?
set -e
python3 - <<'PY' > "$tmp_dir/dependency-counts"
import json
import os
from pathlib import Path
root = Path(os.environ["COMPLIANCE_TMP_DIR"])
node = json.loads((root / "pnpm-audit.json").read_text())
python = json.loads((root / "pip-audit.json").read_text())
node_vulns = node.get("metadata", {}).get("vulnerabilities", {})
node_critical = int(node_vulns.get("critical", 0))
node_high = int(node_vulns.get("high", 0))
python_vulnerable = sum(1 for item in python.get("dependencies", []) if item.get("vulns"))
print(node_critical, node_high, python_vulnerable)
PY
read -r node_critical node_high python_vulnerable < "$tmp_dir/dependency-counts"
report_count node_high_advisories "$node_high"
require_zero node_critical_advisories "$node_critical"
require_zero python_vulnerable_dependencies "$python_vulnerable"
report_count dependency_scanner_failures "$(( pnpm_status != 0 || pip_status != 0 ? 1 : 0 ))"
if (( pnpm_status != 0 || pip_status != 0 )); then
  failures=$((failures + 1))
fi

report_count compliance_scan_failures "$failures"
(( failures == 0 ))
