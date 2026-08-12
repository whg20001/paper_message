# Deferred Production Hardening

These items were explicitly researched during Phase 04C but were not part of its approved single-server deployment boundary. None is authorized for implementation by this backlog file; each requires fresh research and an approved plan.

## Backup, Restore and Disaster Recovery

**Priority**: High before storing irreplaceable production data

**Problem**: The verified Production Compose has persistent PostgreSQL and Redis volumes but no backup, restore, retention, backup encryption, remote copy or disaster-recovery path. Loss of the server or production volume can cause unrecoverable data loss; no RPO or RTO can be promised.

**Root cause**: The user explicitly removed backup/restore from Phase 04C to keep the server-readiness scope local, isolated and independently verifiable.

**Fix options**:

- define an approved backup destination and threat model;
- use a pinned PostgreSQL backup mechanism with encrypted off-host storage, checksum and retention;
- build a guarded restore workflow that can only target a new disposable database during validation;
- measure restore behavior before setting any RPO/RTO targets;
- add monitoring and operator runbooks for failed/missing backups.

**Required next artifact**: a separate feature plan covering backup, restore drills, retention, encryption, RPO/RTO and evidence safety.

## Strict CSP With Nonces or SRI

**Priority**: Medium

**Problem**: Phase 04C uses a production-build-compatible baseline CSP with `script-src 'unsafe-inline'` and `style-src 'unsafe-inline'`. Representative browser flows have zero CSP violations, but the policy is not a strict nonce/SRI design.

**Root cause**: The current Next.js production output contains inline framework scripts. Removing inline allowances would require Web rendering/header coordination beyond the approved deployment-only phase.

**Fix options**:

- research the supported Next.js nonce flow for the pinned version;
- thread a per-response nonce through Caddy/Next rendering without cache or hydration regressions;
- evaluate SRI only for stable self-hosted assets where the build pipeline can maintain hashes;
- rerun the complete auth/admin/feed/preprint browser matrix and CSP console scan.

**Required next artifact**: a focused Web/security plan; do not change CSP ad hoc during Phase 04D unless a concrete launch finding requires returning to PLAN.

## Continuous arXiv Live Enablement

**Priority**: Medium / product decision required

**Problem**: arXiv live transport remains fail-closed with `ARXIV_LIVE_ENABLED=false`. Phase 03 proved only a separately approved bounded OAI gate; Phase 04C staging ran with zero enabled Watches and made no source requests.

**Root cause**: Continuous harvesting needs an explicit operational model for categories, pacing, monitoring, source failure handling and product expectations. Existing evidence does not authorize ongoing requests.

**Fix options**:

- define the initial category/watch population and operator controls;
- retain single-connection and at-least-three-second pacing;
- establish bounded rollout, circuit/recovery metrics and stop conditions;
- run a separately approved live acceptance budget before enabling scheduling;
- document that source availability and completeness remain upstream-dependent.

**Required next artifact**: a dedicated continuous-arXiv plan after the user decides whether launch should keep live ingestion disabled.
