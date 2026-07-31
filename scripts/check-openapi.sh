#!/usr/bin/env bash
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
tmp_dir="$(mktemp -d)"
trap 'rm -rf "$tmp_dir"' EXIT

cd "$root/apps/api"
uv run python ../../scripts/export-openapi.py "$tmp_dir/openapi.json"
cd "$root"
pnpm --filter @paper-daily/api-client exec openapi-typescript \
  "$tmp_dir/openapi.json" -o "$tmp_dir/schema.d.ts"

diff -u packages/api-client/openapi/openapi.json "$tmp_dir/openapi.json"
diff -u packages/api-client/src/schema.d.ts "$tmp_dir/schema.d.ts"
echo "OpenAPI artifacts are up to date."
