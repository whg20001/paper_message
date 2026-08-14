# Testing Context

## Scope

Authoritative runner and command map for the Paper Daily monorepo after verified Phase 04D and scoped Program closeout. Read this file before changing tests, source resilience/recovery, admin/auth/audit, corrections, external-source behavior, CI, Docker health checks, migrations, sessions, metrics, security/compliance scans or generated API contracts.

## Prerequisites

```bash
source "$HOME/.nvm/nvm.sh"
nvm use
cp .env.example .env   # first run only
# Replace local password placeholders and keep DATABASE_URL consistent.
# Live Crossref additionally requires a real monitored CROSSREF_CONTACT_EMAIL.
# Live OpenAlex additionally requires a real OPENALEX_API_KEY.
# Keep ARXIV_LIVE_ENABLED=false unless a separately approved bounded gate or future plan authorizes live access.
chmod 600 .env
pnpm install --frozen-lockfile
uv sync --project apps/api --all-groups --frozen
```

Never commit, echo or paste `.env`. All Docker tests use the isolated Compose project `paper-daily-mvp`. Do not stop or reuse unrelated Docker projects.

## Runner Map

| Surface | Runner | Locations |
|---|---|---|
| Web unit/component | Vitest + Testing Library + jsdom | `apps/web/tests/unit/` |
| Browser E2E | Playwright Chromium | `apps/web/tests/e2e/` |
| API unit/contract | Pytest | `apps/api/tests/unit/`, `apps/api/tests/contract/` |
| API integration | Pytest inside API development image | `apps/api/tests/integration/` |
| Python lint/format | Ruff | `apps/api/` |
| Python types | Mypy strict | `apps/api/app/`, `apps/api/tests/` |
| TypeScript lint | ESLint | `apps/web/` |
| TypeScript types | `tsc --noEmit` | `apps/web/`, `packages/api-client/` |
| Contract drift | FastAPI OpenAPI + openapi-typescript + diff | `scripts/check-openapi.sh` |
| Development runtime | Docker Compose + Caddy | `infra/docker-compose.yml` |
| Production staging | Independent Docker Compose + Caddy TLS | `infra/docker-compose.prod.yml`, `scripts/{production-preflight,smoke-production}.sh` |
| Accessibility | Playwright + Axe + keyboard assertions | `apps/web/tests/e2e/phase04d-accessibility.spec.ts`, `pnpm test:a11y` |
| Security | npm/Python lock plus pinned Trivy/DB image scans | `scripts/security-scan.sh`, `pnpm security:scan` |
| Failure rehearsal | Exact acceptance-only shell/Celery/Compose harness | `scripts/failure-injection.sh`, `pnpm production:failure-injection` |
| Compliance | Count-only shell/Python/SQL scanners | `scripts/compliance-scan.sh`, `pnpm compliance:scan` |

## Static and Unit Gate

```bash
pnpm lint
pnpm typecheck
pnpm test
pnpm api:test
pnpm openapi:check
pnpm build
```

All six must pass before container/E2E validation. The Phase 04D verified baseline has 90 API unit/contract tests, 40 guarded integration tests, 17 Web unit tests, 31 full Chromium tests, 5 dedicated accessibility tests and 9 production smoke/a11y scenarios. Counts may increase, so pass/fail and required behavior matter more than preserving exact counts.

## Container Integration

```bash
pnpm compose:up
pnpm api:test:integration
pnpm test:e2e --grep @crossref
pnpm test:e2e --grep @matching
pnpm test:e2e --grep @feeds
pnpm test:e2e --grep @arxiv
pnpm test:e2e --grep @foundation
pnpm test:e2e --grep @phase04b
pnpm test:e2e --grep @phase04c
pnpm test:e2e --grep @phase04d
pnpm test:a11y
pnpm security:scan
pnpm compliance:scan
pnpm compose:ps
```

`pnpm api:test:integration` creates/reuses `POSTGRES_TEST_DB` (default `paper_daily_test`), migrates it to head, and uses isolated Redis databases 3/4/5. A session-level guard rejects any integration run whose PostgreSQL database does not end in `_test`, whose Redis app database is not `/3`, or whose environment is not `test`. Integration cleanup may `TRUNCATE` only this disposable test database; it must never target the runtime `paper_daily` database.

