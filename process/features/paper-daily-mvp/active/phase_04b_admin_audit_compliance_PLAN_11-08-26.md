# Phase 04B：管理、审计、纠错与合规 UX

**Date**: 2026-08-11
**Complexity**: COMPLEX — Phase 04 subphase
**Status**: ⏳ PLANNED
**Parent**: `phase_04_production_readiness_PLAN_31-07-26.md`
**Depends on**: Phase 04A `✅ VERIFIED`
**Execute anchor**: `process/features/paper-daily-mvp/active/phase_04b_admin_audit_compliance_PLAN_11-08-26.md`
**Report target**: `process/features/paper-daily-mvp/reports/phase-04b-admin-audit-compliance_REPORT_11-08-26.md`
**Harness target**: `process/features/paper-daily-mvp/reports/harness/phase-04b/`

## Overview

在 04A 可观测且可恢复的来源运行层之上，建立最小但完整的管理员权限、隐私安全审计、幂等重试、用户纠错和来源/隐私说明。所有管理 mutation 必须 admin + CSRF + idempotency，并返回可追踪但不泄密的审计事件 ID。

## Phase Completion Rules

本阶段只有在 Integration、Manual、Data Verification、Error Handling、User Confirmation 和 Phase 00–04A 回归全部通过时才可标记 `✅ VERIFIED`。

状态：`⏳ PLANNED` / `🔨 CODE DONE` / `🧪 TESTING` / `✅ VERIFIED` / `🚧 BLOCKED`。

## Scope

### In Scope

- admin dependency 和离线角色管理 CLI；
- 持久 privacy-safe `audit_logs`；
- admin Watch/TaskFailure 列表、pause/resume/retry；
- retry idempotency/replay safety；
- 认证成功/失败、管理 mutation 和纠错状态变更审计；
- 用户 correction request；
- `/privacy`、`/sources`、纠错和 admin Web 页面；
- 四层合规扫描脚本初版。

### Out of Scope

- TLS、prod Compose、request-body cap 和备份（04C）；
- 外部邮件通知或客服工单系统；
- 自动接受纠错或修改 bibliographic truth；
- 超级管理员、多租户组织角色或 OAuth；
- 持续 arXiv live。

## Approved Architecture Decisions

1. **复用 `users.role`**：限定 `user | admin`，不新增权限服务。
2. **离线提权**：新增显式 CLI，按内部 User UUID 设置角色；禁止环境变量启动时自动提权，禁止在日志输出邮箱或 token。
3. **非 admin 行为**：管理 API 对已认证非 admin 返回稳定 404，避免暴露对象存在；未认证仍为 401。
4. **Audit allowlist**：审计只保存事件类型、actor UUID、target type/opaque ID、outcome、request/task ID、HMAC IP hash 和严格 allowlisted safe details。
5. **失败登录隐私**：actor 为空，不保存邮箱、用户名、密码或原始 IP；只保存 HMAC IP hash 和 outcome/code。
6. **幂等管理 mutation**：客户端提供 UUID `Idempotency-Key`；相同 actor/action/key 重放返回原 audit event/result，不重复派发任务。
7. **安全 retry**：TaskFailure retry 只重新进入已有 idempotent task path，消息只含内部标量 ID；不得保存或重放原始 payload。
8. **纠错不是自动修改**：用户提交 field/value/reason 后状态为 pending；管理员 accept/reject 只更新请求状态和审计，不自动覆盖 Paper metadata。
9. **自由文本边界**：字段 allowlist，值和 reason 严格限长，React escaped render，不允许 HTML/URL action。
10. **复用 04A pause 合同**：自动 pause 使用 `resume_at` 非空并由 recovery 到期释放；管理员手动 pause 使用 `resume_at=NULL`、bounded `pause_reason_code=admin_manual`，因此自动恢复不得清除。管理员 resume 原子清除 pause 字段并把 `next_run_at` 设为当前时刻，但如果 per-source Redis circuit 仍打开，后续 poll 可以安全重新进入自动 pause。
11. **Admin retry 不绕过来源保护**：TaskFailure retry 只能派发既有 scalar-ID task path，必须继续经过 04A advisory lock、claim lease、per-Watch pause 和 per-source circuit；不得清零 checkpoint、failure burst 或伪造成功。

## Touchpoints

```text
apps/api/alembic/versions/20260801_0007_admin_audit_compliance.py
apps/api/app/models/{user,task_failure,audit_log,correction_request}.py
apps/api/app/repositories/{audit,admin,corrections,watches}.py
apps/api/app/services/{audit,admin,recovery,corrections,compliance}.py
apps/api/app/dependencies/admin.py
apps/api/app/api/v1/admin/
apps/api/app/api/v1/corrections.py
apps/api/app/api/v1/auth.py
apps/api/app/schemas/{admin,audit,correction}.py
apps/api/app/cli/admin.py
apps/api/tests/{unit,integration,contract}/
apps/web/src/app/(dashboard)/admin/
apps/web/src/app/corrections/
apps/web/src/app/{privacy,sources}/
apps/web/src/components/{admin,legal,corrections}/
apps/web/tests/{unit,e2e}/
scripts/compliance-scan.sh
.env.example
packages/api-client/openapi/openapi.json
packages/api-client/src/schema.d.ts
```

