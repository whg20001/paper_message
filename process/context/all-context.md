# Paper Daily Repository Context

Last updated: 2026-08-14
**Scanned**: 2026-08-14 after verified Phase 04D execution, user approval, cleanup and causal-closure gate
**Mode**: UPDATE PROCESS final Program reconciliation
**Repository state**: Git repository with verified Phase 00–04D implementation/evidence; execution and process changes remain uncommitted locally and push is unauthorized
**Current program**: `paper-daily-mvp` — ✅ VERIFIED scoped MVP
**Current phase**: no active phase; future work must start from the feature backlog and a new approved plan

## Routing Table

This file, `process/context/all-context.md`, is the repository context router.

| Need | Read first | Then inspect |
|---|---|---|
| Product scope and compliance | `paper_daily_mvp_architecture.md` | Program and phase plans under `process/features/paper-daily-mvp/` |
| Post-MVP expansion | `process/features/paper-daily-mvp/README.md` | `backlog/deferred-production-hardening.md`, completed Program/Phase plans and relevant reports/context before creating a new plan |
| Tests and verification commands | `process/context/tests/all-tests.md` | Package tests, root scripts and phase reports |
| Frontend | This file | `apps/web/src/`, `apps/web/tests/`, `packages/api-client/` |
| API/data/tasks | This file | `apps/api/app/`, `apps/api/alembic/`, `apps/api/tests/` |
| Containers/runtime | This file | `infra/docker-compose.yml`, `infra/caddy/Caddyfile`, Dockerfiles |
| API contract changes | `process/context/tests/all-tests.md` | `scripts/export-openapi.py`, `scripts/check-openapi.sh` |
| Verified Phase 03 behavior | Phase 03 report | `reports/harness/phase-03/` and execution commit `b5fdc6f` |
| Verified Phase 04A behavior | Phase 04A report | `reports/harness/phase-04a/`, completed 04A plan and execution commit `ed95a33` |
| Verified Phase 04B behavior | Phase 04B report | `reports/harness/phase-04b/`, completed 04B plan and execution commit `9463a32` |
| Verified Phase 04C behavior | Phase 04C report | `reports/harness/phase-04c/`, completed 04C plan, deployment runbooks and execution commit `96decec` |
| Verified Phase 04D behavior | Phase 04D report | `reports/harness/phase-04d/`, completed 04D plan, final Phase 04 report and Runtime Option A causal-closure evidence |

`all-*.md` files are routers. Follow the relevant row to source files before changing operational behavior.

## Context Group Lifecycle

Create a dedicated context group only when a durable topic has at least three focused documents, one document grows beyond roughly 800 lines with separable concerns, or repeated work needs only one slice of broad context. Every group must expose an `all-{group}.md` router and be added above. Run context validators after routing changes.

Current context inventory has only this root router and `tests/all-tests.md`; no new group is warranted.

## Current Features

- `paper-daily-mvp` — ✅ VERIFIED scoped MVP with no active plan. Status/routing is in `process/features/paper-daily-mvp/README.md`; deferred backup/restore, encryption, strict CSP, continuous arXiv, public-host rollout and CI work is in `backlog/deferred-production-hardening.md`.

## Harness Applicability

This application repository does not track local `AGENTS.md`, `CLAUDE.md`, `.claude/`, or `.codex/` harness surfaces. Locally installed/untracked skill files are not repository truth. The applicable project context gate is:

```bash
node /home/wangjing/.agents/skills/vc-generate-context/scripts/validate-all-context.mjs --strict process/context/all-context.md
```

Full harness skill-routing, generated-catalog and Claude/Codex parity validators require a repository-managed `.claude`/`.codex` harness and are not applicable here.

## 1. Product and Compliance Context

Paper Daily is a personalized research-paper daily feed. The MVP aggregates public bibliographic metadata only. It must not collect or display abstracts, full text, body content, figures, tables, PDFs, institutional credentials, authentication cookies, authorization values, publisher resource links or paywalled content.

Selected stack and source roadmap:

- Frontend: Next.js + TypeScript.
- Backend: FastAPI + PostgreSQL + Redis + Celery.
- Sources: Crossref, then OpenAlex, then arXiv.
- Deployment: independent single-host Production Compose behind bundled Caddy, with local isolated staging proof.
- Verified implementation: Phase 01 Crossref vertical slice, Phase 02 OpenAlex enrichment/journal-first matching/materialized feeds, Phase 03 arXiv Preprint Discovery, Phase 04A source resilience/observability, Phase 04B admin/audit/recovery/corrections/compliance UX, Phase 04C production deployment and Phase 04D launch validation.
- Phase 04A adds persistent per-Watch pause, Redis per-source circuits, stale recovery, opaque HTTP/Celery correlation and internal Prometheus metrics.
- Phase 04B adds CLI-only `user|admin` roles, privacy-safe audit, deep AdminCommand idempotency, durable source-window Recovery Requests, manual-pause precedence, owner-scoped corrections and public privacy/source pages.
- Phase 04C adds independent `infra/docker-compose.prod.yml`, fixed-path file Secrets, a dedicated migration writer, Caddy staging/server TLS, security headers, a dual 65536-byte request-body cap, container/network/resource hardening and production runbooks.
- Phase 04D adds pinned dependency/image scanning, minimal production images, reproducible Caddy wrapper build, accessibility/keyboard gates, fixture-only source faults, worker/dependency recovery rehearsal, exact acceptance cleanup and active-scheduler causal-closure validation.
- Not implemented: public VPS/DNS/certificate rollout, backup/restore/retention/encryption/disaster recovery/RPO/RTO, strict nonce/SRI CSP, continuous arXiv live harvesting or CI/release automation.

Phase 01's compatibility records endpoint remains source-neutral and `materialized=false`. Phase 02 adds the actual personalized latest/history feed without exposing Crossref/OpenAlex as a normal-user subscription choice.

