# Phase 04A：来源弹性、恢复与可观测性

**Date**: 2026-08-11
**Complexity**: COMPLEX — Phase 04 subphase
**Status**: ✅ VERIFIED — implementation, technical verification and explicit user acceptance complete
**Parent**: `phase_04_production_readiness_PLAN_31-07-26.md`
**Depends on**: Phase 03 `✅ VERIFIED` and Phase 04 Stage 0 research approval A
**Historical plan**: `process/features/paper-daily-mvp/completed/completed_phase_04a_resilience_observability_PLAN_11-08-26.md`
**Report target**: `process/features/paper-daily-mvp/reports/phase-04a-resilience-observability_REPORT_11-08-26.md`
**Harness target**: `process/features/paper-daily-mvp/reports/harness/phase-04a/`

## Quick Links

- [Overview](#overview)
- [Phase Completion Rules](#phase-completion-rules)
- [Approved Architecture Decisions](#approved-architecture-decisions)
- [Touchpoints](#touchpoints)
- [Public Contracts](#public-contracts)
- [Implementation Checklist](#implementation-checklist)
- [Verification Evidence](#verification-evidence)
- [Resume and Execution Handoff](#resume-and-execution-handoff)

## Overview

### Objective

在不改变 Phase 00–03 产品行为的前提下，把已有来源 single-flight、`Retry-After`、退避/jitter 和 checkpoint 安全扩展为可观测、可自动暂停和可恢复的来源运行层。一个来源或 Watch 的失败不能触发跨来源阻塞、调用风暴、错误 checkpoint 前进或重复论文。

### In Scope

- 复用并统一 Crossref/OpenAlex/arXiv 现有 transport policy；
- per-Watch 持久 circuit pause 与自动恢复；
- per-source Redis burst/circuit guard，避免多 Watch 同时冲击故障来源；
- stale Watch/checkpoint 安全恢复任务；
- HTTP request ID、Celery task ID 和安全 correlation 日志字段；
- 内部 Prometheus 格式 metrics；
- 来源隔离、retry/recovery、metrics 和日志脱敏测试。

### Out of Scope

- admin 页面或人工 pause/resume/retry API（04B）；
- 持久认证/管理审计（04B）；
- TLS、request-body cap、prod Compose、Secret 和备份（04C）；
- 持续 arXiv live；
- 真实上游故障注入或任何新 live 论文请求。

## Phase Completion Rules

只有 Integration Test、Manual Test、Data Verification、Error Handling、User Confirmation 和 Phase 00–03 代表性回归全部通过时才可标记 `✅ VERIFIED`。

状态：`⏳ PLANNED` / `🔨 CODE DONE` / `🧪 TESTING` / `✅ VERIFIED` / `🚧 BLOCKED`。

完成后必须记录：测试命令、SQL/metrics 结果、故障注入、回归、偏差、用户确认和下一阶段 04B handoff。

## Research Baseline

已确认：

- `source.poll` 当前 `max_retries=5`，尊重 `Retry-After`，使用指数退避 + jitter；
- 三个 Adapter 已有各自 Redis single-flight；Crossref 使用响应头节流，OpenAlex 处理 quota reset，arXiv 强制单连接与至少 3 秒间隔；
- PostgreSQL advisory lock 和幂等 upsert 已验证；
- `source_checkpoints.consecutive_errors` 已存在，但没有持久 pause window、全局 source circuit、metrics 或 task correlation；
- `GET /metrics` 当前为 404；base Caddy 不应在本阶段公开它；
- 所有自动化保持 `ARXIV_LIVE_ENABLED=false`。

## Approved Architecture Decisions

1. **不重复实现 transport limiter**：建立薄的 source policy/recovery seam，保留每个 Adapter 已验证的精确节流语义；不得用通用 token bucket 覆盖 Crossref headers、OpenAlex quota 或 arXiv pacing。
2. **双层 circuit**：
   - PostgreSQL per-Watch pause 记录持久状态；
   - Redis per-source burst circuit 在同一来源短时集中失败时抑制调用风暴。
3. **`enabled` 保留产品含义**：订阅是否需要 Watch 仍由 `enabled` 表示；运行暂停使用独立 `paused_at/resume_at/pause_reason_code`，不能伪装成用户禁用。
4. **自动 circuit 默认值**：连续 retryable errors 阈值 `5`，cooldown `900s`；均由有界配置控制。
5. **恢复幂等**：恢复任务只清除到期 circuit/stale 调度状态，不修改 high-water/pending window、不删除 TaskFailure、不重放 metadata payload。
6. **Correlation 只用不透明 ID**：HTTP 日志保留 `request_id`；Celery 日志增加 task ID/correlation header。不得加入用户、DOI、arXiv ID、查询、邮箱或完整 URL。
7. **Metrics 低基数**：只允许 source、task name、outcome、status class 等固定标签；禁止 Watch/Paper/User/DOI ID 标签。
8. **内部 metrics**：API 容器内 `GET /metrics` 可用；base Caddy 对宿主 `/metrics` 继续 404。公开/认证策略由 04C 决定。

## Touchpoints

```text
apps/api/alembic/versions/20260801_0006_source_resilience.py
apps/api/app/core/{config,logging,metrics}.py
apps/api/app/models/source_watch.py
apps/api/app/repositories/watches.py
apps/api/app/services/{source_policy,recovery,metrics}.py
apps/api/app/tasks/{celery_app,source,maintenance}.py
apps/api/app/api/health.py or a dedicated internal metrics router
apps/api/app/main.py
apps/api/tests/{unit,integration,contract}/
.env.example
packages/api-client/openapi/openapi.json only if the endpoint is intentionally included in OpenAPI
packages/api-client/src/schema.d.ts only if contract generation includes it
```

Do not touch Web product components except a regression fix that is proven necessary and remains within current behavior.

## Public Contracts

### Internal Endpoint

`GET /metrics`

- Prometheus text format；
- intended for internal network only；
- no authentication/session requirement inside the private network；
- base Caddy must continue returning 404 for host `http://127.0.0.1:8080/metrics`；
- must not expose secrets, URLs, IDs, query text or raw errors。

Minimum metrics:

```text
paper_daily_http_requests_total{method,route,status_class}
paper_daily_source_poll_total{source,outcome}
paper_daily_source_retry_total{source,error_class}
paper_daily_source_circuit_open{source}
paper_daily_source_watch_state{source,state}
paper_daily_task_failure_open_total{source}
```

`route` must be normalized route template, never raw path.

### Internal Task

- Candidate task name: `source.recover_stale`.
- Payload: no arguments or bounded internal scalar IDs only.
- Beat frequency: no faster than once per 5 minutes.

### Configuration

```text
SOURCE_CIRCUIT_ERROR_THRESHOLD=5
SOURCE_CIRCUIT_COOLDOWN_SECONDS=900
SOURCE_GLOBAL_FAILURE_WINDOW_SECONDS=60
SOURCE_GLOBAL_FAILURE_THRESHOLD=10
SOURCE_STALE_RECOVERY_SECONDS=600
METRICS_ENABLED=true
```

All numeric settings require lower/upper bounds in Pydantic config validation.

### Database Additions

Additive migration `20260801_0006_source_resilience`:

```text
source_watches.paused_at          TIMESTAMPTZ NULL
source_watches.resume_at          TIMESTAMPTZ NULL
source_watches.pause_reason_code  VARCHAR(64) NULL
source_checkpoints.last_recovered_at TIMESTAMPTZ NULL
```

Constraints:

- `resume_at` cannot exist without `paused_at`;
- pause reason is a bounded code, not arbitrary upstream text;
- downgrade removes only 04A columns and never alters Phase 03 identity/feed data.

## Implementation Checklist

### Stage 0 — Execution Preflight

- [x] Re-read this plan, parent plan, Phase 03 report/harness, `process/context/all-context.md` and `process/context/tests/all-tests.md`.
- [x] Confirm HEAD includes `b5fdc6f` and `ae07b1b`; both remain unpushed and HEAD remains `ae07b1b`.
- [x] Confirm implementation paths were clean at entry; only approved process-plan changes plus excluded `.agents/`/`skills-lock.json` were present.
- [x] Snapshot runtime User/Paper/Subscription/source evidence counts without printing sensitive values.
- [x] Prove `ARXIV_LIVE_ENABLED=false` and no live source request is needed.
- [x] Present exact implementation/touchpoint summary; no material drift required returning to PLAN.

### Stage 1 — Schema and Source Policy Seam

- [x] Add migration 0006 and model fields with constraints/indexes for due/circuit queries.
- [x] Add bounded configuration fields and `.env.example` documentation.
- [x] Introduce source policy helpers that call existing Adapter limiters rather than replacing them.
- [x] Update `claim_due_watch_ids()` to skip active pause windows, reserve a bounded redelivery lease and safely release expired automatic pauses.
- [x] Unit/integration-test enabled vs paused vs expired pause truth table and `0006 -> 0005 -> 0006` behavior.

### Stage 2 — Circuit and Recovery

- [x] Record retryable Watch failures through one helper; open per-Watch circuit at threshold without advancing checkpoint.
- [x] Add opaque Redis per-source failure window/circuit keys with TTL; keys contain only the bounded source label.
- [x] Ensure one source circuit does not block other source platforms.
- [x] Add `source.recover_stale` to clear expired circuits and repair only stale scheduling state.
- [x] Prove recovery does not mutate high-water, pending windows, Papers, Revisions, Matches or Feeds.
- [x] Add concurrent source-failure tests, bounded claim lease coverage and deterministic late-ack/worker-loss redelivery assertions.

### Stage 3 — Correlation and Metrics

- [x] Extend JSON logs with optional safe `task_id`/`correlation_id`; preserve existing request ID and redaction.
- [x] Propagate only validated opaque correlation headers into Celery task headers, never payload metadata.
- [x] Add low-cardinality metrics instrumentation and internal `/metrics` endpoint.
- [x] Ensure metrics return partial dependency state when Redis/DB is unavailable without leaking raw exceptions.
- [x] Keep Caddy host `/metrics` unavailable in base Compose.
- [x] Add unit/integration checks for content type, exact metric names, label bounds and forbidden-value absence.
- [x] Disable raw Uvicorn access logs in container entrypoints so query strings and path IDs are not emitted outside the structured safe logging seam.

### Stage 4 — Failure Injection and Regression

- [x] Inject 429/503/timeout through existing Crossref/OpenAlex/arXiv transport fixtures and retryable source-task faults through the isolated integration database.
- [x] Prove source-specific retry timing, circuit opening, cooldown and recovery.
- [x] Prove another source remains available and checkpoint/Paper duplicate invariants hold.
- [x] Use deterministic `acks_late`/`reject_on_worker_lost` coverage plus isolated `paper-daily-phase04a-e2e`; no runtime failure injection was performed.
- [x] Run static/unit/contract/integration gates and representative Phase 00–03 regressions.
- [x] Receive explicit user confirmation after reviewing the 04A report and harness evidence (2026-08-11).

## Test Procedure

### Automated

```bash
pnpm lint
pnpm typecheck
pnpm api:test
pnpm api:test:integration
pnpm openapi:check
pnpm test:e2e --grep @foundation
pnpm test:e2e --grep @crossref
pnpm test:e2e --grep @feeds
pnpm test:e2e --grep @arxiv
```

No real external-source request is authorized.

### Metrics Checks

```bash
docker compose --env-file .env -f infra/docker-compose.yml exec -T api \
  python -c 'import urllib.request; print(urllib.request.urlopen("http://127.0.0.1:8000/metrics").status)'

curl --silent --output /dev/null --write-out '%{http_code}\n' \
  http://127.0.0.1:8080/metrics
```

Expected: internal `200`, host/base Caddy `404`.

### Data Verification

```sql
SELECT source_platform, enabled, paused_at IS NOT NULL AS paused,
       resume_at, pause_reason_code
FROM source_watches ORDER BY source_platform, id;

SELECT source_platform, max(consecutive_errors),
       count(*) FILTER (WHERE pending_window_end IS NOT NULL
                     OR pending_publication_end IS NOT NULL
                     OR pending_oai_end_date IS NOT NULL)
FROM source_watches JOIN source_checkpoints
  ON source_checkpoints.source_watch_id = source_watches.id
GROUP BY source_platform;
```

Report counts/state classes only; do not print condition keys, external query material or metadata.

## Verification Evidence

Required harness files:

```text
risk-gate.json
context-snippets.json
verification.json
review-decision.json
adversarial-validation.json
security-audit.json
```

Evidence must include:

- migration `0006 -> 0005 -> 0006` on `paper_daily_test`;
- circuit truth table and cross-source isolation;
- checkpoint/Paper/Revision/Match/Feed before-after invariants;
- internal metrics 200 and host metrics 404;
- log/metrics/Redis scans for IDs, query, URL, secret and forbidden metadata leakage;
- exact regression commands/outcomes;
- user confirmation.

## Acceptance Criteria

- [x] Existing Retry-After, backoff/jitter and source-specific pacing remain intact.
- [x] Per-Watch and per-source circuits stop call storms without changing user subscription intent.
- [x] Automatic recovery is bounded, idempotent and checkpoint-safe.
- [x] One source failure does not block other sources.
- [x] Logs correlate HTTP/tasks with opaque IDs only.
- [x] Metrics are low-cardinality, internal and leak-free.
- [x] No real arXiv/Crossref/OpenAlex request was made by 04A verification.
- [x] API integration used `paper_daily_test` and Redis `/3`–`/5`.
- [x] Phase 00–03 representative regressions pass.
- [x] User explicitly confirms 04A (2026-08-11).

## Blocker Rules

Block 04A if:

- implementation needs admin UI, TLS, backup or request-body work from later subphases;
- circuit/recovery can advance or erase a pending checkpoint;
- source policy would replace verified Adapter-specific pacing;
- metrics require sensitive/high-cardinality labels;
- failure injection would touch current runtime or another Docker project;
- material schema/API changes are absent from this plan.

## Blast Radius

High: source polling, retry behavior, Watch scheduling, Celery beat, logs and migration. A defect can cause upstream call storms or stale feeds. Use fixtures and isolated integration only; do not broaden into live testing.

## Resume and Execution Handoff

- Phase 04A is verified and historical; it is no longer an execute anchor.
- Execution commit: `ed95a33`.
- Read this archive/report/harness as the source-resilience baseline for Phase 04B and later regressions.
- Do not infer authorization to execute 04B–04D; Phase 04B must begin with its own re-research and approval checkpoint.

## Cursor Plan + RIPER-5 Guidance

PLAN is complete only after strict validation and user review. EXECUTE requires a new explicit command naming this exact plan.

**Next Step**: begin Phase 04B RESEARCH using `process/features/paper-daily-mvp/completed/completed_phase_04b_admin_audit_compliance_PLAN_11-08-26.md`; do not enter 04B EXECUTE without a fresh approval checkpoint.