## Public Contracts

### Admin API

```text
GET  /api/v1/admin/source-watches?source=&state=&limit=&offset=
POST /api/v1/admin/source-watches/{id}/pause
POST /api/v1/admin/source-watches/{id}/resume
GET  /api/v1/admin/task-failures?status=&source=&limit=&offset=
POST /api/v1/admin/task-failures/{id}/retry
GET  /api/v1/admin/corrections?status=&limit=&offset=
POST /api/v1/admin/corrections/{id}/resolve
```

Mutation requirements:

- authenticated admin；
- same-origin + CSRF；
- UUID `Idempotency-Key` header；
- bounded JSON body；
- response contains `audit_event_id` and safe status only。

### User API

```text
POST /api/v1/corrections
GET  /api/v1/corrections
```

Users can create/list only their own requests. Paper visibility/ownership follows existing Paper access rules.

### Web

```text
/admin/sources
/admin/task-failures
/admin/corrections
/corrections
/privacy
/sources
```

`/privacy` and `/sources` are public read-only pages. Admin routes redirect unauthenticated users and show not-found semantics to non-admin users.

### CLI

```bash
docker compose ... exec api python -m app.cli.admin set-role \
  --user-id <uuid> --role admin
```

CLI output must not print email, session, password, DB URL or role-change diff beyond safe status and User UUID.

## Data Model

Additive migration `20260801_0007_admin_audit_compliance`:

```text
audit_logs
  id BIGINT PK
  event_type VARCHAR(64)
  actor_user_id UUID NULL FK users
  actor_role VARCHAR(32) NULL
  target_type VARCHAR(64) NULL
  target_id VARCHAR(128) NULL
  outcome VARCHAR(32)
  request_id VARCHAR(128) NULL
  task_id VARCHAR(128) NULL
  idempotency_key UUID NULL
  ip_hash VARCHAR(64) NULL
  safe_details JSONB NOT NULL DEFAULT '{}'
  created_at TIMESTAMPTZ

correction_requests
  id UUID PK
  user_id UUID FK users
  paper_id BIGINT FK papers
  field_name VARCHAR(32)
  claimed_value VARCHAR(500)
  reason VARCHAR(1000)
  status VARCHAR(16)
  resolution_note VARCHAR(500) NULL
  resolved_by UUID NULL FK users
  resolved_at TIMESTAMPTZ NULL
  created_at / updated_at TIMESTAMPTZ
```

Extensions:

```text
task_failures.status open|retrying|resolved
task_failures.last_retry_at TIMESTAMPTZ NULL
task_failures.resolved_at TIMESTAMPTZ NULL
task_failures.retry_task_id VARCHAR(128) NULL
```

Constraints/indexes:

- `users.role` check `user | admin`;
- audit idempotency unique on `(actor_user_id, event_type, idempotency_key)` when key exists;
- correction status check `pending | accepted | rejected`;
- correction field allowlist defined in schema and DB check;
- indexes for admin pagination/status/time only; no raw email/IP index.

## Implementation Checklist

### Stage 0 — Preflight

- [ ] Re-read `process/context/all-context.md`, `process/context/tests/all-tests.md`, parent plan, execution commit `ed95a33`, completed 04A plan and 04A report/harness; verify migration head starts at `20260801_0006`.
- [ ] Re-scan current auth/session/ownership/task failure patterns.
- [ ] Confirm `AUDIT_IP_HASH_KEY` secret-loading strategy will be finalized in 04C; local ignored `.env` is allowed for 04B development only.
- [ ] Snapshot audit/correction/task failure counts and runtime user/subscription/Paper counts.
- [ ] Confirm no live source access is required.

### Stage 1 — Schema, Admin Dependency and Audit Core

- [ ] Add migration 0007, model exports and reversible downgrade.
- [ ] Add `require_admin` dependency and role-check tests.
- [ ] Implement audit service with event/detail allowlist and HMAC IP hash.
- [ ] Integrate auth success/failure audit without email/raw IP.
- [ ] Add offline role CLI and tests proving no sensitive output.

### Stage 2 — Admin Source and Failure Operations

