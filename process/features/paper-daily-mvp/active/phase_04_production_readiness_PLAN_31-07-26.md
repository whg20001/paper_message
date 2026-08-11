# Phase 04：稳定性、安全、合规与生产上线

**Date**: 2026-07-31
**Last revised**: 2026-08-11 after verified Phase 03 closeout
**Complexity**: COMPLEX — Phase Program Stage 04
**Status**: ⏳ PLANNED
**Parent**: `paper_daily_mvp_PROGRAM_PLAN_31-07-26.md`
**Depends on**: Phase 03 `✅ VERIFIED`
**Report target**: `process/features/paper-daily-mvp/reports/phase-04-production_REPORT_31-07-26.md`

## Overview

将已完成的产品闭环提升到单机生产可上线标准：来源独立限流、退避和 checkpoint 恢复；失败任务与审计管理；合规扫描、纠错入口和来源说明；备份恢复；安全加固；监控、健康检查和全新环境 Docker Compose 演练。

## Context and Goals

### Objective

- 任一外部来源故障不会丢数据、重复记录或阻塞其他来源。
- 管理员可查看安全脱敏的来源/watch/任务状态并执行受控重试。
- 用户可查看隐私、来源/许可说明并提交论文或作者信息纠错。
- 部署具备 HTTPS、代理安全 headers、私有数据库/Redis、备份和恢复流程。
- MVP 功能、稳定性和合规验收标准全部形成可审计证据。

### Out of Scope

多节点 HA、Kubernetes、Kafka、集中式 Elasticsearch、付费监控平台、邮件通知和自动扩缩容。

## Phase Completion Rules

只有 Integration Test、Manual Test、Data Verification、Error Handling、User Confirmation，以及 Phase 00–03 所有重叠表面的代表性回归均通过时才标记 `✅ VERIFIED`。生产演练只可使用隔离环境和非生产数据。

状态：⏳ PLANNED / 🔨 CODE DONE / 🧪 TESTING / ✅ VERIFIED / 🚧 BLOCKED。

## Architecture Decisions

1. **Per-source resilience**：Redis token bucket、来源独立并发/速率配置、Retry-After 优先、指数退避 + jitter、错误阈值暂停 watch。
2. **Checkpoint safety**：失败页不推进；任务幂等键为 source + source record ID；管理重试必须复用原幂等路径。
3. **Admin**：MVP 使用现有 Web/API 的 admin role，不建立独立服务；所有暂停、恢复、重试和角色变更写审计日志。
4. **Observability**：结构化日志、Prometheus 格式指标、Sentry 可选；指标禁止高基数 DOI/user ID 标签。
5. **Deployment**：Caddy/Nginx 终止 TLS；PostgreSQL/Redis 仅内部网络；容器非 root、最小权限、可行时只读文件系统。
6. **Backup**：每日 `pg_dump` 加密/受限保存；恢复演练使用一次性数据库，绝不覆盖现有环境。
7. **Compliance**：建立数据库/API/UI/log 四层禁存扫描；来源条款/许可复查作为运营 runbook。

## Touchpoints

### Backend and Web

```text
apps/api/app/core/{rate_limit,logging,metrics,security}.py
apps/api/app/services/{recovery,audit,corrections,compliance}.py
apps/api/app/api/v1/admin/...
apps/api/app/api/v1/corrections.py
apps/api/app/tasks/{recovery,maintenance}.py
apps/api/app/models/{audit_log,correction_request}.py
apps/web/app/(dashboard)/admin/...
apps/web/app/{privacy,sources,corrections}/...
apps/web/components/admin/...
apps/web/components/legal/...
```

### Infrastructure and Operations

```text
infra/docker-compose.yml
infra/docker-compose.prod.yml
infra/caddy/Caddyfile
infra/monitoring/...
infra/backup/...
scripts/{backup,restore,smoke,compliance-scan}.sh
docs/{deployment,operations,incident-response,source-policy}.md
.env.example
```

## Public Contracts

