# Phase 04B 管理、审计、来源恢复、纠错与合规 UX 实施报告

**报告时间**：2026-08-11 20:05 +08:00
**历史计划**：`process/features/paper-daily-mvp/completed/completed_phase_04b_admin_audit_compliance_PLAN_11-08-26.md`
**执行提交**：`9463a32 feat(paper-daily): add admin audit recovery and compliance`
**当前结论**：`✅ VERIFIED` — 实现、技术验证、偏差披露、用户明确验收与 scheduler 恢复均完成。
**用户验收**：用户于 2026-08-11 明确确认 Phase 04B，并授权恢复 Beat/Worker。
**执行状态**：verified plan 已通过 UPDATE PROCESS 归档；Phase 04C RESEARCH 是下一有效状态，但 04C EXECUTE 尚未授权。
**外部来源状态**：`ARXIV_LIVE_ENABLED=false`；隔离测试 project enabled Watches 为 0。开发 runtime 重启后、受控验证窗口开始前，既有 Crossref/OpenAlex scheduler 各完成 1 次 poll，均 `processed=0`；用户接受该偏差后恢复 Beat/Worker，一条 due Crossref Watch 正常完成 1 page、`processed=0`。Paper/SourceRecord counts 始终无变化，未发生 arXiv 请求。详见 `live-source-observation.json`。

## 1. 实现结果

### 1.1 Migration、角色与核心领域表

新增 reversible migration `20260801_0007_admin_audit_compliance.py`：

- `users.role`，只允许 `user|admin`；
- `audit_logs`：固定事件、结果、actor、target、opaque correlation、HMAC IP hash 与小型 JSONB allowlist；
- `admin_commands`：`(actor_user_id, idempotency_key)` 全局唯一、HMAC request fingerprint、原始结果与 replay count；
- `source_run_failures`：来源窗口整体失败，与现有单记录 `task_failures` 分离；
- `recovery_requests`：`pending|dispatched|completed|failed|cancelled`，每个 failure 只允许一个 active request；
- `correction_requests`：严格字段 enum、文本长度、状态和 resolution integrity constraints。

验证结果：

- `0006 -> 0007 -> 0006 -> 0007` 在 `paper_daily_test` 通过；
- `alembic check`：`No new upgrade operations detected`；
- runtime migration head：`20260801_0007`；
- SQLAlchemy metadata 与 migration 完全一致。

### 1.2 隐私安全 Audit 与 Auth 原子性

- `AUDIT_IP_HASH_KEY` 为 required `SecretStr`，至少 32 bytes；本地 ignored `.env` 使用 64-byte 随机值，未输出、未提交。
- client IP 只接受 bounded canonical IPv4/IPv6；Audit 只保存 HMAC-SHA256 digest，不保存 raw IP。
- `services/audit.py` 对 event type、outcome、detail key 和 detail value 使用固定 allowlist；未知值在 insert 前拒绝。
- 登录成功 Session 与 `auth.login/success` 同 transaction；audit persistence failure 时没有新增 Session/cookie。
- 失败登录 actor 为 null，safe details 只有 `invalid_credentials`，不保存 email、用户名或凭据。
- Logout Session revoke 与 audit 同 transaction；audit failure 时 Session 保持有效。
- 非 admin 访问管理 API 返回稳定 404，并写 `admin.access.denied`；不查询或记录目标 ID。
- `UserPublic` 只对当前登录用户增加 `role`。

### 1.3 CLI-only 角色管理

新增：

```bash
docker compose --env-file .env -f infra/docker-compose.yml exec -T api \
  python -m app.cli.admin set-role --user-id <uuid> --role admin
```

行为：

- 只接受 User UUID 和 `user|admin`；
- 不支持 startup/env 自动晋升；
- role 变化与全部 active Session revoke 原子提交；
- same-role 命令为 audited no-op；
- stdout/stderr 只含 UUID 与固定状态，不含 email、password、Session、DSN 或 audit key。

### 1.4 Deep AdminCommand seam

所有 admin mutation 统一进入 `execute_admin_command()`：

