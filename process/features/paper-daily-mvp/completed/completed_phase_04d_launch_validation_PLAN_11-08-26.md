# Phase 04D：供应链加固、上线验证、故障演练与最终门禁

**Date**: 2026-08-11；fresh RESEARCH / architecture lock 2026-08-13

**Complexity**: COMPLEX — Phase 04 final subphase

**Status**: ✅ VERIFIED — implementation, full validation, explicit user approval, exact acceptance cleanup and revised AD-04D-007 causal-closure closeout all passed; archived by UPDATE PROCESS.

**Parent**: `phase_04_production_readiness_PLAN_31-07-26.md`

**Depends on**: Phase 04C `✅ VERIFIED` at `../completed/completed_phase_04c_production_deployment_backup_PLAN_11-08-26.md`; execution commit `96decec`

**Execute anchor**: none — completed historical plan; archived at `process/features/paper-daily-mvp/completed/completed_phase_04d_launch_validation_PLAN_11-08-26.md`

**Report target**: `process/features/paper-daily-mvp/reports/phase-04d-launch-validation_REPORT_11-08-26.md`

**Harness target**: `process/features/paper-daily-mvp/reports/harness/phase-04d/`

## Quick Links

- [Context and Goals](#context-and-goals)
- [Phase Completion Rules](#phase-completion-rules)
- [Execution Brief](#execution-brief)
- [Architecture Decisions](#architecture-decisions-final)
- [Isolation and Stop Gates](#isolation-and-stop-gates)
- [Implementation Checklist](#implementation-checklist)
- [Validation Matrix](#validation-matrix)
- [Verification Evidence](#verification-evidence)
- [Resume and Execution Handoff](#resume-and-execution-handoff)

## Context and Goals

Phase 00–04C product behavior and the independent single-server Production Compose have been implemented, verified, user-accepted and archived. Phase 04D is the final launch gate. It must close the deferred dependency/image Critical/High findings, create durable accessibility/security/failure-rehearsal commands, run a fresh isolated production acceptance environment, prove recovery and idempotent convergence under bounded failures, preserve the existing development runtime, and obtain an explicit user server-readiness decision.

Fresh Phase 04D research established:

- Node audit against the official npm registry reports `0 Critical / 5 High` for the full tree and `0 Critical / 1 High` for production; patched versions exist for `nanoid`, `brace-expansion` and `js-yaml`.
- Python lock audit reports zero known vulnerabilities.
- Current image scanning reports Critical/High findings in API, Web, PostgreSQL and Caddy; Redis is zero.
- Research-only candidate builds proved that Python `3.12.13-alpine3.24` and a Web runtime without npm/Corepack can reach image `0/0` while preserving Python 3.12 and Node 24.
- PostgreSQL findings originate from the official image's `gosu` binary, including deleted historical layers; an ordinary child-layer deletion is insufficient for a strict scanner gate.
- Caddy's current official runtime and Alpine 3.24 package have fixable Go findings. The first authorized EXECUTE built the package-derived image and the pinned scanner/DB reported `0 Critical / 6 High`; the pre-destructive gate stopped correctly before staging.
- The first revised Caddy source attempt compiled the immutable Caddy `v2.11.4` commit with Go 1.26.5 and the three authorized module floors, but the exact official `caddy list-modules --packages` byte comparison failed safely. The rebuilt binary had the same 132 standard module IDs and no plugin, yet direct compilation inside Caddy's main module omitted `github.com/caddyserver/caddy/v2` package attribution because Go exposes the main module under `mod`, while Caddy's package lookup examines dependency entries.
- The authoritative Caddy correction is therefore an upstream-documented wrapper-module build: copy the pinned commit's exact `cmd/caddy/main.go` unchanged into an independent local build module, require Caddy `v2.11.4` as a dependency, apply only the three authorized security floors, and compile that entrypoint without xcaddy or plugins. This preserves the official package-attributed 134-line inventory while retaining immutable source provenance.
- The development Beat can legitimately claim source Watches, poll Crossref/OpenAlex, recover stale scheduling state and materialize Feeds. Those roots can dispatch `source.poll`, `paper.match`, `paper.relate` and `subscription.match`, whose lawful writes extend beyond `daily_feeds`/`feed_items`. Exact equality across every data-plane table is therefore incompatible with an independently running development scheduler, but broad “scheduler-owned drift” is also unsafe. Revised Runtime Option A requires an immutable original baseline plus a task/checkpoint/log/time-window causal certificate for every permitted delta.
- Public accessibility baseline is green, but `/login` and `/register` currently lack the `#main-content` target referenced by the global skip link.

### Goals

1. Preserve PostgreSQL 16, Node 24, Python 3.12, Redis 7.4 and Caddy 2 semantics while making every production image pass a pinned Critical/High-zero gate.
2. Make Node production/full-tree, Python lock, image, accessibility, compliance and failure-rehearsal checks durable root contracts.
3. Validate a fresh independent production stack without Beat, live source traffic, development database/Redis/volumes or public VPS/DNS/certificate changes.
4. Prove fixture-only source fault handling, worker-loss redelivery, Redis/PostgreSQL recovery, repeated migration and application reconnection without duplicate or lost state.
5. Preserve the existing `paper-daily-mvp` runtime and prove any independent scheduler mutation through a closed, task-specific causal graph while keeping runtime identity, control-plane state and integrity invariants strict.
6. Produce a secret-safe report/harness and obtain explicit user approval or rejection of single-server readiness with no backup/restore/RPO/RTO capability.

## Phase Completion Rules

Phase 04D is NOT complete until all five conditions are satisfied:

1. **Integration Test** — production images, Compose, TLS, API/Web/worker/data services and failure exercises work together.
2. **Manual Test** — desktop, 390px and keyboard flows are usable by the user.
3. **Data Verification** — acceptance counts/checkpoints/constraints and current-runtime isolation identities are verified.
4. **Error Handling** — scanner, source, worker, Redis, PostgreSQL, migration and cleanup failures fail closed.
5. **User Confirmation** — the user explicitly approves or rejects single-server readiness.

Status meanings:

- ⏳ PLANNED — not started
- 🔨 CODE DONE — written but not end-to-end verified
- 🧪 TESTING — implementation complete and gates in progress
- ✅ VERIFIED — all gates pass and user confirms
- 🚧 BLOCKED — a launch requirement cannot be met safely

After every execution stage, record:

- [x] integration/manual checks performed;
- [x] acceptance state and current-runtime isolation evidence;
- [x] errors, narrow fixes and deviations recorded;
- [x] explicit approval obtained before destructive stages.

## Execution Brief

### Stage 1 — Supply-chain and durable command foundation

**What happens**: close Node advisories, create minimal API/Web/PostgreSQL/Caddy runtime images, pin scanner and vulnerability DB inputs, and add `test:a11y`, `security:scan`, enhanced `compliance:scan` and guarded failure-rehearsal commands.

**Integration points**: Dockerfiles → Production Compose → preflight → security scanner → report-safe JSON summaries.

**Test**: build and scan each production service individually; verify image versions/config/module inventory, command help/dry-run and unsafe-target refusal.

**Verify**: every production image and production dependency tree reports `Critical=0`, `High=0`; generated reports contain no Secret value/path, email, cookie, token, query or prohibited metadata.

**Done when**: Stage 1 gates pass before any acceptance project or destructive exercise is created. Failure to make PostgreSQL or Caddy reach compatible `0/0` is an immediate `🚧 BLOCKED` result, not a waiver.

### Stage 2 — Fresh isolated production acceptance

**What happens**: create a fresh production project with dedicated database, volumes, ports, Secrets and evidence directory; run migrations and API/Web/Worker/PostgreSQL/Redis/Caddy without Beat.

**Integration points**: independent Compose, staging Caddy TLS, file-backed Secrets, one-shot migration, zero enabled Watches and production browser/API flows.

**Test**: HTTPS smoke, headers, request-ID replacement, body limits, internal/public metrics, production docs isolation, registration/login/feed/subscription/preprint/admin/correction/privacy/source flows and accessibility.

**Verify**: migration `20260801_0007`; zero enabled Watches; `ARXIV_LIVE_ENABLED=false`; no source execution-shaped log lines; no Beat container; only Caddy publishes loopback ports.

**Done when**: fresh stack and seeded fixture state are stable and a pre-failure snapshot has been captured.

### Stage 3 — Isolated failure and recovery rehearsal

**What happens**: execute fixture-only source 429/503/timeout tests, advisory-lock late-ACK worker loss/redelivery, acceptance Redis/PostgreSQL restarts and migration replay.

**Integration points**: `paper_daily_test` + Redis `/3`–`/5` for source fixtures; acceptance PostgreSQL advisory lock + Celery broker/worker for worker loss; acceptance data services for restart recovery.

**Test**: exact source metrics/state transitions, readiness 503→200, worker task received before SIGKILL, same task redelivered after restart and final state converges once.

**Verify**: immutable acceptance fixture identity and checkpoint contracts remain stable; duplicate/constraint scans remain zero; current development runtime is not targeted.

**Done when**: all failure classes recover or fail safely, with no real upstream request and no unexplained mutation.

### Stage 4 — Full regression, compliance and manual launch acceptance

**What happens**: run the complete automated matrix, compare runtime invariants, present desktop/mobile/keyboard evidence and obtain the final user decision.

**Integration points**: Phase 00–04C regressions, production staging, a11y, dependency/image security, compliance and operational disclosures.

**Test**: all root gates plus complete Playwright Chromium coverage and manual launch checklist.

**Verify**: acceptance strict counts/constraints and exact cleanup remain passed; development runtime identity and strict control-plane digests are unchanged; every data-plane delta from the immutable original baseline is either enclosed by the registered scheduler task graph or blocks closeout; no backup/restore/RPO/RTO claim exists.

**Done when**: all previously completed Critical/High, accessibility, fault, cleanup and user-decision gates remain valid, the revised read-only Runtime Option A causal-closure gate reports zero unclassified mutations, and the phase is ready for UPDATE PROCESS rather than self-archiving. The final closeout execution does not repeat acceptance, failure injection, full regression or user approval unless the read-only gate discovers repository/runtime identity drift.

### Expected Outcome

- Current major versions and product contracts remain compatible.
- All production dependencies/images satisfy the pinned zero-Critical/High gate.
- Fresh staging works without Beat or live source traffic.
- Worker and dependency failures recover with idempotent convergence.
- Existing development runtime remains isolated and operational.
- User receives an evidence-based single-server readiness decision with the no-backup boundary explicit.

## Phased Execution Workflow

This plan is a single Phase 04D execute anchor, but EXECUTE must use the following internal stop gates:

1. **Pre-stage readback** — read this plan, Phase 04C report/harness, `process/context/all-context.md` and `process/context/tests/all-tests.md`.
2. **Implementation** — implement only the selected stage and approved narrow findings.
3. **Verification** — run the stage-specific tests and write safe temporary summaries.
4. **Checkpoint** — report `What's Functional Now`, `What Was Tested`, `What You Can Test`, `Ready For`.
5. **Stop on architecture drift** — if a main-version upgrade, schema/API/auth change, external service, vulnerability waiver, scanner ignore or real source call becomes necessary, stop and return to PLAN.

The initial explicit `ENTER EXECUTE MODE` authorizes all four stages as written. It does not authorize bypassing Stage 1's pre-destructive stop gate or widening scope.

## Scope

### In Scope

- Node lockfile overrides/upgrades needed to close the five High advisories.
- `@axe-core/playwright` and a dedicated production-aware accessibility suite.
- Minimal runtime images for API/Web/PostgreSQL/Caddy while preserving major versions.
- Reproducible Caddy 2.11.4 source build with an immutable source archive, pinned Go toolchain, exact patched module versions and a locked standard-module inventory.
- Pinned Trivy scanner and pinned immutable vulnerability DB artifact inputs.
- Enhanced count-only compliance across development/acceptance DB, API/UI, logs, Redis/Celery and evidence.
- Fresh production staging without scheduler profile.
- Fixture-only source 429/503/timeout verification.
- Acceptance-only worker kill/redelivery, PostgreSQL/Redis restart and repeated migration.
- Full automated/manual launch validation and final evidence.

### Out of Scope

- PostgreSQL 18, Node 26, Python 3.14 or Redis 8 migration.
- VEX, `.trivyignore`, severity downgrades, unfixed/ignore policies or risk acceptance as substitutes for `0/0`.
- Product API/schema/auth redesign or new test-only production endpoint/task.
- Third-party Caddy plugins, custom Caddy modules, Caddy feature additions or a Caddy version upgrade beyond `2.11.4`.
- Go dependency upgrades beyond the three authorized security floors and their unavoidable Minimal Version Selection consequences; any additional scanner finding returns to PLAN.
- Real Crossref/OpenAlex/arXiv requests or continuous arXiv live operation.
- VPS access, DNS changes or public certificate issuance.
- Backup, restore, retention, encryption, disaster recovery, RPO or RTO.
- Host-wide disk pressure, Docker daemon fault injection or `docker system prune`.

## Architecture Decisions (Final)

### AD-04D-001 — Preserve runtime major versions and require actual `0/0`

Production dependencies and every final production image must scan with zero Critical and zero High findings under the pinned scanner/DB inputs. No ignore file, VEX or reachability waiver is permitted in this phase.

### AD-04D-002 — Minimal API runtime

`apps/api/Dockerfile` uses the recorded Python `3.12.13-alpine3.24` multi-architecture digest. It preserves UID/GID `10001`, Python 3.12, locked application dependencies, direct `.venv/bin/alembic` availability and the existing production command. Build tests must prove psycopg, uvicorn, Celery and Alembic imports plus migration/application startup.

### AD-04D-003 — Minimal Web runtime without package managers

The Web builder remains Node 24 with pinned Corepack/pnpm. The final production stage contains Node and Next standalone output only; npm, npx, Corepack, pnpm and Yarn must be absent. The final image remains UID/GID `10001`, read-only-root compatible and reports Node 24.18.1.

### AD-04D-004 — Flattened PostgreSQL 16 runtime

Add `infra/postgres/Dockerfile` with:

1. a pinned official PostgreSQL 16 Alpine source stage;
2. installation of Alpine `su-exec` and replacement of `gosu` while preserving the official entrypoint contract;
3. a BuildKit `FROM scratch` final stage that copies the prepared root filesystem, preventing deleted vulnerable `gosu` bytes from surviving in historical layers;
4. explicit restoration of official image metadata required by Compose: `PGDATA`, `ENTRYPOINT ["docker-entrypoint.sh"]`, `CMD ["postgres"]`, `STOPSIGNAL SIGINT`, port and volume declarations.

The image must report PostgreSQL 16.x, run `gosu postgres` through the replacement tool, initialize a fresh database, restart against its volume, pass `pg_isready`, retain file-backed password behavior and reach scanner `0/0`.

### AD-04D-005 — Reproducible Caddy 2.11.4 wrapper-module source build

Replace the failed Alpine-package and direct-main-module candidates in `infra/caddy/Dockerfile` with the upstream-documented wrapper-module source-build pattern using these immutable inputs:

```text
Caddy tag/module version: v2.11.4
Caddy commit: e2eee6a7fce366321294c9c2a79f3146891dcbdf
Caddy codeload archive SHA-256: a593bd7077c76102ca76d19287a5e247d4e359dd67eddbc933f865afd3c131eb
Pinned cmd/caddy/main.go SHA-256: ac320c3ac47ad8abed7a0d2595639d78f9ff55cf1dba8494a66cd8851c5d076e
Pinned modules/standard/imports.go SHA-256: 207228f0ff1537602d5e1ba12e91d48928c2e91d808df0c418267c10137602d1
Caddy module checksum: h1:XKxkMTgNSizEvKG6QHue6cAsFOteU2qA61w2tKkCWi0=
Caddy go.mod checksum: h1:zXCl032uTaF5/TpgU38axqFD41jqzxomTDNqK7BzMeI=
Go builder: golang:1.26.5-alpine3.24@sha256:0178a641fbb4858c5f1b48e34bdaabe0350a330a1b1149aabd498d0699ff5fb2
Runtime base: alpine:3.24@sha256:28bd5fe8b56d1bd048e5babf5b10710ebe0bae67db86916198a6eec434943f8b
Patched module floors:
  golang.org/x/net v0.56.0
  golang.org/x/text v0.39.0
  google.golang.org/grpc v1.82.1
```

Why the wrapper module is required:

- Direct `go build ./cmd/caddy` inside the Caddy source module records `github.com/caddyserver/caddy/v2` as the main `mod` entry.
- `caddy list-modules --packages` resolves package ownership only from `build-info` dependency entries, so the direct build omits the Caddy package column even though all 132 standard module IDs are present.
- The unchanged upstream `cmd/caddy/main.go` explicitly documents copying that entrypoint into a new module and building it there. In that form, Caddy `v2.11.4` is a pinned dependency, restoring official package attribution without xcaddy, source modification or plugin selection.

Build contract:

1. retrieve the immutable commit archive with Dockerfile `ADD --checksum`; no mutable Git branch/tag clone;
2. verify the archive commit root has `go.mod`, `go.sum`, `cmd/caddy/main.go` and `modules/standard/imports.go`, then verify the two source-file SHA-256 values above;
3. create an isolated build directory such as `/build/caddy`, copy `cmd/caddy/main.go` there byte-for-byte, and initialize a local main module named exactly `paper-daily.local/caddy-build`; the module contains only this upstream entrypoint plus generated `go.mod`/`go.sum`;
4. use only `GOPROXY=https://proxy.golang.org` and `GOSUMDB=sum.golang.org`; no `direct` fallback, private proxy, vendor tree, local `replace`, workspace or copied Caddy source import;
5. require `github.com/caddyserver/caddy/v2@v2.11.4` through the public module proxy and checksum database, require `go.sum` to contain the exact Caddy module and `go.mod` checksum lines above, then apply exactly the three patched module floors; run `go mod tidy` and `go mod verify`;
6. fail if `go.mod` or `go list -m all` contains any `replace`, `exclude`, Caddy version other than `v2.11.4`, or a resolved version other than the exact three authorized floors; transitive Minimal Version Selection changes caused by those floors are permitted but no fourth direct `go get` choice is authorized;
7. from the wrapper-module root, build package `.` exactly with `CGO_ENABLED=0`, `go build -trimpath -buildvcs=false -ldflags "-s -w -X github.com/caddyserver/caddy/v2.CustomVersion=v2.11.4" -o /out/caddy .`; do not build the copied file as `command-line-arguments`, build `./cmd/caddy` in the upstream module, use xcaddy, edit imports or add plugins;
8. require `caddy build-info` to report main path/module `paper-daily.local/caddy-build`, Go `1.26.5`, dependency `github.com/caddyserver/caddy/v2 v2.11.4`, and the exact patched `x/net`, `x/text` and gRPC versions;
9. require the sorted `caddy list-modules --packages` output to match `infra/caddy/modules-v2.11.4.txt` byte-for-byte, contain exactly 134 lines, report `Standard modules: 132`, and contain no `Non-standard modules` or `Unknown modules` section;
10. copy the static binary into a scratch final image with only the current CA bundle, minimal `/etc/passwd`/`group`, `/data`, `/config` and `/srv` paths, then add OCI labels for Caddy version, source repository, source revision, license and the Paper Daily patched-build purpose.

`infra/caddy/modules-v2.11.4.txt` remains the locked sorted output of `caddy list-modules --packages` from `caddy:2-alpine@sha256:5f5c8640aae01df9654968d946d8f1a56c497f1dd5c5cda4cf95ab7c14d58648`. It has 134 lines and SHA-256 `a1c284daaf8de92b91c54b8fbe2f7fc4c2ce5ed810d1405b28cc6bf27a5db722`. Exact byte equality remains mandatory; name-only/subset normalization is diagnostic evidence only and cannot pass the gate.

The final image must:

- report simple version exactly `v2.11.4` and the required wrapper/dependency/Go/module facts in `caddy build-info`;
- contain no shell, package manager, Go toolchain, source tree, VCS metadata or additional Caddy plugins;
- validate both tracked Caddyfiles, generate staging internal TLS, write to `/data` and `/config`, bind 80/443 with the existing capability and preserve HTTP/3 exposure;
- scan `0 Critical / 0 High` with the already pinned Trivy scanner/DB.

If wrapper compilation, module/checksum resolution, unchanged-entrypoint verification, exact module-inventory comparison, runtime compatibility or scanner `0/0` fails, stop as BLOCKED. No further Go dependency update, Caddy version change, replacement module, generated import list or inventory normalization is authorized without another PLAN revision.

### AD-04D-006 — Scanner reproducibility is a two-input contract

`scripts/security-scan.sh` requires:

- immutable Trivy image digest/version;
- immutable vulnerability DB OCI reference plus manifest digest, downloaded into a script-managed cache outside the repository;
- recorded `UpdatedAt`, `NextUpdate`, schema version, scanner digest and DB digest in safe summary output;
- no dependency on a pre-existing `/tmp` cache;
- fail-closed behavior on download, digest, parse, stale-policy or scan failure.

The DB artifact may be newer than the plan date, but its exact digest must be committed as configuration and used for all release evidence. Updating it requires lock update plus full re-scan, not an implicit mutable refresh.

### AD-04D-007 — Runtime Option A: immutable baseline plus causally closed scheduler observation

Runtime Option A does not freeze an independently scheduled development data plane and does not grant a generic “scheduler-owned” waiver. It proves non-interference with four evidence layers.

#### 1. Immutable baseline and no-rebaseline rule

- `B0` is the original Stage 0 / pre-approval current-runtime baseline already recorded in the Phase 04D report and harness. Its identities and counts remain the comparison anchor and must never be overwritten with later values.
- `H = B0 → O0` is the accumulated historical delta at closeout entry. The known `papers 614 → 615` and `paper_source_records 640 → 641` change remains visible inside `H`; if additional runtime scheduler activity occurs before the resumed gate, those additional deltas are appended to `H`, not absorbed into a new baseline.
- `O0` is a new read-only observation-start snapshot used only to detect later `O0 → O1` mutations at row-digest granularity. It is explicitly not a replacement baseline.
- Historical `B0 → O0` proof may claim only the granularity actually retained by the original count-only contract. It must not claim retroactive row equality. The resumed gate strengthens proof prospectively with per-row digests between `O0` and `O1`.
- No execution may delete a runtime row, edit a checkpoint, pause/disable a Watch, stop Beat/Worker, change a poll interval or otherwise manufacture equality.

#### 2. Strict invariants that never enter the drift allowance

The following remain exact from `B0` through `O1` unless the original evidence was count-only, in which case `B0 → O0` remains count-exact and `O0 → O1` becomes digest-exact:

- **Runtime identity**: Compose project/config labels; the same seven service names, container IDs and image IDs; network identity; volume names/creation timestamps/labels; database names; Redis `/0` broker, `/1` result and `/2` application assignments; published ports; no restart/recreate count increase.
- **Migration and control plane**: migration head; Users and sessions; Journals/ISSNs; Subscriptions, filters, taxonomy filters, journal links and Watch links; CorrectionRequests; AdminCommands; source Watch identity/configuration fields (`id`, platform, type, condition identity digest, Journal binding and poll interval); enabled Watch ID set; zero active arXiv Watches; zero manual pauses.
- **Administrative safety state**: no new user/admin audit event, RecoveryRequest or unresolved SourceRunFailure. Scheduler recovery audit rows are not automatically accepted: with the recorded baseline of zero active recoveries they are a stop condition unless a separately existing recovery at `B0` is proven, which this phase does not currently have.
- **Global integrity**: existing uniqueness, foreign-key and domain checks for Paper/source identity, identifiers, revisions, relations, versioned Matches, subscription/date Feeds, Feed Paper/rank, Watch identity, AdminCommand idempotency and active RecoveryRequest remain zero-violation.

Snapshots are taken with read-only repeatable-read PostgreSQL transactions and record database UTC time, WAL LSN, table counts and canonical row-set/per-row SHA-256 digests. Raw rows, bibliographic payloads, condition keys, emails and Secrets are never retained; a `0700` temporary workspace may stream canonical rows into hashes and retains only safe internal IDs, timestamps, counts and digests.

#### 3. Only the registered scheduler causal graph may explain data-plane drift

The allowed roots are exactly the scheduler registrations already validated from `app.tasks.celery_app`:

```text
source.dispatch_due         every 60s
feed.materialize_due        every 900s
source.recover_stale        every 300s
```

The only allowed descendants are:

```text
source.dispatch_due
  -> source.poll
       -> paper.match
       -> paper.relate
       -> subscription.match
feed.materialize_due
  -> subscription.match
source.recover_stale
  -> no dispatched task
```

`feed.materialize`, manual `source.poll`, preview-triggered polls, admin tasks, unknown task names and any arXiv poll are outside the closeout allowance. `ARXIV_LIVE_ENABLED=false` and the active arXiv Watch count must remain zero. The gate may observe independently initiated Crossref/OpenAlex network work from the existing development Beat; it must not dispatch or provoke that work itself.

A mutation is causally closed only when all of the following are present:

1. an allowlisted root task ID with safe received/start/terminal timestamps inside the historical or live observation interval;
2. an allowlisted descendant task ID/name where applicable, plus the propagated structured `correlation_id` linking it to the root;
3. safe task result fields identifying Watch, Paper, Subscription or Feed internal IDs and terminal status; retries remain attached to the same logical task and all attempts are counted;
4. matching SourceWatch claim/schedule state and SourceCheckpoint attempt/success/error timestamps for the exact Watch when the root is source ingestion/recovery;
5. changed row internal IDs and timestamps/digests scoped to that task’s exact platform, Watch, Paper, Subscription or Feed identities; and
6. complete descendant closure: every dispatched task reaches a terminal state or the gate remains open/blocked.

Timestamp proximity alone, a matching count alone or a generic Beat log line is insufficient. Missing/rotated logs, absent task IDs, absent correlation, processed-count mismatch or an opaque broker message blocks attribution.

Task-specific mutation boundaries are:

- `source.dispatch_due`: scheduler fields on the exact claimed SourceWatch; a normal closeout has no RecoveryRequest/audit mutation because the baseline has no active recovery.
- `source.recover_stale`: only pause/schedule recovery fields on SourceWatch, `SourceCheckpoint.last_recovered_at`, and a pre-existing RecoveryRequest reset. Any recovery mutation in the current zero-recovery baseline blocks closeout.
- Crossref/OpenAlex `source.poll`: exact Watch/Checkpoint scheduler fields; source-scoped `papers`, `paper_source_records`, `paper_identifiers`, `paper_authors`, `paper_keywords`; OpenAlex-only `journal_source_identifiers`, `taxonomy_nodes` and `paper_topics`; source item `task_failures`; and identity-merge effects only when the same poll proves the DOI/source collision, including `paper_id_aliases` plus redirected source evidence, Matches, FeedItems and PaperRelations. `paper_versions` remain strict because arXiv polling is forbidden.
- correlated `paper.match`: `subscription_matches` only for the exact Paper ID and eligible subscriptions.
- correlated `paper.relate`: `paper_relations` only where the exact Paper ID is the preprint source or journal-article target used by the task.
- correlated `subscription.match`: `subscription_matches`, the current-date `daily_feeds` row and `feed_items` only for the exact Subscription ID returned by the task.
- `feed.materialize_due`: only the Feed rows it creates/marks due and the correlated `subscription.match` descendants above.

The table list is a maximum envelope, not permission by presence. A changed row outside the exact task arguments/result, platform, timestamp interval or descendant correlation is unclassified and blocks closeout.

#### 4. Observation-window closure

1. Capture `O0` plus a log cursor and sanitized Celery active/reserved/scheduled, broker-queue and unacked task inventory. Tasks already active or queued at `O0` are carry-in roots and must be closed.
2. Observe without sending tasks, requests or signals. Build one certificate per root and recursively add every correlated descendant.
3. Propose candidate `O1` only when all carry-in and observed closure tasks are terminal and no matching task remains active, reserved, scheduled, queued or unacked.
4. Take `O1` in a second read-only repeatable-read transaction, then immediately re-check logs/task/broker state. If a task with dispatch/receive time at or before `O1` is discovered, extend the window and take a later candidate `O1`; a task first dispatched after the accepted `O1` lies outside the completed proof interval.
5. Bound the closure attempt to 20 minutes. A retry scheduled beyond the bound, persistent task churn, an opaque queue state or inability to establish a consistent boundary returns `🚧 BLOCKED`; it does not authorize stopping Beat/Worker.

The final retained `runtime-invariants.json` records `B0`, `H`, `O0`, `O1`, strict invariant results, registered roots, sanitized task certificates, changed internal row IDs/digests, processed counts, checkpoint evidence, descendant closure, `unclassified_mutations` and `open_tasks_at_close`. Passing requires both final arrays to be empty.

No current service is stopped, restarted, killed, migrated, reconfigured or cleaned by this protocol.

### AD-04D-008 — Staging never runs Beat

The acceptance project starts API, Web, Worker, PostgreSQL, Redis, migrate and Caddy only. Production preflight verifies Beat exists behind the `scheduler` profile and the schedule registrations remain correct, but no Beat container may run during staging/failure exercises.

### AD-04D-009 — Worker loss uses an existing task and acceptance advisory lock

The worker rehearsal uses `subscription.match`, not a new production task:

1. seed an enabled fixture subscription and stable fixture records inside the acceptance database;
2. calculate its PostgreSQL advisory key using the same `hashtextextended(subscription_id, 0)` expression as the application and hold the transaction advisory lock from a dedicated acceptance connection;
3. dispatch exactly one `subscription.match` task with an opaque fixed task ID;
4. wait until the acceptance worker logs the task as received and remains blocked before commit;
5. send `SIGKILL` only to the acceptance worker container;
6. release the database lock, allow Compose to restart the worker, and require the same task ID to be received again because `acks_late` and `reject_on_worker_lost` are true;
7. verify final Match/Feed rows converge to the precomputed expected unique state and no duplicate task-domain result exists.

The rehearsal must time out safely, restore the worker, release the lock in a trap and never target `paper-daily-mvp`.

### AD-04D-010 — Source failure remains fixture-only

Crossref/OpenAlex/arXiv 429/503/timeout behavior is verified through MockTransport integration tests using only `paper_daily_test` and Redis `/3`–`/5`. No acceptance Watch is enabled and no external base URL is contacted.

## High-level Data Flow

```text
Pinned dependency/image inputs
        ↓
Build minimal API/Web/PostgreSQL/Caddy + existing Redis
        ↓
Pinned Trivy scanner + pinned DB digest
        ↓
Critical/High all zero?
  no → BLOCKED, no staging
  yes
        ↓
Create paper_daily_phase04d_acceptance
        ↓
Migrate → API/Web/Worker/Postgres/Redis/Caddy; Beat omitted
        ↓
Seed approved public-metadata fixtures and snapshot acceptance state
        ↓
HTTPS/E2E/a11y/compliance smoke
        ↓
Fixture source faults + worker kill/redelivery + DB/cache restarts
        ↓
Acceptance strict state/constraint comparison
        ↓
Full regression + user server-readiness decision
        ↓
Exact acceptance cleanup
        ↓
Current runtime immutable-baseline comparison + causally closed scheduler observation
        ↓
UPDATE PROCESS eligibility
```

## Security Posture

- Secret values remain only in fixed `/run/secrets/*` files; scans and harness emit names/counts/digests only.
- The image scanner fails closed and permits no ignore surface.
- Package/source downloads are pinned by version, commit, digest or checksum; Go module integrity uses the public checksum database with no direct fallback.
- The Caddy rebuild preserves the standard module inventory exactly and introduces no plugin supply chain.
- Source fault fixtures never include real credentials, contact identities, URLs or upstream bodies.
- Fault scripts allow only exact acceptance project/database/port/volume labels and deny current runtime names.
- Evidence excludes fixture email/password/cookies/CSRF, complete URLs/query strings, raw bibliographic records and source condition keys.
- Application data remains public bibliographic metadata only; abstracts, full text, PDF, raw XML and query text do not cross existing seams.

## Touchpoints

### Expected source/config changes

```text
package.json
pnpm-lock.yaml
pnpm-workspace.yaml
apps/api/Dockerfile
apps/web/Dockerfile
apps/web/package.json
apps/web/src/app/(auth)/login/page.tsx
apps/web/src/app/(auth)/register/page.tsx
apps/web/tests/e2e/phase04d-accessibility.spec.ts
apps/web/tests/e2e/phase04d-production.spec.ts
apps/api/tests/unit/test_phase04d.py
apps/api/tests/integration/test_phase04d_integration.py
infra/docker-compose.prod.yml
infra/postgres/Dockerfile
infra/caddy/Dockerfile
infra/caddy/modules-v2.11.4.txt
scripts/production-preflight.sh
scripts/smoke-production.sh
scripts/security-scan.sh
scripts/compliance-scan.sh
scripts/failure-injection.sh
docs/deployment.md
docs/operations.md
docs/incident-response.md
docs/launch-checklist.md
```

`uv.lock`, schema migrations, public API files and product services are not expected to change. Product code beyond the two skip-link target fixes requires an explicit narrow-finding classification before editing.

## Public Contracts

Required durable root commands:

```text
pnpm test:a11y
pnpm security:scan
pnpm compliance:scan
pnpm production:config:check
pnpm production:smoke
pnpm production:failure-injection
```

Required operational interfaces:

```text
./scripts/production-preflight.sh --env-file <path> --project paper_daily_phase04d_acceptance --mode staging
./scripts/smoke-production.sh --env-file <path> --project paper_daily_phase04d_acceptance
./scripts/smoke-production.sh --cleanup --env-file <path> --project paper_daily_phase04d_acceptance
./scripts/failure-injection.sh --env-file <path> --project paper_daily_phase04d_acceptance
./scripts/failure-injection.sh --dry-run --env-file <path> --project paper_daily_phase04d_acceptance
./scripts/security-scan.sh [--help|--dependencies|--images|--all]
```

Canonical acceptance identity:

```text
project=paper_daily_phase04d_acceptance
database=paper_daily_phase04d_staging
http=127.0.0.1:18086
https=127.0.0.1:18444
secrets=/tmp/paper-daily-phase04d-acceptance-secrets
evidence=/tmp/paper-daily-phase04d-acceptance-evidence
```

No product REST/OpenAPI contract changes are planned.

### Closeout-only resumption touchpoints

After this PLAN revision is approved, the only writable repository targets are:

```text
process/features/paper-daily-mvp/reports/phase-04d-launch-validation_REPORT_11-08-26.md
process/features/paper-daily-mvp/reports/harness/phase-04d/runtime-invariants.json
process/features/paper-daily-mvp/reports/harness/phase-04d/verification.json
process/features/paper-daily-mvp/reports/harness/phase-04d/review-decision.json
process/features/paper-daily-mvp/reports/harness/phase-04d/risk-gate.json
process/features/paper-daily-mvp/reports/harness/phase-04d/adversarial-validation.json
```

Other harness JSON may change only if the closeout result makes an existing top-level status field false; app/infra/script/test/product files are outside the resumed scope.

## Isolation and Stop Gates

### Pre-destructive Stage 1 gate

Before creating the acceptance project, require all of:

- Node production/full audits `Critical=0`, `High=0`;
- Python lock vulnerabilities `0`;
- API/Web/PostgreSQL/Redis/Caddy final image scan `Critical=0`, `High=0`;
- image version and runtime compatibility checks pass;
- scanner/DB digest and metadata captured;
- script help/dry-run/unsafe-target tests pass;
- current runtime baseline captured count-only.

If any item fails, stop. Do not create acceptance volumes or run kill/restart exercises.

### Destructive command denylist

Every destructive script rejects:

```text
paper-daily-mvp
paper_daily
paper_daily_test
default
ports 8000, 8080, 15432, 16379
volumes paper-daily-mvp_postgres-data and paper-daily-mvp_redis-data
any project/container/volume without exact com.docker.compose.project=paper_daily_phase04d_acceptance
```

No glob-based cleanup and no `docker system prune` are permitted.

### Global stop conditions

Stop and report `🚧 BLOCKED` if:

- compatible PostgreSQL/Caddy `0/0` cannot be produced from pinned inputs;
- scanner DB cannot be pinned and verified;
- a Phase 04D action would initiate real upstream traffic or mutate current runtime DB/Redis `/0`–`/2`;
- an exact current-runtime identity or strict control-plane digest changes;
- a runtime delta lacks an allowlisted root task ID, descendant correlation, exact row scope, checkpoint evidence or bounded observation-window closure;
- any arXiv poll, manual/preview task dispatch, opaque broker message, unresolved carry-in task or unclassified mutation is observed;
- the immutable `B0` baseline cannot be recovered from retained evidence without substitution;
- worker lock cannot be safely released in all exit paths;
- recovery loses checkpoint/data or creates duplicates;
- a product API/schema/auth/deployment-major-version change becomes necessary;
- user rejects the no-backup single-server readiness boundary.

## Implementation Checklist

Execution truth as of the 2026-08-14 PLAN revision: items 1–38 and 40–44 are complete. Original item 39 correctly stopped on feed-only contract drift and is superseded by the closeout-only Stage 5 below.

### Stage 0 — Entry snapshot and plan enforcement — ✅ complete

1. [x] Read this plan, Phase 04C archive/report/harness, `process/context/all-context.md` and `process/context/tests/all-tests.md`; record HEAD and selected plan path.
2. [x] Capture the immutable count-only current-runtime `B0` for identity, core/data state, migration, health, volumes, networks and ports.
3. [x] Assert canonical acceptance project/database/ports/temp directories do not exist before creation.
4. [x] Create a `0700` temporary execution workspace outside the repository and exact-resource cleanup/lock traps.

### Stage 1 — Dependency and image zero gate — ✅ complete

5. [x] Close Node full/production advisories with exact lock/override changes.
6. [x] Add pinned `@axe-core/playwright` and root `test:a11y`.
7. [x] Produce the compatible pinned Python 3.12 API runtime.
8. [x] Produce the Node 24 Web runtime without npm/npx/Corepack/pnpm/Yarn.
9. [x] Produce the flattened PostgreSQL 16 runtime with the preserved entrypoint contract.
10. [x] Produce the AD-04D-005 unchanged-entrypoint wrapper-module Caddy build with exact 134-line inventory.
11. [x] Wire the PostgreSQL/Caddy production build targets without changing only-Caddy publication.
12. [x] Complete production preflight contracts, including scheduler registration and profile omission.
13. [x] Complete pinned scanner/DB dependency and image scanning.
14. [x] Complete strict current/acceptance compliance scanning.
15. [x] Complete Phase 04D unit/static contract tests.
16. [x] Pass the clean compatibility/security gate: all dependencies and five final images at `0 Critical / 0 High`.

### Stage 2 — Accessibility and fresh staging smoke — ✅ complete

17. [x] Repair login/register skip-link targets and automate focus assertions.
18. [x] Add the production-aware accessibility suite.
19. [x] Add keyboard/focus/no-trap assertions.
20. [x] Generalize exact-identity smoke/cleanup with disposable file Secrets and no Beat.
21. [x] Seed deterministic public-metadata-only acceptance fixtures with zero enabled Watches.
22. [x] Start fresh acceptance without scheduler and replay migration `20260801_0007`.
23. [x] Verify six long-running services, zero Beat and zero source execution.
24. [x] Verify TLS, headers, request-ID, Cookie, metrics/docs and 65536-byte body contracts.
25. [x] Pass production Playwright and accessibility/keyboard smoke; retain approved screenshots only.
26. [x] Capture strict acceptance pre-failure state.

### Stage 3 — Failure and recovery exercises — ✅ complete

27. [x] Pass fixture-only Crossref/OpenAlex/arXiv 429/503/timeout coverage in guarded test namespaces.
28. [x] Complete exact-project guarded failure-injection tooling.
29. [x] Prove `subscription.match` SIGKILL/same-task redelivery/idempotent convergence.
30. [x] Prove Redis readiness `503 → 200` and recovery.
31. [x] Prove PostgreSQL readiness `503 → 200` and recovery.
32. [x] Replay migration with unchanged head/constraints/counts.
33. [x] Pass focused admin/correction/manual-pause/body-safety regressions.
34. [x] Prove acceptance pre/post failure state convergence and zero duplicates.

### Stage 4 — Full gates, cleanup and user decision — ✅ complete except superseded item 39

35. [x] Pass frozen install, lint/typecheck, Web/API tests, guarded integration, OpenAPI and production build.
36. [x] Pass full Chromium, production E2E and accessibility gates.
37. [x] Pass dependency/image security and current/acceptance compliance gates.
38. [x] Pass retained evidence and runtime log Secret/prohibited-marker scans.
39. [x] Run the original Runtime Option A checkpoints: pre-approval passed; post-cleanup correctly blocked on independently scheduled Crossref data outside the feed-only class. Do not reinterpret this as a pass; Stage 5 supersedes the incomplete contract.
40. [x] Validate deployment/operations/incident/launch documentation and the no-backup boundary.
41. [x] Obtain explicit user `APPROVE` of single-server readiness and the no backup/restore/retention/encryption/disaster-recovery/RPO/RTO boundary.
42. [x] Write the truthful blocked Phase 04D report and harness.
43. [x] Destroy only the canonical acceptance project and exact temporary resources.
44. [x] Prove acceptance resources/ports/temp paths are absent and the seven-service current runtime remains operational.

### Stage 5 — Revised read-only Runtime Option A closeout — ✅ complete

45. [x] Re-read the revision/report/harness; confirm exact plan, HEAD/worktree, acceptance absence and the same seven current service/container/image identities.
46. [x] Recover immutable `B0` from retained evidence with source digests and no substitution; use an external `0700` observation workspace.
47. [x] Capture `O0` at `2026-08-14T04:38:47.219873Z` with DB UTC/WAL boundary, all-table count/digests, strict identity/control-plane state and empty carry-in task inventory.
48. [x] Build `H = B0 → O0` without rebaseline. Exact Celery parent/children metadata, checkpoints and internal row timestamps close Papers `+1`, source records `+1`, DailyFeeds `+1` and FeedItems `+20`.
49. [x] Observe `O0 → O1` for `167.536` seconds without sending tasks/requests/signals; three allowlisted no-op scheduler roots completed.
50. [x] Compare 33 public-table count/digests and strict identity/control plane; changed tables, integrity violations, active arXiv/manual pause/recovery, `unclassified_mutations` and `open_tasks_at_close` are all zero/empty.
51. [x] Update only the Phase 04D report and approved harness JSON; preserve user approval/cleanup evidence and make no implementation, acceptance, commit or push action.
52. [x] Gate passed; close at `🧪 TESTING — ready for UPDATE PROCESS`, then promote to `✅ VERIFIED` and archive in this UPDATE PROCESS.

## Validation Matrix

| Surface | Required proof |
|---|---|
| Static/contracts | lint, format, typecheck, OpenAPI drift, production builds |
| Unit/integration | all Web/API suites; integration only `paper_daily_test` + Redis `/3`–`/5` |
| Dependencies | official npm registry full/prod zero; Python lock zero |
| Images | pinned scanner + pinned DB; API/Web/PostgreSQL/Redis/Caddy zero Critical/High |
| Image compatibility | Python/Node/PostgreSQL/Caddy major versions; imports/modules/entrypoints/health/storage/restart |
| Browser | full Chromium plus production TLS flows, 390px and expired-session/admin/correction/feed/preprint |
| Accessibility | Axe serious/critical zero; skip link, focus visibility and keyboard-only paths |
| Compliance | DB/API/UI/log/Redis/Celery/evidence count-only scans zero real findings |
| Source failure | fixture-only Crossref/OpenAlex/arXiv 429/503/timeout isolation and metrics |
| Worker loss | existing late-ACK task killed while advisory-lock blocked; same task redelivered and converges once |
| Redis/PostgreSQL | readiness 503→200, process recovery and no acceptance state drift |
| Migration | repeated `upgrade head`, head `20260801_0007`, no duplicate/schema drift |
| TLS/security | redirect, HSTS/CSP/Cookie/request-ID/body cap/docs/metrics/internal-port contracts |
| Runtime | immutable `B0`; exact identity/control plane; task/checkpoint/log/window certificates for every Crossref/OpenAlex/Feed data-plane delta; zero unclassified/open closure tasks |
| Deployment disclosure | no backup/restore/RPO/RTO claim; user accepts or rejects boundary |
| User | desktop/mobile/keyboard/admin/correction/launch package explicitly decided |

## Test Procedure

The full command matrix below is completed historical evidence and is not rerun by Stage 5. The resumed execution runs only the read-only AD-04D-007 observation and report/harness update defined in checklist items 45–52.

```bash
source "$HOME/.nvm/nvm.sh"
nvm use
pnpm install --frozen-lockfile
pnpm lint
pnpm typecheck
pnpm test
pnpm api:test
pnpm api:test:integration
pnpm openapi:check
pnpm build
pnpm test:e2e
pnpm test:a11y
pnpm security:scan
pnpm compliance:scan
pnpm production:config:check
pnpm production:smoke
pnpm production:failure-injection
```

Canonical direct script form:

```bash
./scripts/production-preflight.sh \
  --env-file .env.phase04d-staging \
  --project paper_daily_phase04d_acceptance \
  --mode staging

./scripts/smoke-production.sh \
  --env-file .env.phase04d-staging \
  --project paper_daily_phase04d_acceptance

./scripts/failure-injection.sh \
  --env-file .env.phase04d-staging \
  --project paper_daily_phase04d_acceptance
```

### Verification queries

Acceptance pre/post counts must include:

```text
users, subscriptions, papers, paper_source_records, paper_versions,
paper_relations, subscription_matches, daily_feeds, feed_items,
source_watches, source_checkpoints, audit_logs, correction_requests,
source_run_failures, recovery_requests, admin_commands
```

Also require zero duplicate/invalid rows for:

```text
Paper/source identities, Revisions, relations, versioned Matches,
subscription/date Feeds, Feed Paper/rank, Watch identity,
AdminCommand actor/idempotency key, active RecoveryRequest,
manual pause resume_at, migration head multiplicity
```

Current-runtime Runtime Option A compares:

```text
immutable anchor:
  B0 identities and original count snapshot; never overwritten
historical interval H:
  every accumulated B0 -> O0 count delta remains explicit and task-attributed
strict identity/control plane:
  project/config, service/container/image IDs, restart counts,
  volumes/timestamps/labels, networks, DB names, Redis assignments, ports,
  migration, user/subscription/admin/configuration digests,
  Watch identity/config and enabled-ID set
causal scheduler data plane:
  O0 -> O1 per-row digests plus root/descendant task IDs,
  correlation IDs, safe results, Watch checkpoints and bounded timestamps
final integrity:
  zero duplicate/domain violations, zero active arXiv/manual pause/recovery,
  zero unclassified mutations and zero closure tasks open at O1
```

The original retained `B0` count evidence remains authoritative for the historical contract. `O0`/`O1` add stronger prospective row-digest evidence but do not erase `H`.

## Failure Modes and Rollback

| Failure | Required response |
|---|---|
| Lock override breaks install/build | revert only lock/override changes; remain Stage 1 BLOCKED |
| API/Web image incompatible | revert Dockerfile candidate; do not create staging |
| PostgreSQL flattened image fails init/restart/secret/user contract | stop; remove candidate image; return PLAN rather than use official vulnerable image |
| Caddy source archive/source-file/module checksum, wrapper-module name, toolchain or module pin mismatch | stop; remove candidate image; do not fall back to tag clone, xcaddy, direct proxy, local replace, generated imports or package binary |
| Caddy rebuilt inventory differs from the locked 134-line official baseline, including package attribution | stop; name-only equality is insufficient and no normalization is allowed |
| Caddy patched source image still has Critical/High or lacks TLS/write/capability behavior | stop and return PLAN; no additional module/version update is implicit |
| Scanner DB acquisition/digest mismatch | fail security gate; no stale ambient cache fallback |
| Acceptance identifier collision | stop before `compose up`; allocate no alternative identity without PLAN revision |
| Worker rehearsal timeout | trap releases lock, restores acceptance worker, captures counts; mark BLOCKED |
| Redis/PostgreSQL readiness degradation not observed | classify harness timing issue, improve bounded sampling only; do not fake 503 evidence |
| Acceptance state drift/duplicates | stop further exercises, preserve count-only diagnostics and return PLAN/debug |
| Current runtime identity/control-plane drift | stop and investigate; do not clean or restart current runtime |
| Scheduler delta lacks task/checkpoint/log/row-scope proof | leave the delta unclassified, retain safe diagnostics and remain BLOCKED; no timestamp-only inference |
| Carry-in/descendant task cannot close within 20 minutes | stop the observation attempt and remain BLOCKED; do not stop Beat/Worker or purge Redis |
| Historical `B0` evidence or required worker logs are unavailable | remain BLOCKED; do not substitute `O0` as a baseline |
| User rejects readiness | keep plan active and mark decision BLOCKED/needs reconciliation |

Rollback is repository-level for image/script changes and exact-project destruction for staging. There is no production data restore mechanism and no current-runtime rollback action is authorized.

## Acceptance Criteria

- [x] All durable root and operational commands exist, document help and fail closed.
- [x] Official npm registry production/full audits and Python lock audit are zero Critical/High/vulnerable.
- [x] Pinned Trivy scanner + pinned DB digest scan every production image at zero Critical/High.
- [x] Caddy uses the pinned unchanged-entrypoint `v2.11.4` wrapper module, Go 1.26.5, exact patched modules, no plugins/direct fallback/local replace and exact package-attributed 134-line equality.
- [x] PostgreSQL 16.x, Node 24.18.1, Python 3.12.x, Redis 7.4 and Caddy 2.11.4 retain compatible runtime behavior.
- [x] Fresh independent production staging worked end-to-end without Beat, enabled Watches or real source requests.
- [x] Source fixture failures preserved isolation/checkpoints and exposed exact safe metrics.
- [x] Worker SIGKILL caused same-task redelivery and idempotent convergence without duplicate/lost state.
- [x] PostgreSQL/Redis restart and repeated migration recovered readiness and preserved acceptance invariants.
- [x] Accessibility serious/critical findings and keyboard traps are zero; the global skip link works.
- [x] Compliance scans found zero real prohibited/Secret data in runtime and retained evidence.
- [x] Revised Runtime Option A preserves immutable `B0`, closes every historical/live scheduler delta with task/checkpoint/log/time-window evidence, reports zero unclassified mutations/open tasks and leaves the current runtime operational.
- [x] arXiv remains live-off.
- [x] Reports make no backup/restore/retention/RPO/RTO claim.
- [x] User explicitly approved single-server readiness and the disclosed no-backup boundary.

## Blast Radius

High but isolated for the completed implementation. The plan changed dependency resolution, all four application/edge/data image construction paths, Production Compose, release scanners, browser/integration tests and operational scripts. The Caddy path compiles the unchanged upstream entrypoint in a minimal wrapper module, so source-file hashes, build-info assertions, exact module inventory and Caddyfile/runtime compatibility remain mandatory. Destructive runtime activity was restricted to the canonical acceptance project; no schema/API/auth/business feature change occurred.

The remaining Stage 5 blast radius is low and read-only: current runtime inspection, database/queue/log observation and report/harness updates only. Its primary risk is false attribution, controlled by immutable `B0`, exact task graph/correlation requirements, per-row digests and fail-closed missing-evidence rules.

## Verification Evidence

Required final evidence pack:

```text
process/features/paper-daily-mvp/reports/harness/phase-04d/risk-gate.json
process/features/paper-daily-mvp/reports/harness/phase-04d/context-snippets.json
process/features/paper-daily-mvp/reports/harness/phase-04d/verification.json
process/features/paper-daily-mvp/reports/harness/phase-04d/review-decision.json
process/features/paper-daily-mvp/reports/harness/phase-04d/adversarial-validation.json
process/features/paper-daily-mvp/reports/harness/phase-04d/security-audit.json
process/features/paper-daily-mvp/reports/harness/phase-04d/dependency-scan-summary.json
process/features/paper-daily-mvp/reports/harness/phase-04d/image-scan-summary.json
process/features/paper-daily-mvp/reports/harness/phase-04d/failure-matrix.json
process/features/paper-daily-mvp/reports/harness/phase-04d/runtime-invariants.json
process/features/paper-daily-mvp/reports/harness/phase-04d/accessibility-summary.json
```

Evidence rules:

- record commands, exit status, counts, versions, digests and timestamps only;
- dependency/image summaries include advisory/CVE identifiers and package names but no URLs/tokens;
- Caddy evidence includes source commit/archive and entrypoint/import-file checksums, Caddy module checksum, wrapper module name, builder/runtime digests, Go version, Caddy dependency and patched module versions, exact module-inventory hash/count and binary hash;
- DB evidence includes `B0`/`H`/`O0`/`O1`, table/count/digest pairs and approved internal IDs only where needed for task correlation; raw canonical rows exist only in the temporary hash pipeline and are not retained;
- runtime evidence includes the exact registered scheduler graph, sanitized root/descendant task IDs, correlation IDs, safe result counts/status, Watch/checkpoint timestamps, changed-row digests and explicit empty `unclassified_mutations` / `open_tasks_at_close` arrays;
- screenshots contain fixture-only content and pass secret/prohibited-data scans;
- do not retain Caddy root private material, Secret files, cookies, CSRF, passwords, complete URLs/query strings, external payloads or raw service logs;
- final report explicitly separates automated proof, manual proof, user decision and remaining no-backup risk.

## Completion Record

### What's Functional Now

- Node full/production dependencies, Python lock and API/Web/PostgreSQL/Redis/Caddy final images satisfy the pinned `0 Critical / 0 High` release gate.
- Caddy 2.11.4 is reproducibly built through the unchanged-entrypoint wrapper module with exact package-attributed 134-line inventory.
- Fresh independent Production Compose acceptance works without Beat or live source traffic; only Caddy publishes loopback HTTP/HTTPS ports.
- Accessibility, keyboard, complete Chromium, fixture-only source faults, worker-loss redelivery, Redis/PostgreSQL recovery, migration replay, security and compliance gates pass.
- User approved single-server readiness and explicitly accepted the absence of backup/restore/retention/encryption/disaster-recovery/RPO/RTO capability.
- Exact acceptance cleanup is complete and revised Runtime Option A proves current-runtime non-interference without rebaseline.

### Deviations and Narrow Findings

- Worker container SIGKILL recovery relies on Redis visibility timeout; acceptance uses 10 seconds for bounded proof while server mode remains 3600.
- Accessibility required narrow skip-link/animation fixes.
- Retry metric classification required narrow timeout/network/rate-limit normalization.
- The original feed-only Runtime Option A was insufficient for an independently scheduled data plane and correctly returned to PLAN before the causal-closure revision.

### Lessons Learned

- An active scheduler cannot be verified by broad count equality or a generic scheduler waiver. Preserve an immutable baseline and require exact root/child task metadata, checkpoint timing, row scope and a bounded observation boundary.
- Celery result-backend `parent_id` and `children` metadata can provide durable task-graph closure when completed result TTL is captured before expiry.
- Release evidence must pin both scanner image and vulnerability database inputs.
- Source-built infrastructure images require behavioral compatibility proof in addition to vulnerability counts.

## Change Management

This revision incorporates the 2026-08-13 RESEARCH, user-selected INNOVATE direction and both safe Stage 1 execution stops:

- **First safe-stop evidence**: Node full/production, Python, API, Web, PostgreSQL and Redis reached zero findings; the package-derived Caddy candidate reported `0 Critical / 6 High`; no acceptance project, volume, port, restart, migration or fault injection occurred.
- **Second safe-stop evidence**: the direct source candidate compiled `v2.11.4` with Go 1.26.5 and the exact three patched modules; all 132 standard module names matched and no plugin existed, but byte equality against the official package-attributed 134-line inventory failed because direct main-module build-info omitted the Caddy dependency attribution. Candidate images were removed; acceptance remained absent; current seven-container/volume identity and all core counts remained exactly equal with no Beat-owned drift.
- **Caddy strategy modification**: the rejected signed-package and direct-main-module routes are replaced by the upstream-documented unchanged-entrypoint wrapper-module build. This preserves immutable `v2.11.4` source provenance and exact official package attribution without xcaddy or plugins.
- **Scope modification**: Phase 04D now includes supply-chain image construction required by its existing strict launch gate.
- **Removed ambiguity**: staging Beat health is replaced by Beat omission plus offline scheduler-profile validation.
- **Invariant correction**: exact all-table runtime equality was first replaced by feed-only Runtime Option A.
- **Final causal-closure correction (2026-08-14)**: the feed-only allowance was proven incomplete when the independently running development Beat dispatched due Crossref/OpenAlex work after user approval. Revised AD-04D-007 keeps the original baseline immutable, makes the recorded `papers +1` / `paper_source_records +1` delta explicit, and permits only task-specific Crossref/OpenAlex/Feed mutations enclosed by registered roots, propagated correlation, checkpoint/log evidence and a bounded `O0 → O1` observation window. It does not permit generic scheduler drift, rebaseline, deletion, runtime pause or control-plane change.
- **Failure model correction**: worker rehearsal uses existing `subscription.match` and PostgreSQL advisory locking; no test-only production task.
- **Scanner correction**: both Trivy image and vulnerability DB are immutable inputs.
- **Identity change**: Phase 04D uses unique project/database/ports/temp paths and no Phase 04C hard-coded identifiers.

Any execution need for a vulnerability waiver, Caddy plugin, additional Go dependency choice, Caddy/runtime major-version upgrade, API/schema/auth change, Phase-initiated external source request, different destructive identity, runtime scheduler pause/reconfiguration, baseline substitution or broader mutation envelope is a material change and must return to PLAN.

## Resume and Execution Handoff

- This file is completed historical evidence and must not be selected for EXECUTE again.
- Archived path: `process/features/paper-daily-mvp/completed/completed_phase_04d_launch_validation_PLAN_11-08-26.md`.
- Durable evidence remains at `process/features/paper-daily-mvp/reports/phase-04d-launch-validation_REPORT_11-08-26.md` and `reports/harness/phase-04d/`.
- Revised Runtime Option A passed with immutable `B0`, fully closed historical count deltas, equal `O0/O1` table digests, `unclassified_mutations=[]` and `open_tasks_at_close=[]`.
- Future backup/restore, strict CSP, continuous arXiv, public-host rollout, storage encryption or CI automation must start from feature backlog and a new approved plan.
- No commit or push is implied by archival.

## Cursor Plan + RIPER-5 Guidance

- RESEARCH / INNOVATE / PLAN / EXECUTE / validation / user approval / UPDATE PROCESS are complete for Phase 04D.
- This archived plan is read-only historical evidence.
- New adjacent work must use a new selected plan from `process/features/paper-daily-mvp/backlog/` rather than reopening Phase 04D.

**Next Step**: none inside Phase 04D. Phase 04 umbrella and the Paper Daily MVP Program close in the same approved UPDATE PROCESS.