- [ ] Add paginated source Watch and TaskFailure repositories/schemas/routes.
- [ ] Implement manual pause/resume using 04A pause state without changing subscription bindings/checkpoints; manual pause uses `resume_at=NULL` and must survive automatic recovery.
- [ ] Implement idempotent TaskFailure retry through existing task names and scalar IDs; retry must honor active Watch/source circuits and must not clear source failure counters.
- [ ] Audit every intent/outcome, including replay, denied, missing and failed dispatch.
- [ ] Test non-admin 404, missing CSRF 403, cross-site 403, replay and concurrent double-click.

### Stage 3 — Corrections and Compliance Pages

- [ ] Add correction create/list/resolve services and routes.
- [ ] Add Web user/admin correction flows with escaped text and bounded forms.
- [ ] Add `/privacy` and `/sources` with actual Phase 00–04 contracts, arXiv attribution and live-off disclosure.
- [ ] Add admin source/failure pages with safe status only; no condition query/SetSpec/raw error message.
- [ ] Add initial `scripts/compliance-scan.sh` for DB/API/UI/log checks in count-only mode.

### Stage 4 — Verification and User Acceptance

- [ ] Run migration round-trip on `paper_daily_test`.
- [ ] Run auth/admin/CSRF/IDOR/XSS/replay/injection matrices.
- [ ] Verify audit safe_details schema and zero forbidden values.
- [ ] Verify retry/pause/resume idempotency and unchanged checkpoint/Paper counts.
- [ ] Run static/unit/contract/integration/E2E and Phase 00–04A regressions.
- [ ] Produce report/harness and receive explicit user confirmation.

## Test Procedure

```bash
pnpm lint
pnpm typecheck
pnpm test
pnpm api:test
pnpm api:test:integration
pnpm openapi:check
pnpm build
pnpm test:e2e --grep @admin
pnpm test:e2e --grep @corrections
pnpm test:e2e --grep @crossref
pnpm test:e2e --grep @arxiv
```

The `@admin` and `@corrections` tags are created in this subphase.

### Verification Queries

```sql
SELECT event_type, outcome, count(*)
FROM audit_logs GROUP BY event_type, outcome ORDER BY event_type, outcome;

SELECT count(*) FROM audit_logs
WHERE safe_details::text ~* '(password|cookie|authorization|mailto|api[_-]?key|query=|resumptiontoken)';

SELECT status, count(*) FROM correction_requests GROUP BY status;

SELECT status, count(*) FROM task_failures GROUP BY status;
```

Only counts and bounded safe enum values may be reported.

## Verification Evidence

Required:

- migration 0007 round-trip;
- admin/non-admin/unauthenticated/CSRF/IDOR matrix;
- idempotency replay evidence with one audit event and one dispatched retry;
- manual-pause-versus-auto-recovery truth table and active-global-circuit retry behavior;
- exact 04A metric names/state transitions remain low-cardinality during admin pause/resume/retry;
- auth audit privacy scan;
- correction XSS/length/ownership evidence;
- DB/API/UI/log/Celery/Redis forbidden-value count-only scans;
- screenshots for desktop and 390px admin/correction/privacy/source pages;
- regression and user confirmation.

## Acceptance Criteria

- [ ] Only admin users can access management data or mutations.
- [ ] All management mutations require CSRF and idempotency key.
- [ ] Replay/double-click does not duplicate retry or state changes.
- [ ] Audit logs contain no email, raw IP, credentials, query, URL or forbidden metadata.
- [ ] Pause/resume/retry preserves checkpoint and Paper identity.
- [ ] Correction text is bounded, escaped, owned and never auto-applied.
- [ ] Privacy/sources/arXiv attribution accurately describe current behavior.
- [ ] Compliance scan is count-only and fails closed.
- [ ] Phase 00–04A regressions pass.
- [ ] User explicitly confirms 04B.

## Blocker Rules

Block if role provisioning is automatic/implicit, audit needs raw sensitive fields, retries cannot be idempotent, admin actions require metadata payloads, correction resolution mutates bibliographic truth automatically, or 04C infra work becomes necessary.

## Blast Radius

High: authentication, user role, admin mutation, task dispatch, new database tables and public legal pages. Any auth/ownership regression blocks completion.

## Resume and Execution Handoff

- 04A is verified and archived at `process/features/paper-daily-mvp/completed/completed_phase_04a_resilience_observability_PLAN_11-08-26.md`; execution commit `ed95a33` is the source-resilience baseline.
- Begin with a fresh RESEARCH pass over auth/session/TaskFailure drift and the actual 04A pause/circuit/recovery implementation.
- This file becomes the only valid 04B execute anchor only after that research is reviewed and the user explicitly approves EXECUTE.
- Execution receives no authorization for TLS, backup or production Compose.
- After verification: execution commit → UPDATE PROCESS → archive → select 04C.

## Cursor Plan + RIPER-5 Guidance

**Next Step**: enter Phase 04B RESEARCH. Reconfirm admin/audit scope against migration `0006` and 04A runtime contracts, then pause for a new execution approval; do not execute yet.