1. canonical command + HMAC fingerprint；
2. PostgreSQL transaction advisory lock；
3. actor-global idempotency lookup；
4. domain row lock/mutation；
5. privacy-safe audit；
6. AdminCommand + optional RecoveryRequest；
7. one transaction commit；
8. replay reconstructs original status/audit/recovery ID。

已验证：

- 20 个同 actor/key 并发请求只产生 1 个 command 与 1 个 mutation audit，`replay_count=19`；
- 同 key/同 fingerprint 返回相同 body/header；
- 同 key/不同 command 返回 409，不修改 domain；
- 不同 key 对已有 active Recovery Request 返回 `retry_already_pending`，不创建第二个 request；
- missing target/conflict 使用 safe 404/409 与 `X-Audit-Event-ID`；
- command audit persistence failure 回滚 Watch mutation 和 AdminCommand。

### 1.5 Watch 管理与人工 pause 优先级

新增 admin Watch list/filter 与 pause/resume：

- 只返回 Watch ID、source、watch type、safe scope label、enabled/state、bounded pause reason、poll interval、last attempt/success、consecutive errors 和 safe error code；
- 不返回 `condition_key`、SetSpec、URL、query、record ID 或 raw message；
- manual pause 使用 `paused_at=now`、`resume_at=NULL`、`pause_reason_code=admin_manual`；
- resume 清除 pause 并使 Watch due，但不修改 `enabled`、subscription binding、checkpoint 或 failure counter；
- Web 对 disabled Watch 显示“用户意图未启用”，不提供无意义 pause 操作。

Source finalizer 现在在写 pause 前 refresh + row lock：

- in-flight successful window 可按既有语义完成并推进 checkpoint；
- concurrent manual pause 保留；
- automatic circuit/error/success/stale recovery 均不能覆盖 `admin_manual`；
- manual pause 计入 Watch paused state，但不计入 `paper_daily_source_circuit_open`。

### 1.6 Source Run Failure 与 durable Recovery Request

- `TaskFailure` 保持 Record Rejection：diagnostic、`retryable=false`、不承诺精确重放。
- `SourceRunFailure` 表达 `source.poll` 在 max retries 后的来源窗口失败，只保存 source、Watch ID、stable error code、attempt/timestamps。
- Admin retry 只持久化 Recovery Request 并设置 Watch due；HTTP route 不直接发送 Celery。
- `source.dispatch_due` 在同一 DB transaction claim Watch/Recovery、写 lease、`dispatched`、stable task ID 和 system audit；commit 后才派发 scalar IDs。
- `source.poll` 在 transport 前验证 Recovery Request active state；completed/failed/cancelled 或 duplicate message 返回 `recovery_inactive`，零 transport。
- manual/automatic pause、disabled Watch、source circuit 和 stale claim 都保持 request pending 并写 bounded blocker。
- successful fixed window 原子完成 checkpoint、SourceRunFailure 和 RecoveryRequest；normal scheduled poll 也可满足 outstanding recovery。
- stale dispatched request 只重置 dispatch/lease/scheduling state，不改变 high-water/pending window 或业务数据。

覆盖状态：

```text
pending -> dispatched -> completed
stale dispatched -> pending / claim_lease
source circuit -> pending / source_circuit
manual pause -> pending / manual_pause
disabled Watch -> pending / watch_disabled
max retry -> failed; SourceRunFailure returns open
completed duplicate -> recovery_inactive; zero transport
```

### 1.7 Correction API 与 inert-text UX

用户 API：

- `POST /api/v1/corrections`：authenticated + CSRF；
- `GET /api/v1/corrections`：owner-scoped + paginated + no-store；
- exact field enum，claimed value 1–500，reason 10–1000，control-character rejection；
- Paper 必须经过现有 `get_visible_paper(user_id, paper_id)`；不可见/不存在统一 404；
- create 与 `correction.create` audit 同 transaction。

Admin：

- paginated correction list；
- accepted/rejected 通过 AdminCommand + row lock；
- rejected 必须有 bounded resolution note；
- same status 新 key 为 no-op，conflicting status 为 409；
- 无论 accepted/rejected，Paper title、authors、identity、source records 均不修改。

Web：

