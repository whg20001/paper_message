#!/usr/bin/env bash
set -euo pipefail

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$repo_root"

TRIVY_IMAGE='aquasec/trivy@sha256:7228e304ae0f610a1fad937baa463598cadac0c2ac4027cc68f3a8b997115689'
TRIVY_VERSION='0.69.3'
TRIVY_DB='ghcr.io/aquasecurity/trivy-db@sha256:8a40991c4950c8bd75b7c01514d58d5bf00fc7af526432800d7e745aa0fa1c4c'
TRIVY_DB_DIGEST='sha256:8a40991c4950c8bd75b7c01514d58d5bf00fc7af526432800d7e745aa0fa1c4c'
TRIVY_TIMEOUT='15m'
TRIVY_DB_DOWNLOAD_ATTEMPTS=3
REDIS_IMAGE='redis:7.4-alpine@sha256:e7723ff73d963f5cc6d9c4643ea3d989527a402a319239054e9472a7fb9219a2'

usage() {
  cat <<'EOF'
Usage: ./scripts/security-scan.sh [--dependencies|--images|--all]

Runs fail-closed production dependency and image vulnerability scans.
The Trivy scanner image and vulnerability database manifest are immutable inputs.
The digest-keyed database cache is outside the repository and /tmp, and is reused
only while its lock marker, file hashes, schema and NextUpdate freshness validate.
Outputs only versions, digests, package/advisory identifiers and integer counts.
EOF
}

mode="all"
while (($#)); do
  case "$1" in
    --dependencies) mode="dependencies"; shift ;;
    --images) mode="images"; shift ;;
    --all) mode="all"; shift ;;
    --help|-h) usage; exit 0 ;;
    *) echo "Unknown option: $1" >&2; usage >&2; exit 2 ;;
  esac
done

for command in docker jq python3 sha256sum stat; do
  command -v "$command" >/dev/null 2>&1 || { echo "missing_dependency_${command}=1"; exit 1; }
done
pnpm_bin="${PNPM_BIN:-$HOME/.nvm/versions/node/v24.18.1/bin/pnpm}"
if [[ "$mode" != "images" ]]; then
  command -v uv >/dev/null 2>&1 || { echo "missing_dependency_uv=1"; exit 1; }
  [[ -x "$pnpm_bin" ]] || { echo "missing_dependency_pnpm=1"; exit 1; }
fi