By default E2E uses `http://127.0.0.1:8080` through Caddy. Base Compose must show seven running services and publish only Caddy on loopback 8080. Browser E2E may create example-domain fixture users in the local runtime database, but must not truncate or replace existing users.

When a phase claims **zero real external-source requests**, do not rebuild/start the base runtime with Beat/Worker active and then infer zero calls. Either stop Beat/Worker before the observation window or use an isolated Compose project whose enabled source-Watch count is exactly zero. Record the observation-window start and scan Worker logs count-only. If existing scheduler traffic occurs, disclose it and do not erase the evidence.

When a phase requires exact runtime count invariants, run browser regression in an isolated Compose project instead of the base runtime:

```bash
POSTGRES_DB=paper_daily_phase_acceptance_test PROXY_PORT=18080 ARXIV_LIVE_ENABLED=false \
  docker compose -p paper-daily-phase-acceptance --env-file .env \
  -f infra/docker-compose.yml up -d --build

E2E_BASE_URL=http://127.0.0.1:18080 pnpm test:e2e --grep @foundation
# run the approved representative tags, then destroy only the isolated project
POSTGRES_DB=paper_daily_phase_acceptance_test PROXY_PORT=18080 \
  docker compose -p paper-daily-phase-acceptance --env-file .env \
  -f infra/docker-compose.yml down -v --remove-orphans
```

Use a unique project, `_test` database, alternate loopback port and independent volumes. Confirm enabled source Watches are zero before claiming that browser regression made no external source requests.

## Phase 04C Production Staging Verification

The production deployment boundary uses an independent Compose file and must never be layered over development Compose:

```bash
pnpm production:config:check
pnpm production:smoke
```

The canonical acceptance identity is fixed:

```text
project=paper_daily_phase04c_acceptance
database=paper_daily_phase04c_staging
http=127.0.0.1:18085
https=127.0.0.1:18443
```

Rules:

- create an ignored staging env file and four disposable Secret files outside the repository;
- local Compose bind-mounted Secret files must be readable by UID 10001 without world-readable permissions;
- run staging without the `scheduler` profile and require enabled Watches 0, active arXiv Watches 0 and `ARXIV_LIVE_ENABLED=false`;
- verify internal TLS with the extracted Caddy root using `curl --cacert` plus hostname resolution; browser TLS compatibility is separate evidence, not a replacement for CA proof;
- require migration head `20260801_0007`, repeat migration success, Postgres/Redis restart persistence, healthy API/Web/Worker and running Caddy;
- verify HTTP redirect, security headers/CSP, client request-ID replacement, public metrics 404, internal metrics 200 and production docs 404;
- verify 65536 reaches application handling, 65537 and chunked overflow return 413, invalid length returns 400 and protected tables have zero overflow mutations;
- scan controlled-window logs using execution-shaped task patterns. Celery's registered task list containing `source.poll` is not evidence of a source execution;
- destroy only the acceptance project with `down -v --remove-orphans`, then remove its temporary Secret/evidence directories and ignored staging env. Never run `docker system prune`.

The production migrate command should call the installed `.venv/bin/alembic` directly. Do not introduce `uv run` into a read-only production migration path because it may attempt to create a cache under the non-login home.

Representative production browser coverage is tagged `@phase04c`: HTTPS headers/request IDs/CSP, Secure host-only Session Cookie, public metrics isolation and 390px layout. Verified Phase 04D supersedes this with full Chromium plus `@phase04d` production/accessibility coverage.

## Phase 04D Production Acceptance and Failure Matrix

Canonical identity:

```text
project=paper_daily_phase04d_acceptance
database=paper_daily_phase04d_staging
http=127.0.0.1:18086
https=127.0.0.1:18444
Beat=omitted
ARXIV_LIVE_ENABLED=false
```

Durable commands:

```bash
pnpm production:config:check
pnpm production:smoke
pnpm production:failure-injection
pnpm test:a11y
pnpm security:scan
pnpm compliance:scan
```

