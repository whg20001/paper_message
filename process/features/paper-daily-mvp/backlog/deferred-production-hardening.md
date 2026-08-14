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

## Public Host, DNS and Certificate Rollout

**Priority**: High before public Internet launch

**Problem**: Phase 04 verified only local isolated staging with loopback ports and Caddy internal TLS. No VPS access, production domain, DNS change, public ACME issuance or external reachability test was performed.

**Root cause**: The approved MVP launch gate intentionally excluded real infrastructure credentials and public changes.

**Fix options**:

- select the production host, domain, DNS provider and operator access model;
- define firewall, SSH, Docker daemon and host patching requirements;
- configure public ACME issuance and renewal monitoring without exposing Secret values;
- run a bounded external smoke/a11y/security-header check;
- document rollback, maintenance and certificate-failure procedures.

**Required next artifact**: a public-host rollout plan with exact target identity, access approval and rollback boundaries.

## Production Data-at-rest and Host Storage Encryption

**Priority**: High before storing sensitive or irreplaceable production state

**Problem**: The verified deployment does not claim host-disk, volume, database or backup encryption. Secret files are permission-bounded, but loss or theft of unencrypted host storage remains outside the MVP guarantee.

**Root cause**: Encryption threat modeling and key management were explicitly outside the approved single-server acceptance scope.

**Fix options**:

- define the host/storage threat model and whether full-disk, volume or database-layer encryption is required;
- select key ownership, rotation, recovery and operator access procedures;
- ensure encryption does not weaken unattended restart or backup/restore verification;
- validate recovery in a disposable environment before making protection claims.

**Required next artifact**: a storage-encryption plan coordinated with backup/restore design.

## CI and Automated Release Gates

**Priority**: Medium

**Problem**: The repository has durable local commands but no selected CI provider or automated release workflow enforcing install, lint, types, tests, OpenAPI, accessibility, compliance and pinned security scans.

**Root cause**: CI provider selection and remote credential management were not part of the MVP execution boundary.

**Fix options**:

- select a CI provider and least-privilege repository permissions;
- run guarded test namespaces only and prohibit runtime/live source credentials;
- cache dependencies without replacing immutable scanner/DB inputs;
- publish count/digest summaries without retaining Secrets or raw source payloads;
- keep deployment/push/manual approval separate from validation jobs.

**Required next artifact**: a CI/release-gate plan with provider, Secret, artifact-retention and branch-protection decisions.
