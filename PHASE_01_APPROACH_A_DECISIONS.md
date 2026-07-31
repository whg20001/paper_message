# Phase 01 Approach A Decision Record

**Project**: Paper Daily MVP
**Phase**: Phase 01 — Crossref core vertical slice
**Decision date**: 2026-07-31
**Status**: Accepted
**Completed plan**: `process/features/paper-daily-mvp/completed/completed_phase_01_crossref_vertical_slice_PLAN_31-07-26.md`

## Decision

Phase 01 adopts **Approach A — compliance-first and replay-first**. The implementation deliberately accepts lower Crossref throughput and duplicate processing so that forbidden fields are removed at the HTTP boundary, authentication state is revocable, journal watches are globally unique, and failed polling windows can be replayed without data loss.

The implementation must not replace this approach with complete Crossref payloads, persistent cursors, throughput-first concurrency, JWT-only sessions, nullable watch identity, or exactly-once claims.

## Ten Resolved Conflicts

### 1. Crossref cursor pagination versus durable recovery

Crossref cursors are suitable only for one uninterrupted pagination run and can expire after a short idle period. Persisting a cursor as the durable checkpoint would make process restarts and delayed retries fragile.

**Decision**: persist an inclusive update-time high-water and a fixed pending window end. Keep the cursor only in task memory. On failure, replay the fixed time window from a new cursor and rely on idempotent database constraints.

### 2. Crossref `select` performance versus data-minimization compliance

Crossref notes that large `select` projections can be slower than a complete response, while complete work responses can include `abstract`, `link`, `resource`, `reference`, and other fields outside the product boundary.

**Decision**: use a fixed HTTP `select` allowlist and immediately apply an allowlist plus recursive denylist. Performance is subordinate to proving that prohibited data never becomes a domain object, task argument, log field, or database value.

### 3. Static rate configuration versus runtime response headers

Crossref limits can change and the service communicates current rate/concurrency information in response headers. A compile-time request rate cannot be treated as authoritative.

**Decision**: response headers are runtime truth. Configuration supplies only a conservative fallback. Respect `Retry-After`; if absent, use bounded exponential backoff with jitter.

### 4. Secure cookies versus local HTTP development

A cookie marked `Secure` is a production requirement, but the approved local entry point is plain `http://127.0.0.1:8080` until Phase 04.

**Decision**: development/test may explicitly set `Secure=false`; production configuration must reject that value. Keep host-only, `Path=/`, `HttpOnly`, and `SameSite=Lax` in all environments. Phase 01 proves the production header contract, not a real HTTPS transport path.

### 5. Nullable composite uniqueness versus one global watch

PostgreSQL ordinary unique constraints treat null values as distinct. A watch key built from multiple optional condition columns could therefore admit duplicates.

**Decision**: every watch has a non-null stable `condition_key` and unique `(source_platform, watch_type, condition_key)` constraint.

### 6. One journal versus print/electronic ISSN aliases

A journal can expose multiple print/electronic ISSNs. Treating each submitted ISSN as a separate source identity would duplicate polling and split subscriptions.

**Decision**: one internal Journal aggregates validated aliases in `journal_issns`. Canonical ISSN priority is electronic, then print, then lexical fallback. Subscriptions and watches reference the internal journal identity.

### 7. Login CSRF versus post-login session rotation

Login and registration mutate state before an authenticated session exists, but reusing a pre-login session after login risks session fixation.

**Decision**: use a stateful synchronizer token bound to a short Redis pre-session. Registration/login require that token. Successful login destroys the pre-session and creates a new database-backed authenticated session with a new CSRF token.

### 8. Advertised Crossref concurrency versus safe MVP operation

The observed Crossref concurrency allowance is greater than one, while the Phase 00 worker can execute several tasks concurrently. Maximizing throughput would complicate quota coordination and failure evidence.

**Decision**: Phase 01 allows only one Crossref HTTP request in flight globally. A Redis lock/pacing state coordinates worker processes. Later phases may revisit throughput only through a new plan.

### 9. Celery delivery semantics versus checkpoint correctness

Celery late acknowledgement and worker-loss redelivery provide at-least-once delivery, not exactly-once behavior. A crash can replay already committed pages.

**Decision**: `source.poll` uses late ACK, a per-watch PostgreSQL advisory lock, transactional idempotent upserts, and advances high-water only after the full fixed window succeeds. Duplicate work is accepted; duplicate durable rows and skipped windows are not.

### 10. Phase size versus independent risk gates