Required contracts:

- start only pre-scanned production images; staging omits the `scheduler` profile and requires zero enabled Watches;
- only Caddy publishes loopback ports; migrate is the only schema writer;
- dependency/image scans use pinned scanner and vulnerability DB digests and require zero Critical/High without waiver/ignore/VEX;
- source 429/503/timeout tests use MockTransport plus `paper_daily_test` and Redis `/3`–`/5`, never real source requests;
- worker loss uses `subscription.match`, the application advisory key, fixed task ID, SIGKILL and same-task Redis redelivery;
- acceptance visibility timeout is 10 seconds for bounded proof; server mode must remain 3600;
- Redis/PostgreSQL must each show bounded readiness `503 → 200`; repeated migrate stays at `20260801_0007`;
- cleanup matches only the exact acceptance project/labels and removes exact volumes, ports and temporary paths; never run `docker system prune`.

Verified result: 90 API unit/contract, 40 guarded integration, 17 Web unit, 31 Chromium, 5 dedicated accessibility and 9 production smoke/a11y tests; all dependency/final-image Critical/High counts and serious/critical accessibility violations are zero.

## Active Scheduler Runtime Non-interference

Do not require frozen data-plane counts while a development Beat legitimately polls enabled Watches. Also do not accept generic “scheduler-owned drift.” Use this protocol when a phase must prove it did not mutate an active runtime:

1. Preserve immutable count/identity baseline `B0`; never overwrite it with current values.
2. Capture `O0` in a read-only repeatable-read transaction with DB UTC/WAL boundary, all-table counts and canonical row-set/per-row digests.
3. Record `H = B0 → O0` explicitly. Every allowed count delta needs an allowlisted scheduler root, exact child/parent task metadata, Watch/checkpoint timing and affected internal row scope.
4. Allowed roots are `source.dispatch_due`, `feed.materialize_due`, `source.recover_stale`; descendants are only registered `source.poll`, `paper.match`, `paper.relate`, `subscription.match` paths.
5. Observe without sending tasks/HTTP/signals. Carry-in and observed tasks must reach terminal state; active/reserved/scheduled/queued/unacked must be empty at accepted `O1`.
6. Compare `O0/O1` all-table digests and strict runtime/control-plane identity. A task first dispatched after accepted `O1` is outside the proof interval.
7. Pass only with `unclassified_mutations=[]`, `open_tasks_at_close=[]` and zero integrity violations.

Timestamp proximity or count equality alone is insufficient. Missing task metadata, unknown/manual/preview/arXiv task, opaque broker state or row scope outside task arguments blocks attribution. Never pause Beat, edit checkpoints, delete data or rebaseline to manufacture a pass.

Install the matching browser once with:

```bash
pnpm --filter @paper-daily/web exec playwright install chromium
```

### Browser Coverage

- `@foundation`: landing page and ready-platform regression.
- `@crossref`: register, explicit login, protected subscription dashboard, session persistence, logout and post-logout redirect.
- `@matching`: source-neutral journal confirmation, taxonomy/labels, matched-only preview and save flow through deterministic route fixtures.
- `@feeds`: latest/history states, match provenance, OpenAlex-only Paper and 390px no-overflow behavior through deterministic route fixtures.
- `@arxiv`: expired-session guard, deterministic BCI/Chinese/MI/unknown flows, broad/focused preview states, disabled-live copy, Revision/relation/attribution and 390px layout.
- `@phase04b`: public privacy/source disclosure, non-admin admin-route guard, admin pause/resume and audit IDs, Record Rejection vs Source Run Failure recovery UX, owner/admin correction inert-XSS behavior.
- `@phase04d`: production home/feed/admin/privacy flows, headers/body boundary, desktop/390px, Axe serious/critical-zero and keyboard/skip-link behavior.
- Real external-source product behavior still requires an explicitly approved bounded live gate and user acceptance; browser fixtures do not prove upstream availability or authorize continuous harvesting.

Example-domain account emails are test fixtures only. They must never be used as `CROSSREF_CONTACT_EMAIL` for a live request.