- `GET /health/live`, `GET /health/ready`, `GET /metrics`（metrics 仅内网或受认证保护）。
- `GET /api/v1/admin/source-watches`
- `POST /api/v1/admin/source-watches/{id}/pause`
- `POST /api/v1/admin/source-watches/{id}/resume`
- `GET /api/v1/admin/task-failures`
- `POST /api/v1/admin/task-failures/{id}/retry`
- `POST /api/v1/corrections`
- 公开只读页面：`/privacy`、`/sources`。

所有管理写操作要求 admin + CSRF，并返回审计事件 ID；普通用户不可推断管理数据是否存在。

## Data Model

- `audit_logs`：actor、action、target type/id、safe diff、IP hash/metadata、created_at；不可存密码/token。
- `correction_requests`：user/optional contact、paper、field、claimed value、reason、status、created/updated；自由文本限长并防止 XSS。
- 扩展 `source_checkpoints/source_watches/task_failures`：paused reason、next retry、error code、safe message、resolved time。

## Blast Radius

- 全局 Celery retry/rate-limit 配置影响三来源吞吐和 checkpoint。
- 代理、Cookie、CSRF 和 HTTPS 配置影响全部认证流程。
- 容器只读/非 root 可能影响迁移、临时文件、Playwright 和备份。
- 管理重试可造成重复或配额消耗，必须受审计和幂等约束。
- 合规扫描若误判可能阻断上线，需要清晰 allowlist，但不能削弱禁存边界。

## Implementation Checklist

### Stage 0 — Pre-Phase Research

- [ ] 读取 `process/features/paper-daily-mvp/completed/completed_phase_03_arxiv_preprints_PLAN_31-07-26.md`、Phase 03 report/harness、所有 context 路由、真实部署/日志/任务配置，以及 Phase 01 起积累的 security-audit/risk evidence；特别复核 Phase 02 integration runner 曾误清 runtime 数据及其 fail-closed 修复。
- [ ] 核实 Crossref、OpenAlex、arXiv 当前限流与联系/致谢要求；保留 arXiv 精确 `/oai`、catalog-owned SetSpec、全局单连接和至少 3 秒 pacing 合同。
- [ ] 明确生产启动时 arXiv 是保持 `ARXIV_LIVE_ENABLED=false`，还是返回 PLAN 建立单独的持续采集授权与运行门禁；不得在本阶段静默开启持续 live。
- [ ] 威胁建模：auth/session/CSRF、IDOR、SSRF、XSS、raw request-body exhaustion、secret/sensitive URL logging、admin retry、容器网络、备份。
- [ ] 盘点宿主机/目标 VPS 假设、域名/TLS、备份保留和磁盘容量；无真实目标时使用隔离 staging profile。
- [ ] 展示生产差距、风险等级、破坏性操作清单和验证矩阵，暂停等待执行批准。

### Stage 1 — Resilience and Observability

- [ ] 实现来源独立 token bucket、并发、Retry-After、退避/jitter 和 circuit pause。
- [ ] 实现可审计 retry_failed 与 stale lock/checkpoint 恢复。
- [ ] 添加安全结构化日志、request/task correlation ID 和指标；持久化认证成功/失败审计事件但禁止保存邮箱、密码、token、Cookie、contact 或完整外部请求 URL。
- [ ] 保留并扩展 `httpx/httpcore` 敏感请求日志抑制回归，覆盖明文/URL-encoded `mailto` 和未来 API key query/header。
- [ ] 用故障注入验证来源隔离、任务重试和无重复写入。

### Stage 2 — Admin, Corrections and Compliance UX

- [ ] 实现 admin role、watch/失败任务只读列表和受控 pause/resume/retry。
- [ ] 写全量管理审计日志和越权/CSRF/重放测试。
- [ ] 实现用户纠错入口、输入验证、状态查看和安全文本展示。
- [ ] 实现隐私、来源/许可、arXiv attribution 页面和每条论文来源详情。
- [ ] 建立四层合规扫描脚本和条款复查 runbook。