tmp_dir="$(mktemp -d)"
cache_parent="${XDG_CACHE_HOME:-$HOME/.cache}/paper-daily/trivy"
cache_key="${TRIVY_DB_DIGEST#sha256:}"
cache_dir="$cache_parent/$cache_key"
cache_marker="$cache_dir/paper-daily-db-lock.json"
staging_dir=""
cleanup() {
  rm -rf -- "$tmp_dir"
  if [[ -n "$staging_dir" ]]; then
    rm -rf -- "$staging_dir"
  fi
}
trap cleanup EXIT
chmod 700 "$tmp_dir"
case "$cache_parent" in
  "$repo_root"|"$repo_root"/*|/tmp|/tmp/*)
    echo "trivy_cache_location_invalid=1"
    exit 1
    ;;
esac
[[ "$cache_parent" == /* ]] || { echo "trivy_cache_location_invalid=1"; exit 1; }
mkdir -p "$cache_parent"
chmod 700 "$cache_parent"
failures=0

report_count() {
  printf '%s=%s\n' "$1" "$2"
}

scan_dependencies() {
  local full_status prod_status python_status
  set +e
  "$pnpm_bin" audit --registry=https://registry.npmjs.org --json > "$tmp_dir/node-full.json"
  full_status=$?
  "$pnpm_bin" audit --prod --registry=https://registry.npmjs.org --json > "$tmp_dir/node-prod.json"
  prod_status=$?
  (
    cd apps/api
    uvx --from pip-audit pip-audit --format=json > "$tmp_dir/python.json"
  )
  python_status=$?
  set -e

  if ! jq -e '.metadata.vulnerabilities | type == "object"' "$tmp_dir/node-full.json" >/dev/null 2>&1 ||
     ! jq -e '.metadata.vulnerabilities | type == "object"' "$tmp_dir/node-prod.json" >/dev/null 2>&1 ||
     ! jq -e '.dependencies | type == "array"' "$tmp_dir/python.json" >/dev/null 2>&1; then
    report_count dependency_scanner_parse_failures 1
    failures=$((failures + 1))
    return
  fi

  local full_critical full_high prod_critical prod_high python_vulnerabilities
  read -r full_critical full_high < <(jq -r '[.metadata.vulnerabilities.critical // 0, .metadata.vulnerabilities.high // 0] | @tsv' "$tmp_dir/node-full.json")
  read -r prod_critical prod_high < <(jq -r '[.metadata.vulnerabilities.critical // 0, .metadata.vulnerabilities.high // 0] | @tsv' "$tmp_dir/node-prod.json")
  python_vulnerabilities="$(jq '[.dependencies[].vulns[]?] | length' "$tmp_dir/python.json")"

  report_count node_full_critical "$full_critical"
  report_count node_full_high "$full_high"
  report_count node_production_critical "$prod_critical"
  report_count node_production_high "$prod_high"
  report_count python_vulnerabilities "$python_vulnerabilities"
  report_count dependency_scanner_execution_failures "$(( full_status > 1 || prod_status > 1 || python_status > 1 ? 1 : 0 ))"

  if (( full_critical != 0 || full_high != 0 || prod_critical != 0 || prod_high != 0 || python_vulnerabilities != 0 || full_status > 1 || prod_status > 1 || python_status > 1 )); then
    failures=$((failures + 1))
  fi
}

validate_db_cache() {
  local candidate="$1"
  local marker="$candidate/paper-daily-db-lock.json"
  [[ -f "$candidate/db/trivy.db" && -f "$candidate/db/metadata.json" && -f "$marker" ]] || return 1
  [[ ! -L "$candidate/db/trivy.db" && ! -L "$candidate/db/metadata.json" && ! -L "$marker" ]] || return 1
  jq -e \
    --arg scanner "$TRIVY_IMAGE" \
    --arg version "$TRIVY_VERSION" \
    --arg repository "$TRIVY_DB" \
    --arg digest "$TRIVY_DB_DIGEST" \
    '.scannerImage == $scanner and .scannerVersion == $version and .databaseRepository == $repository and .databaseDigest == $digest and .schemaVersion == 2' \
    "$marker" >/dev/null || return 1
  jq -e '.Version == 2 and (.UpdatedAt | type == "string") and (.NextUpdate | type == "string")' "$candidate/db/metadata.json" >/dev/null || return 1
  [[ "$(sha256sum "$candidate/db/trivy.db" | cut -d' ' -f1)" == "$(jq -r '.databaseSha256' "$marker")" ]] || return 1
  [[ "$(sha256sum "$candidate/db/metadata.json" | cut -d' ' -f1)" == "$(jq -r '.metadataSha256' "$marker")" ]] || return 1
  [[ "$(jq -r '.UpdatedAt' "$candidate/db/metadata.json")" == "$(jq -r '.updatedAt' "$marker")" ]] || return 1
  [[ "$(jq -r '.NextUpdate' "$candidate/db/metadata.json")" == "$(jq -r '.nextUpdate' "$marker")" ]] || return 1
  python3 - "$candidate/db/metadata.json" <<'PY'
import datetime as dt
import json
import pathlib
import sys
metadata = json.loads(pathlib.Path(sys.argv[1]).read_text())
next_update = dt.datetime.fromisoformat(metadata["NextUpdate"].replace("Z", "+00:00"))
if next_update <= dt.datetime.now(dt.timezone.utc):
    raise SystemExit(1)
PY
}

write_db_marker() {
  local candidate="$1"
  local metadata="$candidate/db/metadata.json"
  jq -n \
    --arg scannerImage "$TRIVY_IMAGE" \
    --arg scannerVersion "$TRIVY_VERSION" \
    --arg databaseRepository "$TRIVY_DB" \
    --arg databaseDigest "$TRIVY_DB_DIGEST" \
    --arg databaseSha256 "$(sha256sum "$candidate/db/trivy.db" | cut -d' ' -f1)" \
    --arg metadataSha256 "$(sha256sum "$metadata" | cut -d' ' -f1)" \
    --arg updatedAt "$(jq -r '.UpdatedAt' "$metadata")" \
    --arg nextUpdate "$(jq -r '.NextUpdate' "$metadata")" \
    '{scannerImage:$scannerImage,scannerVersion:$scannerVersion,databaseRepository:$databaseRepository,databaseDigest:$databaseDigest,databaseSha256:$databaseSha256,metadataSha256:$metadataSha256,schemaVersion:2,updatedAt:$updatedAt,nextUpdate:$nextUpdate}' \
    > "$candidate/paper-daily-db-lock.json"
  chmod 600 "$candidate/paper-daily-db-lock.json"
}

download_db_cache() {
  local attempt uid gid
  uid="$(id -u)"
  gid="$(id -g)"
  for attempt in $(seq 1 "$TRIVY_DB_DOWNLOAD_ATTEMPTS"); do
    staging_dir="$(mktemp -d "$cache_parent/.${cache_key}.XXXXXX")"
    chmod 700 "$staging_dir"
    if docker run --rm \
      --user "$uid:$gid" \
      -e HOME=/trivy-home \
      -v "$staging_dir:/trivy-home/.cache/trivy" \
      "$TRIVY_IMAGE" image \
      --timeout "$TRIVY_TIMEOUT" \
      --skip-version-check \
      --db-repository "$TRIVY_DB" \
      --download-db-only --no-progress >/dev/null; then
      write_db_marker "$staging_dir"
      if validate_db_cache "$staging_dir"; then
        rm -rf -- "$cache_dir"
        mv "$staging_dir" "$cache_dir"
        staging_dir=""
        return 0
      fi
    fi
    rm -rf -- "$staging_dir"
    staging_dir=""
    report_count trivy_database_download_retry "$attempt"
  done
  return 1
}

ensure_trivy_inputs() {
  docker image inspect "$TRIVY_IMAGE" >/dev/null 2>&1 || docker pull "$TRIVY_IMAGE" >/dev/null
  local actual_version
  actual_version="$(docker run --rm "$TRIVY_IMAGE" version | awk '/^Version:/ {print $2; exit}')"
  [[ "$actual_version" == "$TRIVY_VERSION" ]] || { echo "trivy_version_mismatch=1"; return 1; }

  local cache_reused=1
  if ! validate_db_cache "$cache_dir"; then
    cache_reused=0
    download_db_cache || { echo "trivy_database_missing=1"; return 1; }
  fi
  validate_db_cache "$cache_dir" || { echo "trivy_database_invalid=1"; return 1; }

  printf 'trivy_version=%s\n' "$actual_version"
  printf 'trivy_image_digest=%s\n' "${TRIVY_IMAGE##*@}"
  printf 'trivy_db_digest=%s\n' "$TRIVY_DB_DIGEST"
  printf 'trivy_db_cache_reused=%s\n' "$cache_reused"
  jq -r '"trivy_db_schema=" + (.Version|tostring), "trivy_db_updated_at=" + .UpdatedAt, "trivy_db_next_update=" + .NextUpdate' "$cache_dir/db/metadata.json"
}

scan_images() {
  ensure_trivy_inputs || { failures=$((failures + 1)); return; }

  local image target
  for image in phase04d-api:stage1 phase04d-web:stage1 phase04d-postgres:stage1 phase04d-caddy:stage1; do
    if ! docker image inspect "$image" >/dev/null 2>&1; then
      target="${image//[:\/-]/_}"
      echo "missing_image_${target}=1"
      failures=$((failures + 1))
    fi
  done
  (( failures == 0 )) || return
  docker image inspect "$REDIS_IMAGE" >/dev/null 2>&1 || docker pull "$REDIS_IMAGE" >/dev/null

  local safe status critical high socket_gid uid gid
  socket_gid="$(stat -c %g /var/run/docker.sock)"
  uid="$(id -u)"
  gid="$(id -g)"
  for image in \
    phase04d-api:stage1 \
    phase04d-web:stage1 \
    phase04d-postgres:stage1 \
    phase04d-caddy:stage1 \
    "$REDIS_IMAGE"; do
    safe="$(printf '%s' "$image" | sha256sum | cut -c1-16)"
    set +e
    docker run --rm \
      --user "$uid:$gid" \
      --group-add "$socket_gid" \
      -e HOME=/trivy-home \
      -v /var/run/docker.sock:/var/run/docker.sock \
      -v "$cache_dir:/trivy-home/.cache/trivy" \
      "$TRIVY_IMAGE" image \
      --timeout "$TRIVY_TIMEOUT" \
      --skip-version-check \
      --offline-scan --skip-db-update --skip-java-db-update \
      --scanners vuln --severity CRITICAL,HIGH --format json "$image" \
      > "$tmp_dir/$safe.json"
    status=$?
    set -e
    if (( status != 0 )) || ! jq -e '.Results | type == "array"' "$tmp_dir/$safe.json" >/dev/null 2>&1; then
      report_count image_scanner_execution_failure 1
      failures=$((failures + 1))
      continue
    fi
    critical="$(jq '[.Results[]?.Vulnerabilities[]? | select(.Severity == "CRITICAL")] | length' "$tmp_dir/$safe.json")"
    high="$(jq '[.Results[]?.Vulnerabilities[]? | select(.Severity == "HIGH")] | length' "$tmp_dir/$safe.json")"
    target="${image%%@*}"
    target="${target//[:\/-]/_}"
    report_count "image_${target}_critical" "$critical"
    report_count "image_${target}_high" "$high"
    jq -r '.Results[]?.Vulnerabilities[]? | [.Severity,.VulnerabilityID,.PkgName,.InstalledVersion,(.FixedVersion // "none")] | @tsv' "$tmp_dir/$safe.json" | sort -u | sed 's/^/image_finding=/'
    if (( critical != 0 || high != 0 )); then
      failures=$((failures + 1))
    fi
  done
}

case "$mode" in
  dependencies) scan_dependencies ;;
  images) scan_images ;;
  all) scan_dependencies; scan_images ;;
esac

report_count security_scan_failures "$failures"
(( failures == 0 ))