## Technology Stack

| Layer | Technology |
|---|---|
| JavaScript runtime/package manager | Node 24.18.1, pnpm 11.18.0 |
| Web | Next.js 16.2.12, React 19.2.8, Tailwind CSS import plus local CSS |
| Web tests | Vitest 4.1.10, Testing Library, Playwright 1.62.1 |
| Python | Python 3.12, uv with `apps/api/uv.lock` |
| API | FastAPI 0.141.1, Pydantic Settings 2.14.2, Uvicorn 0.52.0 |
| Auth | argon2-cffi 25.1.0, email-validator 2.3.0, database sessions |
| Data | PostgreSQL 16, SQLAlchemy 2.0.51, Psycopg 3.3.4, Alembic 1.18.5 |
| Queue/cache | Redis 7.4, Celery 5.6.3, redis-py 6.4.0 |
| Proxy | Caddy 2.11.4; production uses a pinned unchanged-entrypoint wrapper-module build |
| Contract | FastAPI OpenAPI -> openapi-typescript -> openapi-fetch |

Do not upgrade redis-py beyond the `<6.5` constraint required by Celery/Kombu without compatibility research.

## Repository Structure

```text
apps/web/                 Next.js App Router UI, unit tests and browser E2E
apps/api/                 FastAPI, models, migrations, tasks and tests
packages/api-client/      Generated OpenAPI schema and typed client factory
infra/                    Compose definitions and Caddy config
scripts/                  OpenAPI export/drift scripts
process/context/          Durable repository and testing knowledge
process/features/         Phase program plans, reports, references and archives
```

The root is a pnpm workspace. Python remains an independent uv project under `apps/api/` and is invoked from root scripts.

## 4. Package Manager and Scripts

Use pnpm, not npm, for repository dependencies. Activate the pinned Node version first:

```bash
source "$HOME/.nvm/nvm.sh"
nvm use
pnpm install --frozen-lockfile
```

Root scripts:

- `pnpm lint`: ESLint plus Ruff lint/format check.
- `pnpm typecheck`: TypeScript plus strict Mypy over `app` and `tests`.
- `pnpm test`: workspace JavaScript tests.
- `pnpm api:test`: Python unit/contract tests excluding integration.
- `pnpm api:test:integration`: Pytest in the API development image against guarded `paper_daily_test` plus Redis 3/4/5; it refuses runtime database/Redis targets before destructive fixture reset.
- `pnpm openapi:generate` / `pnpm openapi:check`: generated contract lifecycle.
- `pnpm build`: production Web build.
- `pnpm security:scan`: official npm full/production audit, Python lock audit and all final production image scans using pinned Trivy scanner/database digests; Critical/High must be zero.
- `pnpm compliance:scan`: count-only DB/OpenAPI/Redis/log/secret/dependency compliance checks; fail closed when required dependencies/scanners are unavailable.
- `pnpm test:a11y`: dedicated production-aware Axe/keyboard suite with serious/critical-zero and no-trap assertions.
- `pnpm production:config:check`: guarded Phase 04D Production Compose/Caddy/Secret/scanner/scheduler metadata validation using the ignored staging env file.
- `pnpm production:smoke`: fixed isolated `paper_daily_phase04d_acceptance` Production Compose smoke with exact cleanup, no Beat and zero enabled Watches.
- `pnpm production:failure-injection`: exact Phase 04D acceptance-only worker/Redis/PostgreSQL/migration rehearsal; refuses current runtime/test identities.
- `pnpm compose:up`, `compose:ps`, `compose:down`: development runtime.
- `pnpm test:e2e --grep @crossref`: Phase 01 auth/dashboard browser path.
- `pnpm test:e2e --grep @foundation`: Phase 00 readiness regression.

## 5. TypeScript and Generated Contracts

- Shared strict defaults live in `tsconfig.base.json`.
- `noUncheckedIndexedAccess` and `exactOptionalPropertyTypes` are enabled.
- Web alias `@/*` maps to `apps/web/src/*`.
- `@paper-daily/api-client` is a workspace package transpiled by Next.js.
- TypeScript is pinned to 5.9.3 because openapi-typescript 7 declares TypeScript 5 compatibility.
- Next.js uses App Router and standalone output.
- FastAPI schemas are the source of truth. Do not handwrite duplicate Web DTOs.
- Commit `packages/api-client/openapi/openapi.json` and `packages/api-client/src/schema.d.ts` together after API changes.

## 6. API Surface

Application factory: `apps/api/app/main.py`.

Health/system:

- `GET /health/live`
- `GET /health/ready`
- `GET /metrics` — internal API-network Prometheus endpoint, excluded from OpenAPI; base Caddy host path remains 404
- `GET /api/v1/system/info`

Authentication:

- `GET /api/v1/auth/csrf`
- `POST /api/v1/auth/register`
- `POST /api/v1/auth/login`
- `POST /api/v1/auth/logout`
- `GET /api/v1/auth/me` — current user including `role: user|admin`

Admin/corrections:

- `GET /api/v1/admin/source-watches`
- `POST /api/v1/admin/source-watches/{watch_id}/pause|resume`
- `GET /api/v1/admin/failures`
- `POST /api/v1/admin/source-run-failures/{failure_id}/retry`
- `GET /api/v1/admin/corrections`
- `POST /api/v1/admin/corrections/{correction_id}/resolve`
- `POST/GET /api/v1/corrections`

Catalog/subscriptions:

- `GET /api/v1/catalog/platforms` — compatibility diagnostics only; normal users do not choose Crossref/OpenAlex.
- `GET /api/v1/catalog/journals?q=`
- `GET /api/v1/catalog/topics?q=&limit=`
- `GET /api/v1/catalog/arxiv-categories?q=&limit=`
- `POST /api/v1/catalog/arxiv-topic-suggestions` — authenticated body-only deterministic recommendations; no-store and no query echo/persistence.
- `POST /api/v1/subscriptions/preview`
- `POST /api/v1/subscriptions`
- `POST /api/v1/subscriptions/preprints/preview`
- `POST /api/v1/subscriptions/preprints`
- `GET /api/v1/subscriptions`
- `GET/PATCH/DELETE /api/v1/subscriptions/{subscription_id}`

Records/feeds/papers:

- `GET /api/v1/subscriptions/{subscription_id}/records` — non-materialized compatibility records.
- `GET /api/v1/subscriptions/{subscription_id}/feed` — deprecated compatibility alias.
- `GET /api/v1/feeds/latest`
- `GET /api/v1/feeds/{feed_date}`
- `GET /api/v1/papers/{paper_id}`
- `GET /api/v1/papers/by-doi/{doi}`

Development OpenAPI is `/api/openapi.json`; docs are `/api/docs`. Production disables docs.

Cross-cutting behavior:

- Required settings are declared in `app/core/config.py`.
- `python -m app.validate_config` reports invalid configuration without values.
- Request IDs are accepted only when ASCII/length-safe; otherwise generated. The same opaque-ID allowlist controls Celery correlation headers; JSON logs carry request/task/correlation IDs.
- Exception responses use a stable error envelope and request ID.
- Logs redact URL passwords, tokens, Cookie/auth values, `mailto` and general email shapes.
- `httpx/httpcore` request logging is suppressed at WARNING or above before source calls; container Uvicorn raw access logs are disabled so query/path IDs cannot bypass structured redaction.
- CORS origins and trusted hosts are explicit arrays.

## 7. Authentication and Ownership

- Email input is trimmed and normalized consistently for registration/login.
- Passwords are 15–256 NFC Unicode code points and use Argon2id at or above OWASP minimum `m=19456 KiB, t=2, p=1`.
- Missing users execute dummy Argon2 verification; login errors remain generic.
- Registration returns the same 202 class for new/existing normalized emails and does not auto-login.
- Redis pre-sessions carry CSRF state before authentication; successful login rotates into a new database session.
- Browser cookies contain only high-entropy raw tokens. PostgreSQL stores SHA-256 session/CSRF hashes, idle/absolute expiry, last-seen and revocation state.
- State-changing authenticated routes require a synchronizer CSRF token and same-origin behavior.
- Admin mutations additionally require a UUID `Idempotency-Key` and execute through one AdminCommand transaction seam.
- Unauthenticated admin access is 401；authenticated non-admin access is audited and returns stable 404 without target disclosure.
- Login has per-account/per-IP limits; registration and CSRF issuance have IP limits.
- Subscription, paper and correction reads include `user_id` ownership predicates and use 404 for inaccessible resources.
- Role provisioning is explicit CLI-only (`python -m app.cli.admin set-role --user-id <uuid> --role <user|admin>`) and role changes revoke active Sessions.
- Development may explicitly use `SESSION_COOKIE_SECURE=false`; production rejects it and uses `__Host-` cookie names.

## 8. Database and Data Identity

Alembic revisions:

- `20260731_0001`: Phase 00 `users` and `user_sessions` foundation.
- `20260731_0002`: Phase 01 auth/session completion, journals/ISSNs, subscriptions, source watches/checkpoints, papers/evidence/authors/keywords and task failures.
- `20260801_0003`: Phase 02 OpenAlex identities/evidence, taxonomy, subscription filters/matches and daily feeds.
- `20260801_0004`: Phase 03 Preprint record kind, arXiv checkpoints/categories, Paper Revisions, publication relations and Feed Revision snapshots.
- `20260801_0005`: deterministic topic-recommendation support, persisted `match_mode` and classifier v3 migration.
- `20260801_0006`: persistent source pause/resume/reason state, recovery timestamp and due-state index.
- `20260801_0007`: `users.role`, privacy-safe `audit_logs`, idempotent `admin_commands`, `source_run_failures`, durable `recovery_requests` and `correction_requests`.

Key tables:

- Identity/auth: `users`, `user_sessions`.
- Journal/Paper identity: `journals`, `journal_issns`, `journal_source_identifiers`, `paper_identifiers`, `paper_id_aliases`.
- User configuration: `subscriptions`, `subscription_sources`, `subscription_journals`, `subscription_watches`, `subscription_filters`, `subscription_taxonomy_filters`.
- Shared polling: `source_watches`, `source_checkpoints`.
- Bibliographic records: `papers`, `paper_source_records`, `paper_authors`, `paper_keywords`, `paper_topics`, `taxonomy_nodes`, `paper_versions`, `paper_relations`.
- Matching/feed: `subscription_matches`, `daily_feeds`, `feed_items`.
- Diagnostics/control: `task_failures`, `source_run_failures`, `recovery_requests`, `audit_logs`, `admin_commands`, `correction_requests`.

Durable rules:

- ISSNs use modulus-11 validation and normalized hyphen form.
- Print/electronic aliases converge on one Journal; canonical priority is electronic, then print, then lexical fallback.
- Shared watch uniqueness is non-null `(source_platform, watch_type, condition_key)`.
- DOI is the canonical journal-article cross-source identifier; OpenAlex Work ID is stable when DOI is absent. Late DOI reconciliation creates a direct old-Paper-ID alias and preserves source evidence.
- A versionless arXiv ID owns one Preprint Paper. Revisions v1..vN remain rows under that Paper; DOI is only `PUBLISHED_AS` relation evidence and never becomes Preprint identity.
- Author/keyword/topic replacement is source-specific; Crossref replay cannot remove OpenAlex evidence.
- Match rows are versioned by classifier/filter version; Feed rows retain immutable reason snapshots.
- Feed uniqueness is `(subscription_id, feed_date)` with unique Paper/rank items; latest aggregation selects only each subscription's newest date.
- Raw metadata is sanitizer-controlled selected public bibliographic data, not a complete upstream payload.
- Record Rejection (`task_failures`) remains diagnostic and is not advertised as exact replay. Source Run Failure represents an exhausted source window and may create one active durable Recovery Request.
- Correction resolution changes request state only and never mutates Paper identity or bibliographic truth.
- There is no durable Crossref/OpenAlex cursor or arXiv resumption-token column. External cursors/tokens remain task-local.