- `/corrections` 用户提交与历史；
- Paper detail 增加纠错入口和 `paper_id` 预填；
- `/admin/sources`、`/admin/failures`、`/admin/corrections`；
- admin action 在 transport 不确定时保留同一 idempotency UUID；
- `<img onerror>`、`<script>` payload 在 user/admin UI 只显示为 inert escaped text，实际 DOM image/script count 为 0。

### 1.8 Privacy、Sources 与 compliance scan

新增公共页面：

- `/privacy`：当前 MVP 的账户、Session、CSRF、公开书目、audit/IP hash、correction、retention 和 deletion truth；
- `/sources`：Crossref/OpenAlex/arXiv 来源边界、官方链接、Adapter allowlist/denylist、arXiv attribution 与 live-off disclosure。

新增：

```bash
pnpm compliance:scan
```

扫描是 count-only、fail-closed，覆盖：

- DB audit allowlist、IP digest、duplicate command/recovery 和 pause integrity；
- admin/recovery schema forbidden columns；
- internal/host metrics exposure、public pages 和 unauth admin 401；
- OpenAPI admin/correction banned fields；
- Redis `/0`–`/5` marker scan；
- API/Worker/Beat logs；
- exact audit key 与 production secret regex；
- Node/Python dependency scanner availability and result。

最终 `compliance_scan_failures=0`。

## 2. 验证结果

| 门禁 | 结果 |
|---|---|
| `pnpm typecheck` | PASS；TS + Mypy 133 files |
| `pnpm lint` | PASS；ESLint + Ruff + format |
| Web unit | PASS；17 |
| API unit/contract | PASS；74；27 integration deselected |
| Full API integration | PASS；27；`paper_daily_test` + Redis `/3`–`/5` |
| Phase 04B focused integration | PASS；7 |
| OpenAPI drift | PASS |
| Next production build | PASS；16 routes |
| Migration round-trip | PASS；`0006 -> 0007 -> 0006 -> 0007` |
| Alembic check | PASS；no new operations |
| Full Chromium | PASS；19 |
| Isolated Compose browser | PASS；project `paper-daily-phase04b-e2e`, DB `paper_daily_phase04b_test`, port `18084`, enabled Watches `0`, destroyed with volumes |
| Compliance scan | PASS；failure count 0 |
| Python dependency audit | PASS；0 vulnerabilities |
| Node audit | 0 Critical；5 High transitive advisories documented for 04D |
| Bandit | one B405 false positive；actual parser is `defusedxml.ElementTree.fromstring` |
| Browser page errors | 0 |
| XSS DOM elements | user 0 / admin 0 |

## 3. Data、Audit 与运行时结果

最终 runtime count-only snapshot：

```text
Migration 20260801_0007
Users 7; Admins 0
Papers 613
PaperSourceRecords 639
SourceWatches 8; manual pauses 0
TaskFailures 0
SourceRunFailures 0
RecoveryRequests 0
CorrectionRequests 0
AdminCommands 0
AuditLogs 13
DailyFeeds 6
FeedItems 120
ARXIV_LIVE_ENABLED=false
```

临时 admin/user、correction XSS fixture、Session 和 AdminCommand 已清理；audit 保持 append-only，actor FK 按设计变为 null。Paper、SourceRecord、Feed counts 与 Phase 04B entry snapshot一致。

Privacy/compliance count：

```text
audit unsafe detail rows 0
audit unknown detail key rows 0
invalid HMAC IP rows 0
duplicate admin commands 0
duplicate active recoveries 0
invalid manual pauses 0
OpenAPI banned admin fields 0
Redis sensitive marker hits 0
runtime log sensitive marker hits 0
production secret pattern hits 0
exact audit key source hits 0
host /metrics 404; internal /metrics 200
```

## 4. Security Review

`vc-security` STRIDE/OWASP review found：

- reachable Critical：0；
- reachable High：0；
- broken access control、CSRF、IDOR、audit repudiation、XSS、SQL injection、secret disclosure and recovery integrity gates all pass；
- no user-supplied URL fetch or new SSRF surface；
- all list endpoints bounded to `limit <= 100`；
- audit/admin/recovery payloads use scalar identifiers and fixed enums only。

Dependency scanner debt：

