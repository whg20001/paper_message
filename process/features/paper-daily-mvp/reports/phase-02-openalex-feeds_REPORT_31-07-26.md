# Phase 02 OpenAlex Matching & Feeds — Execution Report

**Date**: 2026-08-01
**Completed plan**: `process/features/paper-daily-mvp/completed/completed_phase_02_openalex_matching_feeds_PLAN_31-07-26.md`
**Approach**: journal-first product flow with free-tier publication-date bounded convergence
**Closeout state**: ✅ VERIFIED — implementation, automated/live gates and explicit desktop/mobile user acceptance pass

## Summary

Phase 02 Stages 1–5 are implemented across Alembic/PostgreSQL, FastAPI, Redis/Celery, generated OpenAPI types and Next.js. The product now supports the intended flow:

1. search and confirm a journal by name or ISSN;
2. select OpenAlex Domain → Field → Subfield → Topic nodes;
3. add include/exclude labels;
4. preview only matching recent papers with score/reasons and visible sync state;
5. save a source-neutral subscription;
6. view materialized latest and historical feeds by IANA local date.

The application still stores public bibliographic metadata only. OpenAlex-only Works without a DOI retain a stable OpenAlex identity and generated official record link. Crossref remains canonical for DOI/publication fields while OpenAlex contributes additive authors, keywords, taxonomy and source evidence.

All automated, migration, browser-fixture, dependency, security and controlled OpenAlex live gates pass. The user explicitly confirmed the desktop and mobile product flow on 2026-08-01, so Phase 02 is `✅ VERIFIED`.

## Delivered

### Schema and Identity

- Added reversible `20260801_0003` migration without modifying Phase 00/01 revisions.
- Added Journal source identifiers, Paper identifiers, Paper ID aliases, taxonomy, source-specific topics/keywords/authors, subscription filters/matches, daily feeds/items and OpenAlex checkpoint fields.
- Existing Phase 01 subscriptions backfill to `configuration_status=needs_filters` and retain current-record visibility.
- DOI is the canonical cross-source identity when available; OpenAlex Work ID is stable otherwise.
- Late DOI reconciliation deterministically chooses the DOI Paper, moves source evidence and creates a direct old-ID alias.
- Alias primary keys have no accidental autoincrement sequence; self references and alias chains are absent.
- Crossref replay replaces only Crossref author/keyword rows and preserves OpenAlex evidence.

### OpenAlex Boundary and Source Tasks

- Added repr-hidden `OPENALEX_API_KEY` configuration and production host enforcement.
- Added fixed Source/Topic/Works request grammar and root projection.
- Nested allowlists remove abstract, locations, content/PDF URLs, raw author/affiliation and unknown institution fields before `RawPaper`.
- One-hop entity merges accept only HTTPS on the approved host/port.
- Error taxonomy distinguishes missing/invalid key, plan-required 429, quota 429, 5xx/network, malformed response, not found and publication-window capacity.
- Quota reset values support delta/HTTP-date/epoch forms and are bounded to 24 hours.
- `source.poll` dispatches by platform while preserving the verified Phase 01 advisory-lock transaction boundary.
- OpenAlex bootstrap is capped at five pages; normal polling uses fixed seven-day publication overlap and task-local cursor; recent rescan occurs every seven days.
- No durable cursor or complete created/updated/deletion-stream claim was introduced.

### Taxonomy, Preview and Matching

- Added Topic search/cache with persisted hierarchy nodes.
- Added source-neutral Preview and Subscription contracts.
- Preview reuses local 500-paper cache, creates/extends shared 15-minute leases and dispatches bounded asynchronous source tasks after commit.
- Preview returns `syncing`, `partial`, `ready` or `failed`, source-safe status, retry guidance, candidate/match counts and matching items only.
- Added opaque per-user/per-IP Topic and Preview limits plus a separate cold-bootstrap budget.
- Added matcher `ruleset-2026-08-01-v1`:
  - NFKC → casefold → whitespace normalization;
  - Unicode Letter/Number tokens;
  - exact non-CJK single-token boundaries (`ai` does not match `said`);
  - contiguous phrase/CJK substring semantics;
  - exclusion first;
  - title phrase/CJK +5, title token +3, exact source keyword +3, deepest selected taxonomy ancestor +3.
- Filter edits atomically increment `filter_version`; matches and feeds persist versioned reason snapshots.

### Materialized Feeds

- Converts existing UTC instants to IANA local dates without constructing ambiguous wall times.
- Added transaction advisory lock and uniqueness for one Feed per subscription/date, Paper and rank.
- Feed materialization uses only current filter/classifier matches, stable ordering and per-subscription item limits.
- Added 15-minute `feed.materialize_due` schedule and late-ACK materialization task.
- Latest aggregate selects only the newest date per subscription, deduplicates the same Paper across subscriptions and retains bounded match evidence from each subscription.
- Historical missing dates return 404 and are not silently regenerated under newer rules.

### Web Product

