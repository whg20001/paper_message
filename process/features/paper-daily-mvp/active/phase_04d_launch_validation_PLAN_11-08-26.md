# Phase 04D：上线验证、故障演练与最终门禁

**Date**: 2026-08-11
**Complexity**: COMPLEX — Phase 04 subphase
**Status**: ⏳ PLANNED — Phase 04C verified/archived; fresh RESEARCH is now unblocked
**Parent**: `phase_04_production_readiness_PLAN_31-07-26.md`
**Depends on**: Phase 04C `✅ VERIFIED` at `../completed/completed_phase_04c_production_deployment_backup_PLAN_11-08-26.md`; execution commit `96decec`
**Execute anchor**: `process/features/paper-daily-mvp/active/phase_04d_launch_validation_PLAN_11-08-26.md`
**Report target**: `process/features/paper-daily-mvp/reports/phase-04d-launch-validation_REPORT_11-08-26.md`
**Harness target**: `process/features/paper-daily-mvp/reports/harness/phase-04d/`

## Overview

对已完成的 Phase 00–04C 产品和生产配置执行最终隔离验收：全新环境 smoke、完整自动化、accessibility/security/compliance、依赖/镜像扫描、来源与基础设施故障注入、桌面/移动人工验收和最终服务器就绪决定。本阶段以验证和窄修复为主，不新增产品功能，也不增加 backup/restore。

## Phase Completion Rules

只有所有机械门禁、破坏性演练、数据不变量、critical/high finding 清零、完整回归和 **User Confirmation（用户明确服务器就绪决定）** 完成时，04D 和 Phase 04 才可标记 `✅ VERIFIED`。

任何“工具不可用”“测试未运行”“只检查配置”都不能替代真实证据。

## Scope

### In Scope

- 新增/完善 `test:a11y`、`security:scan`、`compliance:scan`；
- pinned dependency/image scanner；
- fresh isolated production smoke；
- 429/503/timeout、worker kill、Redis/Postgres restart；
- runtime before/after invariant comparison；
- 全部 Phase 00–04C regression；
- desktop/390px/keyboard/manual launch acceptance；
- final report/harness、Program closeout recommendation。

### Out of Scope

- 新业务功能、来源或数据字段；
- 真实生产 DNS/VPS cutover；
- 持续 arXiv live；
- 修复需要架构变化的 finding。此类问题返回 PLAN 或标记 BLOCKED。

## Approved Architecture Decisions

1. **验证环境独立**：所有 kill/restart/disk-pressure 操作只作用于 `paper_daily_phase04d_acceptance` 或明确 disposable project。
2. **当前 runtime 只读观测**：只采集安全 count/health/volume identifiers，不 stop/recreate/migrate 当前 project。
3. **扫描可重复**：Node audit 强制使用支持 audit endpoint 的 registry；Python audit使用项目 lock；镜像 scanner 使用 pinned container image/digest。
4. **production critical/high 为零**：production dependency/image/code finding 必须修复或阻塞；dev-only high 需证明不可达并有明确处置，不能静默忽略。
5. **窄修复规则**：仅允许明显、低 blast-radius、与 finding 直接相关的修复；任何 API/schema/auth/deployment architecture 变化返回 PLAN。
6. **无 live source gate**：外部来源使用 fixtures/已有历史 evidence；不得为最终验收新增 Crossref/OpenAlex/arXiv 请求。
7. **证据安全**：logs、traces、screenshots、reports 不能含 secrets、emails、cookies、tokens、完整外部 URLs 或禁存 metadata。

## Touchpoints

```text
package.json
pnpm-lock.yaml
apps/api/pyproject.toml / uv.lock only for approved audit fixes
apps/web/tests/e2e/
apps/api/tests/
scripts/{smoke-production,security-scan,compliance-scan,failure-injection}.sh
infra/docker-compose.prod.yml
infra/monitoring/
docs/{operations,incident-response,launch-checklist}.md
process/features/paper-daily-mvp/reports/phase-04-production_REPORT_31-07-26.md
process/features/paper-daily-mvp/reports/harness/phase-04*/
```

Product code may change only for a narrowly classified regression/finding and must be called out before editing.

