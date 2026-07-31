# Phase 01 Crossref Vertical Slice — Execution Report

**Date**: 2026-07-31
**Selected plan**: `process/features/paper-daily-mvp/active/phase_01_crossref_vertical_slice_PLAN_31-07-26.md`
**Approach**: Approach A — compliance-first and replay-first
**Closeout state**: ✅ VERIFIED — automated, live Crossref and explicit user product gates pass

## Summary

Phase 01 product code is implemented across FastAPI, PostgreSQL, Redis, Celery, generated OpenAPI contracts and Next.js. Automated authentication, CSRF, ownership, migration, alias/watch uniqueness, idempotent ingestion, compliance, build, Compose and browser regression gates pass.

A real monitored Crossref contact is configured locally and the controlled catalog/works/poll/replay acceptance passes. The user explicitly confirmed registration/login, subscription, populated feed, paper detail/DOI, pause/resume/delete and desktop/mobile behavior on 2026-07-31. Phase 01 is `✅ VERIFIED` and ready for its execution commit followed by UPDATE PROCESS archival.

## Delivered

### Authentication and Security

- Argon2id password hashing with explicit OWASP-minimum memory/time/parallelism parameters.
- Shared email normalization for registration and login.
- Generic 202 registration response for new/existing users; no auto-login.
- Generic login failure plus missing-user dummy Argon2 verification.
- Redis pre-session CSRF for registration/login and session rotation after login.
- Database sessions store only session/CSRF hashes, idle/absolute expiry and revocation state.
- Login/account/IP, registration/IP and CSRF/IP rate limits.
- Production rejects `SESSION_COOKIE_SECURE=false`; development HTTP exception remains explicit.
- Ownership filters are embedded in subscription/feed/paper queries.

### Journal and Watch Identity

- Reversible Alembic `20260731_0002` extends the immutable Phase 00 baseline.
- Internal Journal plus validated print/electronic ISSN aliases.
- Canonical priority: electronic, print, lexical fallback.
- PostgreSQL transaction advisory locks serialize alias reconciliation.
- Shared watch identity uses non-null `(source_platform, watch_type, condition_key)`.
- Deleting/disabling the final active subscription disables the watch but preserves checkpoint state.

### Crossref Ingestion

- Live requests require a monitored contact email; example-domain contacts are rejected against the real Crossref base URL.
- Work calls use the locked `select` field list.
- Immediate top-level and nested allowlists remove forbidden/unknown fields before `RawPaper`.
- Celery messages carry only watch IDs.
- Crossref HTTP requests are globally single-flight with conservative response-header pacing.
- `source.poll` uses late ACK, worker-loss redelivery and a per-watch PostgreSQL advisory lock.
- Durable state stores fixed update-time windows; cursors remain task-local.
- DOI/source/author/subject writes are idempotent and high-water advances only after full-window completion.
- 429, 403, 5xx, timeout, malformed JSON and invalid-item classes are handled without retaining upstream bodies.

### Product Surface

- Registration, login, logout and protected session behavior.
- Crossref journal catalog search and ISSN subscription management.
- Current journal record feed labeled `materialized=false` / “当前期刊记录”.
- Paper details contain allowed bibliographic metadata, source evidence and generated DOI official links only.
- Responsive desktop/mobile layout with loading, empty, failure and populated states.
- FastAPI remains the OpenAPI source of truth; Web types are generated.

## Migration Evidence

- `alembic check`: no pending operations.
- Downgrade `20260731_0002 -> 20260731_0001`: only `alembic_version`, `users`, `user_sessions` remained.
- Upgrade `20260731_0001 -> 20260731_0002`: head restored and readiness returned 200.
- Phase 00 revision was not edited.

## Automated Verification

| Gate | Result |
|---|---|
| `pnpm lint` | PASS |
| `pnpm typecheck` | PASS |
| Web unit | PASS — 4 |
| API unit/contract | PASS — 18 |
| API integration | PASS — 5, including real `_poll_source` transaction persistence |
| `pnpm openapi:check` | PASS |
| Next production build | PASS |
| Compose build/health | PASS — 7 services |
| Phase 01 Playwright | PASS — 1 |
| Phase 00 Playwright | PASS — 1 |
| Alembic check/round-trip | PASS |
| Celery control and `system.ping` | PASS |
| Plan/context strict validators | PASS |

## Data and Compliance Evidence

Populated-fixture verification returned zero violations for:

- duplicate watch identities;
- duplicate ISSN aliases;
- duplicate DOI rows;
- duplicate source records;
- duplicate author order;
- forbidden keys in selected raw metadata;
- durable cursor columns;
- invalid session/CSRF hash lengths.

Current API/worker/beat/web/proxy logs contain zero contact-email, unredacted `mailto`, session-cookie, CSRF, authorization, connection-password or forbidden-metadata matches. Only Caddy is host-published at `127.0.0.1:8080`.