- Replaced source-centric setup with a journal-first subscription wizard.
- Added journal confirmation, taxonomy picker, include/exclude chips, IANA timezone, preview sync states and matched-only results.
- Added subscription settings and current-record diagnostics.
- Added latest/history feed controls, building/partial/ready/failed/empty states, match explanations and source provenance.
- Added nullable DOI/OpenAlex-only card/detail behavior.
- Added keyboard focus, skip link, 16px form controls, reduced-motion handling, skeleton loading and responsive 390px layout without horizontal overflow.
- The visual direction is an editorial research desk: asymmetric typography, rule-based ledger composition, paper texture and one restrained green accent; no purple gradient, unsafe HTML or generic spinner.

## OpenAlex Capability Boundary

Research and implementation follow these official surfaces:

- OpenAlex API overview: `https://docs.openalex.org/how-to-use-the-api/api-overview`
- authentication and pricing: `https://docs.openalex.org/how-to-use-the-api/rate-limits-and-authentication`
- paging/cursor behavior: `https://docs.openalex.org/how-to-use-the-api/get-lists-of-entities/paging`
- Works filters: `https://docs.openalex.org/api-entities/works/filter-works`
- Topics: `https://docs.openalex.org/api-entities/topics`

The free path implemented here uses publication-date filters and newest-first ordering only. It does **not** claim a complete metadata update stream, deletion tombstones or snapshot-stable cursor semantics. Research observed that created/updated-date change queries and daily changefiles require a paid plan; no premium behavior was simulated as complete.

## Migration Evidence

- Upgrade `20260731_0002 → 20260801_0003`: PASS.
- Downgrade `20260801_0003 → 20260731_0002`: PASS.
- Re-upgrade to head: PASS.
- `alembic current`: `20260801_0003 (head)`.
- `alembic check`: no new upgrade operations.
- `paper_id_aliases_old_paper_id_seq`: zero.
- Readiness after round-trip: HTTP 200.

## Automated Verification

| Gate | Result |
|---|---|
| `pnpm lint` | PASS — Ruff/format and ESLint |
| `pnpm typecheck` | PASS — generated client, Web and 87 Python source files |
| Web unit | PASS — 7 |
| API unit/contract | PASS — 32 |
| API integration | PASS — 8 against guarded `paper_daily_test`; runtime users/papers/source records unchanged |
| `pnpm openapi:check` | PASS |
| Next production build | PASS — 9 routes |
| Full Playwright | PASS — 5 (`@foundation`, `@crossref`, `@matching`, `@feeds`) |
| Compose | PASS — 7 services; API/Web/Worker healthy |
| Migration round-trip/check | PASS |
| Python dependency audit | PASS — 68 packages, zero known vulnerabilities |
| Node production audit | PASS — zero vulnerabilities |
| `git diff --check` | PASS |

Integration verification now runs against disposable `paper_daily_test` with Redis 3/4/5 while all runtime services remain active. A session guard fails before fixture reset if the environment/database/Redis isolation contract is violated. The legacy unsafe command was explicitly tested and blocked; no other Docker project is touched.

## Data and Replay Evidence

Fresh-session integration proves:

- OpenAlex `source.poll` persists Paper, source record, OpenAlex identifier, author, keyword, topic and checkpoint.
- Immediate replay keeps each evidence count at one.
- DOI-first/two-Paper conflict converges to one canonical Paper and one direct alias.
- Two concurrent Feed replays return the same item count and preserve unique Paper/rank rows.
- One Paper matched by two subscriptions appears once in aggregate with two subscription reason snapshots.
- Historical rows do not leak into `/feeds/latest`.

Final SQL checks returned zero for duplicate watches, identifiers, source records, author orders, versioned matches, feeds, feed papers and feed ranks. Alias self/chain counts, durable cursor columns and forbidden raw-metadata rows are also zero.

## Security and Compliance Review

No unresolved reachable Critical or High finding was found.

Verified controls include:

- authenticated CSRF and same-origin rejection for Preview/Create/Update/Delete;
- cross-user subscription, records and feed IDs return 404;
- opaque Preview/Topic/cold-bootstrap rate limits;
- server-controlled OpenAlex host, paths, filters, selects and cursors;
- generated-only DOI/OpenAlex evidence links;
- no unsafe React HTML rendering;
- internal scalar Celery arguments only;
- dependency audits with zero known vulnerabilities.

Current API/worker/beat log scans return zero raw/encoded OpenAlex key, Crossref contact, database password, `api_key=`, mailto, Cookie, authorization, CSRF or complete external query URL matches. Parsed broker arguments and 170 task results contain zero forbidden terms. Database forbidden metadata count is zero.

Deferred existing findings remain owned by Phase 04:

- transport-level request-body byte cap;
- durable privacy-safe authentication audit sink;
- production TLS/HSTS, backup and monitoring.

See `reports/harness/phase-02/security-audit.json`.

## Visual Evidence

- `reports/harness/phase-02/subscription-preview-desktop.png`
- `reports/harness/phase-02/daily-feed-desktop.png`
- `reports/harness/phase-02/daily-feed-mobile.png`