## Public Contracts

No new product API is planned.

Required root commands become durable contracts:

```text
pnpm test:a11y
pnpm security:scan
pnpm compliance:scan
```

Required operational commands:

```text
PROJECT_NAME=paper_daily_phase04d_acceptance ./scripts/smoke-production.sh
PROJECT_NAME=paper_daily_phase04d_acceptance ./scripts/failure-injection.sh
```

All scripts must have dry-run/help, project-name allow/deny guards and deterministic cleanup behavior.

## Validation Matrix

| Surface | Required proof |
|---|---|
| Static/contracts | lint, format, typecheck, OpenAPI drift, production builds |
| Unit/integration | Web/API suites, guarded `paper_daily_test`, Redis `/3`–`/5` |
| Browser | full E2E, 390px, keyboard, expired session, admin, correction, feed/preprint |
| Accessibility | axe/semantic checks with no serious/critical violation |
| Dependencies | Python/Node production zero; dev highs disposition recorded |
| Images | pinned scanner critical/high zero or BLOCKED |
| Compliance | DB/API/UI/log/Redis/Celery/evidence count-only scans zero |
| Source failure | Crossref/OpenAlex/arXiv fixture 429/503/timeout isolation |
| Worker | kill/restart/redelivery without duplicates |
| Redis/Postgres | readiness degradation, restart recovery and no data drift |
| Deployment disclosure | no backup/restore/RPO/RTO claim; user accepts this boundary |
| TLS/security | HTTPS, HSTS, CSP, Cookie, body cap, internal ports, protected 04A metrics and query-safe logs |
| User | desktop/mobile/admin/correction/launch package explicitly accepted |

## Implementation Checklist

### Stage 0 — Evidence and Isolation Preflight

- [ ] Re-read all Phase 00–04C reports/harness plus `process/context/all-context.md` and `process/context/tests/all-tests.md`.
- [ ] Verify 04A–04C are archived/green and exact execution commits are recorded.
- [ ] Snapshot current runtime health, counts, volumes, image IDs and published ports using count-only output.
- [ ] Allocate unique staging project/port/volume/evidence-directory identifiers.
- [ ] Verify cleanup commands cannot match current project/volumes.
- [ ] Present validation matrix, expected destructive operations and stop conditions.

### Stage 1 — Durable Validation Commands

- [ ] Add `test:a11y` with pinned axe Playwright integration.
- [ ] Add `security:scan` covering Python lock, Node production/full tree and pinned image scan.
- [ ] Add `compliance:scan` covering DB/API/UI/log/Redis/Celery/evidence artifacts in count-only mode.
- [ ] Add `failure-injection.sh` with explicit isolated-project guard.
- [ ] Add operations/incident/launch checklist docs.
- [ ] Test script `--help`, dry-run, missing dependency and unsafe target failures.

### Stage 2 — Fresh Production Smoke

- [ ] Build production images from scratch in isolated project.
- [ ] Run migration service, API/Web/worker/beat/proxy/Postgres/Redis health.
- [ ] Seed only non-sensitive fixture users/subscriptions/Papers.
- [ ] Run registration/login, journal subscription, preprint discovery, feeds, paper detail, admin and correction smoke.
- [ ] Verify HTTPS, headers, secure Cookie, body cap, internal metrics/ports and live-off.
- [ ] Preserve only approved screenshots/traces with secret scan.

### Stage 3 — Failure and Recovery Exercises

- [ ] Inject source-specific 429/503/timeout fixtures and verify circuit/recovery/source isolation plus exact `paper_daily_source_poll_total`, `paper_daily_source_retry_total`, `paper_daily_source_circuit_open` and Watch-state transitions.
- [ ] Kill isolated worker during late-ack task; restart and prove idempotent convergence.
- [ ] Restart isolated Redis/Postgres; verify readiness 503 then recovery 200 and no duplicates.
- [ ] Exercise repeated migrate/start, Postgres/Redis restart and application reconnection without schema/data drift.
- [ ] Exercise admin retry replay and correction XSS/ownership negative paths.
- [ ] Verify operations/launch evidence explicitly states no backup/restore and makes no RPO/RTO claim.