- pnpm reports five High advisories：brace-expansion/js-yaml development/build paths and nanoid through Next/PostCSS build tooling；
- no Phase 04B request path invokes those vulnerable generators/parsers；
- Phase 04D remains the mandatory zero-Critical/High launch gate and may not claim production launch readiness while they remain。

## 5. Plan Deviations and Concerns

### 5.1 Disclosed scheduler deviation

After rebuilding the development runtime, Beat/Worker remained active long enough for two **pre-existing enabled** Watches to run：

- Crossref Watch：1 page，processed 0，failed 0；
- OpenAlex Watch：1 incremental page，processed 0，failed 0；
- external host strings were not logged；
- Paper count stayed 613；SourceRecord count stayed 639；
- arXiv Watches stayed disabled and `ARXIV_LIVE_ENABLED=false`。

This was not required by Phase 04B and conflicts with the cleanest interpretation of “no real source request during 04B”. Mitigation：

1. Beat and Worker were stopped；
2. controlled verification window after stop had `source.poll` log count 0；
3. full browser suite was repeated in isolated Compose with enabled Watches 0；
4. no new record or checkpoint evidence was produced by those polls。

Because the request already occurred, it cannot be erased. The user explicitly reviewed and accepted this disclosed deviation on 2026-08-11；Phase 04B may therefore be marked verified without rewriting the historical evidence。

### 5.2 Runtime scheduler state

用户明确授权后，Beat and Worker 已恢复。7 个 Compose services 运行，API/Web/Worker healthy，Beat running。恢复后的 scheduled recovery 返回 `resumed=0, rescheduled=1`；随后 due dispatcher 派发 1 个 Crossref poll，1 page、processed 0、failed 0；下一轮 dispatch 为 0。paused Watches、open SourceRunFailures、active RecoveryRequests 均为 0，Paper 613、SourceRecords 639 保持不变，arXiv live-off。

### 5.3 Out-of-scope work preserved

No 04C/04D implementation was entered：

- no TLS/prod Caddy/body cap；
- no backup/restore；
- no production Compose or VPS/domain work；
- no image scanner launch gate；
- no continuous arXiv live；
- no bibliographic correction auto-write。

## 6. Manual Review URLs and Actions

Public：

- `http://127.0.0.1:8080/privacy`
- `http://127.0.0.1:8080/sources`

Authenticated user：

- `http://127.0.0.1:8080/corrections`
- open a visible Paper detail and use “报告书目信息问题”

Admin after CLI provisioning and re-login：

- `http://127.0.0.1:8080/admin/sources`
- `http://127.0.0.1:8080/admin/failures`
- `http://127.0.0.1:8080/admin/corrections`

Review checklist presented to the user：

1. verify public copy accurately states no automatic retention/deletion and arXiv live-off；
2. verify ordinary user cannot load admin data；
3. verify source rows expose safe labels only；
4. pause/resume an enabled Watch and confirm audit ID while preserving `enabled`；
5. verify Record Rejection has no generic retry action；
6. verify correction text is visibly escaped and resolution does not alter Paper metadata；
7. review the disclosed pre-window scheduler deviation and decide whether it is accepted。

User outcome：Phase 04B and the disclosed deviation were explicitly accepted on 2026-08-11；Beat/Worker restoration was explicitly authorized and verified。

## 7. Evidence Index

Harness：`process/features/paper-daily-mvp/reports/harness/phase-04b/`

Core files：

- `risk-gate.json`
- `context-snippets.json`
- `security-audit.json`
- `adversarial-validation.json`
- `verification.json`
- `review-decision.json`
- `migration-roundtrip.txt`
- `compliance-scan.txt`
- `runtime-final-counts.json`
- `live-source-observation.json`
- `browser-evidence.json`
- dependency/security/privacy scan JSON files
- desktop and 390px screenshots

## 8. Closeout State

Phase 04B implementation、technical verification、explicit user acceptance and Beat/Worker restoration are complete。Current state：`✅ VERIFIED`。

Next valid actions：

1. Phase 04B execution commit `9463a32` and UPDATE PROCESS archive are complete；
2. begin Phase 04C RESEARCH using the archived 04B plan/report/harness as upstream evidence；
3. do not enter Phase 04C EXECUTE without fresh research, destructive-preflight review and explicit authorization。

No push or Phase 04C execution is implied by this archive transition。