Missing-contact behavior was first verified to return safe `crossref_configuration` status without moving high-water. After a real monitored contact was configured, the controlled live evidence was:

- journal: ISSN `2475-9066` (low-volume public journal);
- catalog and 24-hour works boundary: HTTP 200, rate limit `10`, interval `1s`, forbidden keys `0`;
- first real worker task `9a9c5518-5b0d-4fa6-b91d-f2037ee4c9d5`: one page, 12 processed, 0 failed;
- replay task `d0aed344-0e71-4708-8d8b-6621e46ef9eb`: one page, 0 processed, 0 failed;
- before/after/replay durable counts: `0/0/0/0 -> 12/12/43/0 -> 12/12/43/0` for papers/source records/authors/keywords;
- checkpoint advanced after completion, retained no cursor/pending window and recorded no error;
- duplicate and forbidden-metadata SQL checks returned zero.

## Adversarial Evidence

Passed:

- duplicate registration enumeration resistance;
- missing-user/wrong-password generic path;
- cross-origin request rejection and CSRF rotation;
- sixth account login attempt rate-limited;
- cross-user subscription denial;
- concurrent print/electronic alias convergence;
- idempotent DOI replay and checkpoint completion ordering;
- 429 with/without `Retry-After`, 403, 5xx, timeout and malformed JSON classification;
- nested abstract/link/resource/reference/token/email/authenticated-field removal;
- migration replay.

See `reports/harness/phase-01/adversarial-validation.json`.

## Security Review

Application review found no unresolved Critical or High reachable finding. Python audit found zero known vulnerabilities across 51 resolved dependencies. Secret scans are clean.

The first successful live worker request exposed a resolved High logging issue: Celery's INFO-level `httpx` logger emitted the full request URL containing `mailto`. External requests were stopped, `httpx/httpcore` request logging was suppressed, mailto/general-email redaction was added as defense in depth, and affected API/worker/beat containers were recreated. Repeated live poll and current-log scans now report zero raw/encoded contact, unredacted mailto or secret matches.

Node audit reports upstream scanner-high advisories in Next-transitive PostCSS/Sharp and a dev-only brace-expansion issue. Phase 01 has no user-controlled CSS build input, `next/image`, image upload or runtime image-processing route, so effective current reachability is low. Upstream patched Next dependency pins must be revisited before production.

Deferred Phase 04 findings:

- global proxy request-body byte cap;
- durable structured authentication audit sink;
- real TLS/HSTS and production-domain verification.

See `reports/harness/phase-01/security-audit.json`.

## Visual Evidence

- `reports/harness/phase-01/home-desktop.png`
- `reports/harness/phase-01/subscriptions-desktop.png`
- `reports/harness/phase-01/subscriptions-mobile.png`
- `reports/harness/phase-01/feed-desktop.png`
- `reports/harness/phase-01/paper-detail-desktop.png`

## Debugging Record

The first Phase 01 E2E run failed registration. Evidence showed CSRF and cookies worked and the API returned 422 because the test used the special-use `example.test` domain. The fixture was changed to `example.com`; production email validation was not weakened. The exact E2E then passed.

The first live works request returned Crossref `validation-failure`: update-date values ended in `Z`, while this filter accepts `yyyy-MM-ddTHH:mm:ss` without the suffix. A failing request-parameter unit test was added, `_crossref_time()` was corrected, and the same live boundary returned HTTP 200.

The first real Celery poll reported 12 processed but persisted zero rows and did not advance high-water. A focused integration test reproduced the false-completion state. Root cause was the session-level advisory-lock query opening an outer `AsyncConnection` transaction; `AsyncSession(bind=connection).commit()` could not commit beyond that transaction, which rolled back on connection exit. The implicit lock transaction is now committed before constructing durable session work, and unlock is explicitly committed. The regression test and real poll now persist 12 rows and checkpoint progress; replay preserves counts.

That first live worker request also revealed the contact-email logging issue described in Security Review. Current recreated containers pass exact raw/encoded contact and mailto scans with zero matches.

## Plan Fidelity Self-Review

- Approach A invariants are preserved.
- No persistent Crossref cursor, complete work payload, second normalization task, JWT replacement, nullable watch identity or high-concurrency substitution was introduced.
- No OpenAlex, materialized matching, arXiv, notification or production TLS scope was added.
- No material implementation deviation was found.

## User Acceptance Evidence

The user completed the live flow at `http://127.0.0.1:8080` against ISSN `2475-9066` and explicitly confirmed:

- registration and login;
- subscription creation;
- populated paper list;
- paper detail and DOI official link;
- pause, resume and delete behavior;
- desktop and mobile/narrow layout.

Post-confirmation verification found readiness healthy, 12 compliant papers retained, one successful checkpoint with no pending window, zero invalid session hashes, zero forbidden raw metadata and zero current contact/mailto/secret log matches. The selected plan is ready for UPDATE PROCESS archival after its execution commit.
