#!/usr/bin/env bash
set -euo pipefail

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$repo_root"

readonly expected_project='paper_daily_phase04d_acceptance'
readonly expected_database='paper_daily_phase04d_staging'
readonly expected_http_port='18086'
readonly expected_https_port='18444'
readonly evidence_dir='/tmp/paper-daily-phase04d-acceptance-evidence'
readonly secrets_dir='/tmp/paper-daily-phase04d-acceptance-secrets'
readonly retained_harness="$repo_root/process/features/paper-daily-mvp/reports/harness/phase-04d"

usage() {
  cat <<'EOF'
Usage:
  ./scripts/smoke-production.sh --env-file <path> --project paper_daily_phase04d_acceptance
  ./scripts/smoke-production.sh --cleanup --env-file <path> --project paper_daily_phase04d_acceptance

Runs or cleans the isolated Phase 04D production acceptance project. Beat is never enabled.
Uses only the prebuilt and scanned phase04d-* images; it does not rebuild them.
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
[[ "$project" == "$expected_project" ]] || { echo "Smoke project is forbidden" >&2; exit 2; }
[[ -f "$env_file" && ! -L "$env_file" ]] || { echo "Environment file is unavailable" >&2; exit 2; }

compose=(docker compose --env-file "$env_file" -p "$project" -f infra/docker-compose.prod.yml)

read_env() {
  local key="$1"
  awk -F= -v key="$key" '$1 == key {sub(/^[^=]*=/, ""); gsub(/^[[:space:]]+|[[:space:]]+$/, ""); print; exit}' "$env_file"
}

assert_exact_identity() {
  [[ "$(read_env POSTGRES_DB)" == "$expected_database" ]] || { echo "Smoke database is forbidden" >&2; exit 2; }
  [[ "$(read_env PUBLIC_BIND_IP)" == "127.0.0.1" ]] || { echo "Smoke bind is forbidden" >&2; exit 2; }
  [[ "$(read_env HTTP_PORT)" == "$expected_http_port" ]] || { echo "Smoke HTTP port is forbidden" >&2; exit 2; }
  [[ "$(read_env HTTPS_PORT)" == "$expected_https_port" ]] || { echo "Smoke HTTPS port is forbidden" >&2; exit 2; }
  [[ "$(read_env ARXIV_LIVE_ENABLED)" == "false" ]] || { echo "arXiv live must remain disabled" >&2; exit 2; }
  for path in "$evidence_dir" "$secrets_dir"; do
    [[ "$path" == /tmp/paper-daily-phase04d-acceptance-* ]] || { echo "Smoke temporary path is forbidden" >&2; exit 2; }
  done
}

safe_cleanup() {
  assert_exact_identity
  local name label
  while read -r name; do
    [[ -z "$name" ]] && continue
    label="$(docker inspect "$name" --format '{{index .Config.Labels "com.docker.compose.project"}}')"
    [[ "$label" == "$expected_project" ]] || { echo "Cleanup label mismatch" >&2; return 2; }
  done < <(docker ps -a --filter "label=com.docker.compose.project=$expected_project" --format '{{.Names}}')
  "${compose[@]}" down -v --remove-orphans
  rm -rf -- "$evidence_dir" "$secrets_dir"
}

assert_exact_identity
if [[ "$cleanup" == true ]]; then
  safe_cleanup
  echo "cleanup_project_removed=1"
  exit 0
fi

for image in phase04d-api:stage1 phase04d-web:stage1 phase04d-postgres:stage1 phase04d-caddy:stage1; do
  docker image inspect "$image" >/dev/null 2>&1 || { echo "Pre-scanned image is unavailable" >&2; exit 1; }
done

if docker compose ls --format json | jq -e --arg project "$project" '.[] | select(.Name==$project)' >/dev/null; then
  echo "Acceptance project already exists; use --cleanup before a fresh smoke" >&2
  exit 2
fi
for volume in postgres-data redis-data caddy-data caddy-config; do
  docker volume inspect "${project}_${volume}" >/dev/null 2>&1 && { echo "Acceptance volume already exists" >&2; exit 2; }
done
for port in "$expected_http_port" "$expected_https_port"; do
  ss -ltnH | awk '{print $4}' | grep -Eq "(^|:)${port}$" && { echo "Acceptance port is already in use" >&2; exit 2; }
done
[[ ! -e "$evidence_dir" && ! -e "$secrets_dir" ]] || { echo "Acceptance temporary path already exists" >&2; exit 2; }

mkdir -p "$secrets_dir" "$evidence_dir" "$retained_harness"
chmod 700 "$secrets_dir" "$evidence_dir"
umask 077
python3 - "$secrets_dir" <<'PY'
from pathlib import Path
import secrets
import sys
root=Path(sys.argv[1])
values={
    "postgres_password": secrets.token_urlsafe(36),
    "crossref_contact_email": f"phase04d-contact-{secrets.token_hex(8)}@example.com",
    "openalex_api_key": secrets.token_urlsafe(32),
    "audit_ip_hash_key": secrets.token_hex(32),
    "fixture_user_email": f"phase04d-reader-{secrets.token_hex(8)}@example.com",
    "fixture_user_password": secrets.token_urlsafe(24) + " A9!",
    "fixture_admin_email": f"phase04d-admin-{secrets.token_hex(8)}@example.com",
    "fixture_admin_password": secrets.token_urlsafe(24) + " B8!",
}
for name,value in values.items():
    path=root/name
    path.write_text(value)
    path.chmod(0o600)
PY

docker run --rm \
  -v "$secrets_dir:/secrets" \
  phase04d-postgres:stage1 \
  sh -c 'chown 10001 /secrets/* && chmod 640 /secrets/*'

./scripts/production-preflight.sh --env-file "$env_file" --project "$project" --mode staging
"${compose[@]}" up -d --no-build

services="$(${compose[@]} ps --status running --services | sort)"
for required in api postgres redis reverse-proxy web worker; do
  grep -qx "$required" <<<"$services" || { echo "Required acceptance service is not running" >&2; exit 1; }
done
if grep -qx beat <<<"$services"; then
  echo "Beat must not run in acceptance" >&2
  exit 1
fi
[[ "$(${compose[@]} ps -a --services --filter status=exited | grep -cx migrate || true)" == "1" ]] || { echo "Initial migration service did not complete" >&2; exit 1; }

"${compose[@]}" run --rm --no-deps migrate >/dev/null
migration="$(${compose[@]} exec -T postgres sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Atc "SELECT version_num FROM alembic_version"')"
[[ "$migration" == "20260801_0007" ]] || { echo "Migration head is invalid" >&2; exit 1; }

"${compose[@]}" run --rm --no-deps \
  --user "$(id -u):$(id -g)" \
  -v "$secrets_dir:/phase04d-seed:ro" \
  api /workspace/apps/api/.venv/bin/python - <<'PY' > "$evidence_dir/seed-counts.txt"
import asyncio
import uuid
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

from sqlalchemy import text

from app.core.config import get_settings
from app.core.database import create_database_engine, create_session_factory
from app.models.correction_request import CorrectionRequest
from app.models.feed import DailyFeed, FeedItem
from app.models.journal import Journal, JournalISSN
from app.models.paper import Paper, PaperKeyword, PaperSourceRecord
from app.models.paper_version import PaperVersion
from app.models.source_watch import SourceCheckpoint, SourceWatch, SubscriptionWatch
from app.models.subscription import Subscription, SubscriptionJournal, SubscriptionSource
from app.models.subscription_filter import SubscriptionFilter, SubscriptionTaxonomyFilter
from app.models.subscription_match import SubscriptionMatch
from app.models.taxonomy import PaperTopic, TaxonomyNode
from app.models.user import User
from app.security.passwords import hash_password
from app.services.matching import CLASSIFIER_VERSION

ROOT=Path('/phase04d-seed')
USER_ID=uuid.UUID('41000000-0000-4000-8000-000000000001')
ADMIN_ID=uuid.UUID('41000000-0000-4000-8000-000000000002')
JOURNAL_SUB=uuid.UUID('42000000-0000-4000-8000-000000000001')
PREPRINT_SUB=uuid.UUID('42000000-0000-4000-8000-000000000002')
CORRECTION_ID=uuid.UUID('43000000-0000-4000-8000-000000000001')

async def main() -> None:
    settings=get_settings()
    engine=create_database_engine(settings.database_url)
    session_factory=create_session_factory(engine)
    try:
        async with engine.begin() as connection:
            database=await connection.scalar(text('SELECT current_database()'))
            if database != 'paper_daily_phase04d_staging':
                raise RuntimeError('seed database identity mismatch')
            await connection.execute(text(
                'TRUNCATE recovery_requests, source_run_failures, admin_commands, audit_logs, '
                'correction_requests, paper_relations, feed_items, daily_feeds, subscription_matches, '
                'subscription_taxonomy_filters, subscription_filters, paper_topics, paper_versions, '
                'taxonomy_nodes, paper_id_aliases, paper_identifiers, journal_source_identifiers, '
                'task_failures, paper_keywords, paper_authors, paper_source_records, papers, '
                'source_checkpoints, subscription_watches, source_watches, subscription_journals, '
                'subscription_sources, subscriptions, journal_issns, journals, user_sessions, users '
                'RESTART IDENTITY CASCADE'
            ))
        async with session_factory() as db:
            user_email=(ROOT/'fixture_user_email').read_text().strip()
            admin_email=(ROOT/'fixture_admin_email').read_text().strip()
            user=User(id=USER_ID,email=user_email,password_hash=hash_password((ROOT/'fixture_user_password').read_text().strip(),email=user_email),role='user')
            admin=User(id=ADMIN_ID,email=admin_email,password_hash=hash_password((ROOT/'fixture_admin_password').read_text().strip(),email=admin_email),role='admin')
            journal=Journal(display_name='Phase 04D Systems Journal',publisher='Public Metadata Press',canonical_issn='2049-3630')
            db.add_all([user,admin,journal]); await db.flush()
            db.add(JournalISSN(issn='2049-3630',journal_id=journal.id,media_type='electronic',source='crossref'))
            journal_sub=Subscription(id=JOURNAL_SUB,user_id=USER_ID,name='Phase 04D resilient systems',subscription_type='journal',match_mode='broad',enabled=True,timezone='UTC',daily_item_limit=20,filter_version=1,configuration_status='ready')
            preprint_sub=Subscription(id=PREPRINT_SUB,user_id=USER_ID,name='Phase 04D preprint systems',subscription_type='preprint',match_mode='focused',enabled=True,timezone='UTC',daily_item_limit=20,filter_version=1,configuration_status='ready')
            db.add_all([journal_sub,preprint_sub]); await db.flush()
            db.add_all([
                SubscriptionSource(subscription_id=JOURNAL_SUB,source_platform='crossref'),
                SubscriptionSource(subscription_id=JOURNAL_SUB,source_platform='openalex'),
                SubscriptionSource(subscription_id=PREPRINT_SUB,source_platform='arxiv'),
                SubscriptionJournal(subscription_id=JOURNAL_SUB,journal_id=journal.id),
                SubscriptionFilter(subscription_id=JOURNAL_SUB,filter_type='include_keyword',raw_value='resilient',normalized_value='resilient'),
                SubscriptionFilter(subscription_id=PREPRINT_SUB,filter_type='include_keyword',raw_value='fault tolerance',normalized_value='fault tolerance'),
            ])
            group=TaxonomyNode(source_platform='arxiv',node_type='group',source_id='group:cs',display_name='Computer Science',parent_id=None,catalog_version='phase04d',active=True)
            db.add(group); await db.flush()
            category=TaxonomyNode(source_platform='arxiv',node_type='category',source_id='cs.DC',display_name='Distributed, Parallel, and Cluster Computing',parent_id=group.id,catalog_version='phase04d',active=True)
            db.add(category); await db.flush()
            db.add(SubscriptionTaxonomyFilter(subscription_id=PREPRINT_SUB,taxonomy_node_id=category.id,display_name_snapshot=category.display_name))
            journal_paper=Paper(doi='10.5555/phase04d.1',title='Phase 04D resilient research systems',normalized_title='phase 04d resilient research systems',journal_id=journal.id,container_title=journal.display_name,work_type='journal-article',issued_date='2026-08-13',published_date='2026-08-13',published_online_date='2026-08-13',published_print_date=None,volume='1',issue='1',pages='1-10',article_number=None,official_url='https://doi.org/10.5555/phase04d.1',record_kind='journal_article')
            preprint=Paper(doi=None,title='Fault tolerance for public metadata pipelines',normalized_title='fault tolerance for public metadata pipelines',journal_id=None,container_title='arXiv',work_type='preprint',issued_date='2026-08-13',published_date='2026-08-13',published_online_date=None,published_print_date=None,volume=None,issue=None,pages=None,article_number=None,official_url='https://arxiv.org/abs/2608.00001',record_kind='preprint',first_submitted_at=datetime(2026,8,13,tzinfo=UTC),latest_revision_at=datetime(2026,8,13,tzinfo=UTC))
            db.add_all([journal_paper,preprint]); await db.flush()
            db.add_all([
                PaperSourceRecord(paper_id=journal_paper.id,source_platform='crossref',source_record_id='10.5555/phase04d.1',source_status='active',raw_metadata={'DOI':'10.5555/phase04d.1','title':['Phase 04D resilient research systems']},source_created_at=None,source_deposited_at=None,source_indexed_at=None,source_updated_at=None),
                PaperSourceRecord(paper_id=preprint.id,source_platform='arxiv',source_record_id='2608.00001',source_status='active',raw_metadata={'id':'2608.00001','title':'Fault tolerance for public metadata pipelines','categories':['cs.DC'],'versions':[{'version_label':'v1','version_number':1,'submitted_at':'2026-08-13T00:00:00Z'}]},source_created_at=None,source_deposited_at=None,source_indexed_at=None,source_updated_at=None),
                PaperKeyword(paper_id=journal_paper.id,value='resilient',normalized_value='resilient',keyword_type='subject',source_platform='crossref'),
                PaperKeyword(paper_id=preprint.id,value='fault tolerance',normalized_value='fault tolerance',keyword_type='subject',source_platform='arxiv'),
                PaperVersion(paper_id=preprint.id,source_platform='arxiv',version_number=1,version_label='v1',submitted_at=datetime(2026,8,13,tzinfo=UTC)),
                PaperTopic(paper_id=preprint.id,taxonomy_node_id=category.id,source_platform='arxiv',score=None),
            ]); await db.flush()
            journal_match=SubscriptionMatch(subscription_id=JOURNAL_SUB,paper_id=journal_paper.id,filter_version=1,classifier_version=CLASSIFIER_VERSION,score=5,matched_rules=[{'rule':'title_token','value':'resilient','score':3}])
            preprint_match=SubscriptionMatch(subscription_id=PREPRINT_SUB,paper_id=preprint.id,filter_version=1,classifier_version=CLASSIFIER_VERSION,score=8,matched_rules=[{'rule':'title_phrase','value':'fault tolerance','score':5},{'rule':'arxiv_category','taxonomy_node_id':category.id,'category_code':'cs.DC','category_name':category.display_name,'score':3}])
            db.add_all([journal_match,preprint_match]); await db.flush()
            journal_feed=DailyFeed(subscription_id=JOURNAL_SUB,feed_date=date(2026,8,13),timezone='UTC',filter_version=1,classifier_version=CLASSIFIER_VERSION,status='ready',materialized_at=datetime.now(UTC),last_error_code=None,last_error_message=None)
            preprint_feed=DailyFeed(subscription_id=PREPRINT_SUB,feed_date=date(2026,8,13),timezone='UTC',filter_version=1,classifier_version=CLASSIFIER_VERSION,status='ready',materialized_at=datetime.now(UTC),last_error_code=None,last_error_message=None)
            db.add_all([journal_feed,preprint_feed]); await db.flush()
            version_id=await db.scalar(text("SELECT id FROM paper_versions WHERE paper_id=:paper_id AND version_number=1"),{'paper_id':preprint.id})
            db.add_all([
                FeedItem(daily_feed_id=journal_feed.id,paper_id=journal_paper.id,paper_version_id=None,rank=1,score=5,reason_snapshot=journal_match.matched_rules),
                FeedItem(daily_feed_id=preprint_feed.id,paper_id=preprint.id,paper_version_id=version_id,rank=1,score=8,reason_snapshot=preprint_match.matched_rules),
            ])
            now=datetime.now(UTC)
            crossref_watch=SourceWatch(source_platform='crossref',watch_type='journal',condition_key='journal:phase04d-crossref',journal_id=journal.id,poll_interval_seconds=3600,next_run_at=now+timedelta(days=1),enabled=False)
            openalex_watch=SourceWatch(source_platform='openalex',watch_type='journal',condition_key='journal:phase04d-openalex',journal_id=journal.id,poll_interval_seconds=10800,next_run_at=now+timedelta(days=1),enabled=False)
            arxiv_watch=SourceWatch(source_platform='arxiv',watch_type='category',condition_key='category:cs.DC',journal_id=None,poll_interval_seconds=86400,next_run_at=now+timedelta(days=1),enabled=False)
            db.add_all([crossref_watch,openalex_watch,arxiv_watch]); await db.flush()
            for watch in (crossref_watch,openalex_watch,arxiv_watch):
                db.add(SourceCheckpoint(source_watch_id=watch.id,consecutive_errors=0,bootstrap_complete=False))
            db.add_all([
                SubscriptionWatch(subscription_id=JOURNAL_SUB,source_watch_id=crossref_watch.id),
                SubscriptionWatch(subscription_id=JOURNAL_SUB,source_watch_id=openalex_watch.id),
                SubscriptionWatch(subscription_id=PREPRINT_SUB,source_watch_id=arxiv_watch.id),
                CorrectionRequest(id=CORRECTION_ID,user_id=USER_ID,paper_id=journal_paper.id,field_name='title',claimed_value='Phase 04D resilient research systems',reason='Fixture correction state for isolated acceptance validation.',status='pending'),
            ])
            await db.commit()
            counts=(await db.execute(text("SELECT (SELECT count(*) FROM users),(SELECT count(*) FROM subscriptions),(SELECT count(*) FROM papers),(SELECT count(*) FROM source_watches WHERE enabled),(SELECT count(*) FROM daily_feeds),(SELECT count(*) FROM feed_items),(SELECT count(*) FROM correction_requests)"))).one()
            print('seed_users=%d\nseed_subscriptions=%d\nseed_papers=%d\nseed_enabled_watches=%d\nseed_daily_feeds=%d\nseed_feed_items=%d\nseed_corrections=%d' % tuple(counts))
    finally:
        await engine.dispose()

asyncio.run(main())
PY

enabled_watches="$(${compose[@]} exec -T postgres sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Atc "SELECT count(*) FROM source_watches WHERE enabled"')"
active_arxiv="$(${compose[@]} exec -T postgres sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Atc "SELECT count(*) FROM source_watches WHERE enabled AND source_platform='"'"'arxiv'"'"'"')"
[[ "$enabled_watches" == "0" && "$active_arxiv" == "0" ]] || { echo "Acceptance source Watch state is unsafe" >&2; exit 1; }

"${compose[@]}" cp reverse-proxy:/data/caddy/pki/authorities/local/root.crt "$evidence_dir/caddy-root.crt" >/dev/null
chmod 600 "$evidence_dir/caddy-root.crt"

http_status="$(curl --noproxy '*' -sS --resolve paper-daily.localhost:18086:127.0.0.1 -o /dev/null -w '%{http_code}' http://paper-daily.localhost:18086/)"
[[ "$http_status" =~ ^30[1278]$ ]] || { echo "HTTP redirect failed" >&2; exit 1; }
headers_file="$evidence_dir/headers.txt"
curl --noproxy '*' -sS --cacert "$evidence_dir/caddy-root.crt" --resolve paper-daily.localhost:18444:127.0.0.1 -D "$headers_file" -o /dev/null https://paper-daily.localhost:18444/
for header in strict-transport-security content-security-policy permissions-policy x-content-type-options x-frame-options referrer-policy x-request-id; do
  grep -qi "^${header}:" "$headers_file" || { echo "Required security header is missing" >&2; exit 1; }
done

public_metrics="$(curl --noproxy '*' -sS --cacert "$evidence_dir/caddy-root.crt" --resolve paper-daily.localhost:18444:127.0.0.1 -o /dev/null -w '%{http_code}' https://paper-daily.localhost:18444/metrics)"
internal_metrics="$(${compose[@]} exec -T api python -c "import urllib.request; request=urllib.request.Request('http://127.0.0.1:8000/metrics', headers={'Host':'api'}); print(urllib.request.urlopen(request, timeout=3).status)")"
production_docs="$(curl --noproxy '*' -sS --cacert "$evidence_dir/caddy-root.crt" --resolve paper-daily.localhost:18444:127.0.0.1 -o /dev/null -w '%{http_code}' https://paper-daily.localhost:18444/api/docs)"
[[ "$public_metrics" == "404" && "$internal_metrics" == "200" && "$production_docs" == "404" ]] || { echo "Production route exposure is invalid" >&2; exit 1; }

client_request_id='attacker@example.invalid'
returned_request_id="$(curl --noproxy '*' -sS --cacert "$evidence_dir/caddy-root.crt" --resolve paper-daily.localhost:18444:127.0.0.1 -H "X-Request-ID: $client_request_id" -D - -o /dev/null https://paper-daily.localhost:18444/health/live | awk 'BEGIN{IGNORECASE=1} /^x-request-id:/ {gsub(/\r/,""); print $2; exit}')"
[[ "$returned_request_id" =~ ^[0-9a-f-]{36}$ && "$returned_request_id" != "$client_request_id" ]] || { echo "Request ID replacement failed" >&2; exit 1; }

users_before="$(${compose[@]} exec -T postgres sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Atc "SELECT count(*) FROM users"')"
head -c 65536 /dev/zero > "$evidence_dir/boundary-body.bin"
boundary_status="$(curl --noproxy '*' -sS --cacert "$evidence_dir/caddy-root.crt" --resolve paper-daily.localhost:18444:127.0.0.1 -o /dev/null -w '%{http_code}' -H 'Content-Type: application/json' --data-binary @"$evidence_dir/boundary-body.bin" https://paper-daily.localhost:18444/api/v1/auth/register)"
head -c 65537 /dev/zero > "$evidence_dir/overflow-body.bin"
overflow_status="$(curl --noproxy '*' -sS --cacert "$evidence_dir/caddy-root.crt" --resolve paper-daily.localhost:18444:127.0.0.1 -o "$evidence_dir/overflow.json" -w '%{http_code}' -H 'Content-Type: application/json' --data-binary @"$evidence_dir/overflow-body.bin" https://paper-daily.localhost:18444/api/v1/auth/register)"
[[ "$boundary_status" != "413" && "$overflow_status" == "413" ]] || { echo "Request body boundary failed" >&2; exit 1; }
python3 - "$evidence_dir/overflow.json" <<'PY'
import json,sys,uuid
payload=json.load(open(sys.argv[1]))
assert payload['error']['code']=='request_too_large'
uuid.UUID(payload['error']['request_id'])
PY
users_after="$(${compose[@]} exec -T postgres sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Atc "SELECT count(*) FROM users"')"
[[ "$users_before" == "$users_after" ]] || { echo "Body boundary mutated protected state" >&2; exit 1; }
rm -f "$evidence_dir/boundary-body.bin" "$evidence_dir/overflow-body.bin" "$evidence_dir/overflow.json"

log_file="$evidence_dir/services.log"
"${compose[@]}" logs --no-color api worker reverse-proxy > "$log_file"
source_poll_count="$(grep -Eci 'source\.poll.*(received|succeeded|failed|retry)|task.*source\.poll|source_poll.*(completed|failed|retry)' "$log_file" || true)"
traceback_count="$(grep -Eci 'traceback' "$log_file" || true)"
[[ "$source_poll_count" == "0" && "$traceback_count" == "0" ]] || { echo "Controlled acceptance log window is not clean" >&2; exit 1; }

export E2E_BASE_URL='https://paper-daily.localhost:18444'
export E2E_IGNORE_HTTPS_ERRORS='true'
export E2E_FIXTURE_USER_EMAIL="$(<"$secrets_dir/fixture_user_email")"
export E2E_FIXTURE_USER_PASSWORD="$(<"$secrets_dir/fixture_user_password")"
export E2E_FIXTURE_ADMIN_EMAIL="$(<"$secrets_dir/fixture_admin_email")"
export E2E_FIXTURE_ADMIN_PASSWORD="$(<"$secrets_dir/fixture_admin_password")"
source "$HOME/.nvm/nvm.sh"
nvm use >/dev/null
pnpm --filter @paper-daily/web test:e2e --grep '@phase04d|@a11y'
unset E2E_FIXTURE_USER_EMAIL E2E_FIXTURE_USER_PASSWORD E2E_FIXTURE_ADMIN_EMAIL E2E_FIXTURE_ADMIN_PASSWORD

rm -f "$log_file" "$headers_file" "$evidence_dir/caddy-root.crt"
printf 'smoke_migration=%s\n' "$migration"
printf 'smoke_services_running=6\n'
printf 'smoke_beat_running=0\n'
printf 'smoke_enabled_watches=%s\n' "$enabled_watches"
printf 'smoke_active_arxiv_watches=%s\n' "$active_arxiv"
printf 'smoke_http_redirect=%s\n' "$http_status"
printf 'smoke_public_metrics=%s\n' "$public_metrics"
printf 'smoke_internal_metrics=%s\n' "$internal_metrics"
printf 'smoke_production_docs=%s\n' "$production_docs"
printf 'smoke_body_boundary=%s\n' "$boundary_status"
printf 'smoke_body_overflow=%s\n' "$overflow_status"
printf 'smoke_source_poll_lines=%s\n' "$source_poll_count"
printf 'smoke_fixture_credentials_retained=0\n'
