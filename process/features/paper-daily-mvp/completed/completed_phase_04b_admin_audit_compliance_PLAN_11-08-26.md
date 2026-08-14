# Phase 04B：管理、审计、来源恢复、纠错与合规 UX

**Date**: 2026-08-11
**Complexity**: COMPLEX — Phase 04 subphase
**Status**: ✅ VERIFIED — implementation, technical verification, disclosed deviation acceptance and explicit user confirmation complete
**Parent**: `phase_04_production_readiness_PLAN_31-07-26.md`
**Depends on**: Phase 04A `✅ VERIFIED`
**Historical plan**: `process/features/paper-daily-mvp/completed/completed_phase_04b_admin_audit_compliance_PLAN_11-08-26.md`
**Execution commit**: `9463a32`
**Report target**: `process/features/paper-daily-mvp/reports/phase-04b-admin-audit-compliance_REPORT_11-08-26.md`
**Harness target**: `process/features/paper-daily-mvp/reports/harness/phase-04b/`
**Selected architecture**: Approach 2 — durable source-window Recovery Request + manual-pause precedence + deep AdminCommand seam

## Quick Links

- [Overview](#overview)
- [Phase Completion Rules](#phase-completion-rules)
- [Current Baseline and Research Reconciliation](#current-baseline-and-research-reconciliation)
- [Scope](#scope)
- [Final Architecture Decisions](#final-architecture-decisions)
- [Data Flow](#data-flow)
- [Data Model](#data-model)
- [Public Contracts](#public-contracts)
- [Touchpoints](#touchpoints)
- [Implementation Checklist](#implementation-checklist)
- [Test Procedure](#test-procedure)
- [Verification Evidence](#verification-evidence)
- [Acceptance Criteria](#acceptance-criteria)
- [Resume and Execution Handoff](#resume-and-execution-handoff)

## Overview

在 Phase 04A 已验证的 Watch pause、固定 checkpoint window、PostgreSQL advisory lock、claim lease、per-source Redis circuit 和内部 metrics 之上，建立最小但生产语义完整的管理员权限、隐私安全审计、持久来源恢复请求、用户纠错和来源/隐私说明。

本阶段不把现有单条 `TaskFailure` 误当成可精确重放的任务。管理员 retry 表达“重新运行未完成的来源窗口”，先在 PostgreSQL 持久化一个 Recovery Request，再由既有 due-source 调度路径派发 `source.poll`。HTTP mutation 不直接向 Celery broker 发送消息，因此同一幂等请求不会产生第二个逻辑恢复意图；队列仍保持 at-least-once delivery，并依靠 Recovery Request 状态、claim lease、advisory lock、固定窗口和幂等 upsert 保证重复投递不会重复产生业务结果。

所有管理 mutation 必须经过 authenticated admin、same-origin/CSRF、UUID `Idempotency-Key` 和深的 AdminCommand seam。同步响应只声明命令 applied/accepted/replayed/blocked 等安全状态，不伪造异步来源恢复成功。

## Phase Completion Rules

Phase 04B 只有在以下证据全部完成时才可标记 `✅ VERIFIED`：

1. **Integration Test** — admin、audit、Recovery Request、source dispatcher、correction 与现有系统真实协作；
2. **Manual Test** — 管理员和普通用户能完成规定 UI 流程；
3. **Data Verification** — PostgreSQL、Redis、Celery、metrics 和 API 状态符合计划；
4. **Error Handling** — 401/403/404/409、重放、并发、pause/circuit、worker redelivery 和 XSS/IDOR 均 fail closed；
5. **User Confirmation** — 用户明确确认 04B；
6. **Regression Check** — Phase 00–04A 代表性回归保持绿色。

状态含义：

- `⏳ PLANNED` — 未实施；
- `🔨 CODE DONE` — 代码完成但未完成端到端验证；
- `🧪 TESTING` — 正在验证；
- `✅ VERIFIED` — 全部证据通过且用户确认；
- `🚧 BLOCKED` — 存在阻止完成的问题。

代码存在、build 成功、HTTP 200 或单一 fixture 通过均不构成 `✅ VERIFIED`。

## Execution Brief

### Stage 0–1：前置快照、Schema、角色、审计与 AdminCommand

**What happens**：确认 0006/04A 基线，增加 0007 migration、角色约束、审计、幂等命令 ledger、admin access 和离线角色 CLI。

**Integration points**：FastAPI auth/session、PostgreSQL transaction、CSRF、结构化 request ID、配置验证。

**Done when**：登录 Session 与 audit 原子提交；管理命令 replay/mismatch 行为确定；CLI 不泄漏身份或 secret。

### Stage 2：来源失败、持久恢复请求与人工 pause

**What happens**：区分 Record Rejection 与 Source Run Failure；Recovery Request 通过现有 `source.dispatch_due -> source.poll` 路径调度；人工 pause 在并发 source completion/circuit 中具有优先级。

**Integration points**：`source.poll`、Watch repository、claim lease、advisory lock、per-source circuit、recovery task 和 04A metrics。

**Done when**：同一 admin idempotency key 只产生一个 AdminCommand、一个 Recovery Request 和一个逻辑恢复生命周期；重复物理投递不重复进入已完成恢复的 transport。

### Stage 3：纠错、Admin Web 与合规页面

**What happens**：增加 correction ownership/state flow、admin Watch/failure/correction UI、公开 privacy/sources 页面和 count-only compliance scan。

**Integration points**：Paper visibility、generated OpenAPI client、Dashboard auth/role、React escaped rendering、arXiv attribution。

**Done when**：普通用户只能操作自己的 correction；管理员可安全管理状态；用户文本不会变成 HTML 或 URL action。

### Stage 4：隔离验证、报告和用户验收

**What happens**：在 `paper_daily_test`、Redis `/3`–`/5` 和独立 browser Compose project 中执行 migration、并发、redelivery、auth、IDOR、XSS、metrics、compliance 和回归矩阵。

**Done when**：required harness 全部存在、无 Critical/High、无禁存数据或 secret 泄漏、用户明确确认。

### Expected Outcome

- admin 角色只能由显式离线 CLI 设置；
- 登录和管理行为形成 privacy-safe audit；
- manual pause/resume 在并发 source task 下保持确定语义；
- 来源窗口恢复是持久、可追踪、幂等且不绕过 04A 保护的；
- 用户可提交并查看自己的纠错，管理员只处理状态；
- `/privacy`、`/sources` 和 admin/correction UI 在 desktop/390px 可用；
- Phase 00–04A 行为和内部 metrics 合同保持兼容。

## Current Baseline and Research Reconciliation

### Verified Baseline

- Phase 04A archive：`process/features/paper-daily-mvp/completed/completed_phase_04a_resilience_observability_PLAN_11-08-26.md`；
- Phase 04A execution commit：`ed95a33`；
- Runtime Alembic head：`20260801_0006`；
- 当前 7 个运行服务；`ARXIV_LIVE_ENABLED=false`；
- 当前 Users 7（全部 `user`）、Papers 613、Subscriptions 1、SourceWatches 8、TaskFailures 0、SourceRecords 639、DailyFeeds 6、FeedItems 120；
- runtime paused Watches 0，active arXiv Watches 0；
- internal `/metrics` 200，base Caddy `/metrics` 404。

### Research Findings Incorporated

1. 现有 `TaskFailure` 只表示单条记录拒绝，且始终 `retryable=false`；它不是来源窗口失败；
2. 单条记录失败后来源窗口仍可完成并推进 checkpoint，因此重新派发 Watch 不能保证精确重放该记录；
3. HTTP transaction 与 Celery broker 不原子，audit unique key 本身不能提供 crash-safe dispatch；
4. 当前 source completion 会无条件清除 pause，可能覆盖并发写入的人工 pause；
5. 当前 `paper_daily_source_circuit_open` 会把所有 pause 计为 circuit，人工 pause 会导致语义错误；
6. 当前 login service 在 route 可写 audit 前已提交 Session，无法天然保证 login/audit 原子性；
7. `users.role` 已存在，但没有 DB check、admin dependency、role-aware `UserPublic` 或角色 CLI。

### Change Classification

| Change | Classification | Impact |
|---|---|---|
| 直接 TaskFailure retry 改为 Source Run Failure + Recovery Request | Technical and contract correction | API、schema、worker、UI |
| Audit idempotency 改为独立 `admin_commands` ledger | Architecture refinement | 管理 mutation transaction |
| 人工 pause 在 source completion/circuit 中优先 | Behavioral correction | Watch repository/task finalization |
| Admin failure route 改为 kind-aware failure surface | Public contract revision before implementation | No backward compatibility impact; endpoint does not yet exist |
| Circuit/open-failure metrics 改为 reason/status aware | Metric semantic preservation | Names/labels remain unchanged |

当前没有已发布的 Phase 04B API，因此这些变化不构成外部 backward compatibility break。

## Scope

### In Scope

- `users.role` DB constraint、role-aware `/auth/me` 和 admin dependency；
- 离线角色管理 CLI，角色变化时撤销该用户所有活跃 Session；
- required `AUDIT_IP_HASH_KEY`、canonical client IP 和 HMAC-SHA256 hash；
- append-only privacy-safe `audit_logs`；
- durable `admin_commands` idempotency ledger；
- durable `source_run_failures` 与 `recovery_requests`；
- Record Rejection 与 Source Run Failure 的 admin-safe 列表；
- admin Watch pause/resume；
- source-window retry request，经现有 due dispatcher、claim lease、advisory lock、Watch pause 和 source circuit；
- login success/failure、logout、admin access/mutation、role CLI、recovery lifecycle 和 correction state audit；
- 用户 correction create/list 与管理员 resolve；
- `/admin/sources`、`/admin/failures`、`/admin/corrections`、`/corrections`、`/privacy`、`/sources`；
- namespace-aware、count-only、fail-closed compliance scan；
- 04B report/harness 和 desktop/390px evidence。

### Out of Scope

- 精确重新获取单条 rejected Crossref/OpenAlex/arXiv record；
- 自动接受 correction 或修改 Paper、Author、Keyword、Topic、Revision、Relation；
- TLS、production domain、HSTS、global request-body byte cap、prod Compose、backup/restore（04C）；
- 外部邮件通知、客服工单、OAuth、多组织角色、超级管理员；
- audit/correction 自动 retention 或 self-service account deletion；页面必须如实披露当前没有自动 retention；
- 持续 arXiv live；
- dependency/image advisory closure（04D）。

## Final Architecture Decisions

1. **Failure domain split**
   - `task_failures` 继续表示 **Record Rejection**：单条来源记录无法规范化或通过 catalog 校验；不提供通用 retry；
   - 新增 `source_run_failures` 表示 **Source Run Failure**：`source.poll` 在 Celery 最大 retry 后仍失败，且固定 pending window/checkpoint 未完成；
   - admin retry 只接受 unresolved、retryable Source Run Failure。

2. **Durable Recovery Request**
   - admin retry 先在 PostgreSQL 创建一个 `recovery_requests` row；
   - HTTP 请求不得直接调用 `dispatch_task()`；
   - 创建 Recovery Request 时只把关联 Watch 的 `next_run_at` 原子设为当前时刻，不修改 pause、checkpoint、failure counters 或 source circuit；
   - 现有 `source.dispatch_due` 认领 Watch 时同时认领最早 pending Recovery Request，并把其 UUID 作为可选内部标量传给 `source.poll`。

3. **Delivery guarantee**
   - 系统承诺一个 admin idempotency request 对应一个逻辑 Recovery Request；
   - Celery 仍为 at-least-once，不能宣称 exactly-once message delivery；
   - stale claim 可重新发送，重复物理消息必须在 transport 前检查 Recovery Request 状态；completed/failed/cancelled request 不得再次进入外部 transport；
   - 同一固定窗口的 crash/retry 依赖既有 checkpoint 和 idempotent upsert，不产生重复 Paper/Feed。

4. **Recovery lifecycle**
   - `pending`：等待 Watch 可运行；
   - `dispatched`：due dispatcher 已设置 claim lease 并发送 `source.poll`；
   - `completed`：来源窗口成功完成；
   - `failed`：该人工恢复运行也耗尽 Celery retry；
   - manual/automatic pause、disabled Watch 或 source circuit 使用 bounded `blocked_reason`，request 保持 pending，直到状态允许调度；
   - 一次 failed request 不自动无限重试；新的管理员意图需要新的 idempotency key。

5. **Manual-pause precedence — Variant A**
   - manual pause 使用 `paused_at=now`、`resume_at=NULL`、`pause_reason_code=admin_manual`；
   - 当前已开始的 poll 可以完成并推进其既有固定窗口；manual pause 从下一次 source run 起生效；
   - source success、automatic circuit 和 retry error finalizer 在写 pause 状态前必须刷新/锁定 Watch；发现 `admin_manual` 时不得清除或覆盖；
   - automatic recovery 永远不得清除 `resume_at=NULL` 的 manual pause；
   - admin resume 清除所有 pause 字段并设置 `next_run_at=now`，不修改 `enabled`、checkpoint 或 failure counters；若 Redis source circuit 仍打开，下一次 poll 可重新写入 automatic pause。

6. **Deep AdminCommand seam**
   - 外部 interface 为一个 command executor，输入 verified admin、command union、UUID idempotency key、request context；
   - 内部隐藏 request fingerprint、command row、domain mutation、audit event 和 replay reconstruction；
   - route 不得分别拼装 idempotency/audit/mutation 顺序；
   - command types：`source_watch.pause`、`source_watch.resume`、`source_failure.retry`、`correction.resolve`。

7. **Idempotency semantics**
   - `admin_commands` unique scope 为 `(actor_user_id, idempotency_key)`；
   - canonical command fingerprint 使用 `AUDIT_IP_HASH_KEY` 做 HMAC-SHA256，只持久化 64-char digest；
   - 相同 actor/key/fingerprint 返回原 HTTP status、result status、audit event ID 和 recovery request ID；不创建新 audit/domain row；
   - 相同 actor/key 但不同 target/body 返回 409，且不执行 mutation；
   - 不同 key 对已经存在的 active Recovery Request 返回 `retry_already_pending`，可产生一个 no-op command/audit，但不得创建第二个 active Recovery Request；
   - replay 只增加 bounded `replay_count`，不写新的 audit event。

8. **Admin access order**
   - unauthenticated：admin GET/mutation 返回 401；不写持久 audit，避免匿名 DB write amplification；
   - authenticated non-admin：返回稳定 404，并写 `admin.access.denied`，不包含 target ID；
   - verified admin mutation：CSRF 失败返回 403；missing/invalid UUID `Idempotency-Key` 返回 400；两者均无 domain mutation；
   - authorized target missing 返回 404，并持久化 command/audit；响应使用现有安全 error envelope，并在 `X-Audit-Event-ID` header 返回 event ID；
   - authorized idempotency mismatch 返回 409 和同样的 audit-event header。

9. **Auth audit transaction**
   - credential-checked login success：Session 创建与 `auth.login/success` audit 在同一 DB transaction；任一失败则不发 Session cookie；
   - credential-checked login failure：actor null、`auth.login/failure`、HMAC IP hash、fixed reason code；不得保存 email/account hash/password；
   - pre-session CSRF rejection和 Redis rate-limit rejection 继续由现有控制/HTTP metrics覆盖，不生成无限 durable rows；
   - logout Session revoke 与 `auth.logout/success` audit 同一 transaction。

10. **Offline role management**
    - CLI 只接受 internal User UUID 和 `user|admin`；
    - role update、全部 active Session revoke 和 `admin.role.set` system audit 在同一 transaction；
    - actor null、actor_role `system`、IP null；
    - output 只含 safe status 和 User UUID，不输出 email、旧/新角色 diff、session count、DB URL 或 secret。

11. **Audit allowlist**
    - event types：`auth.login`、`auth.logout`、`admin.access.denied`、`admin.source_watch.pause`、`admin.source_watch.resume`、`admin.source_failure.retry`、`admin.correction.resolve`、`admin.role.set`、`source.recovery.dispatched`、`source.recovery.completed`、`source.recovery.blocked`、`source.recovery.failed`、`correction.create`；
    - outcomes：`success`、`failure`、`denied`、`not_found`、`conflict`、`accepted`、`replayed`、`no_op`、`blocked`；
    - `safe_details` keys 仅允许：`reason_code`、`result_status`、`source`、`watch_state`、`failure_kind`、`correction_status`、`role`、`recovery_status`；
    - safe detail values 必须来自 event-specific fixed enum；不得写自由文本、email、IP、URL、condition key、SetSpec、source record ID 或 metadata。

12. **IP privacy**
    - `AUDIT_IP_HASH_KEY` 为 required secret，至少 32 bytes，Pydantic `SecretStr/repr=False`；
    - 只接受 canonical IPv4/IPv6；首个有效 proxy client value 不超过 64 chars，否则回退有效 `request.client.host`，再否则不写 hash；
    - 只持久化 HMAC-SHA256 hex；原始 IP 不进入日志、audit、response 或 report；
    - 04C 再把 key 改为 file-backed production secret，不在 04B 实现 prod secret mount。

13. **Correction domain**
    - exact field categories：`title`、`author_name`、`author_affiliation`、`container_title`、`publication_date`、`volume_issue_pages`、`identifier`、`other_bibliographic`；
    - `claimed_value` trimmed 1–500 chars；`reason` trimmed 10–1000 chars；NUL 和非 whitespace control chars 拒绝；
    - status：`pending|accepted|rejected`；
    - rejected resolution 必须有 trimmed 1–500 char note；accepted note optional 0–500；
    - 用户文本作为 inert text 返回，React 默认 escape；不得通过 `dangerouslySetInnerHTML`、自动 linkification 或 HTML/URL action 渲染；
    - accepted/rejected 只更新 correction row，不修改 bibliographic truth。

14. **Metrics compatibility**
    - 保留 Phase 04A 所有 metric names 和 labels；
    - `paper_daily_source_watch_state{state="paused"}` 包含 manual/automatic pause；
    - `paper_daily_source_circuit_open` 只计算 automatic reason `watch_error_threshold|source_global_circuit`，不计算 `admin_manual`；
    - `paper_daily_task_failure_open_total` 聚合 Record Rejection count 加 unresolved Source Run Failure count，仍只使用 bounded source label；
    - Recovery Request、admin command、user、Watch、audit ID 不得成为 Prometheus label。

15. **No live-source expansion**
    - 全部 04B source recovery 验证使用 MockTransport、`paper_daily_test` 和 Redis `/3`–`/5`；
    - `ARXIV_LIVE_ENABLED=false` 保持不变；
    - 不授权任何新的 Crossref/OpenAlex/arXiv live request。

## Data Flow

### Admin Mutation

```text
HTTP request
  -> OptionalAuth / admin access (401 or audited 404)
  -> same-origin + CSRF
  -> UUID Idempotency-Key
  -> build bounded command + HMAC fingerprint
  -> AdminCommand executor transaction
       -> reserve/fetch admin_commands row
       -> lock target row
       -> apply mutation or no-op
       -> append audit_logs row
       -> save safe result
  -> commit
  -> return applied/accepted/replayed/blocked + audit_event_id
```

### Source Recovery

```text
Admin source_failure.retry
  -> create one Recovery Request + set Watch next_run_at=now
  -> HTTP 202 accepted (no broker side effect)
  -> existing source.dispatch_due Beat task
       -> skip disabled/paused/leased Watch
       -> claim Watch + oldest pending Recovery Request
       -> set 600s claim lease + status=dispatched
       -> dispatch source.poll(watch_id, recovery_request_id)
  -> source.poll
       -> validate request still active
       -> acquire existing advisory lock
       -> re-check Watch pause/source circuit
       -> execute existing fixed pending window
       -> complete checkpoint + failure/request status in one DB commit
```

### Correction

```text
Authenticated user + CSRF
  -> validate bounded inert text
  -> get_visible_paper(user_id, paper_id)
  -> create pending correction + audit in one transaction
  -> list only by correction.user_id

Admin resolve
  -> AdminCommand executor
  -> lock pending correction
  -> accepted/rejected status only
  -> append audit
  -> never update Paper metadata
```

## Data Model

Additive/reversible migration `20260801_0007_admin_audit_compliance`, down revision `20260801_0006`.

### `audit_logs`

```text
id BIGINT PK
 event_type VARCHAR(64) NOT NULL
 actor_user_id UUID NULL FK users ON DELETE SET NULL
 actor_role VARCHAR(32) NULL               -- user|admin|system
 target_type VARCHAR(64) NULL
 target_id VARCHAR(128) NULL
 outcome VARCHAR(32) NOT NULL
 request_id VARCHAR(128) NULL
 task_id VARCHAR(128) NULL
 idempotency_key UUID NULL
 ip_hash CHAR(64) NULL
 safe_details JSONB NOT NULL DEFAULT '{}'
 created_at TIMESTAMPTZ NOT NULL
```

Constraints/indexes:

- DB checks for event type, actor role and outcome allowlists；
- `safe_details` must be a JSON object and serialized size <= 1024 bytes；
- indexes on `(event_type, created_at DESC)`、`(actor_user_id, created_at DESC)`、`(target_type, target_id, created_at DESC)`；
- no email/IP/raw-detail index；
- no update/delete application repository or API。

### `admin_commands`

```text
id UUID PK
 actor_user_id UUID NOT NULL FK users
 command_type VARCHAR(64) NOT NULL
 target_type VARCHAR(64) NOT NULL
 target_id VARCHAR(128) NOT NULL
 idempotency_key UUID NOT NULL
 request_fingerprint CHAR(64) NOT NULL
 result_status VARCHAR(64) NOT NULL
 http_status SMALLINT NOT NULL
 audit_log_id BIGINT NOT NULL UNIQUE FK audit_logs
 replay_count INTEGER NOT NULL DEFAULT 0
 created_at TIMESTAMPTZ NOT NULL
 updated_at TIMESTAMPTZ NOT NULL
 UNIQUE(actor_user_id, idempotency_key)
```

Only safe fixed result values are stored. No request body, resolution note, email, IP or source metadata is copied here.

### `source_run_failures`

```text
id BIGINT PK
 source_watch_id BIGINT NULL FK source_watches ON DELETE SET NULL
 source_platform VARCHAR(32) NOT NULL
 error_code VARCHAR(64) NOT NULL
 status VARCHAR(32) NOT NULL              -- open|recovery_requested|resolved
 retryable BOOLEAN NOT NULL DEFAULT true
 attempt_count INTEGER NOT NULL DEFAULT 1
 first_failed_at TIMESTAMPTZ NOT NULL
 last_failed_at TIMESTAMPTZ NOT NULL
 resolved_at TIMESTAMPTZ NULL
 created_at TIMESTAMPTZ NOT NULL
 updated_at TIMESTAMPTZ NOT NULL
```

Constraints/indexes:

- one unresolved Source Run Failure per non-null Watch via partial unique index；
- status/timestamp consistency checks；
- source platform allowlist `crossref|openalex|arxiv|unknown`；
- no exception message、URL、query、condition key、record identifier or payload。

### `recovery_requests`

```text
id UUID PK
 source_run_failure_id BIGINT NOT NULL FK source_run_failures
 source_watch_id BIGINT NOT NULL FK source_watches
 requested_by UUID NOT NULL FK users
 admin_command_id UUID NOT NULL UNIQUE FK admin_commands
 status VARCHAR(32) NOT NULL              -- pending|dispatched|completed|failed|cancelled
 blocked_reason VARCHAR(32) NULL          -- manual_pause|automatic_pause|watch_disabled|source_circuit|claim_lease
 dispatch_attempt_count INTEGER NOT NULL DEFAULT 0
 last_task_id VARCHAR(128) NULL
 last_dispatched_at TIMESTAMPTZ NULL
 completed_at TIMESTAMPTZ NULL
 failed_at TIMESTAMPTZ NULL
 created_at TIMESTAMPTZ NOT NULL
 updated_at TIMESTAMPTZ NOT NULL
```

Constraints/indexes:

- one active request per Source Run Failure where status is `pending|dispatched`；
- lifecycle timestamp consistency checks；
- index `(status, created_at)` for dispatcher；
- only internal scalar IDs enter Celery payload。

### `correction_requests`

```text
id UUID PK
 user_id UUID NOT NULL FK users ON DELETE CASCADE
 paper_id BIGINT NOT NULL FK papers ON DELETE CASCADE
 field_name VARCHAR(32) NOT NULL
 claimed_value VARCHAR(500) NOT NULL
 reason VARCHAR(1000) NOT NULL
 status VARCHAR(16) NOT NULL DEFAULT pending
 resolution_note VARCHAR(500) NULL
 resolved_by UUID NULL FK users ON DELETE SET NULL
 resolved_at TIMESTAMPTZ NULL
 created_at TIMESTAMPTZ NOT NULL
 updated_at TIMESTAMPTZ NOT NULL
```

Constraints/indexes:

- field/status checks use the exact enums above；
- trim/length/status-resolution consistency checks；
- indexes `(user_id, created_at DESC)`、`(status, created_at ASC)`、`paper_id`。

### Existing-table changes

- `users.role` check `user|admin`；default remains `user`；
- no retry/status reinterpretation is added to existing `task_failures`；it remains Record Rejection storage；
- no Paper/checkpoint/identity column is removed or reset。

## Public Contracts

### Admin Read API

```text
GET /api/v1/admin/source-watches?source=&state=&limit=&offset=
GET /api/v1/admin/failures?kind=&status=&source=&limit=&offset=
GET /api/v1/admin/corrections?status=&limit=&offset=
```

Requirements:

- authenticated admin only；
- unauthenticated 401；authenticated non-admin stable 404；
- `limit` 1–100，default 20；`offset >= 0`；
- deterministic order by relevant timestamp descending then ID descending；
- no CSRF/idempotency requirement for GET；
- `Cache-Control: no-store`。

Source Watch response may include only：internal Watch ID、source、watch type、safe scope label、enabled、state、bounded pause reason、poll interval、next run、last attempt/success、consecutive errors、last error code。Safe scope label is Journal display name or product arXiv category code; never expose `condition_key` or SetSpec。

Failure response is a tagged union：

- `record_rejection`：ID、source、error code、attempt count、created time、status `open`、retryable `false`；
- `source_run`：ID、source、error code、status、attempt count、failure timestamps、active Recovery Request safe status；
- never expose `source_record_id`、message、condition、query、URL or payload。

### Admin Mutation API

```text
POST /api/v1/admin/source-watches/{id}/pause
POST /api/v1/admin/source-watches/{id}/resume
POST /api/v1/admin/source-run-failures/{id}/retry
POST /api/v1/admin/corrections/{id}/resolve
```

Every mutation requires：

- verified admin；
- same-origin + authenticated CSRF；
- UUID `Idempotency-Key`；
- bounded JSON body；
- deep AdminCommand execution；
- successful/accepted response includes `status` and `audit_event_id`；retry additionally includes `recovery_request_id` and optional bounded `blocked_reason`。

Status/HTTP contract：

| Scenario | HTTP | Safe result |
|---|---:|---|
| pause applied / already manual-paused | 200 | `paused` / `already_paused` |
| resume applied / already active | 200 | `resumed` / `already_active` |
| retry request created | 202 | `retry_accepted` |
| different key while active request exists | 200 | `retry_already_pending` |
| correction accepted/rejected | 200 | `correction_accepted` / `correction_rejected` |
| same resolution repeated with new key | 200 | `already_resolved` |
| conflicting second resolution | 409 | safe error + `X-Audit-Event-ID` |
| target missing | 404 | safe error + `X-Audit-Event-ID` |
| same key and same fingerprint | original | original body/header; replay_count increments |
| same key but different fingerprint | 409 | safe error; no mutation |
| missing/invalid idempotency key | 400 | safe error; no command/domain row |
| CSRF/origin failure | 403 | safe error; no command/domain row |
| authenticated non-admin | 404 | same not-found semantics; no target disclosure |
| unauthenticated | 401 | existing auth error |

`Idempotency-Key` is added to CORS allowed headers. Admin Web generates one UUID per user intent and retains it across transport retries; a new UUID is generated only after the user explicitly initiates a new action。

### User Correction API

```text
POST /api/v1/corrections
GET  /api/v1/corrections?limit=&offset=
```

- authenticated only；POST requires same-origin + CSRF；
- create body：`paper_id`、exact `field_name` enum、bounded `claimed_value`、bounded `reason`；
- Paper visibility uses existing `get_visible_paper(user_id, paper_id)`；inaccessible Paper returns 404；
- list query always filters `correction_requests.user_id == auth.user.id`；
- response includes correction status and resolution note only for that owner；
- create returns 201 and `Cache-Control: no-store`；list returns no-store；
- no correction field triggers bibliographic mutation。

### Auth Contract

- `UserPublic` adds `role: user|admin` for the current user only；
- generic login failure response remains unchanged；
- login/logout response and cookie behavior remain compatible；
- audit failure during successful login causes transaction rollback and no session cookie。

### CLI

```bash
docker compose --env-file .env -f infra/docker-compose.yml exec -T api \
  python -m app.cli.admin set-role --user-id <uuid> --role admin
```

- explicit role only；no startup/env auto-promotion；
- idempotent same-role result；
- role update revokes active sessions；
- stdout/stderr never includes email、session、password、DB URL、audit key or role diff。

### Web

```text
/admin/sources
/admin/failures
/admin/corrections
/corrections
/privacy
/sources
```

- `/privacy`、`/sources` public/read-only；
- unauthenticated admin pages redirect to `/login`；authenticated non-admin receives not-found UX；
- admin nav only appears when `/auth/me.role == admin`，但 API authorization 仍为权威；
- failure UI 明确区分 Record Rejection 与 Source Run Failure；只有 unresolved Source Run Failure 显示 retry；
- manual pause copy 明确“当前正在运行的同步可以完成，暂停从下一轮生效”；
- correction values/reasons/notes are inert escaped text；
- public pages如实说明公开书目范围、排除数据、cookies/session、HMAC IP audit、correction、retention 现状、Crossref/OpenAlex/arXiv 来源、arXiv attribution 和 live-off 状态。

## Security and Privacy Posture

- Audit row 不含 email、raw IP、password、cookie、authorization、CSRF、query、URL、condition key、SetSpec、source record ID 或 correction text；
- `admin_commands` 不持久化 request body，只保存 HMAC fingerprint 和 fixed result；
- Source failure/recovery tables只保存内部 ID 和 bounded enum/code；
- non-admin 404 不查询或返回 target object；
- correction XSS payload 可作为 inert text round-trip，但不得成为 DOM/URL action；
- compliance scan 必须区分 user-authored correction text 与系统审计数据，不能把用户自由文本误报为 Adapter metadata 泄漏；
- global raw body cap 仍属 04C，04B 只声明 schema-level bounds，不宣称 transport-level byte cap；
- no new dependency is required。

## Failure Modes

| Failure | Required behavior |
|---|---|
| Audit DB insert fails during login success | Roll back Session; no cookie; safe 5xx |
| Admin command concurrent same key | One command/domain mutation/audit; loser returns replay |
| Same key reused for different target/body | 409; no mutation |
| Recovery Request created while manual paused | Remains pending with `manual_pause`; no dispatch |
| Recovery Request created while automatic pause active | Remains pending with `automatic_pause`; dispatch after safe release |
| Watch disabled | Request pending with `watch_disabled`; admin retry does not enable Watch |
| Source circuit opens after dispatch | Existing poll writes automatic pause; request returns pending/blocked without clearing circuit |
| Dispatcher crashes after DB claim, before send | Stale recovery resets claim/request for safe redispatch; checkpoint unchanged |
| Duplicate broker delivery | Advisory lock + active request check; completed request makes zero transport calls |
| Recovery poll exhausts max retries | Request `failed`; Source Run Failure `open`; no automatic infinite loop |
| Normal scheduled poll succeeds before recovery dispatch | Resolve Source Run Failure and complete/supersede active request in same source completion transaction |
| Admin pauses during in-flight success | Current window may commit; manual pause remains set afterward |
| Automatic circuit races manual pause | `admin_manual` wins; no automatic overwrite |
| Correction target Paper inaccessible | 404; no correction/audit row |
| Non-admin guesses admin object ID | Stable 404; denied audit contains no target ID |
| `AUDIT_IP_HASH_KEY` missing/invalid | Startup validation fails naming variable only |
| Compliance dependency unavailable | Scan exits non-zero without printing sensitive values |

## Touchpoints

```text
apps/api/alembic/versions/20260801_0007_admin_audit_compliance.py
apps/api/app/models/{user,task_failure,audit_log,admin_command,source_run_failure,recovery_request,correction_request}.py
apps/api/app/models/__init__.py
apps/api/app/repositories/{audit,admin_commands,admin_queries,corrections,source_failures,watches,sessions}.py
apps/api/app/services/{audit,admin_commands,client_identity,corrections,source_recovery}.py
apps/api/app/dependencies/admin.py
apps/api/app/api/v1/admin/{router,source_watches,failures,corrections}.py
apps/api/app/api/v1/{auth,corrections,router}.py
apps/api/app/schemas/{auth,admin,audit,correction}.py
apps/api/app/tasks/{celery_app,source,maintenance}.py
apps/api/app/services/metrics.py
apps/api/app/core/{config,errors}.py
apps/api/app/main.py
apps/api/app/cli/{__init__,admin}.py
apps/api/tests/{unit,integration,contract}/
apps/web/src/app/(dashboard)/admin/{sources,failures,corrections}/page.tsx
apps/web/src/app/corrections/page.tsx
apps/web/src/app/{privacy,sources}/page.tsx
apps/web/src/components/{admin,corrections,legal}/
apps/web/src/components/{dashboard-nav,papers/paper-detail}.tsx
apps/web/src/lib/api.ts
apps/web/tests/{unit,e2e}/
infra/docker-compose.yml
.env.example
package.json
scripts/compliance-scan.sh
packages/api-client/openapi/openapi.json
packages/api-client/src/schema.d.ts
process/features/paper-daily-mvp/reports/phase-04b-admin-audit-compliance_REPORT_11-08-26.md
process/features/paper-daily-mvp/reports/harness/phase-04b/
```

No Phase 04C production Compose、TLS、backup or request-body implementation is authorized。

## Implementation Checklist

### Stage 0 — Execution Preflight

1. [x] Re-read `process/context/all-context.md`、`process/context/tests/all-tests.md`、Phase 04 umbrella、completed 04A plan/report/harness、commit `ed95a33` and this exact execute anchor。
2. [x] Confirm HEAD/migration start at `20260801_0006`, worktree contains no unapproved tracked changes, and `.agents/`/`skills-lock.json` remain excluded。
3. [x] Snapshot count-only Users by role、Papers、Subscriptions、TaskFailures、SourceWatches by state、source records、feeds and runtime metrics exposure without printing sensitive values。
4. [x] Confirm `ARXIV_LIVE_ENABLED=false`, no active arXiv Watch, and no external-source request is needed。
5. [x] Ensure ignored local `.env` has a cryptographically random `AUDIT_IP_HASH_KEY` of at least 32 bytes; if absent, generate/write it without stdout and never commit it。

### Stage 1 — Migration, Models and Configuration

6. [x] Add reversible migration `20260801_0007_admin_audit_compliance.py` with all tables、constraints、indexes and `users.role` check defined above；write migration-focused tests and complete `0006 -> 0007 -> 0006 -> 0007` on `paper_daily_test`。
7. [x] Add/export SQLAlchemy models for AuditLog、AdminCommand、SourceRunFailure、RecoveryRequest and CorrectionRequest；update Mypy/model metadata coverage。
8. [x] Add required secret `AUDIT_IP_HASH_KEY` to `Settings` with safe validation、`.env.example` and base Compose environment propagation；prove validation errors never print values。
9. [x] Add canonical client-IP parsing and HMAC helpers with unit tests for IPv4、IPv6、invalid/oversize forwarding values、fallback and no-raw-value guarantees。

### Stage 2 — Audit, Auth and Role Administration

10. [x] Implement event/outcome/detail allowlists in `services/audit.py`; reject unknown event/key/value before DB insert and test serialized detail-size bounds。
11. [x] Refactor login transaction ownership so Session + success audit commit atomically, failed credentials write actor-null audit without email/raw IP, and audit failure yields no cookie/session。
12. [x] Add logout audit in the same transaction as Session revoke; preserve current auth responses and CSRF behavior。
13. [x] Add role to `UserPublic` and generated API contract；test only the current authenticated user receives it。
14. [x] Implement `dependencies/admin.py` with unauthenticated 401、audited non-admin 404 and verified-admin result；test no target query or target ID in denied audit。
15. [x] Implement `python -m app.cli.admin set-role` with UUID/role validation、atomic role change + active-session revoke + system audit、idempotent same-role handling and sensitive-output tests。

### Stage 3 — Deep AdminCommand Module

16. [x] Implement typed internal command/result variants and one `execute_admin_command()` interface covering pause、resume、retry and correction resolve；routes may not duplicate command transaction logic。
17. [x] Implement AdminCommand reservation、HMAC request fingerprint、global actor/key uniqueness、same-request replay、mismatch 409、bounded replay count and original-response reconstruction。
18. [x] Implement authorized command error handling so target-missing/conflict audit persists and `X-Audit-Event-ID` is returned without changing the global safe error envelope。
19. [x] Add concurrency integration tests for same-key double-click、different-key no-op、key/body mismatch and rollback on audit/command failure。

### Stage 4 — Watch Admin and Manual-Pause Precedence

20. [x] Add safe paginated source-Watch query/repository/schema with exact source/state filters and safe scope labels；exclude condition keys、SetSpec and raw messages。
21. [x] Implement pause/resume commands without changing `enabled`、subscription bindings、checkpoints or failure counters；test disabled、automatic-paused、manual-paused and already-active states。
22. [x] Update source success/error/circuit finalizers to refresh/lock Watch and preserve `admin_manual`; test an in-flight successful poll and an automatic circuit race cannot clear/overwrite manual pause。
23. [x] Update metrics aggregation so manual pause changes Watch state but not circuit-open gauge；retain exact metric names/labels and add low-cardinality tests。

### Stage 5 — Source Run Failure and Recovery Request

24. [x] Persist one unresolved SourceRunFailure when `source.poll` exhausts max retries, using only stable error code/source/watch ID；upsert repeated exhausted episodes without raw exception text。
25. [x] Add kind-aware admin failure list that combines Record Rejection and Source Run Failure safe projections；retry is exposed only for unresolved retryable Source Run Failure。
26. [x] Implement retry command to create exactly one active RecoveryRequest, set SourceRunFailure to `recovery_requested`, and make the Watch due without clearing pause/circuit/checkpoint state。
27. [x] Refactor due-source claim result to carry optional Recovery Request UUID、set claim lease/status/task ID atomically and dispatch scalar IDs only。
28. [x] Extend `dispatch_task()`/`source.poll` to accept persisted task identity and optional Recovery Request ID while retaining opaque correlation、late ACK、worker-loss rejection and existing max retries。
29. [x] Add pre-transport Recovery Request state validation so stale/duplicate messages for completed/failed/cancelled requests make zero external calls。
30. [x] Complete SourceRunFailure and active RecoveryRequest atomically with source checkpoint success；normal scheduled success may satisfy an outstanding recovery。
31. [x] Extend stale recovery to reset only stale Recovery Request dispatch/lease state and scheduling metadata；never change high-water、pending windows、Papers、Matches or Feeds。
32. [x] Add integration tests for pending/manual pause、automatic pause、disabled Watch、active source circuit、claim crash、duplicate delivery、locked poll、successful recovery and exhausted recovery failure。

### Stage 6 — Corrections and Web/API Contracts

33. [x] Implement correction schemas/repository/service/routes with exact field enum、length/control-char validation、Paper visibility predicate、own-list query、no-store and create audit in one transaction。
34. [x] Implement admin correction list/resolve through AdminCommand with row lock、accepted/rejected rules、same-status no-op、conflicting-status 409 and zero Paper metadata mutation。
35. [x] Register admin/correction routers, add `Idempotency-Key` to CORS allowed headers, regenerate OpenAPI JSON/TypeScript declarations and pass drift/type checks。
36. [x] Add role-aware admin navigation and protected admin Sources/Failures/Corrections pages using safe API fields only；retain one idempotency UUID across browser retries。
37. [x] Add user `/corrections` flow and Paper-detail correction entry；render claimed/reason/resolution text as inert escaped text with no automatic links or HTML execution。
38. [x] Add public `/privacy` and `/sources` pages with accurate data scope、audit/IP hash、cookies、correction、retention、source policy、arXiv attribution and live-off disclosure。
39. [x] Add focused Web unit tests for role navigation、admin status/actions、correction bounds/escaping、public legal copy and 390px no-overflow behavior。

### Stage 7 — Compliance, Full Verification and Acceptance

40. [x] Add `scripts/compliance-scan.sh` and root `pnpm compliance:scan`; scan DB/API/OpenAPI/UI/log/Celery/Redis namespaces count-only, never print matches/secrets, exclude user-authored correction text from metadata-leak heuristics, and exit non-zero on dependency/scan failure。
41. [x] Add `tests/integration/test_phase04b_integration.py` covering migration、auth audit、admin access、AdminCommand、pause precedence、Recovery Request、metrics、correction ownership and database invariants。
42. [x] Run the complete static/unit/contract/integration gate and focused Phase 04B integration using only `paper_daily_test` and Redis `/3`–`/5`。
43. [x] Run `@admin`、`@corrections` and Phase 00–04A representative Playwright tags in an isolated Compose project/database/port with zero enabled external-source Watches；destroy only that isolated project afterward。
44. [x] Run count-only SQL、metrics、OpenAPI、log、Redis and broker/result scans；prove zero forbidden audit/admin/recovery values and unchanged runtime Paper/checkpoint identity counts。
45. [x] Produce risk gate、context snippets、security audit、adversarial validation、verification and review decision harness JSON plus desktop/390px screenshots and the Phase 04B report。
46. [x] Present manual test URLs/actions and evidence to the user；do not mark `✅ VERIFIED` until explicit confirmation。

## Execution Outcome — 2026-08-11

- Implementation, migration, generated contracts, compliance UX and required harness artifacts are complete.
- Static/unit/contract/build gates passed；API integration passed `27` tests in `paper_daily_test` with Redis `/3`–`/5`.
- Full Chromium regression passed `19` tests in isolated project `paper-daily-phase04b-e2e`、database `paper_daily_phase04b_test`、port `18084` with enabled Watches `0`; the project and volumes were destroyed.
- Runtime head is `20260801_0007`; final product counts remain Papers `613`、SourceRecords `639`、Feeds `6`、FeedItems `120`、manual pauses `0`.
- `pnpm compliance:scan` passes with `compliance_scan_failures=0`; no reachable Critical/High security finding remains. Five transitive Node High advisories remain assigned to the Phase 04D launch gate.
- Disclosed concern：after a development runtime restart and before the controlled verification window, two existing Crossref/OpenAlex scheduler polls completed with `processed=0`; no Paper/SourceRecord count changed and arXiv remained live-off. Beat/Worker were stopped for review, then restored only after explicit user acceptance. See `reports/harness/phase-04b/live-source-observation.json`.
- User explicitly accepted Phase 04B and the disclosed scheduler deviation on 2026-08-11. Beat/Worker were restored and verified healthy; one due Crossref Watch completed one page with `processed=0`, and runtime Paper/SourceRecord counts remained unchanged.
- Current phase result is `✅ VERIFIED`; execution commit `9463a32` and UPDATE PROCESS archive are complete. Phase 04C RESEARCH is now unblocked, while 04C EXECUTE still requires fresh approval.

## Test Procedure

### Static and Unit Gate

```bash
pnpm lint
pnpm typecheck
pnpm test
pnpm api:test
pnpm openapi:check
pnpm build
```

### Guarded Integration

```bash
pnpm api:test:integration
./scripts/run-api-integration.sh tests/integration/test_phase04b_integration.py -q
```

Requirements：PostgreSQL database name ends `_test`；app Redis `/3`；broker `/4`；result backend `/5`；`ENVIRONMENT=test`；`ARXIV_LIVE_ENABLED=false`。

### Browser

```bash
pnpm test:e2e --grep @admin
pnpm test:e2e --grep @corrections
pnpm test:e2e --grep @foundation
pnpm test:e2e --grep @crossref
pnpm test:e2e --grep @feeds
pnpm test:e2e --grep @arxiv
```

Use an isolated Compose project, alternate loopback port, `_test` database and independent volumes. Promote the fixture admin through the CLI, which revokes its Session; login again before testing admin routes. Confirm enabled external-source Watches are zero before claiming no live requests。

### Compliance

```bash
pnpm compliance:scan
```

The command outputs check names and integer counts only. Missing DB、Redis、Docker、OpenAPI or parser dependencies is a failure, not a skipped green result。

### Verification Queries

Only bounded enum/count output may be reported：

```sql
SELECT role, count(*) FROM users GROUP BY role ORDER BY role;

SELECT event_type, outcome, count(*)
FROM audit_logs GROUP BY event_type, outcome ORDER BY event_type, outcome;

SELECT count(*) FROM audit_logs
WHERE safe_details::text ~* '(password|cookie|authorization|mailto|api[_-]?key|query=|resumptiontoken|https?://|@)';

SELECT count(*)
FROM audit_logs, LATERAL jsonb_object_keys(safe_details) AS key
WHERE key NOT IN ('reason_code','result_status','source','watch_state',
                  'failure_kind','correction_status','role','recovery_status');

SELECT actor_user_id, idempotency_key, count(*)
FROM admin_commands GROUP BY 1,2 HAVING count(*) > 1;

SELECT source_run_failure_id, count(*)
FROM recovery_requests
WHERE status IN ('pending','dispatched')
GROUP BY source_run_failure_id HAVING count(*) > 1;

SELECT status, count(*) FROM source_run_failures GROUP BY status ORDER BY status;
SELECT status, count(*) FROM recovery_requests GROUP BY status ORDER BY status;
SELECT status, count(*) FROM correction_requests GROUP BY status ORDER BY status;

SELECT count(*) FROM source_watches
WHERE pause_reason_code = 'admin_manual' AND resume_at IS NOT NULL;
```

Before/after snapshots must prove pause/resume/retry did not change Paper、source-record、Revision、relation、Match、Feed or checkpoint high-water/pending values except the deliberately completed fixture window。

## Adversarial Test Matrix

| Dimension | Scenarios |
|---|---|
| Authentication | unauth 401、non-admin 404、revoked session after role change、expired session |
| CSRF/origin | missing/wrong token、cross-site Origin、`Sec-Fetch-Site: cross-site` |
| Idempotency | same key concurrent、same key after response loss、same key different target/body、different key same active recovery |
| Audit privacy | failed login email sentinel、raw IP sentinel、URL/query/credential markers、unknown safe-detail key |
| Admin IDOR | guessed Watch/failure/correction IDs as user and as admin missing target |
| Pause races | in-flight success then manual pause、automatic circuit vs manual pause、manual pause vs recovery task |
| Recovery | disabled Watch、manual/automatic pause、source circuit、stale claim、duplicate broker message、max retry exhaustion |
| Correction | other user's Paper、other user's correction、oversize/control chars、stored XSS payload、conflicting resolution |
| Metrics | manual pause not circuit、resolved failure excluded、no high-cardinality labels |
| Compliance | unavailable dependency、matching secret sentinel、user-authored correction false-positive separation |

Use `vc-security` STRIDE/OWASP review and `vc-scenario` edge-case coverage before review decision. Any Critical/High reachable finding blocks completion。

## Verification Evidence

Required harness files：

```text
process/features/paper-daily-mvp/reports/harness/phase-04b/risk-gate.json
process/features/paper-daily-mvp/reports/harness/phase-04b/context-snippets.json
process/features/paper-daily-mvp/reports/harness/phase-04b/security-audit.json
process/features/paper-daily-mvp/reports/harness/phase-04b/adversarial-validation.json
process/features/paper-daily-mvp/reports/harness/phase-04b/verification.json
process/features/paper-daily-mvp/reports/harness/phase-04b/review-decision.json
```

Required proof：

- migration `0006 -> 0007 -> 0006 -> 0007` and Alembic check；
- login Session/audit atomicity and failed-login privacy；
- CLI role change/session revoke/no-sensitive-output；
- admin 401/404/403/400/409 matrix；
- one same-key AdminCommand/Recovery Request/audit event under concurrent replay；
- key-mismatch 409 and different-key active-recovery no duplicate；
- manual pause precedence race truth table；
- source recovery pending/dispatched/completed/failed and stale-redelivery evidence；
- duplicate completed Recovery Request task makes zero transport calls；
- checkpoint/Paper/source-record/Revision/relation/Match/Feed invariants；
- exact Phase 04A metric names and corrected manual-pause/source-failure semantics；
- correction ownership、XSS inert rendering、length/control-char、resolution conflict evidence；
- DB/API/OpenAPI/UI/log/Celery/Redis count-only compliance evidence；
- desktop and 390px screenshots for admin sources/failures/corrections、user corrections、privacy and sources；
- Phase 00–04A representative regression；
- explicit user confirmation。

## Acceptance Criteria

- [x] Only authenticated admins can access management data；non-admin object guessing returns stable 404。
- [x] Every admin mutation requires CSRF and UUID idempotency key in the defined order。
- [x] Same actor/key/request replays the original result without duplicate domain mutation、audit event or Recovery Request。
- [x] Key reuse with a different command fails 409 without mutation。
- [x] Audit logs contain no email、raw IP、credentials、query、URL、condition key、SetSpec、record identifier、correction text or forbidden metadata。
- [x] Login success Session and audit are atomic；failed login audit has actor null and HMAC IP only。
- [x] Role provisioning is explicit CLI-only and revokes active Sessions。
- [x] Manual pause survives automatic recovery、source success and circuit races；resume does not change user intent or checkpoint。
- [x] Admin retry represents source-window recovery only；Record Rejection is never falsely advertised as exactly retryable。
- [x] Recovery Request uses existing due claim、lease、advisory lock、pause and per-source circuit protections。
- [x] Duplicate/redelivered recovery work is effect-idempotent and completed requests make zero new transport calls。
- [x] Retry/pause/resume preserve Paper identity and checkpoint truth；only successful fixed window completion advances progress。
- [x] Manual pause does not increment `paper_daily_source_circuit_open`；metric names/labels remain low-cardinality compatible。
- [x] Correction create/list is owner-scoped；resolution never mutates bibliographic truth。
- [x] Correction text is bounded、control-safe and rendered as inert escaped text with no link/HTML action。
- [x] Privacy/sources pages accurately describe current behavior、retention limitations、arXiv attribution and live-off state。
- [x] Compliance scan is namespace-aware、count-only and fails closed。
- [x] Source-request boundary reconciled：controlled/isolated verification had zero source requests；the user explicitly accepted the disclosed two pre-window runtime polls；`ARXIV_LIVE_ENABLED=false` remained and no arXiv request occurred。
- [x] Phase 00–04A regressions pass。
- [x] User explicitly confirmed Phase 04B on 2026-08-11 and authorized Beat/Worker restoration。

## Blocker Rules

Phase 04B becomes `🚧 BLOCKED` if any of the following occurs：

- admin recovery requires raw upstream payload、query、URL、condition key、SetSpec or record ID in Celery；
- HTTP mutation must directly dispatch Celery to work；
- same idempotency key can create multiple Recovery Requests or domain mutations；
- manual pause can be cleared/overwritten by source completion、automatic circuit or stale recovery；
- source retry advances/clears checkpoint before successful fixed-window completion；
- audit requires email/raw IP/free text or cannot commit atomically with protected mutation；
- role provisioning is automatic、environment-driven or leaves promoted active Sessions valid；
- correction resolution automatically edits bibliographic truth；
- implementation requires 04C TLS、prod Compose、body-cap or backup work；
- destructive tests target runtime DB/volume or Redis outside `/3`–`/5`；
- any Critical/High reachable security finding or real prohibited-data finding remains；
- required scanner/test dependency is unavailable and no explicit approved equivalent evidence exists。

## Risks and Mitigations

| Risk | Mitigation |
|---|---|
| Source task/admin state race | manual-pause precedence、row refresh/lock、race integration fixtures |
| DB/broker atomic gap | HTTP creates DB-only Recovery Request；existing due scheduler owns dispatch；stale recovery repairs claims |
| Celery duplicate delivery | request state check before transport、advisory lock、fixed-window idempotency |
| Admin command replay ambiguity | actor-global key uniqueness + HMAC canonical fingerprint + original result storage |
| Audit write amplification | no durable anonymous admin-denial rows；rate gates remain before credential audit scope |
| Audit privacy leakage | event/detail allowlists、HMAC IP、no free text、count-only scans |
| Correction stored XSS | inert React render、no HTML/linkification、browser adversarial tests |
| Metrics semantic drift | reason/status-aware aggregation with exact-name regression |
| Scope expansion into exact record refetch | explicit out-of-scope and blocker rule |

## Blast Radius

**Risk level: High.**

Affected surfaces：authentication transaction、session lifecycle、role authorization、database migration、admin mutation、source Watch scheduling、Celery task arguments、source completion、metrics、generated API contracts and public/admin Web routes。

Potential failure impact：privilege escalation、audit gaps、source call storms、stale/manual pause loss、duplicate recovery attempts、checkpoint drift、correction IDOR or sensitive-data leakage。Execution requires manual-first evidence pack and reviewer decision before completion。

Unchanged contracts：Paper identity、DOI/arXiv semantics、subscription matching、Feed immutability、Adapter sanitizer、source pacing、internal metrics exposure model and base Caddy `/metrics` 404。

## Rollback and Recovery

- Migration downgrade is tested only on disposable `paper_daily_test`；do not downgrade runtime after user/admin/correction data exists without a separate approved data-export plan；
- 0007 downgrade removes only 04B tables/constraints and role check，not Phase 00–04A product data；
- if source recovery dispatcher is defective during testing，stop only isolated Beat/Worker，leave Recovery Requests durable，fix/return to PLAN，then resume；
- never delete Recovery Requests or reset checkpoints to make tests pass；
- no production deployment or backup claim is made in this phase。

## Change Management

Any execution-time change to these contracts requires returning to PLAN：

- exact-record retry instead of source-window retry；
- new external source endpoint or live request；
- broker payload containing anything beyond internal scalar IDs；
- alternative manual-pause storage；
- removal/change of audit allowlists；
- new role type；
- automatic Paper correction；
- TLS/body-cap/backup/prod Compose work。

Minor file splits、test fixture placement or internal function names may vary only when external interfaces、data model、ordering、failure semantics and verification evidence remain identical and the deviation is recorded in the report。

## Resume and Execution Handoff

- Feature：`paper-daily-mvp`；
- Historical plan：`process/features/paper-daily-mvp/completed/completed_phase_04b_admin_audit_compliance_PLAN_11-08-26.md`；
- Execution commit：`9463a32`；
- Supporting context：
  - `process/features/paper-daily-mvp/reports/phase-04b-admin-audit-compliance_REPORT_11-08-26.md`；
  - `process/features/paper-daily-mvp/reports/harness/phase-04b/`；
  - `process/context/all-context.md`；
  - `process/context/tests/all-tests.md`；
  - `process/features/paper-daily-mvp/completed/completed_phase_04_production_readiness_PLAN_31-07-26.md`；
  - `process/features/paper-daily-mvp/completed/completed_phase_04a_resilience_observability_PLAN_11-08-26.md`；
  - `process/features/paper-daily-mvp/reports/phase-04a-resilience-observability_REPORT_11-08-26.md`；
  - `process/features/paper-daily-mvp/reports/harness/phase-04a/`；
  - execution commit `ed95a33`。
- RESEARCH：✅ complete；
- INNOVATE：✅ selected Approach 2 + manual precedence Variant A + deep AdminCommand seam；
- PLAN：✅ complete and strictly validated；
- EXECUTE：✅ technically complete and explicitly accepted；
- user acceptance：✅ 2026-08-11，including the disclosed scheduler deviation and Beat/Worker restoration；
- no authorization is granted for 04C/04D；
- Beat and Worker are restored and healthy；normal due polling completed with no errors/data-count drift，and arXiv remains live-off；
- EXECUTE commit and UPDATE PROCESS archive are complete；
- Phase 04C RESEARCH is the next valid state；04C EXECUTE still requires fresh research, plan review and explicit authorization。

## Cursor Plan + RIPER-5 Guidance

This archived file is historical evidence and is no longer an execute anchor. Use it, the Phase 04B report/harness and commit `9463a32` as the verified upstream baseline for Phase 04C research。

Validate this artifact：

```bash
node /home/wangjing/.agents/skills/vc-generate-plan/scripts/validate-plan-artifact.mjs --strict \
  process/features/paper-daily-mvp/completed/completed_phase_04b_admin_audit_compliance_PLAN_11-08-26.md
```

**Next Step**：enter Phase 04C RESEARCH using `process/features/paper-daily-mvp/completed/completed_phase_04c_production_deployment_backup_PLAN_11-08-26.md`. Do not enter 04C EXECUTE without fresh research, destructive-preflight review and explicit approval。