## Migration Verification

Run destructive migration tests only against a deliberately disposable database. API integration tests use `paper_daily_test`; manual phase-boundary migration round trips against the local runtime database require an explicit disposable-state checkpoint because they can delete phase data and sessions.

Current Phase 04B boundary round-trips:

```bash
docker compose --env-file .env -f infra/docker-compose.yml exec api alembic check
# Run only inside a disposable test database/container environment:
alembic downgrade 20260801_0006
alembic upgrade head
alembic check
```

Pass conditions:

- `0007 -> 0006 -> 0007` removes/restores only admin/audit/source-recovery/correction schema and the role constraint while preserving Phase 00–04A identity/feed data;
- re-upgrade reaches `20260801_0007 (head)` without duplicate identity, Revision, relation, Match, Feed, AdminCommand or RecoveryRequest rows;
- `/health/ready` returns 200 afterward;
- `alembic check` reports no new operations.

Use `downgrade base` only for a deliberately disposable empty-environment test. Never downgrade shared or production databases.

## Phase 01 Data Verification

Required zero-row duplicate checks:

```sql
SELECT source_platform, watch_type, condition_key, count(*)
FROM source_watches GROUP BY 1,2,3 HAVING count(*) > 1;

SELECT issn, count(*) FROM journal_issns GROUP BY issn HAVING count(*) > 1;

SELECT doi, count(*) FROM papers
WHERE doi IS NOT NULL GROUP BY doi HAVING count(*) > 1;

SELECT source_platform, source_record_id, count(*)
FROM paper_source_records GROUP BY 1,2 HAVING count(*) > 1;

SELECT paper_id, author_order, count(*)
FROM paper_authors GROUP BY 1,2 HAVING count(*) > 1;
```

Additional assertions:

- no database column contains `cursor`;
- failed/retryable windows leave high-water unchanged and retain the fixed pending end;
- completed windows clear pending end and advance high-water once;
- replay leaves paper/source/author/keyword counts stable;
- revoked/idle/absolute-expired sessions cannot authenticate;
- stored session/CSRF hashes are 64-character SHA-256 hex values;
- deleting the final subscription disables the orphan watch but preserves checkpoint/public papers.

## Source Task Transaction Test

Service-level upsert tests are insufficient. Every source task implementation must exercise the actual `_poll_source` boundary:

1. acquire the PostgreSQL session advisory lock;
2. end the implicit lock-query transaction;
3. bind/use `AsyncSession` for page commits;
4. complete the checkpoint;
5. release and commit the advisory unlock;
6. open a fresh session and assert rows/checkpoint survived connection exit.

The regression is `test_poll_source_commits_rows_and_checkpoint`. It exists because a real task once returned `completed` while the outer connection rolled back every row and checkpoint change.

For Phase 02, extend this exact boundary test before claiming an OpenAlex worker path is durable.

## Crossref Contract and Sanitizer Tests

Required fixture coverage:

- ISSN modulus-11 and DOI normalization;
- exact update-date filter string `yyyy-MM-ddTHH:mm:ss` without trailing `Z`;
- cursor stays task-local;
- top-level/nested allowlists remove abstract, body, full text, PDF, link, resource, reference, token, Cookie, authorization and email fields;
- missing/invalid DOI/title, missing authors and partial dates;
- 429 with/without `Retry-After`, 403, 5xx, timeout and malformed JSON;
- no upstream response body appears in safe error messages.

Do not let permissive mocks hide exact external parameter grammar. Mock handlers should inspect filter/select/cursor values, not only return success.

## Phase 02 Data Verification

Required zero-count checks include:

- duplicate source-watch identity, source records and Paper identifiers;
- duplicate source-specific author order, keywords and topics;
- duplicate versioned subscription matches, subscription/date Feeds, Feed Paper and Feed rank;
- self aliases and multi-hop alias chains;
- durable cursor columns;
- forbidden keys in sanitizer-controlled JSONB.

Feed replay must prove one row per subscription/date and stable Paper/rank uniqueness. Aggregate latest must select only each subscription's newest date and deduplicate one Paper across subscriptions while retaining bounded match evidence.