Authentication and external ingestion are both high-risk. Splitting Phase 01 would reduce individual phase size but add program artifacts and delay the first usable vertical slice.

**Decision**: keep one Phase 01 plan with mandatory internal Auth, Watch, Ingestion, and Product gates. A failed internal gate stops later work and keeps the phase active.

## Locked Implementation Decisions

1. Durable checkpoints store update-time windows, never Crossref cursors.
2. Failed attempts retain `pending_window_end` and replay the same inclusive window.
3. Crossref work requests use the approved `select` allowlist.
4. Sanitization precedes `RawPaper`; Celery messages carry IDs only.
5. Crossref traffic is globally single-flight and dynamically paced from response headers.
6. 429/5xx/network failures are bounded retries; 400/401 are non-retryable; 403 disables the watch for operator review.
7. Internal journals aggregate validated print/electronic ISSNs with deterministic canonical selection.
8. Watch uniqueness uses a non-null `condition_key`.
9. Passwords use Argon2id with at least `m=19456 KiB`, `t=2`, `p=1`; accepted input is 15–256 NFC Unicode code points and is checked against a local common/context blocklist.
10. Registration and login share one normalized, case-insensitive email identity function.
11. The browser holds the raw random session token; PostgreSQL stores only token/CSRF hashes and expiry/revocation metadata.
12. Login and registration use Redis pre-sessions; login rotates into a new database session.
13. Insecure cookies are limited to development/test; production rejects them.
14. Polling uses late ACK, worker-loss redelivery, per-watch advisory locking, and idempotent writes.
15. Public work links are generated as `https://doi.org/{normalized_doi}`.
16. Phase 01 adds a new reversible Alembic revision and never edits `20260731_0001`.
17. Authentication failures are generic and non-owned resources return 404.
18. Normalization remains an in-process service in `source.poll`; external metadata is not placed in a second Celery task.

## Approach Comparison

| Approach | Summary | Result |
|---|---|---|
| A | Strict projection/sanitization, database sessions, stable watch identity, fixed-window replay, conservative concurrency | **Selected** |
| B | Throughput-first complete payloads, broader concurrency and cursor-oriented progress | Rejected: expands compliance, quota and recovery risk |
| C | Split authentication and ingestion into separate program phases | Rejected: unnecessary program overhead; internal gates provide the needed stop points |

## Green-Check Boundary

A green Phase 01 proves:

- local email/password registration and login with revocable sessions, CSRF, rate limiting, rotation and ownership isolation;
- structurally secure production cookie configuration, without claiming that production TLS has been exercised;
- validated ISSN aliases converging on one journal and one global Crossref watch;
- compliant, single-source Crossref ingestion with fixed-window replay and idempotent writes;
- user-visible current journal records containing only allowed bibliographic metadata, retrieval evidence and official DOI links.

It does **not** prove OpenAlex enrichment, matching/scoring, materialized daily feeds, arXiv, admin recovery, production TLS/domain, backups, notification delivery or institution-specific access.

## Operational Contact Rule

Every real Crossref request must identify a valid, monitored contact email through configuration and Crossref request identity. No academic domain or Crossref account is required. Placeholder/example addresses are allowed only in mocks and fixtures and block live/manual acceptance.

## Primary Sources

Retrieved 2026-07-31:

- Crossref REST API documentation: https://www.crossref.org/documentation/retrieve-metadata/rest-api/
- Crossref REST API tips and etiquette: https://www.crossref.org/documentation/retrieve-metadata/rest-api/tips-and-tricks/
- Crossref REST API Swagger: https://api.crossref.org/swagger-ui/index.html
- Crossref REST API repository: https://github.com/CrossRef/rest-api-doc
- PostgreSQL 16 constraints: https://www.postgresql.org/docs/16/ddl-constraints.html
- PostgreSQL advisory locks: https://www.postgresql.org/docs/16/explicit-locking.html#ADVISORY-LOCKS
- Celery task acknowledgement and retry guidance: https://docs.celeryq.dev/en/stable/userguide/tasks.html
- NIST SP 800-63B authentication guidance: https://pages.nist.gov/800-63-4/sp800-63b.html
- OWASP Password Storage Cheat Sheet: https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html
- OWASP Session Management Cheat Sheet: https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html
- OWASP CSRF Prevention Cheat Sheet: https://cheatsheetseries.owasp.org/cheatsheets/Cross-Site_Request_Forgery_Prevention_Cheat_Sheet.html
- MDN `Set-Cookie`: https://developer.mozilla.org/en-US/docs/Web/HTTP/Headers/Set-Cookie
