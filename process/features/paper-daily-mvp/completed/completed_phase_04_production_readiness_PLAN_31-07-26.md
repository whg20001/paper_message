# Phase 04：生产就绪子程序编排

**Date**: 2026-07-31
**Last revised**: 2026-08-14 after verified Phase 04D causal-closure closeout
**Complexity**: COMPLEX — Phase Program Stage 04 umbrella
**Status**: ✅ VERIFIED — 04A–04D verified with reports/harness, user approval and completed plan archives
**Parent**: `paper_daily_mvp_PROGRAM_PLAN_31-07-26.md`
**Depends on**: Phase 03 `✅ VERIFIED`
**Execution rule**: This umbrella is not an EXECUTE anchor. Select exactly one 04A–04D child plan.
**Final report target**: `process/features/paper-daily-mvp/reports/phase-04-production_REPORT_31-07-26.md`

## Quick Links

- [Context and Goals](#context-and-goals)
- [Phase Completion Rules](#phase-completion-rules)
- [Approved Research Decisions](#approved-research-decisions)
- [Phased Delivery Plan](#phased-delivery-plan)
- [Public Contracts](#public-contracts)
- [Verification Strategy](#verification-strategy)
- [Resume and Execution Handoff](#resume-and-execution-handoff)

## Context and Goals

Phase 00–03 已形成可用产品闭环，但当前运行形态仍是 loopback HTTP 开发环境，不是生产可上线系统。Phase 04 将生产弹性、管理与合规、独立生产部署、最终上线验证拆成四个独立绿灯，避免一次巨型 EXECUTE 同时修改任务、权限、数据库和代理。用户已明确移除 backup/restore 范围；Phase 04 不再提供灾难恢复保证。

最终目标：

- 单一来源故障不会丢 checkpoint、产生重复或阻塞其他来源；
- 管理员可审计地查看、暂停、恢复和重试；普通用户不可访问管理数据；
- 用户可查看隐私/来源说明并提交安全的纠错请求；
- 隔离 staging 具备独立 Production Compose、HTTPS、安全 headers、request-body cap、file-backed Secret、dedicated migration 和最小权限容器；
- 全套自动化、故障注入、生产环境重启恢复、合规扫描和用户服务器就绪确认形成可审计证据；不宣称 backup/restore、RPO 或 RTO。

### Out of Scope

- 真实 VPS/域名上线和 DNS 变更；
- 多节点 HA、Kubernetes、Kafka、集中式搜索、自动扩缩容；
- 付费 Sentry/监控平台；
- 邮件或即时消息通知；
- 持续 arXiv live enablement。该能力仍需单独返回 PLAN。
- backup/restore、灾难恢复、RPO 或 RTO；如未来需要，必须建立独立计划。

## Phase Completion Rules

每个 04A–04D 子阶段只有在以下证据全部完成时才可标记 `✅ VERIFIED`：

1. **Integration Test** — 与现有 API、任务、数据库、Web 或 infra 真实协作；
2. **Manual Test** — 操作者或用户能完成该阶段规定的动作；
3. **Data Verification** — SQL、API、metrics、备份或容器状态证明结果持久且幂等；
4. **Error Handling** — 失败、重放、越权、资源中断或错误输入按计划 fail closed；
5. **User Confirmation** — 用户明确确认该子阶段结果；
6. **Regression Check** — 与 Phase 00–03 重叠的最窄代表性表面保持绿色。

状态：`⏳ PLANNED` / `🔨 CODE DONE` / `🧪 TESTING` / `✅ VERIFIED` / `🚧 BLOCKED`。

不得因 build、HTTP 200、文件存在或单一 fixture 通过而标记 `✅ VERIFIED`。

## Approved Research Decisions

用户选择方案 A，批准以下计划形态与默认边界：

1. **分阶段执行**：Phase 04 拆为 04A、04B、04C、04D；每个子阶段分别 RESEARCH/PLAN/EXECUTE/VERIFY/UPDATE PROCESS。
2. **现有弹性优先复用**：Crossref/OpenAlex/arXiv 已有 single-flight、`Retry-After`、指数退避和 jitter。04A 扩展 source policy/circuit/recovery，不重复实现或削弱既有合同。
3. **隔离 staging 优先**：没有真实域名、VPS 或远程备份目标时，只实现参数化生产配置并在独立 project/端口/卷中验证。
4. **arXiv 保持 fail closed**：所有 Phase 04 自动化和 staging 使用 `ARXIV_LIVE_ENABLED=false`；不得通过 Phase 04 静默授权持续采集。
5. **监控选择**：先实现内部 Prometheus 格式指标，不接 Sentry；禁止 DOI、Paper ID、用户 ID、邮箱或完整外部 URL 等高基数/敏感标签。
6. **破坏性操作隔离**：migration、故障注入、备份恢复、磁盘演练和 prod smoke 只可使用显式 disposable project/database/volume。
7. **依赖现状**：Python 和 Node production audit 当前为零；Node full/dev tree 有 5 个 high advisories，镜像扫描器尚不可用，必须在 04D 关闭或阻塞。
8. **官方来源合同**：Crossref polite pool/contact、OpenAlex free API key/额度、arXiv 单连接和至少 3 秒 pacing 保持不变。

## Phased Delivery Plan

| 顺序 | 子计划 | 状态 | 依赖 | Green check 证明 |
|---|---|---|---|---|
| 04A | `../completed/completed_phase_04a_resilience_observability_PLAN_11-08-26.md` | ✅ VERIFIED | Phase 03 | 来源 circuit/recovery、低基数 metrics、安全 correlation、隔离回归和用户验收通过；执行提交 `ed95a33` |
| 04B | `../completed/completed_phase_04b_admin_audit_compliance_PLAN_11-08-26.md` | ✅ VERIFIED | 04A `✅ VERIFIED` | admin authorization、privacy-safe audit、AdminCommand、来源窗口恢复、纠错和合规 UX 通过；执行提交 `9463a32` |
| 04C | `../completed/completed_phase_04c_production_deployment_backup_PLAN_11-08-26.md` | ✅ VERIFIED | 04B `✅ VERIFIED` | 独立 Production Compose、TLS、双层 body cap、file-backed Secret、dedicated migration 与容器加固在隔离 staging 成立；执行提交 `96decec`，用户接受无 backup/restore/RPO/RTO 边界 |
| 04D | `../completed/completed_phase_04d_launch_validation_PLAN_11-08-26.md` | ✅ VERIFIED | 04C `✅ VERIFIED` | dependency/image `0/0`、Caddy wrapper provenance、fresh acceptance、a11y、fixture faults、worker/data-service recovery、完整回归、用户批准、exact cleanup 与 Runtime Option A causal closure 全部通过 |

### Per-Subphase Loop

每个子阶段必须执行：

1. 重新读取父计划、选定子计划、上游 report/harness 和 relevant context；
2. 展示代码漂移、风险和 exact gate；
3. 用户明确批准唯一 execute anchor；
4. 只实施该子计划；
5. 运行阶段验证和 Phase 00–03 代表性回归；
6. 写独立 report/harness；
7. `vc-git-manager` 形成执行提交；
8. `ENTER UPDATE PROCESS MODE` 归档子计划并同步本父计划；
9. 明确下一个唯一子计划。

## Public Contracts

### Public/API Contracts

Phase 04 合同按所属子计划验证后成为真实合同：

- 04A（已实现）：内部 `GET /metrics`、`source.recover_stale`、持久 Watch pause/per-source circuit 和 opaque correlation；base Caddy 不暴露 metrics；
- 04B（已实现）：`/api/v1/admin/*`、`POST/GET /api/v1/corrections`、`/privacy`、`/sources`、CLI-only role provisioning、privacy-safe audit 和 durable Recovery Request；
- 04C（已实现）：HTTPS staging/production Compose、全局 `413` request-body 响应；
- 04D（已实现）：durable accessibility/security/compliance/production smoke/failure-injection contracts，不新增产品 API。

### Stable Existing Contracts

- Phase 00–04B 认证、CSRF、ownership、admin/audit/recovery/correction、期刊/预印本订阅、Feed、Paper、Revision、relation、source resilience 和内部 metrics 合同不得漂移；
- DOI、OpenAlex ID、版本无关 arXiv ID 与来源记录 identity 不得改变；
- `ARXIV_LIVE_ENABLED=false` 仍在 transport 前 fail closed；
- Celery payload 继续只含内部标量 ID 和不透明 correlation header，不含查询、URL、metadata 或凭据；
- 数据库/API/UI/log/Redis/Celery/备份禁止摘要、正文、PDF、comments、submitter、journal-ref、认证材料和完整敏感 URL。

## Touchpoints

Umbrella 允许各子阶段按自身计划触及：

```text
apps/api/app/{api,core,models,repositories,security,services,tasks}/
apps/api/alembic/versions/
apps/api/tests/
apps/web/src/{app,components}/
apps/web/tests/
infra/{caddy,monitoring}/
infra/docker-compose*.yml
scripts/
docs/
.env.example
package.json / lockfiles / OpenAPI artifacts
```

任何子阶段不得通过 umbrella 获得超出自身计划的修改授权。

## Blast Radius

- 04A：所有 source task、checkpoint、Celery retry、日志和内部 metrics；
- 04B：用户 role、认证事件、admin mutation、task retry、公开合规页面；
- 04C：代理、Cookie、容器启动、网络、migration、Secret 和 request-body streaming；
- 04D：全部测试运行器、隔离环境、服务 kill/restart、扫描和最终状态。

跨子阶段变更必须返回 PLAN，不得在 EXECUTE 中顺手完成后续阶段。

## Verification Strategy

持续真相源：`process/context/tests/all-tests.md`。

最终 Phase 04 至少要求：

```bash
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
```

还需：

- independent production Compose config + isolated fresh-environment smoke；
- 429/503/timeout、worker kill、Redis/Postgres restart 故障注入；
- runtime project/database/volume/config identity 不受隔离测试影响；active scheduler data-plane drift 通过 immutable `B0`、task/checkpoint/log evidence 和 `O0/O1` bounded observation 因果闭包；
- critical/high production 与 image finding 为零；
- 用户明确批准或拒绝服务器就绪状态。

## Verification Evidence

子阶段报告：

```text
process/features/paper-daily-mvp/reports/phase-04a-resilience-observability_REPORT_11-08-26.md
process/features/paper-daily-mvp/reports/phase-04b-admin-audit-compliance_REPORT_11-08-26.md
process/features/paper-daily-mvp/reports/phase-04c-production-deployment_REPORT_11-08-26.md
process/features/paper-daily-mvp/reports/phase-04d-launch-validation_REPORT_11-08-26.md
```

每个子阶段使用独立 `reports/harness/phase-04a/` … `phase-04d/`。最终汇总写入本计划的 final report target。

## Acceptance Criteria

- [x] 04A–04D each reach `✅ VERIFIED` with report/harness and user confirmation.
- [x] Existing Phase 00–03 public contracts and identity boundaries remain compatible through the complete Phase 04 regression matrix.
- [x] Production dependency/image critical/high findings are zero under pinned scanner and DB digests.
- [x] Independent Production Compose, TLS, body cap, file-backed Secret, migration ordering and container isolation are proven in isolated staging.
- [x] Admin/audit/retry/correction flows pass auth, CSRF, ownership, XSS and idempotency gates through production HTTPS regression.
- [x] Fixture source faults, worker SIGKILL redelivery, Redis/PostgreSQL restart and migration replay recover without checkpoint loss or duplicate records.
- [x] Compliance scans find zero real prohibited or secret data.
- [x] Destructive tests target only acceptance; current runtime strict identity/control plane remain intact and scheduler data-plane deltas are causally closed.
- [x] User explicitly approved final single-server launch readiness and the no-backup boundary.

## Blocker Rules

以下任一项阻塞当前子阶段：

- 会触碰当前 runtime database/volume 或其他 Docker project；
- critical/high 未处理漏洞或真实禁存数据泄漏；
- checkpoint 前进、重复记录、越权、审计缺失或重试非幂等；
- TLS/body cap/Secret/migration/container controls 仅配置存在但未真实验证；
- image scan 不可执行且没有批准的等价证据；
- 子阶段 report/harness 或用户确认缺失。

## Completion Record

### What's Functional Now

- 04A persistent source pause/circuit/recovery, internal low-cardinality metrics and safe correlation are verified.
- 04B admin authorization, privacy-safe audit, idempotent commands, durable recovery requests, corrections and compliance UX are verified.
- 04C independent Production Compose, TLS, dual body cap, file-backed Secrets, dedicated migration and container hardening are verified.
- 04D closes dependency/image Critical/High findings, proves accessibility and full regression, rehearses source/worker/PostgreSQL/Redis/migration failures, obtains user approval and proves exact acceptance cleanup/current-runtime causal non-interference.

### Phase 04 Boundary

The verified scope is a local single-server deployment contract. It does not include public VPS/DNS/certificate rollout, backup/restore/retention/encryption/disaster recovery/RPO/RTO, strict nonce/SRI CSP or continuous arXiv live harvesting.

## Resume and Execution Handoff

- This umbrella is completed historical orchestration and must not be selected as an EXECUTE anchor.
- Read `process/context/all-context.md` and `process/context/tests/all-tests.md` for current post-MVP repository truth rather than using historical next-step text.
- Archived path: `process/features/paper-daily-mvp/completed/completed_phase_04_production_readiness_PLAN_31-07-26.md`.
- 04A–04D completed plans and reports/harness remain the evidence source.
- Final Phase 04 report: `process/features/paper-daily-mvp/reports/phase-04-production_REPORT_31-07-26.md`.
- Future production hardening starts from `process/features/paper-daily-mvp/backlog/deferred-production-hardening.md` and requires a new approved plan.
- No commit or push is implied by archival.

## Cursor Plan + RIPER-5 Guidance

- RESEARCH / INNOVATE / PLAN / phase-by-phase EXECUTE / verification / user approval / UPDATE PROCESS are complete for Phase 04.
- All four child plans are archived and this umbrella is read-only historical evidence.

**Next Step**：none inside Phase 04. The Paper Daily MVP Program closes in this UPDATE PROCESS; future work must select a new backlog-derived plan.
