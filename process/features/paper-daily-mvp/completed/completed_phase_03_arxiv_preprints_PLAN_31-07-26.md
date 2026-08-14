# Phase 03：arXiv 预印本发现、版本与正式发表关系

**Date**: 2026-07-31
**Last revised**: 2026-08-11 after UPDATE PROCESS archival
**Complexity**: COMPLEX — Phase Program Stage 03
**Status**: ✅ VERIFIED — automated, corrected live, compliance and explicit user acceptance gates pass; archived after execution commit `b5fdc6f`
**Parent**: `paper_daily_mvp_PROGRAM_PLAN_31-07-26.md`
**Depends on**: Phase 02 `✅ VERIFIED`
**Historical plan**: `process/features/paper-daily-mvp/completed/completed_phase_03_arxiv_preprints_PLAN_31-07-26.md`
**Report target**: `process/features/paper-daily-mvp/reports/phase-03-arxiv_REPORT_31-07-26.md`

## Quick Links

- [Context and Goals](#1-context-and-goals)
- [Approved Architecture Decisions](#2-approved-architecture-decisions)
- [Domain Model and Invariants](#3-domain-model-and-invariants)
- [Access and Data Flow](#4-access-and-data-flow)
- [Touchpoints](#5-touchpoints)
- [Public Contracts](#6-public-contracts)
- [Database and Migration Contract](#7-database-and-migration-contract)
- [Execution Brief](#8-execution-brief)
- [Implementation Checklist](#9-implementation-checklist)
- [Verification Strategy](#10-verification-strategy)
- [Failure and Security Matrix](#11-failure-and-security-matrix)
- [Blast Radius and Rollback](#blast-radius)
- [Acceptance Criteria](#13-acceptance-criteria)
- [Verification Evidence](#14-verification-evidence)
- [Resume and Execution Handoff](#15-resume-and-execution-handoff)
- [Natural-Language Topic Recommendation Amendment](#16-natural-language-topic-recommendation-amendment)
- [Official OAI SetSpec Protocol Correction](#17-official-oai-setspec-protocol-correction)

## 1. Context and Goals

### 1.1 Objective

Add a separate user-facing **Preprint Discovery** lane without weakening the verified journal-first lane. Users choose arXiv research categories and optional include/exclude labels, not a source-platform switch. arXiv records enter the existing personalized preview and daily-feed system as explicit preprints.

The implementation must:

- discover category updates through official OAI-PMH machine access;
- preserve one Preprint Paper per versionless arXiv ID;
- retain the complete Revision index supplied by `arXivRaw` without storing version content;
- keep a Preprint and its DOI Journal Article as separate Papers;
- represent publication through one directional `PUBLISHED_AS` relation;
- preserve explainable matching and immutable feed evidence;
- keep abstracts, comments, submitter data, source files and PDF URLs outside `RawPaper`, queues, logs, database, API and UI.

### 1.2 Approved Product Shape

- Existing `/subscriptions/new` remains the journal-subscription entry.
- A separate `/subscriptions/preprints/new` entry lets users choose preprint research categories.
- Both subscription types appear in one subscription dashboard and one latest/history feed.
- The UI may name arXiv as provenance and display required attribution, but never asks the user to toggle Crossref/OpenAlex/arXiv as platforms.
- No OpenAlex-to-arXiv taxonomy mapping is introduced.

### 1.3 In Scope

- A checked-in, versioned arXiv category catalog based on the official taxonomy.
- Category watch sharing across users.
- OAI-PMH `ListRecords` with `metadataPrefix=arXivRaw`, category sets and datestamp windows.
- Modern and legacy arXiv ID normalization.
- Complete version-label/date index as returned by each valid `arXivRaw` record.
- Preprint type/date/source/category API and UI.
- Confirmed DOI relations and conservative title/author/year candidates.
- Preprint preview, matching, materialized feed and relation-aware paper visibility.
- Source-specific pacing, retry, checkpoint and compliance verification.

### 1.4 Out of Scope

- Abstract display or persistence, even though descriptive metadata is CC0.
- PDF/source download, HTML scraping, full-text comparison or version-content diffing.
- Automated OpenAlex-to-arXiv taxonomy mapping.
- Treating a Preprint and Journal Article as one canonical Paper.
- Claiming title similarity proves equivalence.
- User relation review/moderation workflow; candidate relations are read-only indicators.
- Email/notification delivery, production TLS, backups, global inbound request-body limits or admin recovery; these remain Phase 04.
- Reworking all subscriptions into a generalized research-interest product.

## Phase Completion Rules

Phase 03 is not complete until all of the following are green:

1. **Integration Test** — guarded PostgreSQL/Redis integration proves category subscription → OAI fixture poll → preprint match → feed → relation.
2. **Manual Test** — a user can create a Preprint Discovery subscription and inspect explicit preprint metadata on desktop and mobile.
3. **Data Verification** — identifiers, Revisions, relations, watches, matches, feeds and forbidden-field checks are confirmed in database state.
4. **Error Handling** — rate, OAI protocol, XML, checkpoint, identity and relation failure paths behave predictably.
5. **User Confirmation** — the user explicitly confirms the result.
6. **Regression Check** — representative Phase 00–02 health, auth, journal subscription, identity, matching and feed paths remain green.

Status meanings:

- ⏳ PLANNED — not implemented
- 🔨 CODE DONE — code exists but end-to-end proof is incomplete
- 🧪 TESTING — implementation is under verification
- ✅ VERIFIED — automated, integration, data, manual and user gates passed
- 🚧 BLOCKED — an evidenced blocker prevents completion

A build, typecheck or HTTP 200 alone cannot mark this phase `✅ VERIFIED`.

## 2. Approved Architecture Decisions

### AD-301: Separate Preprint Discovery Lane

**Decision**: Keep the journal lane intact and add an independent preprint lane. Both use the same Subscription, Match and Feed infrastructure.

**Rationale**: arXiv preprints generally do not belong to a future journal at submission time. A journal-attached arXiv toggle would require an unofficial, noisy taxonomy mapping.

**Implications**:

- `subscriptions` must discriminate `journal` and `preprint`.
- Journal fields become nullable only for preprint responses; existing journal values and request contracts remain unchanged.
- Preprint subscriptions bind category Watches rather than Journal Watches.

### AD-302: Paper Represents a Bibliographic Manifestation

**Decision**: A Preprint and Journal Article are separate Papers even when arXiv reports the article DOI.

**Rationale**: the two records have different status, dates, versions and official landing pages. Merging would erase those differences and mislabel the preprint.

**Implications**:

- arXiv ingestion resolves only the versionless arXiv ID.
- The arXiv-reported DOI is relation evidence and is never assigned to `papers.doi` or a DOI `paper_identifier` for the Preprint.
- Existing DOI merge behavior remains for Crossref/OpenAlex Journal Article evidence.

### AD-303: Revision Is Not a Paper

**Decision**: `v1`, `v2`, and later arXiv revisions belong to one Preprint Paper and are stored in `paper_versions`.

**Rationale**: revisions are upstream versions of one preprint identity, not independently recommended Papers.

**Implications**:

- No `VERSION_OF` Paper relation is created.
- Revisions upsert by `(paper_id, source_platform, version_number)`.
- A newer revision updates current preprint metadata but does not create a duplicate Match or Paper.
- Feed items retain the Revision current at materialization so historical feed evidence can distinguish “selected at v2, now v3.”

### AD-304: One Directional Publication Relation

**Decision**: Persist only `PREPRINT --PUBLISHED_AS--> JOURNAL_ARTICLE`.

**Rationale**: storing both `PUBLISHED_AS` and `PREPRINT_OF` would create duplicated state that could disagree.

**Implications**:

- The inverse is derived when querying the Journal Article.
- Exact arXiv-reported DOI plus an evidence-based `journal_article` target creates or upgrades a `confirmed` relation at confidence `1.0`.
- Exact normalized title, at least one conservative author-name match and a publication-year delta no greater than two creates only a `candidate` relation at confidence `0.6`.
- Candidate relations never merge Papers and are labelled unconfirmed in API/UI.
- Confirmed relations are never automatically downgraded by later title drift.

### AD-305: No Cross-Taxonomy Mapping

**Decision**: arXiv categories are an independent taxonomy vocabulary.

**Rationale**: no official OpenAlex-to-arXiv crosswalk was found, and inferred mappings would be hard to explain or maintain.

**Implications**:

- Only leaf arXiv categories are selectable.
- A selected category contributes an `arxiv_category` match reason.
- Existing OpenAlex taxonomy behavior remains unchanged.
- The classifier version advances to `ruleset-2026-08-01-v2`; historical reason snapshots remain unchanged.

### AD-306: OAI-PMH Category Incremental Access

**Decision**: Use `https://oaipmh.arxiv.org/oai` with category sets, datestamp windows and `metadataPrefix=arXivRaw`.

**Rationale**: OAI-PMH provides category sets and update datestamps appropriate for a daily background discovery system. `arXivRaw` supplies the complete Revision label/date index selected by the user.

**Implications**:

- Resumption tokens are task-local and never durable.
- A fixed datestamp window is replayed after worker loss or token expiry.
- The adapter enforces one global connection and at least three seconds between all arXiv requests.
- The parser accepts only an explicit projection and fails closed on unsafe or incompatible XML.

### AD-307: Official Landing Page and Attribution

**Decision**: Generate only `https://arxiv.org/abs/{base-id}` and visibly include the official requested statement:

> Thank you to arXiv for use of its open access interoperability.

**Implications**:

- No PDF link or source-download link is generated or stored.
- No arXiv logo, color imitation or wording may imply endorsement.
- Attribution is a UI product concern, not duplicated as a constant field in every Paper API payload.

### AD-308: Conservative XML and Author Handling

**Decision**: Add `defusedxml==0.7.1`, reject DTD/entity-bearing input, cap decoded response bytes, and build the selected metadata object directly during parsing.

**Implications**:

- Raw XML is never persisted, queued or logged.
- The allowed metadata projection contains only ID, title, conservative author display data, category codes, version labels/dates, optional related DOI and OAI header timestamps/status.
- `abstract`, `comments`, `submitter`, `journal-ref`, `size`, `source_type`, license, source/PDF data and unknown fields are ignored before `RawPaper` exists.
- Because `arXivRaw` author text is not reliably structured, split only an explicit ` and ` delimiter; otherwise retain the normalized upstream author line as one display entry rather than guessing comma boundaries.

## 3. Domain Model and Invariants

### 3.1 Canonical Terms

- **Journal Subscription**: an existing ISSN-based subscription backed by Crossref/OpenAlex Journal Watches.
- **Preprint Subscription**: a category-based subscription backed by arXiv Category Watches.
- **Discovery Scope**: the user-selected Journal or arXiv category set; never a source-platform switch.
- **Preprint**: a Paper identified by one versionless canonical arXiv ID.
- **Revision**: one numbered version of a Preprint, with label and submitted timestamp only.
- **Journal Article**: a Paper classified from positive source evidence such as Crossref `journal-article`; a DOI alone is insufficient.
- **Publication Relation**: one evidence-bearing `PUBLISHED_AS` edge from Preprint to Journal Article.

### 3.2 Record-Kind Rules

Allowed values are `unknown`, `journal_article`, and `preprint`.

- Every arXiv-ingested Paper is `preprint`.
- Existing Papers are backfilled to `journal_article` only when a Crossref source record and `work_type=journal-article` provide positive evidence.
- All other existing Papers become `unknown`.
- OpenAlex-only DOI Papers remain `unknown` unless another source provides positive classification.
- A Preprint cannot carry `papers.doi`; an arXiv DOI remains relation evidence.

### 3.3 arXiv ID Rules

The normalizer must:

- accept canonical modern IDs, pre-2015 four-digit modern IDs and legacy archive IDs;
- accept optional `arXiv:` prefix, approved arXiv `/abs/` URL form and trailing `vN`;
- return a lowercase/versionless base ID plus a positive integer version when present;
- reject partial IDs, invalid months/sequence widths, `v0`, query/fragment suffixes, non-arXiv hosts and PDF/source paths;
- produce the official abs URL from the normalized base ID only.

The base ID is stored once as `paper_identifiers(scheme='arxiv')`; no duplicate `papers.arxiv_id` column is introduced. API `arxiv_id` is derived from the identifier table.

### 3.4 Revision Rules

- A valid complete record must have unique positive, contiguous versions starting at `v1`.
- Version rows retain only version number, canonical label, submitted timestamp and retrieval timestamp.
- Replaying the same record is idempotent.
- Receiving `v2` metadata before any local `v1` row still inserts the complete upstream `v1,v2` index.
- A later response never deletes an already stored Revision. A missing/gapped version list is an item failure, not evidence to remove history.
- The largest version number is the current Revision; its timestamp becomes `latest_revision_at`, while `v1` becomes `first_submitted_at` and `issued_date` for source-neutral ordering.

### 3.5 Relation Rules

- `from_paper_id` must reference a `preprint`.
- `to_paper_id` must reference a `journal_article`.
- Self-relations are forbidden.
- Unique identity is `(from_paper_id, to_paper_id, relation_type)`.
- Evidence JSON is an allowlisted explanation only:
  - DOI method: method name and normalized DOI;
  - candidate method: method name, exact-title boolean, author-match boolean and year delta.
- Full title, full author lists, abstract text or raw upstream payloads do not enter relation evidence.
- Journal Article merges must redirect/deduplicate relation targets without altering the Preprint.

### 3.6 Feed Semantics

- A Preprint and related Journal Article remain separate feed items.
- Relationship hints connect them; relation status never drives deduplication.
- Preprint ordering uses first submission, not latest revision, so routine revisions do not masquerade as newly submitted Papers.
- `FeedItem.paper_version_id` snapshots the current Revision at materialization; Journal Article items keep it null.
- Match reasons remain immutable snapshots under their classifier/filter version.

## 4. Access and Data Flow

### 4.1 Official Constraints Captured by RESEARCH

Sources to cite in the Phase 03 report:

- `https://info.arxiv.org/help/api/tou.html`
- `https://info.arxiv.org/help/api/index.html`
- `https://info.arxiv.org/help/api/user-manual.html`
- `https://info.arxiv.org/help/oa/index.html`
- `https://info.arxiv.org/help/category_taxonomy.html`
- `https://info.arxiv.org/help/arxiv_identifier.html`
- `https://info.arxiv.org/help/arxiv_identifier_for_services.html`
- `https://info.arxiv.org/help/withdraw.html`
- `https://info.arxiv.org/help/license/index.html`
- `https://arxiv.org/OAI/arXivRaw.xsd`

Required operational interpretation:

- Legacy APIs, including OAI-PMH, are globally limited to one request every three seconds and one connection across all controlled machines.
- Descriptive metadata reuse is allowed; paper-content licensing remains separate.
- OAI metadata is updated on arXiv’s schedule and is suitable for daily, not real-time, discovery; the same live query is not repeated within 24 hours solely to demonstrate replay.
- The `arXivRaw` format is officially exposed but may change with the internal format; incompatible changes must fail closed.
- Publicly announced withdrawals are new revisions; this phase does not infer withdrawal from comments because comments are not retained.

### 4.2 Configuration Contract

Add and document:

- `ARXIV_LIVE_ENABLED=false` by default; only an explicitly approved live gate may set it true temporarily;
- `ARXIV_OAI_BASE_URL=https://oaipmh.arxiv.org/oai`
- `ARXIV_ABS_BASE_URL=https://arxiv.org/abs`
- `ARXIV_CONNECT_TIMEOUT_SECONDS=5`
- `ARXIV_READ_TIMEOUT_SECONDS=60`
- `ARXIV_REQUEST_INTERVAL_SECONDS=3`
- `ARXIV_RESPONSE_MAX_BYTES=33554432`
- `ARXIV_INITIAL_LOOKBACK_DAYS=14`
- `ARXIV_WINDOW_DAYS=1`
- `ARXIV_MAX_WINDOWS_PER_TASK=3`
- `ARXIV_MAX_PAGES_PER_TASK=20`
- `ARXIV_POLL_INTERVAL_SECONDS=86400`

Production validation must reject:

- a non-HTTPS OAI or abs base URL;
- any host/port other than the approved defaults;
- request intervals below three seconds;
- non-positive or out-of-range body/page/window caps.

No arXiv credential is required or added.

### 4.3 Watch and Checkpoint Flow

```text
Preprint preview/create
  -> validate category codes against checked-in catalog
  -> upsert arXiv taxonomy nodes
  -> ensure shared (arxiv, category, category:<code>) watches
  -> bind preview lease or SubscriptionWatch
  -> queue source.poll(watch_id)

source.poll
  -> PostgreSQL advisory lock for watch
  -> fixed inclusive OAI date window
  -> arXiv global Redis single-flight + 3-second pacing
  -> ListRecords(arXivRaw, set=<category>, from=<date>, until=<date>)
  -> response-size/security checks
  -> strict projection before RawPaper
  -> normalize arXiv identity/current metadata/complete Revisions
  -> transaction upsert Paper/evidence/categories/Revisions
  -> queue paper.match(paper_id) and paper.relate(paper_id)
  -> follow task-local resumptionToken
  -> complete checkpoint only after the fixed window succeeds
```

Checkpoint rules:

- Add `high_water_oai_date` and `pending_oai_end_date` to `source_checkpoints`.
- Initial high-water is current UTC date minus 14 days.
- Each window uses inclusive `from=high_water` and `until=min(high_water+1 day, current UTC date)`, intentionally replaying the boundary day.
- A task may complete at most three windows and twenty pages.
- Resumption tokens never enter PostgreSQL, Celery arguments/results or logs.
- While bootstrap backlog remains, schedule the next run after 60 seconds; once caught up, use the daily poll interval.
- `noRecordsMatch` completes an empty window; transport/XML/protocol failure does not advance it.

### 4.4 XML Projection Boundary

The adapter may emit only these logical fields into `RawPaper.metadata`:

- normalized source identifier candidate;
- title;
- conservative author display entries;
- category codes;
- complete list of `{version_label, version_number, submitted_at}`;
- optional normalized related DOI;
- OAI datestamp and source status.

The following must be discarded while parsing and must never appear in `RawPaper`:

- abstract/summary;
- comments and withdrawal reason text;
- submitter identity;
- journal reference free text;
- source type, size and source files;
- license URL;
- PDF, link/resource fields;
- unknown XML fields, DTDs and entities.

If an upstream record contains a category absent from the checked-in catalog, ingest its known watched-category evidence, omit the unknown cross-list from persisted taxonomy, and create a safe `arxiv_category_catalog_drift` item failure. If the watched category itself is unknown, fail the item/Watch without advancing the affected window until the catalog is reviewed; never invent a user-facing category label silently.

### 4.5 Matching and Relation Flow

- Every arXiv category is persisted as source-specific taxonomy evidence for the Preprint.
- A Preprint Subscription selects one or more leaf category node IDs plus optional labels.
- Exclusion rules remain first and terminal.
- Each selected arXiv category match adds score `3` and an `arxiv_category` reason containing category code/name and score.
- Existing title/include keyword and OpenAlex taxonomy scoring remain unchanged.
- Relation recomputation runs after arXiv ingestion and after Journal Article DOI ingestion/merge.
- DOI evidence takes precedence over candidate evidence for the same pair.

## Touchpoints

### 5.1 Backend and Data

```text
.env.example
apps/api/pyproject.toml
apps/api/uv.lock
apps/api/alembic/versions/20260801_0004_arxiv_preprints.py
apps/api/app/data/arxiv_categories.json
apps/api/app/adapters/{base,arxiv}.py
apps/api/app/core/config.py
apps/api/app/models/{__init__,paper,paper_identity,paper_relation,paper_version,source_watch,subscription,taxonomy,feed}.py
apps/api/app/repositories/{papers,paper_identity,relations,subscriptions,taxonomy,versions,watches,matches,feeds}.py
apps/api/app/services/{arxiv_ingestion,arxiv_normalization,matching,preview,relations,watch,feeds}.py
apps/api/app/tasks/{celery_app,source,subscription,paper}.py
apps/api/app/schemas/{catalog,paper,subscription,feed}.py
apps/api/app/api/v1/{catalog,subscriptions,papers,feeds,router}.py
apps/api/tests/{unit,contract,integration}/...
infra/docker-compose.yml
```

### 5.2 Frontend and Generated Contract

```text
apps/web/src/app/(dashboard)/subscriptions/preprints/new/page.tsx
apps/web/src/components/subscriptions/{subscription-dashboard,subscription-settings,preprint-subscription-wizard,arxiv-category-picker}.tsx
apps/web/src/components/papers/{paper-card,paper-detail,source-provenance,preprint-badge,paper-relations}.tsx
apps/web/src/components/sources/arxiv-attribution.tsx
apps/web/src/components/{dashboard-nav}.tsx
apps/web/src/components/feeds/{daily-feed,feed-history}.tsx
apps/web/src/app/globals.css
apps/web/tests/{unit,e2e}/...
packages/api-client/openapi/openapi.json
packages/api-client/src/schema.d.ts
```

### 5.3 Process Evidence During Verification

```text
process/features/paper-daily-mvp/reports/phase-03-arxiv_REPORT_31-07-26.md
process/features/paper-daily-mvp/reports/harness/phase-03/
```

The report/harness are produced during verification/UPDATE PROCESS, not during PLAN.

## Public Contracts

### 6.1 Category Catalog

`GET /api/v1/catalog/arxiv-categories?q=<optional>&limit=<1..200>`

Response fields:

- `catalog_version` — fixed initial value `arxiv-taxonomy-2026-07-30`;
- `items[]` — `code`, `display_name`, `group_code`, `group_name`, optional `archive_code`, `path_label`, `active`.

Rules:

- Returns checked-in catalog data; it does not scrape arXiv at request time.
- Only active leaf categories are selectable.
- Search is case-insensitive over code, name and path.
- `/catalog/platforms` remains diagnostics-only and does not become a source selector.

### 6.2 Preprint Preview

`POST /api/v1/subscriptions/preprints/preview`

Request fields:

- `category_codes`: 1–10 unique active category codes;
- `include_keywords`: 0–20;
- `exclude_keywords`: 0–20;
- `timezone`: valid IANA name;
- `daily_item_limit`: 1–50.

Response fields:

- selected category summaries;
- `sync_state`: `syncing | partial | ready | failed`;
- one source-state row per shared category Watch, all with platform `arxiv`;
- `retry_after_seconds`, `is_complete`, `candidate_count`, `match_count`, matched Paper items.

Behavior:

- Authenticated CSRF and existing preview rate limits apply.
- A category-set digest scopes the cold-preview limiter and shared dispatch lease.
- HTTP returns cache-first data and never waits for unbounded OAI scanning.

### 6.3 Preprint Subscription Creation

`POST /api/v1/subscriptions/preprints`

Request is the preview request plus `name`.

Behavior:

- Creates `subscription_type=preprint`.
- Binds only arXiv Category Watches and selected arXiv taxonomy nodes.
- Queues `subscription.match` and each newly bound `source.poll` by identifier only.
- Existing `POST /api/v1/subscriptions` remains the journal create contract.

### 6.4 Existing Subscription Responses

`SubscriptionResponse` adds:

- `subscription_type: journal | preprint`;
- `source_platform` on each taxonomy response;
- nullable `journal_id`, `journal_name`, `canonical_issn` and `issns` for preprint subscriptions.

Existing Journal Subscription values remain non-null at runtime. PATCH/DELETE/ownership/404 behavior remains unchanged. PATCH validates replacement taxonomy nodes against the subscription type; OpenAlex nodes cannot be assigned to preprint subscriptions and arXiv nodes cannot be assigned to journal subscriptions.

### 6.5 Paper and Feed Responses

`PaperResponse` adds:

- `record_kind: unknown | journal_article | preprint`;
- nullable `arxiv_id`, `current_revision`, `first_submitted_at`, `latest_revision_at`;
- `categories[]` with arXiv code/name/path/source;
- `relations[]` with direction, type, status, confidence, sanitized evidence method and related-Paper summary;
- `source_status` on provenance rows.

`MaterializedFeedItemResponse` adds nullable `selected_revision` so a historical feed can show the Revision selected at materialization.

Rules:

- Preprints display no publication date/Journal claim unless it exists on the related Journal Article.
- Candidate relations are labelled “可能的正式版本（未确认）”.
- Confirmed relations are labelled “已有正式版本”.
- Related Papers are visible through the owning visible Preprint/Journal Article relation, while unrelated Papers retain existing ownership behavior.
- Source URLs are generated only for Crossref, OpenAlex and arXiv approved forms.

### 6.6 Contract Lifecycle

After FastAPI schema/route changes:

```bash
pnpm openapi:generate
pnpm openapi:check
pnpm typecheck
```

Both generated OpenAPI JSON and TypeScript declarations must change together. No schema may expose raw XML, raw relation JSON, abstracts, comments, PDF/source URLs or submitter fields.

## 7. Database and Migration Contract

### 7.1 Migration

Create additive revision `20260801_0004_arxiv_preprints` with down revision `20260801_0003`.

### 7.2 Existing Table Changes

`subscriptions`:

- add non-null `subscription_type`, default/backfill `journal`;
- check value in `journal | preprint`.

`source_watches`:

- make `journal_id` nullable;
- check Journal Watches have a Journal and Category Watches do not;
- preserve unique `(source_platform, watch_type, condition_key)`.

`source_checkpoints`:

- add nullable `high_water_oai_date` and `pending_oai_end_date`.

`papers`:

- add non-null `record_kind`, default `unknown`;
- add nullable `first_submitted_at` and `latest_revision_at` timestamps;
- backfill `journal_article` only for positive Crossref `journal-article` evidence.

`paper_source_records`:

- add non-null `source_status`, default `active`, check `active | deleted`.

`taxonomy_nodes`:

- add nullable `catalog_version`;
- add non-null `active`, default true.

`feed_items`:

- add nullable `paper_version_id`, foreign key to `paper_versions` after that table exists.

### 7.3 New `paper_versions`

Fields:

- `id` bigint primary key;
- `paper_id` foreign key to Papers with cascade delete;
- `source_platform` fixed to `arxiv` in Phase 03;
- `version_number` positive integer;
- `version_label` canonical `vN`;
- `submitted_at` timezone-aware timestamp;
- `retrieved_at` timezone-aware timestamp.

Constraints/indexes:

- unique `(paper_id, source_platform, version_number)`;
- unique `(paper_id, source_platform, version_label)`;
- index `(paper_id, version_number desc)`.

No version title, abstract, comments, source type, size, content hash, PDF or source URL is stored.

### 7.4 New `paper_relations`

Fields:

- `id` bigint primary key;
- `from_paper_id`, `to_paper_id` foreign keys to Papers with cascade delete;
- `relation_type`, fixed to `published_as` in Phase 03;
- `status`: `candidate | confirmed`;
- `confidence` numeric value in `[0,1]`;
- allowlisted `evidence` JSONB;
- `created_at`, `updated_at`.

Constraints/indexes:

- unique `(from_paper_id, to_paper_id, relation_type)`;
- check `from_paper_id <> to_paper_id`;
- indexes on both endpoints and status.

Application-level validation enforces source/target record kinds and evidence shape before upsert.

### 7.5 Taxonomy Persistence

- `apps/api/app/data/arxiv_categories.json` is the authoritative checked-in catalog snapshot.
- Preview/create upserts only selected category paths into `taxonomy_nodes` with `source_platform=arxiv` and the catalog version.
- Existing selections remain readable if a future catalog marks a category inactive; new selection is rejected.
- `paper_topics` and `subscription_taxonomy_filters` remain the generic Paper/subscription taxonomy joins.

### 7.6 Downgrade Boundary

Downgrade to `20260801_0003` is destructive only for Phase 03 data:

- remove preprint subscriptions and dependent matches/feeds/bindings;
- remove arXiv source records, identifiers, taxonomy evidence, Revisions, relations and arXiv-only Papers;
- preserve every pre-existing Phase 02 Journal Article/OpenAlex/Crossref Paper and user/session row;
- remove unreferenced arXiv taxonomy nodes;
- remove Phase 03 columns/tables/constraints and restore non-null Journal Watch semantics.

The round trip is tested only against guarded `paper_daily_test` or an explicitly disposable database. It must never be run destructively against the runtime database without a separate disposable-state checkpoint.

## 8. Execution Brief

### Stage 1: Migration, Domain Models and Catalog

**What happens**: Add record/subscription kinds, nullable category Watches, Revisions, publication relations, feed Revision snapshots and the checked-in arXiv category catalog.

**Integration points**: Alembic → SQLAlchemy models → subscription/taxonomy repositories.

**Test**: Upgrade from `0003`, verify backfill, create representative Phase 03 rows, downgrade to `0003`, re-upgrade, and prove Phase 02 counts survive.

**Done when**: schema constraints reject invalid Watch kinds, duplicate Revisions and self-relations; migration checks are green.

### Stage 2: Secure OAI Adapter and Checkpointing

**What happens**: Implement global pacing, bounded OAI windows, task-local resumption tokens, XML protection, strict projection and source-specific errors.

**Integration points**: Settings/Compose → arXiv adapter → `source.poll` advisory-lock transaction → checkpoint repository.

**Test**: MockTransport fixtures prove exact parameters, pacing, body cap, DTD/entity rejection, retry behavior, token replay and durable transaction effects.

**Done when**: no prohibited input reaches `RawPaper`, failed windows do not advance and replay is idempotent.

### Stage 3: Preprint Identity, Revisions and Relations

**What happens**: Normalize modern/legacy IDs, upsert Preprint metadata/category evidence/full Revision index and build DOI/candidate publication relations without invoking DOI Paper merge.

**Integration points**: arXiv normalization → identity repository → ingestion → relation task → merge redirection.

**Test**: v1/v2/v2 and out-of-order fixtures produce one Paper and two Revisions; DOI evidence keeps two Papers and one confirmed relation; title evidence stays candidate.

**Done when**: all identity/relation SQL invariants and error paths pass.

### Stage 4: Preprint Subscription, Preview, Matching and Feed

**What happens**: Add category catalog/preview/create contracts, preprint subscription views, category Match reasons, relation-aware visibility and feed Revision snapshots.

**Integration points**: FastAPI/CSRF → subscription/watch repositories → matching tasks → feed materialization → generated client.

**Test**: Guarded integration creates two users sharing one category Watch, previews cached records, materializes feeds and proves ownership/404 isolation.

**Done when**: both subscription types coexist and Phase 02 journal behavior remains unchanged.

### Stage 5: Web Product and Attribution

**What happens**: Add the independent preprint wizard, update the combined dashboard, display preprint badges/dates/categories/Revisions/relations and show official attribution.

**Integration points**: generated client → Next.js route/components → existing feed/detail screens.

**Test**: Vitest and Playwright cover loading, empty, syncing, failed, ready, confirmed/candidate relation, desktop and 390px mobile states.

**Done when**: users never see a platform toggle, Preprints are never labelled as formally published, and no PDF action exists.

### Stage 6: Full Verification and User Acceptance

**What happens**: Run static, unit, integration, migration, contract, E2E, compliance, representative regressions and an optional explicitly approved live gate.

**Integration points**: complete runtime through Caddy at `127.0.0.1:8080`.

**Done when**: report/harness evidence exists, user confirmation is recorded and the plan can be classified `✅ VERIFIED`.

### Expected Outcome

- Journal subscriptions continue unchanged.
- Users can independently follow preprint categories.
- arXiv records are explicit, version-aware Preprints.
- Journal versions remain separate and relation-linked.
- Shared daily feeds contain both record kinds with explainable reasons.
- OAI access is replayable, paced and compliance-safe.

## 9. Implementation Checklist

### Stage 0 — Completed Research and Architecture Lock

- [x] Read Phase 02 archive/report, context, identity, matching, preview/feed and journal-first UI.
- [x] Verify official arXiv API/OAI-PMH ToU, pacing, category, identifier, withdrawal, license and attribution documentation.
- [x] Compare separate preprint entry, journal-attached discovery and generalized research-interest models.
- [x] User approved separate Preprint Discovery, shared Feed, independent identity, one-way relation, no taxonomy mapping and OAI category incremental access.
- [x] User approved a complete Revision index from strictly projected `arXivRaw`.

### Stage 1 — Dependency, Catalog and Schema

- [x] Add pinned `defusedxml==0.7.1` and update `apps/api/uv.lock`; run dependency advisory review and record only safe result summaries.
- [x] Add the official category snapshot at `apps/api/app/data/arxiv_categories.json` with catalog version, source URL, groups/archives/categories and active flags; do not add article metadata.
- [x] Add migration `20260801_0004_arxiv_preprints.py` with all schema/backfill/check/downgrade rules from Section 7.
- [x] Add/update SQLAlchemy models and exports for subscription kind, record kind, source status, OAI checkpoint, Revisions, relations, taxonomy catalog metadata and Feed Revision pointer.
- [x] Add migration integration tests for `0003 → 0004`, `0004 → 0003 → 0004`, backfill truth table, constraints and Phase 02 row preservation.
- [x] Run `alembic check` and migration tests against guarded `paper_daily_test` only.

### Stage 2 — Catalog and Normalization

- [x] Add catalog loader/search validation with deterministic ordering and exact `arxiv-taxonomy-2026-07-30` version.
- [x] Add arXiv category path upsert/read helpers without changing OpenAlex path semantics.
- [x] Implement modern/legacy arXiv ID/version normalization and approved abs URL generation.
- [x] Implement `NormalizedArxivPaper` with only permitted metadata, complete contiguous Revisions and optional related DOI.
- [x] Add synthetic XML fixtures covering modern four/five-digit IDs, legacy IDs, v1/v2, DOI/no DOI, journal-ref present/absent, cross-listing, tombstone and malformed/gapped versions.
- [x] Put unique synthetic sentinels inside forbidden XML fields and assert none survive parser projection, normalized objects, errors or persisted JSON.

### Stage 3 — OAI Adapter and Source Task

- [x] Add arXiv settings, production host validation, `.env.example` and Compose propagation without credentials.
- [x] Implement `ArxivClient` with one Redis single-flight lock, at least three-second pacing, one connection, explicit User-Agent, strict timeouts and a 32 MiB decoded-body cap.
- [x] Reject DTD/entity-bearing or structurally incompatible XML before selected metadata construction.
- [x] Implement exact `ListRecords` category/from/until/`arXivRaw` requests and task-local resumption-token handling.
- [x] Classify HTTP 429/503/5xx/timeouts, OAI errors, token expiry, oversize and malformed XML into safe retryable/non-retryable error codes without logging URL/query/body.
- [x] Extend Watch context to support category Watches without a Journal.
- [x] Implement fixed OAI date windows, bounded catch-up scheduling and completion/error bookkeeping.
- [x] Extend `source.poll` to dispatch arXiv while preserving late ACK, worker-loss rejection, advisory lock and page/window transaction commits.
- [x] Add exact-request, pacing, response-cap, protocol-error and actual `_poll_source` transaction-boundary tests.

### Stage 4 — Ingestion, Identity, Revisions and Relations

- [x] Implement arXiv ingestion that resolves only the arXiv identifier and creates/updates `record_kind=preprint` with generated abs URL.
- [x] Persist source-specific authors/category evidence and allowlisted `raw_metadata`; ensure title/category/Revision replacement is idempotent and source-isolated.
- [x] Upsert every validated Revision and update first/current Revision timestamps without deleting historical rows.
- [x] Preserve OAI tombstones with `source_status=deleted`; do not hard-delete Paper/Revisions or infer withdrawal from comments.
- [x] Add relation repository/service with confirmed DOI and conservative exact-title/author/year candidate rules.
- [x] Add `paper.relate` as an at-least-once task carrying only `paper_id`; dispatch it after arXiv and Journal Article ingestion.
- [x] Extend DOI merge handling to redirect/deduplicate relation targets and never merge the Preprint source.
- [x] Test late DOI arrival, conflicting DOI metadata, candidate-to-confirmed upgrade, candidate refresh, target merge, repeated tasks and concurrent ingestion.

### Stage 5 — Subscription, Preview, Matching and Feed

- [x] Add `GET /catalog/arxiv-categories` schemas/route and catalog tests.
- [x] Add preprint preview/create request/response schemas and authenticated CSRF/rate-limited routes.
- [x] Implement shared category Watch creation, preview leases, multi-category deduplication and orphan disable behavior.
- [x] Generalize Subscription views/updates to `journal` and `preprint` without changing existing Journal create payload behavior.
- [x] Update matching input/repositories for arXiv categories and bump classifier to `ruleset-2026-08-01-v2`.
- [x] Preserve exclusion-first semantics; add source-specific category reason snapshots and prevent score duplication from repeated/crosslisted category evidence.
- [x] Extend Paper visibility to current owned preprint matches and their relation-linked Papers while preserving 404 ownership behavior.
- [x] Add source/status/category/Revision/relation Paper response builders and approved arXiv source URL generation.
- [x] Snapshot the current Revision on preprint FeedItems and expose `selected_revision` without changing Journal Article item behavior.
- [x] Test mixed Journal/Preprint aggregate feeds, same-Paper cross-category deduplication, confirmed/candidate relation display data and historical Revision snapshot behavior.
- [x] Regenerate OpenAPI/client artifacts and make drift check green.

### Stage 6 — Web Product

- [x] Add `/subscriptions/preprints/new` and a category-first wizard with search/grouping, include/exclude labels, cache-first preview and save.
- [x] Update subscription navigation/dashboard/settings copy and rendering for two subscription types; retain `/subscriptions/new` as the Journal lane.
- [x] Add explicit Preprint badge, arXiv ID/current Revision, first-submitted/latest-revised labels and category chips.
- [x] Add relation presentation for confirmed and candidate states without hiding either Paper.
- [x] Add approved arXiv abs action text; remove OpenAlex fallback wording for arXiv Papers and never render a PDF action.
- [x] Add the exact official attribution statement on Preprint Discovery and arXiv Paper/feed surfaces without arXiv logo/endorsement styling.
- [x] Add responsive and accessible styles, focus states, labels and 390px no-horizontal-overflow coverage.
- [x] Add Vitest component tests and Playwright `@arxiv` flows for empty/syncing/failed/ready, mixed feed, details, relations and mobile.

### Stage 7 — Verification and Closeout

- [x] Run all static/unit/contract/build gates.
- [x] Run guarded API integration and prove it targets `paper_daily_test` plus Redis `/3`, `/4`, `/5` before test-body execution.
- [x] Run Phase 03 E2E and representative Phase 00–02 E2E regressions through Caddy.
- [x] Run duplicate, identity, Revision, relation, Watch, Match, Feed and forbidden-field SQL/API/log scans.
- [x] Run security review focused on XML/entity/decompression, SSRF/redirect, URL/log leakage, CSRF/ownership and task payloads.
- [x] After Stage 12, run only the separately approved corrected gate from Section 17.8; the corrected gate completed one fixed window in 1/2 requests with a valid empty result and safe restoration.
- [x] Present desktop/mobile manual steps and receive explicit user confirmation.
- [x] Finalize the Phase 03 report and harness evidence with live and user gates recorded.
- [x] After live and user gates pass, mark the plan `✅ VERIFIED` and route to UPDATE PROCESS.

## 10. Verification Strategy

Authoritative runner, isolation and regression rules come from `process/context/tests/all-tests.md`.

### 10.1 Static, Unit, Contract and Build Gate

```bash
pnpm lint
pnpm typecheck
pnpm test
pnpm api:test
pnpm openapi:check
pnpm build
```

Pass criteria:

- every command exits zero;
- Ruff/Mypy cover adapter/parser/task tests;
- generated OpenAPI and TypeScript declarations are clean;
- no API schema contains forbidden upstream fields.

### 10.2 Guarded Integration Gate

```bash
pnpm api:test:integration
```

Required assertions:

- environment is `test`;
- PostgreSQL database name ends in `_test`;
- Redis app/broker/result targets are `/3`, `/4`, `/5`;
- an unsafe runtime target fails before any destructive fixture action;
- runtime Paper/User/subscription counts remain unchanged by integration execution.

Integration scenarios:

1. Two users select the same category and share one SourceWatch.
2. v1/v2 ingest/replay creates one Preprint and stable Revision counts.
3. Cold preview dispatches once per shared Watch and returns `syncing` without waiting.
4. Warm preview returns matched-only results with `arxiv_category` reason.
5. Preprint subscription materializes a FeedItem with selected Revision.
6. Mixed Journal/Preprint aggregate Feed preserves separate related Papers.
7. Explicit DOI creates confirmed relation but no identity merge.
8. Exact title/author/year creates candidate only.
9. Other-user Paper/subscription/feed access remains 404.
10. Retryable OAI failure and worker loss preserve the fixed checkpoint window.

### 10.3 Migration Verification

Run only against guarded/disposable data:

```bash
docker compose --env-file .env -f infra/docker-compose.yml exec api alembic check
docker compose --env-file .env -f infra/docker-compose.yml exec api alembic downgrade 20260801_0003
docker compose --env-file .env -f infra/docker-compose.yml exec api alembic upgrade head
```

Pass criteria:

- `0004` is head and `alembic check` reports no operations;
- downgrade removes Phase 03 rows/schema only;
- Phase 02 users, sessions, journal subscriptions, Papers, OpenAlex evidence, matches and feeds retain pre-recorded counts;
- re-upgrade succeeds and health readiness returns 200.

### 10.4 Database Verification Queries

Zero-row duplicate/invariant checks:

```sql
SELECT pi.normalized_value, count(*)
FROM paper_identifiers pi
WHERE pi.scheme = 'arxiv'
GROUP BY 1 HAVING count(*) > 1;

SELECT paper_id, source_platform, version_number, count(*)
FROM paper_versions
GROUP BY 1,2,3 HAVING count(*) > 1;

SELECT from_paper_id, to_paper_id, relation_type, count(*)
FROM paper_relations
GROUP BY 1,2,3 HAVING count(*) > 1;

SELECT id FROM paper_relations WHERE from_paper_id = to_paper_id;

SELECT id, doi FROM papers
WHERE record_kind = 'preprint' AND doi IS NOT NULL;

SELECT source_platform, watch_type, condition_key, count(*)
FROM source_watches GROUP BY 1,2,3 HAVING count(*) > 1;

SELECT id FROM source_watches
WHERE (watch_type = 'journal' AND journal_id IS NULL)
   OR (watch_type = 'category' AND journal_id IS NOT NULL);

SELECT fi.id
FROM feed_items fi
JOIN papers p ON p.id = fi.paper_id
WHERE (p.record_kind = 'preprint' AND fi.paper_version_id IS NULL)
   OR (p.record_kind <> 'preprint' AND fi.paper_version_id IS NOT NULL);
```

Additional assertions:

- each Preprint’s versions are contiguous from 1 through the current maximum;
- relation source/target kinds are `preprint → journal_article`;
- confirmed DOI evidence equals the target DOI and never appears as the Preprint DOI identifier;
- arXiv `raw_metadata` keys are a subset of the approved projection;
- Celery arguments/results contain identifiers/counts only;
- no durable OAI resumption-token column/value exists.

### 10.5 Parser and Compliance Verification

Scan persisted JSONB, API responses, task arguments/results and current logs for:

```text
abstract|summary|comments|submitter|journal-ref|pdf|/pdf/|source_type|source-file|body|full_text|figure|table|cookie|authorization|token|resource|email
```

Interpret code/test literals separately. Production/live database, API responses, queue messages and logs must have zero prohibited hits. Scans must print counts only, never matching sensitive lines or raw payloads.

Required parser attacks:

- DTD/external entity;
- billion-laughs/entity expansion attempt;
- oversized decoded response;
- unexpected namespace/root;
- duplicate/missing IDs;
- duplicate/gapped/invalid versions;
- malformed dates/DOI/categories;
- unsafe non-arXiv URLs;
- unknown fields containing forbidden sentinels.

### 10.6 Post-Phase Testing: Browser and Manual Gate

```bash
pnpm test:e2e --grep @arxiv
pnpm test:e2e --grep @matching
pnpm test:e2e --grep @feeds
pnpm test:e2e --grep @crossref
pnpm test:e2e --grep @foundation
```

Manual user flow:

1. Open the subscription dashboard and choose “发现预印本”.
2. Search/select valid research categories, add include/exclude labels and preview.
3. Observe safe syncing/partial/ready behavior, then save.
4. Open latest Feed and verify explicit Preprint badge, first-submitted date, current/selected Revision, category reason and official arXiv page action.
5. Open a confirmed relation and a candidate relation; verify both Papers remain distinct and candidate wording is unambiguous.
6. Repeat key pages at 390px width and keyboard-only navigation.
7. Confirm the attribution statement is visible and no abstract/PDF action/content appears.

### 10.7 Controlled Live arXiv Acceptance

The first approved attempt on 2026-08-11 failed safely after two requests (`/oai/` 404 fixed, then OAI `badArgument`). Section 17 supersedes the category-set assumption and defines the only valid future gate.

Live OAI requests are forbidden until the user separately approves them during verification.

If approved:

- use one low-volume category (`cs.DL`) and one fixed UTC OAI date window;
- cap the whole live gate to no more than two total OAI requests and never follow beyond the approved request budget;
- execute through `ArxivClient` and the real `source.poll` transaction path;
- keep the global lock and three-second minimum pace enabled;
- print only response class, page/item/failure counts and safe checkpoint/row counts;
- do not print URLs, resumption tokens, XML, titles, authors, DOI values or raw metadata;
- do not repeat the same live query within 24 hours merely to prove replay; use deterministic MockTransport integration evidence for immediate replay, or perform a separately approved delayed live replay after 24 hours;
- require the first live run and fixture replay evidence together to establish stable Paper/Revision/relation/category behavior;
- scan database, task payloads/results and current logs for prohibited data and token/query leakage using count-only output;
- restore default page/window settings and normal beat state afterward.

A live upstream count is evidence, not a permanent expectation. If live approval is declined, keep Phase 03 in testing rather than claiming the upstream gate passed.

### 10.8 Post-Stage User Summary

After implementation/verification, present:

- **What’s Functional Now** — the exact user-visible capabilities;
- **What Was Tested** — commands, integration scenarios and data checks;
- **What You Can Test** — URLs and manual steps without credentials in chat;
- **What Remains Unverified** — especially live arXiv or user acceptance;
- **Ready For** — continued testing, UPDATE PROCESS or return to PLAN.

## 11. Failure and Security Matrix

| Failure | Classification | Required behavior |
|---|---|---|
| 429/503 with valid `Retry-After` | retryable | bounded delay; no checkpoint advance |
| timeout/network/5xx | retryable | source-specific retry; no effect on other sources |
| `badResumptionToken` | retryable window replay | discard task-local token and replay fixed window from its first page |
| `noRecordsMatch` | successful empty window | complete the fixed date window |
| `badArgument` / unsupported metadata format | configuration/protocol failure | safe code, disable affected Watch, no body/URL in error |
| response exceeds 32 MiB | retryable safety failure | stop reading, discard body, no parse/checkpoint advance |
| DTD/entity/unsafe namespace | non-ingestable security failure | no `RawPaper`, safe error, no payload logging |
| malformed XML envelope | retryable | replay whole fixed window |
| valid envelope but unusable record | durable item failure | continue other records, record safe ID/error, allow window completion |
| missing/gapped Revision list | durable item failure | preserve prior Revisions, do not claim completeness for new item |
| OAI tombstone | source-state update | retain Paper/history, mark source deleted, do not infer withdrawal text |
| inactive/unknown configured category | 422 for new config | existing subscriptions remain readable with diagnostic state |
| unknown upstream cross-list category | catalog-drift item failure | ingest known watched evidence, omit unknown cross-list, require catalog review |
| unknown upstream watched category | protocol/catalog blocker | no checkpoint advance until catalog review; never invent a label |
| arXiv ID conflict | ingest failure | no merge/mutation; durable safe failure |
| related DOI absent locally | deferred relation | retain related DOI only in sanitized source evidence; retry relation when DOI Paper arrives |
| DOI metadata conflicts | independent Papers | do not merge; relation only if target kind/evidence gates pass |
| candidate relation | unconfirmed | never merge or use confirmed wording |
| concurrent same Watch | advisory lock | one HTTP owner; other task exits locked |
| worker loss after page commit | at-least-once replay | committed rows survive; fixed window replays idempotently |
| forbidden field sentinel | blocker | stop verification; find and fix the earliest projection leak |

Security invariants:

- Only approved HTTPS OAI/abs hosts and default ports are accepted in production.
- OAI response redirects are not followed to unapproved hosts.
- No full external request URL is logged.
- No upstream response body is included in exceptions, task failures or reports.
- CSRF/rate-limit/ownership rules apply to new mutation/preview routes.
- Related-Paper visibility is bounded to a directly visible Paper relation; it does not make unrelated catalog data globally enumerable.
- Use `vc-security`/review methodology for XML, SSRF, redirect, queue and output-sanitization review before user acceptance.

## Blast Radius

### 12.1 Blast Radius

- **Identity**: arXiv DOI must bypass the current DOI merge path; a mistake could delete the Preprint.
- **Subscription model**: existing code assumes every subscription has one Journal; response, repository, visibility and UI paths must become type-aware.
- **Watch model**: `journal_id` becomes nullable for category Watches; all Journal callers must retain explicit invariants.
- **Matching**: classifier version bump rematerializes current feeds and must preserve historical reason snapshots.
- **Feed**: mixed record kinds change ordering/display and add selected Revision evidence.
- **Paper UI**: current DOI-null fallback assumes OpenAlex and current detail labels assume formal publication.
- **External input**: XML introduces entity/decompression/schema-drift attack surface.
- **Migration**: downgrade removes Phase 03 data and must not affect Phase 02 rows.

### 12.2 Risk Mitigations

- Keep arXiv identity and relation code paths separate from DOI canonical merge.
- Use database checks plus repository validation for record kinds and relation direction.
- Make source-specific parser output an allowlisted domain object, never a raw dictionary copy.
- Use fixture-first tests; live requests are separately approved and bounded.
- Exercise the actual advisory-lock/transaction boundary, not only service-level commits.
- Keep journal create/preview routes unchanged and add dedicated preprint routes.
- Preserve classifier/filter/relation evidence versions and Feed Revision snapshot.

### 12.3 Rollback

- Before migration round-trip, record Phase 02 row counts in the disposable test database.
- Application rollback without schema downgrade may leave Phase 03 Watches disabled while retaining data; old code must not be deployed against active category Watches.
- Schema downgrade is allowed only in disposable verification and intentionally removes Phase 03 data.
- If production rollout fails after migration, stop arXiv Watch dispatch first, retain schema/data, and deploy a forward fix unless a separately approved backup/restore procedure exists.
- Phase 04 owns production backup/restore proof; Phase 03 cannot claim safe production downgrade.

## 13. Acceptance Criteria

### Product

- [x] Existing users can still create/manage Journal Subscriptions unchanged.
- [x] Users can open a separate Preprint Discovery flow and select active research categories without a source-platform toggle.
- [x] Journal and Preprint subscriptions appear together and feed into shared latest/history views.
- [x] Preprints always display an explicit badge, arXiv ID, current/selected Revision and preprint date labels.
- [x] Required arXiv attribution is visible without endorsement-like branding.

### Access and Reliability

- [x] OAI requests use category sets, bounded fixed datestamp windows, task-local tokens, one global connection and at least three-second pacing.
- [x] Retryable failures and worker loss do not incorrectly advance checkpoint state.
- [x] Replay is idempotent under at-least-once Celery delivery.
- [x] No HTTP request waits for unbounded discovery.

### Identity, Revision and Relations

- [x] Repeating v1/v2/v2 yields one Preprint and two Revisions.
- [x] Legacy and modern IDs normalize deterministically; invalid/unsafe forms fail.
- [x] Preprints never receive a DOI canonical identity.
- [x] An explicit arXiv DOI creates a confirmed `PUBLISHED_AS` relation only when a Journal Article target exists.
- [x] Conservative title/author/year evidence remains candidate and never merges/confirms Papers.
- [x] A related Preprint and Journal Article remain separately visible.
- [x] Feed items snapshot the selected Preprint Revision.

### Matching and Contracts

- [x] arXiv category evidence participates in `ruleset-2026-08-01-v2` with explainable source-specific reasons.
- [x] Exclusions remain terminal and crosslisted/replayed categories do not duplicate score/reasons.
- [x] OpenAPI/client artifacts are synchronized and contain no forbidden fields.
- [x] Auth, CSRF, rate-limit and 404 ownership behavior cover all new routes.

### Compliance and Verification

- [x] Database, API, UI, queue, logs and reports contain no abstracts, comments, submitter, PDF/source links or raw XML.
- [x] Only generated arXiv abs links are exposed.
- [x] Migration, static, unit, contract, integration, E2E, security and representative Phase 00–02 regressions pass.
- [x] A separately approved bounded live gate passes. The first attempt failed safely after 2/2 requests; corrected Stage 13 then completed in 1/2 requests with a valid empty window, completed checkpoint and zero leakage.
- [x] The user completes desktop/mobile manual acceptance and explicitly confirms the result.

## Verification Evidence

The Phase 03 report must include:

- approved RESEARCH/INNOVATE Decision Summary;
- official documentation URLs, retrieval date and operative ToU/pacing/attribution conclusions;
- category catalog version/source and change policy;
- exact ID/version truth table without real abstract/body data;
- XML security/projection fixture results;
- migration upgrade/downgrade/backfill evidence and Phase 02 preservation counts;
- actual worker transaction/checkpoint/replay evidence;
- identity/Revision/relation SQL result summaries;
- mixed subscription/match/feed/visibility results;
- OpenAPI drift and generated-client results;
- forbidden-field and log/query/token scans using counts only;
- security/adversarial review artifacts;
- desktop/mobile screenshots or traces containing no credentials;
- controlled live evidence or an explicit statement that it remains unverified;
- user confirmation and deviations from this plan.

Harness target:

```text
process/features/paper-daily-mvp/reports/harness/phase-03/
  context-snippets.json
  risk-gate.json
  security-audit.json
  adversarial-validation.json
  verification.json
  review-decision.json
```

## 15. Resume and Execution Handoff

### 15.1 Read First

1. `process/features/paper-daily-mvp/completed/completed_paper_daily_mvp_PROGRAM_PLAN_31-07-26.md`
2. This exact Phase 03 plan.
3. `process/context/all-context.md`, then `process/context/tests/all-tests.md`.
4. `process/features/paper-daily-mvp/completed/completed_phase_02_openalex_matching_feeds_PLAN_31-07-26.md`
5. `process/features/paper-daily-mvp/reports/phase-02-openalex-feeds_REPORT_31-07-26.md`
6. Existing identity, Watch/task transaction, subscription, matcher, Feed and paper-response modules named in Touchpoints.

### 15.2 Execution Boundary

- This file is the **only** Phase 03 execute anchor.
- The original Phase 03 baseline implementation and automated verification are complete, including the classifier-refresh acceptance fix.
- The user approved and explicitly authorized EXECUTE for Section 16; its implementation and automated verification now pass.
- The previously implemented Phase 03 surfaces remain in TESTING. The first controlled live gate failed safely after two requests; Stage 12 corrected official SetSpecs with zero live requests; separately approved corrected Stage 13 then completed the preserved fixed window in one request with a valid empty result and passed post-live scans.
- Do not execute the umbrella Program or Phase 04 plan.
- Do not introduce source-platform selection, taxonomy mapping, microservices, abstracts/PDFs or production-hardening scope.
- Official OAI behavior contradicted the assumed category-set parameter contract. Return to RESEARCH/PLAN to verify the official setSpec/parameter encoding; do not improvise around ToU/protocol constraints.
- Both bounded gate budgets are closed. `ARXIV_LIVE_ENABLED=false` is restored and all arXiv Watches are disabled. No continuous or additional live request is authorized.

### 15.3 Environment Safety

- Integration tests must use `scripts/run-api-integration.sh`, `paper_daily_test` and Redis `/3`, `/4`, `/5`.
- An unsafe target must fail before destructive reset.
- Do not stop, modify or reuse unrelated Docker projects.
- Runtime remains exposed only through `127.0.0.1:8080`.
- `.env` values, credentials, full external URLs, OAI tokens and raw XML must not enter chat, reports or task metadata.

### 15.4 Mid-Execution Change Rule

Return to PLAN before continuing if any of these changes:

- product entry or subscription type;
- OAI vs another access interface;
- full vs observed-only Revision semantics;
- identity merge policy;
- relation direction/confirmation threshold;
- forbidden data boundary;
- live request budget;
- Phase 04 scope is required for green.

### 15.5 Closeout

After verified implementation:

1. present selected plan path, finished work, verified/unverified evidence and touched files;
2. recommend an execution commit before UPDATE PROCESS when code/tests are green;
3. request `ENTER UPDATE PROCESS MODE` to archive this plan and update context/Program/Phase 04 handoff;
4. identify `process/features/paper-daily-mvp/completed/completed_phase_04_production_readiness_PLAN_31-07-26.md` as the later archived phase after cleanup.

## 16. Natural-Language Topic Recommendation Amendment

### 16.1 Change Classification and Current Boundary

**User-approved direction**: Replace the code-first arXiv category experience with a complete, deterministic natural-language topic recommendation flow. A user may enter Chinese, English, a common acronym or a research phrase, receive explainable category and label suggestions, explicitly apply/edit them, choose broad or focused matching, preview, and save.

**Change classification**:

- Product scope: modified — topic intent becomes the primary entry; official category selection remains the final explicit control.
- Public contract: modified — one authenticated recommendation endpoint and `match_mode` fields are added.
- Schema: modified — one backward-compatible Subscription column is added in migration `20260801_0005`.
- Matcher: modified — classifier advances to `ruleset-2026-08-01-v3` with an explicit focused eligibility gate.
- UI: modified — natural-language recommendations, featured topics, hierarchical browse, no-result recovery and mode selection replace the single category-code search as the primary experience.
- External access: unchanged — recommendation and browse are local-only and must not call arXiv, OpenAlex, an LLM, an embedding provider or any search service.
- Data boundary: unchanged — no abstract, full text, PDF, source content or user-query persistence.

**Baseline preserved**:

- The implemented OAI, identity, Revision, relation, Watch, source task, attribution and generated abs-link contracts remain unchanged.
- Existing Journal Subscriptions remain `broad`; no Journal request payload gains a user-selectable mode.
- Existing Preprint Subscriptions backfill to `broad`, preserving current behavior.
- Historical Match rows and FeedItem reason snapshots are immutable.
- The separate controlled live arXiv gate and explicit user acceptance remain required after this amendment passes fixture and automated verification.

### 16.2 Goals, Non-Goals and Success Metrics

#### Goals

- Users can start with intent such as `BCI`, `脑机接口`, `motor imagery`, `大语言模型` or `brain compter interface` without remembering arXiv category codes.
- Every recommendation names official category codes, gives a short product-authored reason and requires an explicit user action before changing configuration.
- Users can ignore recommendations and browse all 155 checked-in official categories by group/archive.
- No-result states remain actionable and never imply that a research topic is itself an official arXiv category.
- Focused matching can require both selected category evidence and at least one include-label hit; broad mode preserves category coverage and uses labels as boosts.
- Recommendation results are deterministic, local, versioned, explainable and covered by contract/unit/E2E tests.

#### Non-Goals

- No OpenAlex → arXiv crosswalk or reuse of OpenAlex Topic IDs.
- No automatic category selection, automatic subscription creation or hidden label mutation.
- No external LLM, embeddings, vector database, analytics SDK or third-party recommendation API.
- No claim that a suggested category is exhaustive, canonical or endorsed by arXiv.
- No abstract/body/semantic-content search; include labels match only approved title/source-keyword fields. For arXiv Preprints this is normally title-only because arXivRaw keywords are not persisted.
- No user-query history, popularity telemetry, personalization or recommendation feedback database in Phase 03.
- No Phase 04 TLS/audit/backup/monitoring work.

#### Measurable Success

- Exact `BCI` and `脑机接口` return the Brain-computer interface profile with `cs.HC`, `eess.SP`, `q-bio.NC` and optional `cs.LG` recommendations.
- Exact `motor imagery` and `运动想象` return Motor imagery; exact short `MI` is marked ambiguous and never auto-applied.
- One-edit typo `brain compter interface` returns the intended profile below exact/prefix results.
- Exact official category input such as `cs.HC` remains discoverable.
- Unknown intent returns featured topics, browse controls and guidance instead of a dead end.
- Focused mode excludes a category-matched Preprint with no include-label hit, includes it after a hit, and still lets any exclusion veto it.
- Existing broad subscriptions retain behavior after migration and v3 refresh.
- Recommendation search performs no network I/O and does not persist or log the submitted phrase.

### 16.3 Locked Architecture Decisions

#### AD-308: Editorial Suggestion Layer

Add a checked-in product-authored recommendation catalog that references official arXiv category codes but is not taxonomy truth and is not stored in `taxonomy_nodes`. Response/UI copy must label it `产品建议`; users must click `使用建议` before categories or labels enter form state. Profiles may overlap.

#### AD-309: Privacy-Safe Local Endpoint

Use authenticated `POST /api/v1/catalog/arxiv-topic-suggestions` with a JSON body. The operation is non-mutating and does not require CSRF, but it is authenticated, rate-limited and `Cache-Control: no-store`. Request/normalized text must not enter URLs, logs, Redis keys/values, tasks, database rows or response echoes.

#### AD-310: Deterministic Ranking Without Dependencies

Use NFKC/casefold, Unicode token/CJK substring rules and bounded edit distance in Python; add no fuzzy-search dependency.

Ranking is fixed:

1. exact topic ID, bilingual display name, alias or official category code/name: `100`;
2. display-name/alias prefix: `85`;
3. all normalized query tokens covered by a display name/alias: `70`;
4. substring of at least 3 Latin/number characters or 2 CJK characters: `60`;
5. typo score `40`, only for normalized query length >=5; edit distance <=1 for lengths 5–12 and <=2 for lengths 13–40;
6. ties: score descending, checked-in `editorial_order`, then `topic_id`.

Return top `1..20`; never expose an opaque model confidence.

#### AD-311: Ambiguous Acronyms

Aliases carry `kind = name | phrase | acronym` and `ambiguous`. Exact ambiguous acronyms may return a suggestion with `ambiguous_acronym=true` and a fixed warning, but never auto-apply. `MI` must recommend the full phrase `motor imagery` and state that the acronym can have other meanings.

#### AD-312: Browse Complements Recommendations

The Web loads all active official categories from the existing endpoint without a query, groups by group/archive, and filters code/name locally. The topic endpoint supplies featured/common-topic recommendations.

#### AD-313: Broad and Focused Matching

Persist `match_mode = broad | focused`:

- `broad`: existing exclusion-first, positive-score behavior; category/title/source-keyword evidence can qualify and include labels add score.
- `focused`: Preprint-only; exclusion remains terminal, and at least one selected arXiv category plus one include-label title/source-keyword hit are both required. Scores/reason objects remain unchanged.
- Focused with zero include labels is invalid (422).
- Journal Subscriptions always remain broad; focused Journal updates fail (422 and database check).

Compatibility:

- database/API defaults are broad;
- all existing Subscriptions backfill broad;
- the new Web wizard defaults focused and disables Preview/Save until an include label exists, unless the user explicitly switches to broad;
- mode changes increment `filter_version`, dispatch `subscription.match`, and rebuild only the current local-date Feed after current-version Matches commit.

#### AD-314: Classifier v3

Advance to `ruleset-2026-08-01-v3`. Migration `0005` marks only current local-date Feeds with an older classifier as building; existing match-before-feed refresh recomputes first. Historical Feeds, old Match versions and reason snapshots are not rewritten.

### 16.4 Recommendation Catalog Contract

Add `apps/api/app/data/arxiv_topic_recommendations.json`:

- `recommendation_version = arxiv-topic-recommendations-2026-08-01-v1`;
- `category_catalog_version = arxiv-taxonomy-2026-07-30`;
- `reviewed_at = 2026-08-01`;
- each profile has unique `topic_id`/`editorial_order`, bilingual display names, `featured`, aliases, recommended categories/reasons and 1–6 suggested include labels;
- each alias has `value`, `kind`, `ambiguous`;
- each category has official `code`, fixed `reason_zh`, `reason_en`;
- no article metadata, abstracts, user data, raw payloads or third-party prose.

`apps/api/app/services/arxiv_topic_recommendations.py` fails closed on unknown keys, version drift, duplicate IDs/orders/normalized values, inactive/unknown category codes, empty profile sections, more than 10 categories or more than 6 labels.

Initial v1 inventory is fixed; spelling variants may be added, but no 21st profile may be introduced during EXECUTE:

| Topic ID | Required intent/aliases | Official categories | Suggested labels |
|---|---|---|---|
| `brain-computer-interface` | Brain-computer interface, BCI, 脑机接口 | `cs.HC`, `eess.SP`, `q-bio.NC`, `cs.LG` | brain-computer interface, BCI, motor imagery |
| `motor-imagery` | Motor imagery, MI (ambiguous), 运动想象 | `eess.SP`, `q-bio.NC`, `cs.LG` | motor imagery, EEG |
| `large-language-models` | Large language model, LLM, 大语言模型 | `cs.CL`, `cs.AI`, `cs.LG` | large language model, LLM, language model |
| `multimodal-learning` | Multimodal learning, 多模态学习 | `cs.CV`, `cs.CL`, `cs.LG` | multimodal learning, vision-language |
| `computer-vision` | Computer vision, CV, 计算机视觉 | `cs.CV` | computer vision, visual recognition |
| `natural-language-processing` | NLP, natural language processing, 自然语言处理 | `cs.CL` | natural language processing, NLP |
| `reinforcement-learning` | RL, reinforcement learning, 强化学习 | `cs.LG`, `cs.AI`, `stat.ML` | reinforcement learning, policy learning |
| `robotics` | Robotics, robot learning, 机器人 | `cs.RO`, `cs.LG` | robotics, robot learning |
| `recommender-systems` | Recommender systems, recommendation, 推荐系统 | `cs.IR`, `cs.LG` | recommender system, recommendation |
| `graph-neural-networks` | GNN, graph neural network, 图神经网络 | `cs.LG`, `stat.ML` | graph neural network, GNN |
| `time-series` | Time series, forecasting, 时间序列 | `stat.ML`, `eess.SP`, `cs.LG` | time series, forecasting |
| `medical-imaging` | Medical imaging, 医学影像 | `eess.IV`, `cs.CV`, `physics.med-ph` | medical imaging, image segmentation |
| `bioinformatics` | Bioinformatics, computational biology, 生物信息学 | `q-bio.GN`, `q-bio.QM`, `cs.LG` | bioinformatics, computational biology |
| `cybersecurity` | Cybersecurity, security, 网络安全 | `cs.CR` | cybersecurity, security |
| `human-computer-interaction` | HCI, human-computer interaction, 人机交互 | `cs.HC` | human-computer interaction, HCI |
| `software-engineering` | Software engineering, 软件工程 | `cs.SE` | software engineering |
| `distributed-systems` | Distributed systems, 分布式系统 | `cs.DC` | distributed systems |
| `databases` | DB, database systems, 数据库 | `cs.DB` | database, data management |
| `quantum-computing` | Quantum computing, 量子计算 | `quant-ph` | quantum computing, quantum algorithm |
| `speech-processing` | ASR, speech processing, 语音处理 | `eess.AS`, `cs.SD`, `cs.CL` | speech processing, speech recognition, ASR |

### 16.5 Public Contracts

#### Topic Suggestions

`POST /api/v1/catalog/arxiv-topic-suggestions`

Request:

```text
query: string | null, trimmed, 0..100 characters
limit: integer, default 10, 1..20
```

Blank/null returns featured profiles in editorial order and no direct categories. Non-blank returns ranked profiles plus direct official-category matches. Apply authenticated per-user `60/minute` and per-IP `120/minute` opaque limits.

Response:

```text
recommendation_version
category_catalog_version
items[]:
  topic_id, display_name_en, display_name_zh
  score: 40 | 60 | 70 | 85 | 100
  match_kind: exact | prefix | tokens | substring | typo | featured
  matched_aliases[]
  ambiguous_acronym, warning
  categories[]:
    code, display_name, group_name, archive_code, path_label
    reason_zh, reason_en
  suggested_include_keywords[]
direct_categories[]: existing ArxivCategoryResponse
```

`matched_aliases` contains checked-in aliases only, never arbitrary input.

#### Subscription Contracts

Add required response/internal and optional/default request field `match_mode: broad | focused` to Preprint Preview/Create, Subscription Update/Response, `SubscriptionView` and `MatchFilterSpec`. API Preview/Create default broad for compatibility; the Web sends its explicit selection. Journal request shapes remain unchanged and Journal responses report broad.

Validation order: normalize/deduplicate → reject focused with no include labels → reject focused Journal → resolve active categories → apply exclusions before eligibility/scoring.

### 16.6 Migration and Matcher Contract

Create `apps/api/alembic/versions/20260801_0005_preprint_topic_recommendations.py`:

- add `subscriptions.match_mode VARCHAR(16) NOT NULL SERVER DEFAULT 'broad'`;
- check `match_mode IN ('broad', 'focused')`;
- check `(subscription_type = 'preprint') OR (match_mode = 'broad')`;
- preserve/backfill all existing Subscriptions broad;
- mark only current local-date old-classifier Feeds building and clear materialized/error fields;
- downgrade removes checks/column without deleting Subscriptions, Matches, Feeds or Papers.

Round trip `0004 → 0005 → 0004 → 0005` on `paper_daily_test` must prove existing Journal/Preprint preservation, Preprint-only focused checks, current invalidation, historical byte-equivalent items/reasons and zero Alembic drift.

Matcher computes `excluded`, `include_matched`, and `taxonomy_matched`. Exclusion always returns no match; focused requires taxonomy and include; broad uses existing positive-score behavior. Recommendation-profile identity is never Match evidence—only user-confirmed categories/labels are stored.

### 16.7 Web Product Contract

The wizard order is fixed:

1. **Describe research intent** — examples `脑机接口、BCI、motor imagery`; submit or 300 ms debounce after >=2 characters. One-character CJK searches only on explicit submit.
2. **Suggested topics** — bilingual cards with `产品建议`, match reason, ambiguity warning, category/label checkboxes and `使用建议`.
3. **Atomic explicit apply** — deduplicate categories/labels; if 10-category/20-label limits would be exceeded, apply nothing and show an error.
4. **Official browse** — collapsible group/archive tree over all active categories with local code/name filter.
5. **Match mode** — `精准筛选（分类 + 至少一个包含标签）` or `分类覆盖（标签用于排序）`, with title-only limitation explained.
6. **Preview/Save** — selected categories/labels/mode summary, existing states and attribution.

Unknown copy:

```text
没有直接对应的主题建议。arXiv 使用官方学科分类；你可以浏览相关分类，或改用完整英文研究短语。
```

Known BCI copy must say BCI is not an official category and shown categories are editable product suggestions.

All controls are keyboard-operable, status/error roles are correct, focus is predictable, stale async responses are ignored, labels do not rely on color, and 390 px has no overflow.

### 16.8 Data Flow

```text
intent body (ephemeral)
  → authenticated/rate-limited local recommendation service
  → validated checked-in profiles + official category catalog
  → ranked explainable response (no query echo/persistence)
  → explicit user Apply
  → selected category codes + labels + match_mode
  → existing Preview/Create API
  → shared category Watches + v3 matcher
  → current Feed refresh after Matches commit
```

### 16.9 Touchpoints and Blast Radius

#### API/Data

- Add `apps/api/app/data/arxiv_topic_recommendations.json`.
- Add `apps/api/app/services/arxiv_topic_recommendations.py`.
- Add `apps/api/alembic/versions/20260801_0005_preprint_topic_recommendations.py`.
- Modify `models/subscription.py`, `schemas/{catalog,subscription}.py`, `api/v1/{catalog,subscriptions}.py`, `repositories/{subscriptions,matches}.py`, `services/{matching,preview,watch}.py`.

#### Web/Contract

- Add `arxiv-topic-recommendations.tsx`, `arxiv-category-browser.tsx`, `preprint-match-mode.tsx` under Web subscription components.
- Refactor `preprint-subscription-wizard.tsx`; reduce `arxiv-category-picker.tsx` to a shared primitive or remove it—do not retain competing primary search flows.
- Modify `subscription-settings.tsx` for Preprint mode only and `globals.css` for responsive states.
- Regenerate OpenAPI JSON and TypeScript declarations together.

#### Tests/Evidence

- Extend Phase 03 API unit/contract/integration and Web unit/E2E files plus the existing classifier-refresh regression.
- Update the existing Phase 03 report and six harness JSONs; add new screenshots without overwriting Phase 00–02 artifacts.

**Blast radius**: Subscription model/migration, preprint preview/create/update, classifier version, current Feed rebuild, generated client and preprint wizard/settings. OAI transport, arXiv identity, Revisions, relations, Journal create payloads, historical Feeds and Phase 04 remain outside the change.

### 16.10 Scope-Expansion Implementation Checklist

#### Stage 8 — Catalog, Search and API

- [x] Add/validate the fixed 20-profile bilingual recommendation artifact and official-category references.
- [x] Implement exact/prefix/token/substring/typo ranking and ambiguous-acronym warnings without dependencies/network access.
- [x] Add authenticated no-store body-based schemas/route with opaque user/IP rate limits.
- [x] Add unit tests for schema drift, all ranking tiers, BCI/Chinese/MI/typo/unknown cases, stable order, limits and zero network calls.
- [x] Add contract tests for body bounds, enums/versions, no query echo and no forbidden fields.

#### Stage 9 — Mode, Migration and Feed Compatibility

- [x] Add migration `0005` with broad backfill, Preprint-only focused checks, current-feed invalidation and safe downgrade.
- [x] Add `match_mode` through model/view/repositories/services/schemas while leaving Journal requests unchanged.
- [x] Implement focused validation/eligibility, preserve score/reason objects and bump classifier v3.
- [x] Ensure mode change increments `filter_version`, serializes match refresh and materializes only current local-date Feed after v3 Matches.
- [x] Add matcher truth tables and integration tests for broad compatibility, focused preview/save/update, v2→v3 refresh, history immutability, replay, ownership and CSRF.
- [x] Run guarded `0004 → 0005 → 0004 → 0005`, invariant queries and `alembic check` on `paper_daily_test` only.

#### Stage 10 — Topic-First Web

- [x] Build intent search and explainable cards with explicit atomic Apply.
- [x] Build complete group/archive browse with local official code/name filtering.
- [x] Build broad/focused control, title-only label explanation, validation guidance and selected-state summary.
- [x] Wire recommendation/browse/mode into Preview, Save and Preprint settings without Journal UI changes.
- [x] Cover featured, BCI, Chinese, MI warning, typo, unknown recovery, API failure, overflow and empty-preview states.
- [x] Add component accessibility/state tests and Playwright BCI→focused preview→save, manual browse, unknown recovery, settings and 390 px flows.
- [x] Capture `topic-recommendation-desktop.png`, `focused-preview-desktop.png`, `category-browser-mobile.png` in Phase 03 harness.

#### Stage 11 — Verification and Reopened Acceptance

- [x] Run lint/format/types, API unit/contract, Web unit, OpenAPI drift and production build.
- [x] Run all guarded integration tests using `paper_daily_test` and Redis `/3`, `/4`, `/5`.
- [x] Run full Playwright through `127.0.0.1:8080`; restore any regenerated Phase 00–02 screenshot bytes.
- [x] Prove recommendation text is absent from URLs/logs/Redis/tasks/persistence and no external recommendation call occurred.
- [x] Prove runtime existing subscriptions are broad, current Feeds converge to v3, history remains stable and no duplicates appear.
- [x] Update report/harness to TESTING with controlled live/user gates pending.
- [x] Present BCI/Chinese/browse/focused/broad/mobile manual steps and receive explicit user confirmation.
- [x] Only after amendment, separately approved live gate and user acceptance pass may Phase 03 become `✅ VERIFIED`.

### 16.11 Verification Matrix

| Surface | Scenarios | Evidence |
|---|---|---|
| Recommendation unit | 20-profile validation; BCI/Chinese/category/MI/prefix/tokens/substring/typo/unknown/ties | `pnpm api:test` |
| Matcher unit | broad compatibility; focused category+include; exclusions; no labels; Unicode/CJK; unchanged reasons | `pnpm api:test` |
| Contract | POST bounds/auth/rates/versions; no query echo/forbidden fields | API contract + OpenAPI diff |
| Migration | 0004/0005 round trip; checks; current invalidation; history preservation | disposable test DB evidence |
| Integration | route; focused preview/create/update; v3 refresh; history; ownership/CSRF/replay | `scripts/run-api-integration.sh` |
| Web unit | apply/dedup/atomic limits; mode; ambiguity; browse; recovery | `pnpm test` |
| Browser | BCI/Chinese/unknown/browse/focused/settings/mobile + prior regressions | `pnpm test:e2e` through Caddy |
| Static/build | Python/TS lint/type and production build | `pnpm lint`, `pnpm typecheck`, `pnpm build` |
| Privacy | no query URL/log/cache/task/persistence; no external calls | count-only harness evidence |
| Manual | desktop + 390 px user confirmation | screenshots + explicit response |

### 16.12 Failure and Edge-Case Rules

| Scenario | Required result |
|---|---|
| Empty query | Featured profiles only; no inferred category |
| Unknown query | Browse/rephrase recovery; no invented mapping |
| `MI` | Ambiguous Motor imagery suggestion with warning |
| Duplicate alias across profiles | Deterministic separate results; no profile merge |
| Invalid catalog/category reference | Fail closed; release test catches drift |
| API unavailable | Preserve selected state; retry/manual browse remain |
| Apply exceeds limits | Atomic no-op and visible error |
| Focused with no include label | UI disables Preview/Save; API 422 |
| Focused Journal | API/database reject; Journal stays broad |
| Include and exclusion both hit | Exclusion wins |
| Markup/control characters | Treat as validated text; never render HTML/log body |
| Rapid search | Abort/ignore stale client response; normal 429 envelope |
| Classifier race | Subscription lock + match-before-feed converge v3 |
| Downgrade 0005→0004 | Drop mode safely; preserve data; current feed refreshes on classifier mismatch |

### 16.13 Amendment Acceptance Criteria

- [x] `BCI` and `脑机接口` produce the fixed editable product suggestions without claiming an official BCI category.
- [x] `MI` is visibly ambiguous and recommends `motor imagery`.
- [x] Official code/name search and complete group/archive browse work without recommendations.
- [x] Unknown input has an actionable recovery path, not the former dead end.
- [x] No suggestion mutates form state before explicit Apply.
- [x] Broad preserves existing behavior; focused requires category + include hit; exclusions stay terminal.
- [x] Existing subscriptions migrate broad, current Feeds refresh v3 and historical snapshots remain unchanged.
- [x] Search is local/authenticated/rate-limited and absent from URLs/logs/tasks/persistence.
- [x] OpenAPI, migration, static, unit, integration, browser, privacy and regression gates pass.
- [x] Desktop/390 px controls are accessible with no overflow.
- [x] User explicitly confirms the revised flow before live acceptance closes Phase 03.

### 16.14 Verification Evidence Additions

Record recommendation version/profile/category counts, ranking truth-table counts without query content, broad/focused truth table, 0005/current-vs-history evidence, v3 convergence counts, zero query-persistence/network scans, new screenshots and user result in the existing Phase 03 harness/report. Do not create a competing report.

### 16.15 Resume and EXECUTE Override

- Section 16 supersedes earlier category-picker/additive-label wording where conflicting.
- This file remained the sole execute anchor; Stages 8–10 and automated Stage 11 are complete with no material deviation.
- Prior Stages 1–7 were preserved and regression-tested.
- The first controlled live gate ran and failed safely; Section 17 owns the required SetSpec correction and any future separately approved rerun.
- If a 21st profile, external semantic service, persisted query history, abstract search, different mode model or automatic category application is required, return to PLAN.

## 17. Official OAI SetSpec Protocol Correction

### 17.1 Trigger and Evidence

The separately approved controlled live gate on 2026-08-11 exhausted its `2 / 2` request budget safely:

1. Request one returned HTTP 404 because the HTTP client normalized the configured `/oai` base path to `/oai/`. The Adapter now uses the exact `/oai` path and a MockTransport assertion proves it.
2. Request two reached OAI-PMH but returned `badArgument`. No window completed, no Paper/Revision/relation was persisted, the Watch was disabled, post-live count-only scans passed and `ARXIV_LIVE_ENABLED=false` was restored.

Official arXiv harvester documentation at `https://info.arxiv.org/help/oa/index.html#sets` states:

- a single Computer Science category is harvested with a SetSpec such as `cs:cs:AI`;
- the current set hierarchy is `group:archive:CATEGORY`;
- archive-only harvesting uses a SetSpec such as `physics:hep-th`;
- the current base URL remains `https://oaipmh.arxiv.org/oai`.

Current implementation instead sends the product code directly (`set=cs.DL`). The request fixture and parameter test repeat that same assumption, so deterministic tests could not detect the live mismatch.

### 17.2 Objective and Non-Goals

**Objective**: translate every checked-in product category into the official OAI SetSpec through one deep catalog module, pass only the derived SetSpec into the Adapter, replace unrealistic fixtures, and re-establish automated proof before requesting a new bounded live gate.

**Non-goals**:

- no new product taxonomy, category, recommendation profile or user-facing code;
- no REST/OpenAPI, database, migration, queue payload or UI contract change;
- no runtime `ListSets` lookup, third-party mapping or external semantic service;
- no switch to the legacy export endpoint;
- no all-arXiv harvest and no omission of `set` as a fallback;
- no live OAI request during Section 17 implementation or automated verification;
- no continuous-live enablement decision; the future gate remains temporary and restores fail-closed defaults.

### 17.3 Locked Architecture Decisions

#### Decision A — Product Code and OAI SetSpec Are Distinct Contracts

- Product/API/Watch identity remains the official category code, for example `cs.DL`.
- OAI SetSpec is a derived transport value, for example `cs:cs:DL`.
- SetSpec must not be stored in `condition_key`, subscription filters, taxonomy nodes, logs, task payloads or API responses.

**Rationale**: product identity and upstream protocol addressing have different syntax and lifecycle. Keeping the transport representation behind the catalog seam prevents OAI details from leaking across the codebase.

#### Decision B — Deep Mapping Module at the Catalog Seam

Add one pure interface in `apps/api/app/services/arxiv_catalog.py`:

```python
def arxiv_oai_set_spec(category: ArxivCategory) -> str:
    ...
```

The module hides hierarchy reconstruction and catalog consistency checks. `source.poll` resolves the checked-in `ArxivCategory`, calls this interface, and passes the result to the Adapter.

Rejected alternatives:

- `category_code.replace(".", ":")`: rejected because `cs.DL` requires `cs:cs:DL`, while archive-only `hep-th` requires `physics:hep-th`;
- hard-coded 155-entry SetSpec map: rejected as duplicate taxonomy state with drift risk;
- runtime `ListSets`: rejected because it adds external dependency, cache/persistence questions and consumes live requests;
- Adapter importing/loading the category catalog: rejected because it couples transport parsing to product taxonomy resolution and weakens locality.

#### Decision C — Adapter Receives a Validated SetSpec

Change the internal Adapter interface from:

```python
list_records_page(category_code=...)
```

to:

```python
list_records_page(set_spec=...)
```

The Adapter remains responsible for exact HTTP/OAI parameters, pacing, response bounds and XML projection. It must not infer category hierarchy.

#### Decision D — Exact Path Fix Remains Locked

`ArxivClient._request()` must retain the exact path behavior that produces `/oai`, not `/oai/`. Unit tests must assert both path and parameters.

### 17.4 SetSpec Mapping Contract

The checked-in 155-category catalog currently has three shapes:

| Shape | Count | Mapping |
|---|---:|---|
| dotted code, implicit group archive | 104 | `{group}:{code-prefix}:{code-suffix}` |
| dotted code, explicit archive | 42 | `{group}:{archive}:{code-suffix}` |
| archive-only code | 9 | `{group}:{archive}` |

Algorithm:

1. Resolve the active `ArxivCategory` from the checked-in catalog; never accept an arbitrary SetSpec.
2. If `category.code` contains `.`, split once into `code_archive` and `category_suffix`.
3. Set `archive = category.archive_code or code_archive`.
4. Require `code_archive == archive`; otherwise fail closed as catalog inconsistency before transport.
5. Return `{group_code}:{archive}:{category_suffix}`, preserving upstream case and punctuation.
6. For archive-only codes, require `archive_code == code` and return `{group_code}:{archive_code}`.
7. Require every segment to be non-empty and valid for OAI SetSpec syntax.
8. Validate all 155 derived SetSpecs are unique.

Required truth table:

| Product category | Derived OAI SetSpec |
|---|---|
| `cs.DL` | `cs:cs:DL` |
| `cs.AI` | `cs:cs:AI` |
| `eess.SP` | `eess:eess:SP` |
| `q-bio.NC` | `q-bio:q-bio:NC` |
| `math.NA` | `math:math:NA` |
| `astro-ph.CO` | `physics:astro-ph:CO` |
| `cond-mat.mes-hall` | `physics:cond-mat:mes-hall` |
| `physics.atom-ph` | `physics:physics:atom-ph` |
| `hep-th` | `physics:hep-th` |
| `math-ph` | `physics:math-ph` |

### 17.5 Touchpoints and Blast Radius

| Touchpoint | Planned change | Compatibility requirement |
|---|---|---|
| `apps/api/app/services/arxiv_catalog.py` | Add pure SetSpec mapping and catalog invariants | Existing 155-item catalog/search/resolve behavior unchanged |
| `apps/api/app/adapters/arxiv.py` | Rename internal request argument to `set_spec`; retain exact `/oai` path | XML parsing, pacing, byte cap and error classification unchanged |
| `apps/api/app/tasks/source.py` | Resolve category once, derive SetSpec and pass it to Adapter | Watch/checkpoint identity remains product category code |
| `apps/api/tests/unit/test_phase03.py` | Replace unrealistic request/SetSpec assumptions; add complete mapping tests | Existing parser/security/identity tests remain green |
| `apps/api/tests/integration/test_phase03_integration.py` | Assert real task seam passes derived SetSpec and preserves replay/error semantics | Test DB/Redis isolation remains mandatory |
| Phase 03 report/harness | Record Stage 12 and any later Stage 13 evidence | No competing report artifact |

**Blast radius**:

- no Alembic migration;
- no persisted-data rewrite;
- no REST/OpenAPI/client regeneration;
- no Web component or screenshot change expected;
- existing failed fixed windows remain replayable because checkpoint and Watch identity are unchanged;
- a mapping defect could select the wrong upstream category, so release proof must cover all 155 categories rather than examples only.

### 17.6 Public and Internal Contracts

Public contracts remain unchanged:

- users continue selecting official codes such as `cs.DL`;
- Preview/Create/Update bodies and responses are unchanged;
- Feed reasons retain official product category codes, not SetSpecs;
- no SetSpec appears in browser URLs, API responses, logs, Redis or persisted metadata.

Internal contracts:

- `source.poll` is the only production caller that converts category identity to SetSpec;
- Celery continues carrying only the scalar Watch ID;
- the resumption-token request remains token-only, with no repeated `set/from/until/metadataPrefix` parameters;
- `badArgument` remains terminal/fail-closed with no checkpoint advance;
- no fallback broadening is allowed when mapping fails.

### 17.7 Stage 12 — SetSpec Code and Automated Proof

#### Stage 12A — Catalog Module

- [x] Add `arxiv_oai_set_spec(category)` at the catalog seam.
- [x] Validate dotted implicit-archive, dotted explicit-archive and archive-only invariants.
- [x] Validate legal non-empty segments and uniqueness across all 155 categories.
- [x] Add unit truth tables for the ten representative categories above.
- [x] Add a release test that derives exactly 155 unique SetSpecs with zero invariant failures.

#### Stage 12B — Adapter and Task Integration

- [x] Rename `ArxivClient.list_records_page(category_code=...)` to `set_spec=...`.
- [x] Keep request keys exactly `verb`, `metadataPrefix`, `set`, `from`, `until` on the first page.
- [x] Retain exact `/oai`, redirects disabled, one connection, global lock, >=3-second pacing and response byte cap.
- [x] Resolve one `ArxivCategory` in `_poll_arxiv`, derive SetSpec through the catalog module and retain the product code for normalization/evidence.
- [x] Ensure mapping failure occurs before transport, task dispatch side effects or checkpoint advancement.

#### Stage 12C — Fixtures and Regression Matrix

- [x] Replace request expectations such as `set=cs.AI` with official `cs:cs:AI`.
- [x] Replace OAI header fixture SetSpecs with realistic hierarchy values while retaining product categories inside approved `arXivRaw` metadata.
- [x] Assert the Adapter receives a SetSpec and never receives arbitrary user text.
- [x] Add archive-only, explicit-archive, punctuation, cross-list and resumption-token cases.
- [x] Preserve DTD/entity, schema drift, oversize, timeout, redirect, `badArgument`, token expiry and malformed XML tests.
- [x] Preserve concurrent ingestion, identity, Revision, relation, preview, ownership and classifier regressions.

#### Stage 12D — Verification and Handoff

Run without live OAI access:

```bash
cd apps/api && uv run pytest -q -m 'not integration'
./scripts/run-api-integration.sh -q
uv run --project apps/api ruff check apps/api
uv run --project apps/api ruff format --check apps/api
cd apps/api && uv run mypy app tests
./scripts/check-openapi.sh
pnpm --filter @paper-daily/web test -- --run
pnpm --filter @paper-daily/web exec playwright test tests/e2e/phase03-arxiv.spec.ts
```

- [x] Prove `ARXIV_LIVE_ENABLED=false` before and after all automated commands.
- [x] Prove no enabled arXiv Watch or OAI transport call was created.
- [x] Run database/log/Redis count-only scans for category intent, SetSpec, query and secret leakage.
- [x] At the Stage 12 handoff, update this plan/report/harness to `🧪 TESTING` with Stage 13 pending.
- [x] At the Stage 12 handoff, stop and request explicit live-gate approval rather than continuing directly into Stage 13.

### 17.8 Stage 13 — Newly Approved Controlled Live Gate

Stage 13 was separately approved after Stage 12 became green. Approval text was interpreted from the user's explicit instruction to proceed with Stage 13:

```text
批准执行修正后的受控 arXiv live gate
```

Gate contract:

- use the existing `cs.DL` Watch and replay its preserved fixed UTC failed window;
- derive the internal SetSpec as `cs:cs:DL`, but never print or persist the query;
- pause only this Compose project's Beat during the gate;
- cap the new gate at no more than two total OAI requests;
- request 1 is the first `ListRecords` page;
- request 2 is permitted only when request 1 returns a resumption token; do not spend it on a redundant replay or preflight;
- execute through `ArxivClient` and the real `_poll_source` transaction path;
- keep one global connection and the >=3-second pacing key;
- print only status class, request/page/item/failure counts and safe checkpoint/row counts;
- do not print URL, SetSpec, dates, token, XML, identifier, title, author, DOI or raw metadata;
- use deterministic fixture replay, not an immediate duplicate live query, to prove idempotency;
- restore `ARXIV_LIVE_ENABLED=false`, default limits, disabled arXiv Watches and normal Beat afterward regardless of outcome;
- repeat database/log/Redis count-only scans.

Gate success:

- no redirect, HTTP error, `badArgument`, schema drift or safety exception;
- task status is `completed` with one completed fixed window and `pages <= 2`;
- checkpoint advances exactly to the fixed window end and clears its pending end;
- source rows, Papers and Revisions converge without duplicates if records are present;
- a valid `noRecordsMatch` is acceptable protocol completion when combined with fixture ingestion/replay proof;
- forbidden-data/query/token/secret scans remain zero;
- default live-off state and service health are restored.

Gate stop rules:

- any `badArgument` or unsupported set returns to RESEARCH/PLAN; do not omit `set`, widen to archive/group or query `ListSets` ad hoc;
- any resumption token after request 2 yields a bounded incomplete result, not a third request;
- any unexpected payload or persistence invariant failure blocks Phase 03 and triggers rollback/count-only evidence capture;
- successful gate evidence still does not authorize continuous live harvesting.

#### Stage 13 Result — PASS

- request budget used: `1 / 2`; request 2 was not used because no resumption token was returned;
- task status `completed`; windows `1`; pages `1`; processed records `0`; item failures `0`;
- upstream outcome was a valid empty fixed window (`noRecordsMatch` semantics);
- checkpoint completed and cleared pending/error state;
- arXiv source records, Preprint Papers, Revisions, relations, task failures and duplicates remained `0`;
- database/log/Redis SetSpec, query, XML, token, secret and forbidden-field scans returned `0` matches;
- Beat, default limits, `ARXIV_LIVE_ENABLED=false`, disabled Watches and service health were restored.

### 17.9 Verification Matrix

| Surface | Required proof |
|---|---|
| Official evidence | Static arXiv documentation records `group:archive:CATEGORY` and `cs:cs:AI` |
| Catalog unit | 155 categories -> 155 unique valid SetSpecs; zero invariant failures |
| Shape truth table | 104 implicit-archive dotted, 42 explicit-archive dotted, 9 archive-only |
| Adapter unit | exact `/oai`; official SetSpec; exact first-page/token parameter shapes; pacing |
| Parser fixture | realistic header SetSpecs; approved `arXivRaw` category codes remain product codes |
| Task integration | Watch ID -> category -> SetSpec -> Adapter; fixed-window replay and fail-closed errors |
| Regression | 51+ API unit/contract, 15+ guarded integration, strict static checks, Phase 03 browser suite |
| Privacy | no SetSpec/query/token in task payloads, persistence, API, logs or Redis |
| Live | newly approved <=2-request gate plus post-live count-only scans |
| Manual | user confirms topic-first desktop/390px flow independently of upstream gate |

### 17.10 Acceptance Criteria

- [x] Official category SetSpec is derived at one catalog seam, never reconstructed in callers.
- [x] `cs.DL` produces `cs:cs:DL`; all required truth-table values match official hierarchy rules.
- [x] All 155 checked-in categories derive unique, valid SetSpecs.
- [x] Product category codes remain unchanged in API, Watch, taxonomy, Match and Feed contracts.
- [x] Adapter first-page and token requests have exact path/parameter shapes.
- [x] Mapping/catalog inconsistency fails before transport and checkpoint mutation.
- [x] Automated Stage 12 gates pass with live disabled and zero external OAI requests.
- [x] Report/harness capture the prior failed gate and Stage 12 proof without raw upstream content.
- [x] A separately approved Stage 13 gate completes safely within its new request budget.
- [x] Post-live scans remain zero and runtime returns to live-off with no enabled arXiv Watches.
- [x] User explicitly accepts the revised desktop/mobile product flow.

### 17.11 Resume and EXECUTE Override

- Section 17 supersedes all earlier wording that passes `set=<product category code>` directly.
- Section 17.8 supersedes Section 10.7 for any future live rerun.
- Stage 12, corrected Stage 13 and explicit desktop/mobile user acceptance are complete. Phase 03 is VERIFIED; continuous live harvesting remains unauthorized.
- No migration, OpenAPI, database or UI change is authorized by Section 17.
- Any need for runtime `ListSets`, a new endpoint, a persisted mapping table, different source interface or continuous-live enablement returns to PLAN.
- This file was the sole Phase 03 execute anchor during implementation and is now historical.

## Archived Resume and Execution Handoff

本计划已完成并归档，不再是 EXECUTE anchor。历史实现由 execution commit `b5fdc6f`、Phase 03 report 和 `reports/harness/phase-03/` 证明。

未来回归应读取：

1. `process/context/all-context.md` 与 `process/context/tests/all-tests.md`。
2. 本 archived plan、Phase 03 report/harness 和 execution commit `b5fdc6f`。
3. migrations `20260801_0004`/`0005`、arXiv Adapter、identity/revision/relation/matcher/feed services。
4. 当前 umbrella 和 Phase 04 active plan。

不得重新执行本计划或在没有新 PLAN 的情况下开启持续 arXiv live。

## Cursor Plan + RIPER-5 Guidance

- RESEARCH：✅ 完成 arXiv OAI、产品入口、identity/version/relation 和安全边界研究。
- INNOVATE：✅ 用户选择独立预印本发现、共享日报、自然语言建议与 broad/focused。
- PLAN：✅ 实现、修正和验证规格已执行。
- EXECUTE：✅ 全部实现完成，execution commit `b5fdc6f`。
- VERIFY：✅ 自动化、迁移、安全、受控 live gate 与桌面/390px 用户验收通过。
- UPDATE PROCESS：✅ 计划已归档，context/umbrella/Phase 04 handoff 已刷新。

**Historical Next Step**：Phase 04 后续已完成并归档至 `process/features/paper-daily-mvp/completed/completed_phase_04_production_readiness_PLAN_31-07-26.md`。