## 9. Crossref Adapter and Task Semantics

Primary implementation:

- `apps/api/app/adapters/crossref.py`
- `apps/api/app/services/{watch,normalization,ingestion}.py`
- `apps/api/app/tasks/source.py`

Rules:

- Live Crossref requires a valid monitored `CROSSREF_CONTACT_EMAIL`; the value lives only in local `.env`.
- Example-domain contact values are fixtures only and are rejected against the real API.
- Work requests use a fixed `select` allowlist and recursively remove abstract/body/full-text/PDF/link/resource/reference/authentication/email fields before `RawPaper`.
- Official paper URLs are generated as `https://doi.org/{normalized_doi}`; upstream URL/link/resource fields are not trusted.
- Crossref update-date filters use UTC `yyyy-MM-ddTHH:mm:ss` without trailing `Z`; preserve the exact-parameter regression test.
- One global Redis single-flight lock controls live Crossref HTTP calls. Response headers drive conservative pacing; honor `Retry-After` where present.
- Durable checkpoints store fixed update windows/high-water only. Cursor values are task-local and must not survive a restart.
- `source.poll` uses late ACK, worker-loss rejection and a PostgreSQL session advisory lock per watch.
- Commit the implicit connection transaction immediately after obtaining the session advisory lock before binding `AsyncSession`; otherwise page/checkpoint commits can be rolled back on connection exit.
- High-water advances only after the entire fixed window completes. Crash/retry replays the window through idempotent upserts.
- 403 disables the watch; retryable 429/5xx/timeout/malformed JSON does not advance progress.
- Celery messages carry `source_watch_id` only; never put upstream payloads in broker messages/results.

Verified live Phase 01 evidence used low-volume ISSN `2475-9066`: 12 papers and 12 source records persisted; immediate replay added zero rows; prohibited-field and current-log contact scans were zero.

## 9b. OpenAlex, Matching and Feed Semantics

Primary implementation:

- `apps/api/app/adapters/openalex.py`
- `apps/api/app/services/{enrichment,matching,preview,feeds,dates}.py`
- `apps/api/app/repositories/{paper_identity,taxonomy,matches,feeds}.py`
- `apps/api/app/tasks/{source,subscription,feed}.py`

Rules:

- Live OpenAlex requires `OPENALEX_API_KEY` from ignored `.env`; requests use the approved HTTPS host, fixed root projection and a global single-flight lock.
- Nested allowlists discard abstract, locations, content/PDF URLs, raw author/affiliation and credential-shaped fields before `RawPaper`.
- Free-tier discovery is publication-date bounded convergence: task-local cursor, 7-day overlap, capped bootstrap and periodic recent rescan. Do not claim a complete created/updated/deletion stream.
- One-hop merged-entity redirects must remain HTTPS on the approved host/port. Plan-required 429 is non-retryable; quota reset supports delta/date/epoch forms and is bounded.
- Matcher `ruleset-2026-08-01-v3` uses NFKC, casefold, Unicode Letter/Number tokens, CJK substring semantics and exclusion-first scoring. Broad preserves category-or-label behavior; Preprint focused requires category plus include-label evidence. Persist reason, score, classifier version and filter version.
- Preview is cache-first and matched-only. Cold journals use shared watches plus a 15-minute lease; HTTP never waits for unbounded Works scans.
- UTC instants convert to IANA local `feed_date`; Phase 02 does not promise an exact delivery wall time.
- Controlled JOSS evidence used Source `S4210214273`: one bootstrap Works page processed 100, one incremental replay page processed 9, durable OpenAlex record/identifier counts remained 101, and duplicate/forbidden/log-secret scans were zero.

## 9c. arXiv Preprint, Recommendation and OAI Semantics

Primary implementation:

- `apps/api/app/adapters/arxiv.py`
- `apps/api/app/services/{arxiv_catalog,arxiv_normalization,arxiv_ingestion,arxiv_topic_recommendations,relations}.py`
- `apps/api/app/repositories/{taxonomy,versions,relations,watches}.py`
- `apps/api/app/tasks/{source,paper}.py`

Rules:

- The checked-in official catalog contains 155 active categories. Product/API/Watch identity uses codes such as `cs.DL`; transport-only SetSpecs are derived centrally, for example `cs:cs:DL`, and must never leak into product identity, persistence, logs, Redis or task payloads.
- OAI transport uses exact `/oai`, fixed category/datestamp windows, task-local resumption tokens, one global connection, at least three-second pacing, strict XML/schema rejection and a 32 MiB decoded-body cap.
- Adapter projection removes abstract, comments, submitter, journal-ref, PDF/source links, raw XML and authentication-shaped fields before domain objects.
- `ARXIV_LIVE_ENABLED=false` rejects before transport. The corrected controlled gate completed one valid empty window in one request and restored live-off; this does not authorize continuous harvesting.
- `arxiv-topic-recommendations-2026-08-01-v1` is a checked-in 20-profile bilingual product suggestion layer, not official taxonomy. Ranking is local/deterministic; users must explicitly Apply and may browse all official categories.
- Recommendation input uses authenticated POST body, opaque rate keys and no-store response; query text is absent from URL, logs, Redis, Celery, database and response echo.
- Existing subscriptions migrated broad. New Web Preprint flow defaults focused; exclusions remain terminal. Classifier v3 refreshes current Matches before current Feed materialization and never rewrites historical Feed snapshots.