## Phase 03 Data Verification

Required zero-count checks include:

- duplicate versionless arXiv source identities and Preprint Papers;
- duplicate `(paper_id, version_number)` Revisions and duplicate directional publication relations;
- any DOI stored as Preprint identity;
- SetSpec values in Watch identity, database errors, task failures, logs, Redis or API responses;
- forbidden arXiv fields such as abstract/summary, comments, submitter, journal-ref, PDF/source URLs and raw XML;
- recommendation query text in URLs, persistence, logs, Redis, Celery arguments/results or response echo.

Focused matching must require selected category plus at least one include-label hit; broad preserves category-or-label compatibility and exclusion always wins. Classifier upgrades must commit current-version Matches before current Feed materialization and must not rewrite historical Feed snapshots.

## Phase 04A Source Resilience and Metrics Verification

Required coverage:

- active pause is not claimed; expired automatic pause is cleared and records `last_recovered_at` without changing high-water/pending state;
- retryable errors open a Watch circuit at the bounded threshold while `enabled` remains true;
- concurrent per-source failures open only that source's Redis circuit;
- a subsequent poll makes zero transport calls while the Watch/source circuit is active;
- due claim lease (default 600 seconds) exceeds the Celery hard limit (330 seconds), while tasks retain late ACK and worker-loss rejection;
- `source.recover_stale` changes only pause/scheduling recovery fields and is registered on a 300-second Beat schedule;
- replay/concurrent source tests keep Paper, source-record, Revision, relation, Match and Feed uniqueness stable;
- opaque request/task correlation rejects query/email-like values and raw Uvicorn access logging remains disabled;
- internal API `/metrics` returns Prometheus text/no-store, exact low-cardinality metric names and bounded dependency gauges;
- base Caddy host `/metrics` returns 404 and metrics/Redis/log scans contain no query, URL, secret, forbidden metadata or resource-ID labels.

Canonical focused regression:

```bash
./scripts/run-api-integration.sh tests/integration/test_phase04a_integration.py -q
```

Do not inject real source faults. Use MockTransport plus `paper_daily_test` and Redis 3/4/5.

## Phase 04B Admin, Audit, Recovery and Correction Verification

Required coverage:

- unauthenticated admin 401；authenticated non-admin 404 without target query/disclosure；admin mutations enforce CSRF before UUID `Idempotency-Key`;
- login Session + audit and logout revoke + audit are atomic；failed-login audit has null actor, fixed reason and HMAC IP only;
- CLI role change revokes active Sessions, same-role is idempotent and output contains no email/password/DSN/audit key;
- same actor/key/fingerprint replay returns the original result；20-way concurrent replay creates one command/audit/domain mutation；key mismatch returns 409;
- manual pause uses `resume_at=NULL`, preserves `enabled`/checkpoint/failure counters and wins against in-flight success/automatic circuit/stale recovery;
- Record Rejection is never advertised as exact retry；SourceRunFailure creates at most one active RecoveryRequest;
- recovery transitions pending/dispatched/completed/failed and stale reset do not mutate checkpoint high-water/pending values before successful fixed-window completion;
- completed/failed/cancelled duplicate recovery message makes zero transport calls;
- correction create/list is owner-scoped；admin resolution never mutates Paper metadata；user text remains inert escaped text;
- manual pause is absent from circuit-open gauge；resolved SourceRunFailure is excluded from open failure gauge；labels remain low-cardinality;
- `pnpm compliance:scan` emits names/counts only and exits non-zero if required DB/Redis/Docker/OpenAPI/parser/scanner dependencies are unavailable.

Canonical focused regression:

```bash
./scripts/run-api-integration.sh tests/integration/test_phase04b_integration.py -q
pnpm test:e2e --grep @phase04b
pnpm compliance:scan
```

Use `paper_daily_test`, Redis 3/4/5 and an isolated zero-Watch browser project for phase acceptance. `AUDIT_IP_HASH_KEY` must be at least 32 bytes in ignored `.env` and must never be printed or committed.

## Phase 04C Focused Regression