### Stage 3 — Production Containers and Backup

- [ ] 创建 prod Compose override、TLS 代理、内部网络、资源限制、healthcheck 和 restart policy；在代理/ASGI 边界设置经过验证的全局 request-body 字节上限。
- [ ] 容器非 root；可行时只读 FS/tmpfs；PostgreSQL/Redis 不映射公网端口。
- [ ] 创建 Secret 注入说明和启动配置验证；保证示例/镜像/日志无密钥。
- [ ] 实现每日备份脚本、保留策略、校验和与隔离恢复脚本。
- [ ] 完成 migration-before-start 与失败回滚/前滚 runbook。

### Stage 4 — Full Validation and Launch Gate

- [ ] 在全新隔离环境 build/up/migrate/seed/smoke。
- [ ] 运行 unit、guarded `paper_daily_test` integration、contract、E2E、accessibility、security 和 compliance suites；测试前后比较 runtime 用户/论文/订阅计数并要求完全不变。
- [ ] 运行 429/5xx/timeout、worker kill、Redis/Postgres restart、磁盘/备份恢复演练。
- [ ] 完成 OWASP/STRIDE review 和依赖/镜像扫描，处理 critical/high finding；确认 Phase 03 已修复的生产 PostCSS/Sharp 告警保持为零，并重新评估仍存在的开发链或镜像告警。
- [ ] 完成人工浏览器验收和完整 risk evidence pack。

## Test Procedure

### Automated

```bash
pnpm install --frozen-lockfile
pnpm lint && pnpm typecheck
pnpm test
pnpm api:test
pnpm api:test:integration
pnpm openapi:check
pnpm build
pnpm test:e2e
pnpm test:a11y
pnpm security:scan
pnpm compliance:scan
docker compose -f infra/docker-compose.yml -f infra/docker-compose.prod.yml config
```

不得为变绿而跳过失败测试；live API smoke 必须显式、低频且使用非敏感凭据。

### Fresh Environment Test

```bash
PROJECT_NAME=paper_daily_acceptance ./scripts/smoke-production.sh
```

脚本必须使用独立 project name、端口、卷和测试数据库，执行 build、迁移、seed、核心 E2E、健康检查，最后安全清理；不得触碰开发/生产卷。

### Data and Recovery Verification

```sql
SELECT source_platform, consecutive_errors, enabled, next_run_at
FROM source_watches ORDER BY source_platform;

SELECT action, count(*) FROM audit_logs GROUP BY action;

SELECT subscription_id, paper_id, count(*)
FROM subscription_matches GROUP BY 1,2 HAVING count(*) > 1;
```

执行备份 -> 校验和 -> 恢复到全新数据库 -> 比较关键表行数/约束 -> 运行只读 smoke。记录 RPO/RTO 实测，不承诺未测指标。

### Failure Injection

- 对单一来源连续注入 429/503，确认只暂停该来源且 checkpoint 不前进。
- kill worker 后重启，确认任务重放不重复。
- 暂停 Redis/PostgreSQL，确认 readiness/告警/恢复语义。
- 管理 retry 双击/重放，确认幂等且每次意图可审计。
- 非 admin、无 CSRF、跨用户 ID、恶意 correction HTML/URL、SSRF 候选均被拒绝或安全转义。

### Manual Test

1. 在全新隔离环境完成注册、登录、期刊订阅、预印本发现、预览、日报和来源详情；若生产决策保持 arXiv live-off，使用批准的 deterministic fixtures 验证产品面并明确展示不可用状态，不以此伪装真实持续采集。
2. 管理员查看来源状态，暂停/恢复一个测试 watch，安全重试失败任务并核对审计日志。
3. 普通用户提交纠错请求，确认文本安全显示。
4. 检查 privacy/sources/attribution 页面和官方链接。
5. 检查浏览器 Cookie、安全 headers、HTTPS 重定向、移动端与键盘操作。
6. 用户审阅验证包并明确批准或拒绝上线。