## 9d. Phase 04A Source Resilience and Observability

Primary implementation:

- `apps/api/app/repositories/watches.py`
- `apps/api/app/services/{source_policy,metrics}.py`
- `apps/api/app/core/{logging,metrics,middleware}.py`
- `apps/api/app/tasks/{celery_app,source,maintenance}.py`
- `apps/api/app/api/health.py`

Rules:

- `SourceWatch.enabled` remains user/subscription intent. Automatic runtime suspension uses `paused_at`, `resume_at` and a bounded `pause_reason_code`; success clears automatic pause state.
- Five consecutive retryable Watch errors open a 900-second pause by default. A Redis per-source burst circuit defaults to 10 failures in 60 seconds and a 900-second cooldown; keys contain only a fixed source label.
- Source circuits wrap, rather than replace, Adapter-specific Crossref/OpenAlex/arXiv limiter, `Retry-After`, quota, host and pacing behavior.
- Due claims reserve `SOURCE_STALE_RECOVERY_SECONDS` (default 600), exceeding the 330-second Celery hard limit. `source.recover_stale` runs every 300 seconds and may only release expired automatic pauses or repair stale scheduling plus `last_recovered_at`.
- Recovery never advances/erases high-water or pending windows and never mutates Papers, Revisions, Matches or Feeds.
- Internal `GET /metrics` exposes exact low-cardinality `paper_daily_*` HTTP/source/circuit/Watch/failure metrics. It returns bounded dependency gauges on partial DB/Redis failure; Caddy host `/metrics` remains 404.
- HTTP and Celery correlation accepts opaque ASCII IDs only. Do not add users, DOI/arXiv IDs, query text, email or full URLs to labels/headers/logs.
- Phase 04B manual pause uses `resume_at=NULL` so automatic recovery cannot clear it; admin retry continues through the same source protections.

## 9e. Phase 04B Admin, Audit, Recovery and Correction Semantics

Primary implementation:

- `apps/api/app/services/{admin_commands,audit,client_identity,corrections}.py`
- `apps/api/app/repositories/{admin_queries,source_failures,corrections,watches}.py`
- `apps/api/app/api/v1/admin/`, `apps/api/app/api/v1/corrections.py`
- `apps/api/app/cli/admin.py`
- `apps/web/src/components/{admin,corrections,legal}/`
- `scripts/compliance-scan.sh`

Rules:

- Audit events/outcomes/details are fixed allowlists. Failed login stores no email or raw IP；IP is canonicalized then HMAC-SHA256 hashed with required `AUDIT_IP_HASH_KEY` (at least 32 bytes).
- Login Session + success audit, logout revoke + audit, and protected admin domain mutation + audit commit atomically. Audit failure rolls the protected operation back.
- `AdminCommand` uniqueness is `(actor_user_id, idempotency_key)`. Same key/fingerprint reconstructs the original response；different fingerprint returns 409. HTTP admin mutation never dispatches Celery directly.
- Manual `admin_manual` pause has precedence over source success/error/circuit/stale finalizers. Resume does not modify Watch `enabled`, checkpoint or failure counters.
- One unresolved SourceRunFailure exists per Watch and one active RecoveryRequest per failure. Dispatcher claim writes task ID/status/lease atomically；queue delivery remains at-least-once and completed/failed duplicate messages make zero transport calls.
- User corrections are owner-scoped and bounded. User-authored text remains outside audit details and is rendered as inert escaped text. Admin accepted/rejected state never edits Paper metadata.
- Internal metrics preserve Phase 04A names/labels；manual pause changes Watch state but is excluded from circuit-open gauge.

## 9f. Phase 04D Supply-chain, Launch Validation and Runtime Observation

Primary implementation/evidence:

- `apps/api/Dockerfile`, `apps/web/Dockerfile`, `infra/postgres/Dockerfile`, `infra/caddy/Dockerfile`
- `scripts/{security-scan,compliance-scan,production-preflight,smoke-production,failure-injection}.sh`
- `apps/api/tests/{unit,integration}/test_phase04d*`
- `apps/web/tests/e2e/phase04d-*`
- `process/features/paper-daily-mvp/reports/harness/phase-04d/`

Rules:

- Release evidence pins both Trivy scanner and vulnerability DB immutable digests. Node full/production, Python lock and every final production image must report zero Critical/High without VEX, ignore files, severity downgrade or risk acceptance.
- Caddy v2.11.4 is compiled from immutable source through module `paper-daily.local/caddy-build`, copying upstream `cmd/caddy/main.go` unchanged. Build-info and the exact package-attributed 134-line inventory are mandatory compatibility evidence.
- Production Web contains no npm/npx/Corepack/pnpm/Yarn. PostgreSQL 16 replaces vulnerable `gosu` with `su-exec` and uses a scratch-flattened final filesystem while preserving the official entrypoint contract.
- Phase 04D acceptance identity is fixed to project `paper_daily_phase04d_acceptance`, database `paper_daily_phase04d_staging`, HTTP `127.0.0.1:18086` and HTTPS `127.0.0.1:18444`. Staging omits Beat and keeps enabled Watches zero.
- Source 429/503/timeout verification is fixture-only through MockTransport, `paper_daily_test` and Redis `/3`–`/5`. The acceptance failure harness may kill/restart only exact labeled acceptance services.
- Worker-loss proof uses existing `subscription.match`, PostgreSQL advisory locking, late ACK, fixed task ID and Redis visibility timeout. Acceptance uses 10 seconds for bounded evidence; server mode remains 3600.
- Active development schedulers require causal non-interference proof rather than frozen counts or a broad scheduler waiver. Preserve immutable `B0`; record historical `H = B0 → O0`; take read-only repeatable-read `O0/O1` snapshots with count/row digests; require exact allowlisted root/child task metadata, Watch/checkpoint timing and row scope for every delta.
- Allowed scheduler roots are `source.dispatch_due`, `feed.materialize_due` and `source.recover_stale`. Allowed descendants are `source.poll`, `paper.match`, `paper.relate` and `subscription.match` along the registered graph. Unknown/manual/preview/arXiv tasks or missing correlation evidence block attribution.
- Close only when carry-in/observed tasks are terminal and active/reserved/scheduled/queued/unacked are empty. `unclassified_mutations` and `open_tasks_at_close` must both be empty. Do not pause Beat, edit checkpoints, delete rows or rebaseline to force a pass.