```bash
./scripts/run-api-integration.sh \
  tests/integration/test_phase04a_integration.py \
  tests/integration/test_phase04b_integration.py \
  tests/integration/test_phase04c_integration.py -q
```

This continues to use only `paper_daily_test` and Redis `/3`, `/4`, `/5`. The verified result was 15 passed. Production HTTPS browser regression covered representative `@foundation`, `@crossref`, `@phase04b` and `@phase04c` flows; it did not authorize live source traffic.

## Controlled Live Crossref Acceptance

Live requests are not part of the default automated suite. They require explicit approval and all of:

1. local `.env` has a real monitored `CROSSREF_CONTACT_EMAIL`;
2. example/reserved contact domains are rejected;
3. use one known low-volume ISSN and a bounded update window;
4. call through `CrossrefClient`, preserving the global single-flight lock and response-header pacing;
5. never print the request URL, User-Agent, contact or raw response body;
6. report only safe status/header summaries and sanitized item counts;
7. dispatch one real `source.poll`, inspect durable rows/checkpoint in a new database session, then replay;
8. require stable replay counts and zero forbidden metadata;
9. scan current service logs for the exact raw and URL-encoded contact without printing either value.

Phase 01 reference evidence used ISSN `2475-9066`: the first poll persisted 12 papers/12 source records/43 authors and replay added zero. Treat those counts as historical evidence, not a permanent API expectation.

## Controlled Live OpenAlex Acceptance

Live OpenAlex is not part of automated tests. It requires explicit user approval and a real `OPENALEX_API_KEY` only in ignored `.env`.

1. Recreate only Paper Daily API/worker/beat if the key was configured after container creation.
2. Use JOSS ISSN `2475-9066` and expected Source `S4210214273`.
3. Bound the run to one Topic search and at most two total Works pages across poll/replay.
4. Plan Source resolution as part of the worker flow or persist the preflight mapping; do not accidentally perform a duplicate Source singleton request.
5. Capture only safe status, count and quota-header summaries; never print key, contact, full URL or raw response.
6. Verify Source ID, records, identifiers, authors, topics, keywords and checkpoint from a fresh database session.
7. Immediate replay must keep identity/evidence counts stable and all duplicate/forbidden checks at zero.
8. Scan exact raw/encoded key/contact/password plus `api_key`, mailto, Cookie, auth, CSRF, complete external query URL, broker arguments and task results using count-only output.
9. Restore normal page caps and beat state after the bounded check.

Phase 02 reference evidence: bootstrap processed 100 JOSS Works on one page; immediate seven-day replay processed 9 on one page; records/identifiers/Papers remained 101; forbidden and secret scans were zero. Counts are historical evidence, not permanent API expectations.

## Controlled Live arXiv Acceptance

Live OAI is not part of default automation. It requires a separately approved bounded gate and all of:

1. default/runtime `ARXIV_LIVE_ENABLED=false` before and after the gate;
2. one preserved fixed category/datestamp window and exact `/oai` transport path;
3. catalog-derived SetSpec only; product category codes remain unchanged outside transport;
4. one global connection, at least three-second pacing, task-local resumption token and strict page/request budget;
5. the second request is allowed only when the first page returns a resumption token;
6. no fallback that drops `set`, broadens archive/group scope or calls `ListSets` ad hoc;
7. output only safe status/page/item/checkpoint counts, never URL/query/SetSpec/date/token/XML or bibliographic rows;
8. restore disabled Watches, normal Beat, default limits and live-off regardless of outcome;
9. count-only database/log/Redis scans for forbidden fields, SetSpec/query/XML/token and configured secrets.

Reference evidence: the corrected Phase 03 gate completed one valid empty fixed window in 1/2 requests, persisted zero arXiv rows, completed the checkpoint and restored live-off. A valid empty window plus deterministic fixture ingestion/replay proves protocol behavior but does not authorize continuous harvesting.

## Compliance Verification

Scan selected JSONB, API responses, task arguments/results and current service logs for prohibited data:

```text
abstract|summary|full_text|body|comments|submitter|journal-ref|pdf|source_url|figure|table|cookie|authorization|token|resource|link|reference|email|raw_xml
```