### Stage 4 — Full Gates and Finding Closure

- [ ] Run all root static/unit/integration/contract/build/E2E/a11y/security/compliance commands.
- [ ] Scan API/edge/worker logs for query/path/correlation sentinels and prove 04A raw-access-log suppression remains effective in production mode.
- [ ] Run Phase 00–04C representative regression matrix.
- [ ] Classify every failure as product/test/harness/stale-command drift.
- [ ] Apply only approved narrow fixes; otherwise return PLAN/BLOCKED.
- [ ] Re-run affected gates and require production critical/high zero.
- [ ] Compare current runtime before/after counts and require exact equality.

### Stage 5 — Manual Launch Acceptance

- [ ] User verifies desktop and 390px journal/preprint/feed/admin/correction/privacy/source flows.
- [ ] User reviews metrics, failure/recovery, deployment restart, no-backup disclosure and security evidence summaries.
- [ ] User explicitly approves or rejects single-server readiness.
- [ ] Write final Phase 04 report and all harness artifacts.
- [ ] If approved, mark 04D/Phase04/Program `✅ VERIFIED` only in UPDATE PROCESS.

## Test Procedure

```bash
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

PROJECT_NAME=paper_daily_phase04d_acceptance ./scripts/smoke-production.sh
PROJECT_NAME=paper_daily_phase04d_acceptance ./scripts/failure-injection.sh
```

### Runtime Invariants

Before and after isolated validation, compare current runtime counts for:

```text
users
subscriptions
papers
paper_source_records
paper_versions
paper_relations
subscription_matches
daily_feeds
feed_items
source_watches
source_checkpoints
audit_logs
correction_requests
```

Only table/count pairs may enter reports.

## Verification Evidence

Required final evidence pack:

```text
reports/harness/phase-04d/risk-gate.json
reports/harness/phase-04d/context-snippets.json
reports/harness/phase-04d/verification.json
reports/harness/phase-04d/review-decision.json
reports/harness/phase-04d/adversarial-validation.json
reports/harness/phase-04d/security-audit.json
```

Include command/exit summaries, Compose/service state, fault matrix, dependency/image findings, compliance counts, no-backup disclosure, screenshots, regression results and user decision.

## Acceptance Criteria

- [ ] All defined commands exist and pass.
- [ ] Isolated fresh production environment works end-to-end.
- [ ] Failure injection recovers without duplicate/lost checkpoint.
- [ ] Repeated migration and dependency/service restart recover without schema/count/constraint drift.
- [ ] Production dependency/image critical/high findings are zero.
- [ ] Accessibility serious/critical findings are zero.
- [ ] Compliance scans find zero real prohibited/secret data.
- [ ] Current runtime is unchanged.
- [ ] arXiv remains live-off unless a separate future plan authorizes it.
- [ ] User explicitly approves single-server readiness.

## Blocker Rules

Block if scanner is unavailable without approved equivalent evidence, any destructive command can target current runtime, critical/high remains, compliance scan finds real data, service recovery loses/duplicates state, deployment evidence falsely implies backup/RPO/RTO, or user rejects server readiness.

## Blast Radius

Critical but isolated: all services and production operations are exercised. No destructive command may use the default project or runtime volumes.

## Resume and Execution Handoff

- 04C is verified and archived at `../completed/completed_phase_04c_production_deployment_backup_PLAN_11-08-26.md`; execution commit `96decec`; report/harness are the required upstream deployment baseline.
- This file is the only valid 04D execute anchor.
- First enter fresh RESEARCH over all Phase 00–04C reports/harness, current dependency/image scanners, Production Compose and runtime invariants.
- Start execution only after the destructive validation matrix and exact isolated identifiers are explicitly approved; stop if identifiers are ambiguous.
- After user server-readiness decision, enter UPDATE PROCESS for final Program closeout; do not self-archive during EXECUTE.

## Cursor Plan + RIPER-5 Guidance

**Next Step**: enter fresh Phase 04D RESEARCH. Reconcile the archived Phase 04C evidence, the five deferred Node High advisories, image-scanner availability, current runtime and the exact isolated destructive matrix; do not enter EXECUTE without explicit approval.