## 10. Web Product Surface

Routes:

- `/`: product/foundation landing page.
- `/register`, `/login`: pre-session CSRF auth forms.
- `/subscriptions`: protected journal-first subscription dashboard.
- `/subscriptions/new`: journal confirmation, taxonomy/label rules and matched-only preview wizard.
- `/subscriptions/preprints/new`: authenticated topic-first Preprint Discovery with suggestions, complete category browse, broad/focused controls and safe preview states.
- `/subscriptions/[id]`: subscription settings and current-record diagnostics.
- `/feeds`, `/feeds/[date]`: latest and historical materialized feeds.
- `/papers`, `/papers/[id]`: Paper list/detail with match reasons, source provenance and correction entry.
- `/corrections`: authenticated correction submission/history.
- `/admin/sources`, `/admin/failures`, `/admin/corrections`: role-guarded admin operations.
- `/privacy`, `/sources`: public data/privacy/source/live-off disclosure.

Components are under `apps/web/src/components/{auth,subscriptions,feeds,papers,admin,corrections,legal}/`.

Behavior:

- Registration does not auto-login; users explicitly log in after generic account processing.
- Normal users search by journal name/ISSN for formal publications or use a separate natural-language Preprint Discovery entry; they never select Crossref/OpenAlex/arXiv platforms.
- Recommendation suggestions are inert until explicit Apply. Unknown intent routes to complete category browse; ambiguous short acronyms display a warning.
- Preview exposes syncing/partial/ready/failed state and only matched Papers with versioned reasons.
- Feed history is immutable; same-Paper multi-subscription aggregation keeps bounded evidence from each subscription.
- DOI links are generated from normalized DOI; OpenAlex-only Papers use validated `openalex.org/{Work-ID}` links.
- Deleting the final subscription disables an orphan watch but preserves its checkpoint and already collected public metadata. Preview-only arXiv Watches remain disabled and expire when unbound.
- Loading, empty, failure and populated states plus desktop/mobile layouts were explicitly accepted in Phase 02.

## 11. Environment Variables

Documented names are in `.env.example`.

Foundation:

- `APP_NAME`, `APP_VERSION`, `ENVIRONMENT`, `LOG_LEVEL`
- `POSTGRES_DB`, `POSTGRES_TEST_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `DATABASE_URL`
- `REDIS_URL`, `CELERY_BROKER_URL`, `CELERY_RESULT_BACKEND`
- `ALLOWED_ORIGINS`, `TRUSTED_HOSTS`, `DEPENDENCY_TIMEOUT_SECONDS`
- `API_INTERNAL_URL`, `PROXY_PORT`

Phase 01:

- `CROSSREF_CONTACT_EMAIL`, `CROSSREF_BASE_URL`, `CROSSREF_ROWS`
- `CROSSREF_CONNECT_TIMEOUT_SECONDS`, `CROSSREF_READ_TIMEOUT_SECONDS`
- `CROSSREF_INITIAL_LOOKBACK_DAYS`
- `SESSION_COOKIE_SECURE`, `SESSION_IDLE_SECONDS`, `SESSION_ABSOLUTE_SECONDS`, `PRE_SESSION_SECONDS`

Phase 02:

- `OPENALEX_API_KEY`, `OPENALEX_BASE_URL`, `OPENALEX_ROWS`
- `OPENALEX_CONNECT_TIMEOUT_SECONDS`, `OPENALEX_READ_TIMEOUT_SECONDS`
- `OPENALEX_PUBLICATION_OVERLAP_DAYS`, `OPENALEX_BOOTSTRAP_MAX_PAGES`
- `OPENALEX_INCREMENTAL_MAX_PAGES`, `OPENALEX_RESCAN_INTERVAL_DAYS`, `OPENALEX_POLL_INTERVAL_SECONDS`

Phase 03:

- `ARXIV_LIVE_ENABLED`, `ARXIV_OAI_BASE_URL`, `ARXIV_ABS_BASE_URL`
- `ARXIV_CONNECT_TIMEOUT_SECONDS`, `ARXIV_READ_TIMEOUT_SECONDS`, `ARXIV_REQUEST_INTERVAL_SECONDS`
- `ARXIV_RESPONSE_MAX_BYTES`, `ARXIV_INITIAL_LOOKBACK_DAYS`, `ARXIV_WINDOW_DAYS`
- `ARXIV_MAX_WINDOWS_PER_TASK`, `ARXIV_MAX_PAGES_PER_TASK`, `ARXIV_POLL_INTERVAL_SECONDS`

Phase 04A:

- `SOURCE_CIRCUIT_ERROR_THRESHOLD`, `SOURCE_CIRCUIT_COOLDOWN_SECONDS`
- `SOURCE_GLOBAL_FAILURE_WINDOW_SECONDS`, `SOURCE_GLOBAL_FAILURE_THRESHOLD`
- `SOURCE_STALE_RECOVERY_SECONDS`, `METRICS_ENABLED`

Phase 04B:

- `AUDIT_IP_HASH_KEY` — required development/test secret, at least 32 bytes；never print or commit it.

Phase 04C production:

- `DEPLOYMENT_MODE`, `APP_DOMAIN`, `PUBLIC_BIND_IP`, `HTTP_PORT`, `HTTPS_PORT`, `TLS_CONTACT_EMAIL`, `CADDY_CONFIG_FILE`, `REQUEST_BODY_MAX_BYTES`
- `POSTGRES_PASSWORD_FILE`, `CROSSREF_CONTACT_EMAIL_FILE`, `OPENALEX_API_KEY_FILE`, `AUDIT_IP_HASH_KEY_FILE` — absolute host file paths outside the repository; inside application containers they are fixed `/run/secrets/*` paths.
- Per-service `*_CPUS`, `*_MEMORY`, `*_PIDS` overrides for Postgres, Redis, migrate, API, Worker, Beat, Web and Caddy.

`.env` and `.env.*` runtime files are ignored and must never be committed, printed, placed in reports or copied into task metadata. Development Compose publishes only Caddy on `127.0.0.1:8080`; Production Compose publishes only Caddy at the explicitly configured bind/ports.

## 12. Linting, Testing and Quality

Read `process/context/tests/all-tests.md` for exact runner and live-smoke procedures.

- ESLint applies Next.js core web vitals and TypeScript rules.
- Ruff checks imports, correctness, async and basic security rules; Ruff format is authoritative.
- Mypy runs strict over `app` and `tests`.
- OpenAPI JSON and generated TypeScript declarations are committed artifacts; drift is failure.
- External API tests default to fixtures/MockTransport.
- API integration tests run through `scripts/run-api-integration.sh` against guarded `paper_daily_test` plus Redis 3/4/5; a session fixture rejects runtime targets before destructive reset.
- Any approved live smoke must be low-frequency, use required local credentials, avoid logging full URLs and scan current logs/data afterward.
- Task tests must prove database effects and checkpoint state after the real `_poll_source` transaction boundary, not only service-level commits.
- Exact outbound request parameter tests are required for source API time/filter/cursor syntax.
- Phase 04D verified 90 API unit/contract tests, 40 guarded integration tests, 17 Web unit tests, 31 full Chromium tests, 5 dedicated accessibility tests and 9 production smoke/a11y scenarios.
- Source resilience tests must cover active/expired/manual pause truth, concurrent per-source failure isolation, claim lease versus task hard limit, checkpoint/pending-window immutability and internal/public metrics 200/404.
- Phase 04B integration additionally covers admin 401/404/403/400/409, 20-way idempotency concurrency, audit rollback, CLI Session revoke, manual-pause races, recovery pending/dispatched/completed/failed/stale states, correction ownership/inert XSS and metrics semantics.

## 13. Security Posture

- PostgreSQL and Redis have no host-published ports in base Compose.
- Runtime application containers use UID/GID 10001.
- Base images use recorded multi-architecture digests.
- Caddy sends `nosniff`, `DENY` frame and strict referrer headers.
- Argon2id, revocable hashed sessions, synchronizer CSRF, rate limits and ownership filters are verified.
- Crossref, OpenAlex and arXiv allowlist/denylist cleaning occurs before domain objects, queue messages, database, API and UI.
- Production configuration requires secure cookies and approved HTTPS source hosts.
- Current app/worker logs must have zero raw/encoded contact, unredacted `mailto`, session, CSRF, authorization and connection-password matches.

Verified Phase 04C production boundary:

- Production rejects direct Secret environment values, insecure Cookie/origin/host/source settings, body-cap drift and arXiv live true.
- Caddy replaces client request IDs, redirects HTTP to HTTPS, supplies HSTS/CSP/security headers and keeps public `/metrics` 404.
- Caddy and pure ASGI middleware both enforce exactly 65536 bytes; overflow/invalid length returns safe 413/400 before protected mutation.
- Only Caddy publishes host ports. Application services run as `10001:10001`, drop all capabilities, use read-only roots/bounded tmpfs/resources/PIDs; documented minimum exceptions apply to Caddy/Postgres/Redis.
- Production currently has no backup, restore, retention, disaster-recovery, RPO or RTO guarantee.

Verified Phase 04D launch boundary:

- Node full/production, Python lock and API/Web/PostgreSQL/Redis/Caddy final images pass the pinned zero-Critical/High gate with no ignore/VEX/waiver.
- Production Web contains no package manager; PostgreSQL 16 uses a flattened `su-exec` runtime; Caddy 2.11.4 uses the unchanged-entrypoint wrapper module with exact 134-line inventory.
- Accessibility serious/critical findings and keyboard traps are zero.
- Fixture source faults, worker loss, Redis/PostgreSQL restart and migration replay converge without duplicate/lost state.
- User approved single-server readiness; exact acceptance cleanup and revised Runtime Option A passed.

## 14. Monitoring and Operations

Compose project name is `paper-daily-mvp`; no fixed container names are used. Services:

- `postgres`, `redis`, `api`, `worker`, `beat`, `web`, `reverse-proxy`.
- Runtime Redis DB `/0`: Celery broker; `/1`: result backend; `/2`: pre-session, rate limits, preview cache, source pacing/locks, source circuit TTLs and bounded metrics counters. Integration uses disposable `/3`, `/4`, `/5`.
- Development API startup validates config, applies migrations, then starts Uvicorn with raw access logs disabled. Production API/Worker/Beat never migrate; the one-shot `migrate` service is the only Alembic writer and application services wait for its successful completion.
- Worker registers `system.ping`, `source.dispatch_due`, `source.poll`, `source.recover_stale`, `paper.match`, `paper.relate`, `subscription.match`, `feed.materialize_due`, `feed.materialize`.
- Beat dispatches due source watches every 60 seconds, stale recovery every 5 minutes and due Feed materialization every 15 minutes.
- Liveness does not depend on downstream services; readiness requires PostgreSQL and Redis.
- API-network `/metrics` is Prometheus text and may degrade to dependency gauges; base Caddy `/metrics` remains 404.
- Production deployment is defined independently in `infra/docker-compose.prod.yml`: edge/data networks, optional `scheduler` Beat profile, Caddy staging/server modes and persistent Postgres/Redis/Caddy volumes. Phase 04D verified final scans, accessibility, fault injection, cleanup and server-readiness decision; no backup work is implied.

Do not stop, modify or reuse unrelated Docker projects. Paper Daily base runtime is exposed only through `127.0.0.1:8080`.

## 15. Conventions and Rules

- Keep TypeScript/Python modules focused and roughly below 200 lines when practical.
- Prefer explicit result/error handling and deterministic contracts.
- Source adapters remain modules in the existing API/worker; do not create microservices.
- Database schema changes require additive/reversible Alembic migrations plus upgrade/downgrade/data checks.
- New API response types originate in FastAPI and are generated for Web.
- One phase plan is the execute anchor; do not widen into later phases.
- The Phase 00–04D program is closed. Do not reuse completed plans as execute anchors; post-MVP changes begin from backlog with fresh research and a new approved plan.
- Source task integration tests must exercise the actual lock/session/commit boundary.
- Never log complete external request URLs when query/header identity contains contact or credentials.

## 16. Key Files and Durable Evidence

- Architecture: `paper_daily_mvp_architecture.md`
- Program archive: `process/features/paper-daily-mvp/completed/completed_paper_daily_mvp_PROGRAM_PLAN_31-07-26.md`
- Phase 00 archive: `process/features/paper-daily-mvp/completed/completed_phase_00_foundation_PLAN_31-07-26.md`
- Phase 01 archive: `process/features/paper-daily-mvp/completed/completed_phase_01_crossref_vertical_slice_PLAN_31-07-26.md`
- Phase 01 report: `process/features/paper-daily-mvp/reports/phase-01-crossref_REPORT_31-07-26.md`
- Phase 01 harness: `process/features/paper-daily-mvp/reports/harness/phase-01/`
- Phase 02 archive: `process/features/paper-daily-mvp/completed/completed_phase_02_openalex_matching_feeds_PLAN_31-07-26.md`
- Phase 02 report: `process/features/paper-daily-mvp/reports/phase-02-openalex-feeds_REPORT_31-07-26.md`
- Phase 02 harness: `process/features/paper-daily-mvp/reports/harness/phase-02/`
- Phase 03 archive: `process/features/paper-daily-mvp/completed/completed_phase_03_arxiv_preprints_PLAN_31-07-26.md`
- Phase 03 report: `process/features/paper-daily-mvp/reports/phase-03-arxiv_REPORT_31-07-26.md`
- Phase 03 harness: `process/features/paper-daily-mvp/reports/harness/phase-03/`
- Phase 03 execution commit: `b5fdc6f`
- Phase 04A archive: `process/features/paper-daily-mvp/completed/completed_phase_04a_resilience_observability_PLAN_11-08-26.md`
- Phase 04A report: `process/features/paper-daily-mvp/reports/phase-04a-resilience-observability_REPORT_11-08-26.md`
- Phase 04A harness: `process/features/paper-daily-mvp/reports/harness/phase-04a/`
- Phase 04A execution commit: `ed95a33`
- Phase 04B archive: `process/features/paper-daily-mvp/completed/completed_phase_04b_admin_audit_compliance_PLAN_11-08-26.md`
- Phase 04B report: `process/features/paper-daily-mvp/reports/phase-04b-admin-audit-compliance_REPORT_11-08-26.md`
- Phase 04B harness: `process/features/paper-daily-mvp/reports/harness/phase-04b/`
- Phase 04B execution commit: `9463a32`
- Phase 04C archive: `process/features/paper-daily-mvp/completed/completed_phase_04c_production_deployment_backup_PLAN_11-08-26.md`
- Phase 04C report: `process/features/paper-daily-mvp/reports/phase-04c-production-deployment_REPORT_11-08-26.md`
- Phase 04C harness: `process/features/paper-daily-mvp/reports/harness/phase-04c/`
- Phase 04C execution commit: `96decec`
- Deployment runbooks: `docs/deployment.md`, `docs/migrations.md`, `docs/secrets.md`, `docs/operations.md`
- Phase 04 umbrella archive: `process/features/paper-daily-mvp/completed/completed_phase_04_production_readiness_PLAN_31-07-26.md`
- Phase 04D archive: `process/features/paper-daily-mvp/completed/completed_phase_04d_launch_validation_PLAN_11-08-26.md`
- Phase 04 final report: `process/features/paper-daily-mvp/reports/phase-04-production_REPORT_31-07-26.md`
- Feature status/backlog router: `process/features/paper-daily-mvp/README.md`
- Decision record: `PHASE_01_APPROACH_A_DECISIONS.md`
- Testing router: `process/context/tests/all-tests.md`

## 17. Open Questions and Next State

- The verified launch boundary keeps continuous arXiv live disabled; enabling it requires a dedicated backlog-derived plan.
- CI provider is not selected; the repository currently tracks a GitHub `origin/main` remote.
- Production domain, TLS contact and deployment host are not selected. There is intentionally no backup destination, storage-encryption or disaster-recovery contract.
- Phase 04B resolved durable auth/admin audit, idempotent admin recovery and correction UX without bypassing 04A circuits.
- Phase 04C resolved request-body limiting, TLS/file-backed Secrets, dedicated migrations, independent Compose and container hardening in local isolated staging.
- Phase 04D resolved deferred dependency/image findings, accessibility, failure rehearsal, final acceptance cleanup and runtime scheduler attribution.
- Phase 00–04D execution and user acceptance are complete. No active plan remains; the next valid state is a new RESEARCH/PLAN cycle for a selected backlog item.