### Regression Check

- Phase 00：全新 Compose、健康、迁移、契约、system ping。
- Phase 01：认证/CSRF/ownership、Crossref 共享 watch/幂等/合规、worker 事务持久化、精确 contact/mailto 日志扫描。
- Phase 02：OpenAlex merge、matcher、preview、时区 feed。
- Phase 03：arXiv ID/version、preprint badge、relations、attribution。

## Acceptance Criteria

- [ ] 每个来源独立限流；429/5xx/timeout 不丢 checkpoint。
- [ ] worker/服务重启后安全恢复且不产生重复论文、匹配或日报。
- [ ] 管理端权限、CSRF、审计和重试幂等通过攻击面测试。
- [ ] 日志、指标、错误响应、备份和元数据不泄露密钥或禁存内容。
- [ ] PostgreSQL/Redis 不暴露公网；HTTPS、安全 headers 和 Cookie 属性正确。
- [ ] 每日备份流程与隔离恢复演练成功，证据记录完整。
- [ ] 隐私、来源/许可、arXiv attribution 和纠错入口可用。
- [ ] unit/integration/contract/E2E/a11y/security/compliance 全部通过。
- [ ] 所有 destructive integration/migration/restore 操作只针对显式 disposable database/project；运行环境用户、订阅、论文与 source evidence 计数不变。
- [ ] 所有上游代表性回归通过，critical/high 安全问题为 0。
- [ ] 用户人工验收并明确确认上线门禁结果。

## Verification Evidence

Report 包含完整命令/退出码、Compose 配置与 `ps`、故障注入、checkpoint SQL、审计样本、备份恢复校验、E2E traces/screenshots、a11y/security/compliance 报告、回归结果和用户决定。

高风险证据必须写入：

```text
process/features/paper-daily-mvp/reports/harness/phase-04/risk-gate.json
process/features/paper-daily-mvp/reports/harness/phase-04/context-snippets.json
process/features/paper-daily-mvp/reports/harness/phase-04/verification.json
process/features/paper-daily-mvp/reports/harness/phase-04/review-decision.json
process/features/paper-daily-mvp/reports/harness/phase-04/adversarial-validation.json
```

## Blocker Rules

存在 critical/high 未处理漏洞；备份无法恢复；数据库/Redis 暴露公网；禁存扫描命中真实数据；故障恢复产生重复/丢 checkpoint；生产演练会触碰共享状态；风险证据缺失。任一项均为 `🚧 BLOCKED`，不得宣称可上线。

## What Green Proves

Green 证明当前范围的单机 Docker Compose MVP 在隔离验收环境达到已定义的功能、稳定性、安全和合规门槛；不证明多区域 HA、无限扩展能力或未测试的云平台兼容性。

## Resume and Execution Handoff

- 先读 umbrella、本文件、`process/features/paper-daily-mvp/completed/completed_phase_03_arxiv_preprints_PLAN_31-07-26.md`、Phase 03 report/harness、`process/context/all-context.md` 及 tests 路由。
- Phase 03 已验证并完成 UPDATE PROCESS；执行提交为 `b5fdc6f`。
- 唯一 execute anchor：本文件。
- 所有破坏性/恢复测试必须使用隔离 project、端口、卷和数据库；API integration 保持 `ENVIRONMENT=test`、数据库名 `_test` 后缀、Redis app DB `/3` 的 fail-closed guard。
- 完成后推荐执行提交、最终 UPDATE PROCESS、归档所有阶段并更新 umbrella；Program 完成仍需用户上线确认。

## Cursor Plan + RIPER-5 Guidance

Stage 0 先完成生产差距与威胁研究，并在任何配置/容器更改前暂停。不得把未验证结果标为 production-ready。

**Next Step**：进入本阶段 RESEARCH，输出生产差距、风险等级、破坏性操作隔离方案、arXiv live 运行决策点与验证矩阵；获批后才可 `ENTER EXECUTE MODE`。