The screenshots are generated from deterministic Playwright fixtures and contain no credentials or private user data.

## Plan Fidelity and Debugging Record

No material plan deviation occurred. Phase 03 arXiv and Phase 04 production controls were not implemented.

Resolved execution findings:

1. `/feeds/latest` initially queried every historical Feed row. It now selects the newest Feed date per subscription; integration coverage preserves immutable history while excluding it from latest.
2. `x-ratelimit-reset` could be treated as a raw delay even when it was an epoch. Conversion now handles epoch/delta/HTTP-date values and caps delay.
3. Paper alias old-ID primary key originally implied an unused sequence. Autoincrement is disabled in model and migration; round-trip verifies no sequence.
4. Running destructive fixture `TRUNCATE` while the local beat/worker is active can deadlock. The first verification paused/restarted this Compose project's worker/beat around integration tests.
5. Manual acceptance then exposed a more serious isolation flaw: `pnpm api:test:integration` pointed fixture `TRUNCATE` at the runtime `paper_daily` database, deleting the prior local user and subscriptions. Integration now creates/uses guarded `paper_daily_test`, isolates app/broker/result Redis at 3/4/5, clears live credentials in the test container, and refuses any environment other than `test`, database name not ending in `_test`, or Redis app database other than `/3`. All 8 integration tests pass without pausing runtime services; before/after runtime user/Paper/source-record counts are identical. The deleted account credential cannot be recovered and must be registered again.

## Controlled Live Acceptance

The user explicitly authorized the controlled live check on 2026-08-01. The key remained only in ignored `.env`, was never printed and was loaded by recreating only Paper Daily API/worker/beat containers.

Safe evidence:

- JOSS ISSN `2475-9066` resolved to the expected Source `S4210214273`.
- One Topic search returned 3 results; all had complete Domain → Field → Subfield → Topic paths.
- Observed quota limit was 10,000; remaining values were 9,999 after Source preflight and 9,989 after Topic search; reset metadata was present.
- The worker was temporarily constrained to one bootstrap page so first poll plus replay could not exceed two Works pages.
- Bootstrap: `completed`, 1 page, 100 processed, 0 failed.
- Immediate incremental replay: `completed`, 1 page, 9 processed, 0 failed.
- Fresh-session counts before/after replay remained 101 Papers, 101 OpenAlex source records, 101 OpenAlex identifiers, 394 authors, 293 topic links and 488 keywords.
- Checkpoint has `bootstrap_complete=true`, publication high-water `2026-08-01`, cleared pending bounds, zero consecutive errors and no last error.
- Duplicate watches/source records/identifiers/author order/topics/keywords, self aliases, alias chains, durable cursor columns and forbidden raw metadata all remained zero.
- Exact raw/encoded key, contact and database password plus `api_key`, mailto, Cookie, authorization, CSRF and complete external query URL log scans all returned zero.
- Broker arguments and 170 task results contained zero forbidden-field matches.
- The default bootstrap cap of 5 and incremental cap of 100 were restored; beat restarted and all seven services are healthy.

Minor procedural deviation: Source preflight was followed by one additional Source singleton request inside the first worker poll so the worker itself could persist Journal Source identity. This made two Source requests rather than one. The authorized Works limit was preserved at exactly two pages, only one Topic search occurred, and no extra Works request was made.

## User Acceptance Evidence

The user re-registered after the resolved integration-isolation defect and explicitly confirmed desktop and mobile acceptance on 2026-08-01. The accepted checklist was:

1. Open `http://127.0.0.1:8080`, register/login and open **期刊订阅**.
2. Select **新建期刊订阅**, search `Journal of Open Source Software` or `2475-9066`, and confirm the ISSN.
3. Search/select a Topic path, add one include label and one exclusion label.
4. Click **预览匹配论文**; verify `syncing/partial` can refresh to ready and only matched papers appear with scores/reasons.
5. Save the subscription and open **今日日报**.
6. Filter by subscription, open a historical date and inspect match reasons/source evidence.
7. Open a no-DOI fixture and verify the safe OpenAlex record link; DOI records must keep DOI links.
8. Edit filters and verify the rule version increases; current Feed changes while old historical snapshots do not.
9. Pause/resume/delete and confirm current-record diagnostics remain source-neutral.
10. Repeat the wizard/feed/detail checks at desktop and narrow mobile width, including keyboard focus.
11. Confirm no abstract, full text, PDF or upstream location/content link appears.

Post-user database evidence shows 2 users, 1 active session, 1 configured/enabled subscription, 1 taxonomy filter, 124 current versioned matches, 1 ready Feed and 20 FeedItems. JOSS OpenAlex source-record identity remains 101/101 distinct; duplicate/alias/forbidden scans remain zero. Post-user API/worker/beat logs and 685 task results contain zero secret, complete query URL or forbidden-field matches.

## Next Valid State

Phase 02 is `✅ VERIFIED` and archived through UPDATE PROCESS. The next valid state is Phase 03 RESEARCH; no Phase 03 implementation approval exists.