Interpret code/test literals separately from persisted/runtime data. Production/live database and API output must have zero prohibited keys. Generated DOI official links are allowed; upstream `link`/`resource` fields are not.

Current logs must also have zero matches for:

- the exact contact value and its `%40` encoded form;
- unredacted `mailto` query/user-agent material;
- session/CSRF Cookie values;
- authorization values;
- database URLs containing a password.

Do not print matching sensitive lines while scanning. Emit counts only. `httpx` and `httpcore` effective levels must remain at WARNING or higher before external calls.

## Authentication and Ownership Matrix

Required behavior:

| Scenario | Expected result |
|---|---|
| New vs existing normalized registration email | Same 202 response class; no auto-login |
| Missing user vs wrong password | Same 401/message and dummy Argon2 path |
| Missing/invalid CSRF | 403 and no mutation |
| Pre-session reused after login | Rejected; authenticated session is new |
| Revoked/idle/absolute-expired session | 401 and cookie expiry |
| Sixth account login attempt in window | 429 after five allowed failures |
| Other user's subscription/paper | 404 |
| Production with insecure Cookie config | Startup/config validation fails |

Cross-origin state changes must fail. Ownership checks belong inside repository query predicates, not only route code.

## Error-Path Checks

- Stop only the Paper Daily PostgreSQL service: liveness remains 200; readiness becomes 503.
- Stop only the Paper Daily Redis service: liveness remains 200; readiness becomes 503.
- Restore each dependency and require readiness 200 before continuing.
- Missing required environment variables fail through `python -m app.validate_config` without displaying values.
- Missing Crossref contact returns safe `crossref_configuration`, performs no live call and does not advance high-water.
- 403 disables only the affected watch; retryable failures preserve checkpoint progress.
- Concurrent tasks for one watch allow one advisory-lock owner and one zero-HTTP exit.

Never stop or rename unrelated Docker containers.

## Contract Updates

After changing FastAPI routes or response models:

```bash
pnpm openapi:generate
pnpm openapi:check
pnpm typecheck
```

Commit both generated OpenAPI JSON and TypeScript declarations with the API change. OpenAPI schemas must not expose forbidden metadata fields.

## Debugging

```bash
docker compose --env-file .env -f infra/docker-compose.yml logs --tail 200 api worker beat web reverse-proxy
pnpm --filter @paper-daily/web test:e2e -- --trace on
```

Before displaying logs, consider whether an external client can log a full URL containing `mailto`, API keys or other identity. Prefer count-only scans and logger-level assertions. Never paste `.env`, database URLs containing passwords, authentication headers, cookies, contact emails or raw external payloads into reports.

Playwright artifacts live in ignored `test-results/` and `playwright-report/` directories.

## Phase Regression Routing

- Phase 00 regression: readiness, foundation E2E, migration baseline and `system.ping`.
- Phase 01 regression: auth/CSRF/ownership, shared watch, exact Crossref request format, sanitizer, actual worker transaction persistence, replay and contact-log scan.
- Phase 02 must run both Phase 00 and the narrow Phase 01 regression before verification.
- Phase 03 additionally runs OpenAlex identity merge, matcher truth table, matched preview, local-date feed and integration-isolation regressions.
- Phase 04A additionally runs Phase 03 arXiv ID/Revision/relation, recommendation privacy, broad/focused, disabled-live, attribution and `@arxiv` representative regressions plus source circuit/recovery/metrics checks.
- Phase 04B additionally requires admin/auth/audit/idempotency/recovery/correction/compliance and `@phase04b` regressions.
- Phase 04C verified the 04A/04B focused integrations plus production TLS/headers/body-cap/Secret/migration/container surfaces.
- Phase 04D verified the complete retained regression set plus accessibility, pinned dependency/image scanning, fixture-only source faults, worker-loss redelivery, Redis/PostgreSQL recovery, migration replay, exact acceptance cleanup and scheduler causal-closure observation.
- Post-MVP changes select only the narrowest overlapping regression surfaces from this verified baseline.
