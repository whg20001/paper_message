# 论文日报平台 MVP 总体编排计划

**Date**: 2026-07-31
**Complexity**: COMPLEX — Phase Program
**Status**: ✅ VERIFIED — Phase 00–04D and the scoped Paper Daily MVP Program are complete, user-approved and archived through UPDATE PROCESS
**Architecture source**: `paper_daily_mvp_architecture.md`

## Overview

在一个全新仓库中交付可上线的论文日报 MVP：Next.js 前端、FastAPI API、PostgreSQL、Redis、Celery，以及 Crossref、OpenAlex、arXiv 三个公开元数据来源。系统只处理书目元数据，不采集或展示摘要、正文、图表及 PDF；按全局唯一数据源监控项轮询，再为用户订阅生成可解释的个性化日报。

本文件只负责编排。任何一次 EXECUTE 都只能选择一个阶段计划，不能把整个项目作为单次执行范围。

## Quick Links

- [Context and Goals](#context-and-goals)
- [Phase Completion Rules](#phase-completion-rules)
- [Architecture Decisions](#architecture-decisions)
- [Phased Delivery Plan](#phased-delivery-plan)
- [Program Acceptance Criteria](#program-acceptance-criteria)
- [Resume and Execution Handoff](#resume-and-execution-handoff)

## Context and Goals

### Goals

- 用户可使用邮箱和密码注册、登录并管理账户。
- Phase 02 的普通用户流程以期刊为中心：按名称/ISSN 选刊、选择 OpenAlex taxonomy 与包含/排除标签、预览匹配的最新论文后订阅；Crossref/OpenAlex 来源选择由后台自动完成。
- 系统统一轮询 Crossref、OpenAlex 和后续 arXiv，不按用户重复调用外部 API；Phase 03 开始前必须重新确认 arXiv 如何融入期刊优先产品体验。
- 论文以 DOI、arXiv ID 和来源记录 ID 幂等入库，并保留字段来源证据。
- 用户可查看当日与历史日报、匹配原因、数据来源和官方落地页。
- 系统具备限流、checkpoint、退避、失败恢复、审计和独立 Docker Compose 服务器部署能力。当前 Program 明确不提供 backup/restore、RPO 或 RTO 保证。

### Product Boundary

允许：题目、作者、公开机构、关键词、主题、分类、日期、期刊、卷期页码、DOI/PMID/arXiv ID、官方链接、来源证据、开放状态。
禁止：摘要、正文、图表、PDF、认证 Cookie、高校订阅、付费墙绕过、通用网页抓取、来源不明的下载链接。

### Assumptions

- 首个部署目标为单机 Docker Compose，Web 与 API 同站点反向代理。
- 首期日报仅在 Web 展示，不发送邮件或即时消息。
- UI 默认中文，元数据保留来源语言。
- 本地和 CI 可使用 Docker、Node/pnpm、Python 3.12 与 `uv`。
- `process/context/all-context.md` 与 `process/context/tests/all-tests.md` 是当前 repo/context 与测试操作真相源；每阶段入口必须先读取并跟随路由。

### Non-Goals

- PubMed、Europe PMC、DOAJ、Unpaywall。
- 摘要/全文处理、PDF 下载、LLM 总结或向量检索。
- Kafka、Elasticsearch/OpenSearch、Kubernetes、微服务拆分。
- 邮件日报、企业微信、微信或钉钉通知。
- 自动合并低置信度的标题相似记录。

## Phase Completion Rules

阶段只有在以下证据齐全时才可标为 `✅ VERIFIED`：

1. **Integration Test**：跨组件核心链路真实工作。
2. **Manual Test**：用户可按计划给出的步骤完成操作。
3. **Data Verification**：使用 SQL/API 检查持久化状态与幂等性。
4. **Error Handling**：关键失败路径行为可预测且不泄密。
5. **User Confirmation**：用户明确确认结果符合预期。
6. **Regression Check**：所有与本阶段 blast radius 重叠的既有已验证表面通过代表性回归检查。

状态定义：

- ⏳ PLANNED — 尚未开始
- 🔨 CODE DONE — 代码完成但证据不完整
- 🧪 TESTING — 正在验证
- ✅ VERIFIED — 阶段门禁、回归检查和用户确认均通过
- 🚧 BLOCKED — 存在有证据的阻塞项

每阶段结束必须在对应 report 中记录命令、输出摘要、数据库检查、错误场景、回归结果、偏差和用户确认。

## Architecture Decisions

### AD-001：模块化单体与独立 Worker

- `apps/web`：Next.js App Router + TypeScript。
- `apps/api`：FastAPI + SQLAlchemy 2 + Alembic。
- Celery worker/beat 复用 API 的领域模块和 Adapter，不建立额外微服务。
- PostgreSQL 为事实来源，Redis 只用于队列、短期缓存和限流。

### AD-002：跨语言契约

FastAPI OpenAPI 是 REST 契约源；前端通过固定版本的 OpenAPI TypeScript 生成器产出类型化客户端。CI 检查生成物无漂移，不手写重复 DTO。

### AD-003：认证和会话

邮箱密码使用 Argon2id；浏览器接收 Secure、HttpOnly、SameSite Cookie，服务器保存可撤销的哈希会话令牌。状态变更请求具备 CSRF 防护；登录、注册和密码验证限流。MVP 不依赖邮件服务，因此不包含邮件验证和找回流程。

### AD-004：期刊优先、全局发现与订阅匹配

普通用户选择期刊与领域条件，不直接选择 Crossref/OpenAlex。`source_watches` 仍以来源与监控条件唯一化；一个 ISSN/来源组合只轮询一次。Phase 02 允许订阅前缓存优先 preview，并通过短期共享 lease 异步补齐冷数据；记录进入全局论文库后再匹配所有订阅。

### AD-005：元数据证据与合规清理

标准化记录和原始元数据均保留来源；Adapter 在持久化前递归丢弃 `abstract`、`full_text`、`body`、`pdf`、认证参数等禁存字段。日志使用结构化脱敏器。

### AD-006：标识符与关系

- DOI 规范化后唯一，官方地址动态生成为 `https://doi.org/{doi}`。
- 无 DOI 时使用 `(source_platform, source_record_id)`，arXiv 使用规范化 arXiv ID。
- 预印本和正式论文保持独立记录，通过 `paper_relations` 表达 `PUBLISHED_AS` 等关系。

### AD-007：可解释匹配

标题短语、普通关键词、平台关键词、OpenAlex Topic 与 arXiv Category 使用版本化规则评分；排除词优先。每次匹配保存分数、命中规则、关键词和分类器版本。

## High-Level Data Flow

```text
Browser -> Next.js -> FastAPI -> PostgreSQL
                         |
                         +-> Redis -> Celery Worker -> Source Adapter
                                                    -> sanitize
                                                    -> normalize/dedupe
                                                    -> enrich
                                                    -> subscription match
                                                    -> feed materialize
```

## Security Posture

- 所有用户资源按 `user_id` 授权，禁止仅凭对象 ID 访问。
- 外部 URL 只允许受支持来源域名与 DOI/arXiv 官方地址，防止 SSRF/开放重定向。
- 外部 API Key、Cookie、密码、完整认证头不得进入日志或 `raw_metadata`。
- 管理端要求管理员角色并写审计日志。
- 认证、迁移、公共 API、容器/代理均属高风险变更；对应阶段必须在 `reports/harness/` 形成 `risk-gate.json`、`context-snippets.json`、`verification.json`、`review-decision.json`，攻击面阶段补充 `adversarial-validation.json`。

## Phased Delivery Plan

| 顺序 | 阶段计划 | 状态 | 依赖 | Green check 证明 |
|---|---|---|---|---|
| 00 | `process/features/paper-daily-mvp/completed/completed_phase_00_foundation_PLAN_31-07-26.md` | ✅ VERIFIED | 无 | 自动化、runtime、故障注入与用户手工验收全部通过 |
| 01 | `process/features/paper-daily-mvp/completed/completed_phase_01_crossref_vertical_slice_PLAN_31-07-26.md` | ✅ VERIFIED | Phase 00 | 用户可订阅 ISSN，Crossref 增量记录幂等入库并在 UI 展示 |
| 02 | `process/features/paper-daily-mvp/completed/completed_phase_02_openalex_matching_feeds_PLAN_31-07-26.md` | ✅ VERIFIED | Phase 01 | 期刊优先预览、匹配、日报、OpenAlex live replay 与桌面/移动验收通过 |
| 03 | `process/features/paper-daily-mvp/completed/completed_phase_03_arxiv_preprints_PLAN_31-07-26.md` | ✅ VERIFIED | Phase 02 | 独立预印本发现、自然语言主题建议、版本身份、发表关系、受控 OAI 与桌面/移动验收通过 |
| 04 | `process/features/paper-daily-mvp/completed/completed_phase_04_production_readiness_PLAN_31-07-26.md` | ✅ VERIFIED | Phase 03 | 04A–04D resilience/admin/deployment/launch gates 全部通过，用户批准单服务器边界 |

### Phase 04 Subphase Plan Set

| 顺序 | 子计划 | 状态 | Green check 证明 |
|---|---|---|---|
| 04A | `process/features/paper-daily-mvp/completed/completed_phase_04a_resilience_observability_PLAN_11-08-26.md` | ✅ VERIFIED | 来源 circuit/recovery、metrics、correlation 和 Phase 00–03 回归成立；执行提交 `ed95a33` |
| 04B | `process/features/paper-daily-mvp/completed/completed_phase_04b_admin_audit_compliance_PLAN_11-08-26.md` | ✅ VERIFIED | admin role/audit、幂等管理命令、durable source-window recovery、纠错与合规 UX 通过；执行提交 `9463a32` |
| 04C | `process/features/paper-daily-mvp/completed/completed_phase_04c_production_deployment_backup_PLAN_11-08-26.md` | ✅ VERIFIED | 独立 Production Compose、TLS/body cap/file-backed Secret/dedicated migration/container hardening 在隔离 staging 通过；执行提交 `96decec`，用户接受无 backup/restore/RPO/RTO 边界 |
| 04D | `process/features/paper-daily-mvp/completed/completed_phase_04d_launch_validation_PLAN_11-08-26.md` | ✅ VERIFIED | dependency/image `0/0`、Caddy wrapper、a11y、fault rehearsal、full regression、approval/cleanup 与 scheduler causal closure 通过 |

### Per-Phase Workflow

每一阶段严格执行：

1. 重新研究选定阶段、上游报告和代码漂移；展示发现并暂停。
2. 获得该阶段执行批准。
3. 只实现选定阶段。
4. 执行自动化、集成、手工和数据验证。
5. 对上游已验证表面执行最窄代表性回归检查。
6. 若发现回归，分类、修复并重新验证，或标记 BLOCKED。
7. 写阶段 report，必要时更新后续计划与 `process/context/`。
8. 使用 `vc-git-manager` 建议形成独立执行提交。
9. 进入 UPDATE PROCESS，归档阶段计划并捕获知识。
10. 明确下一个唯一阶段。

## Public Contracts

### REST Base

- `/api/v1/auth/*`
- `/api/v1/catalog/*`
- `/api/v1/subscriptions/*`
- `/api/v1/feeds/*`
- `/api/v1/papers/*`
- `/api/v1/admin/*`
- `/health/live`、`/health/ready`

### Internal Task Names

当前已实现：`system.ping`, `source.dispatch_due`, `source.poll`, `source.recover_stale`, `paper.match`, `paper.relate`, `subscription.match`, `feed.materialize_due`, `feed.materialize`。后续 Phase 04 新任务必须在对应计划获批后加入，不得把候选名称当成现有契约。

### Stable Identifiers

规范化 DOI、PMID、arXiv ID、OpenAlex Work ID 与 `(source_platform, source_record_id)` 不得因来源增强而变化。

## Touchpoints

- 根目录工作区、版本锁与质量脚本。
- `apps/web/` Next.js 页面、组件、客户端与 E2E。
- `apps/api/` FastAPI、模型、迁移、仓储、服务、Adapter、任务和测试。
- `infra/` Docker Compose、反向代理、备份与监控。
- `packages/` OpenAPI 生成客户端或共享配置。
- `process/context/`、本 feature 的 `reports/` 与 `references/`。

## Blast Radius

- 数据库迁移与唯一约束影响所有来源写入。
- OpenAPI 变更影响 Web 编译和 E2E。
- 认证 Cookie/CSRF/代理配置影响所有写操作。
- Celery 路由、Redis 与 checkpoint 影响采集可靠性。
- 合规清理器影响所有外部元数据持久化和日志。

## Program Verification Strategy

测试命令与 runner 的持续真相源为 `process/context/tests/all-tests.md`；Phase 00 创建后，各阶段必须先读取该文档再执行测试。

- Python：Pytest、pytest-asyncio、respx、测试 PostgreSQL/Redis。
- TypeScript：ESLint、TypeScript、Vitest/Testing Library。
- 契约：OpenAPI 快照和生成客户端漂移检查。
- E2E：Playwright 覆盖注册、登录、创建订阅、查看日报和来源详情。
- 外部 API：默认使用脱敏 fixture/MockTransport；live smoke 必须显式启用并遵守限流。
- 运行时：独立 Production Compose 新环境启动、dedicated migration、worker/optional beat、TLS、健康检查和服务重启演练。

## Program Acceptance Criteria

### Functional

- [x] 用户可注册、登录、退出并只访问自己的订阅和日报。
- [x] 用户可按期刊名称/ISSN 选择期刊、配置 OpenAlex 领域层级与包含/排除标签，并在预览匹配的最新论文后订阅；Crossref/OpenAlex 由后台自动协作。
- [x] 用户可通过独立预印本发现入口输入自然语言研究意图、确认官方 arXiv 分类并选择 broad/focused，而无需选择数据平台。
- [x] 用户可配置包含词、排除词并预览结果。
- [x] 三个来源按各自经研究确认的官方契约支持可重放发现；OpenAlex 免费层只承诺 publication-date 有界收敛，arXiv 仅完成受控协议 gate 且持续 live 仍关闭；同一监控项不按用户重复轮询。
- [x] DOI、arXiv ID 与来源记录写入幂等；Revision 属于同一 Preprint，正式发表以 `PUBLISHED_AS` 关系连接而不合并身份。
- [x] 日报展示标题、作者、来源、日期、关键词/标签、推荐原因和官方链接。
- [x] 用户可查看当天及历史日报和字段来源。

### Reliability and Security

- [x] 429/5xx/超时不会推进错误 checkpoint，也不会产生重复数据。
- [x] 单来源故障不阻塞其他来源；per-Watch/per-source circuit 与自动恢复已验证。
- [x] 失败可在管理端区分 Record Rejection 与 Source Run Failure，并通过 durable Recovery Request 安全恢复来源窗口。
- [x] 密钥、密码、会话和认证头不会写入日志或元数据。
- [x] Independent Production Compose、TLS、Secret、migration ordering、body cap 和容器隔离在 staging 通过。
- [x] OWASP 关键路径、安全 headers、权限隔离、CSRF、依赖/镜像 `0/0` 和完整 launch 门禁通过。
- [x] 用户已审阅并接受当前没有 backup/restore、RPO 或 RTO 保证。

### Compliance

- [x] 数据库、API、页面和日志均不含摘要、正文、PDF 或认证数据。
- [x] 所有展示记录可追溯来源和获取时间。
- [x] arXiv 来源致谢可见；官方链接优先级符合架构文档。
- [x] 作者/机构及其他公开书目信息具备 owner-scoped 纠错入口；管理员 resolution 不修改 bibliographic truth。

## Verification Evidence

每个阶段写入：

```text
process/features/paper-daily-mvp/reports/phase-XX-*_REPORT_31-07-26.md
process/features/paper-daily-mvp/reports/harness/phase-XX/*
```

Program 完成前汇总：测试命令与结果、SQL 查询摘要、Playwright 截图/trace、容器健康状态、生产部署证据、安全评审、无备份能力披露和用户确认。

## Risks and Mitigations

| 风险 | 缓解 |
|---|---|
| 外部 API 字段/限额变化 | Adapter 隔离、契约 fixture、速率配置和来源独立熔断 |
| 错误合并论文 | 仅高置信度 ID 自动合并，标题相似只标记候选 |
| 禁存内容进入 JSONB/日志 | Adapter allowlist + 全局 denylist + 合规回归测试 |
| Cookie 认证攻击面 | Argon2id、哈希会话、CSRF、限流、轮换和安全 headers |
| 本地通过但容器失败 | 每阶段运行 Compose 集成门禁，Phase 04 全新环境演练 |
| 计划与空仓库现实不一致 | 每阶段入口重新研究；偏差先更新计划再执行 |

## Program Completion Record

### Scoped MVP Outcome

- Users can register/login, create journal and preprint subscriptions, preview matched results, browse current/history Feeds, inspect Paper provenance/revisions/relations, request corrections and use admin recovery/compliance surfaces.
- Crossref/OpenAlex/arXiv metadata identity, checkpointing, matching and Feed materialization are verified with source-specific resilience and privacy-safe observability.
- Independent single-server Production Compose, TLS, file-backed Secrets, dedicated migration, request-body cap and hardened containers are verified in isolated acceptance.
- Dependency/image `0 Critical / 0 High`, accessibility, browser regression, fixture source faults, worker loss, dependency restarts, migration replay, compliance and exact cleanup all pass.
- User approved the single-server launch boundary while explicitly accepting no backup/restore/retention/encryption/disaster-recovery/RPO/RTO capability.

### Durable Follow-up Boundary

The MVP Program is complete even though adjacent production expansion remains. Backup/restore, storage encryption, strict CSP, continuous arXiv, public host/DNS/certificate rollout and CI automation remain backlog work requiring new plans.

## Change Management

范围、契约、技术栈或阶段依赖改变时：停止执行，记录变更类型、原因、受影响阶段、迁移/回滚策略和新增验证门禁；同步 umbrella 与所有下游计划。不要在 EXECUTE 中静默扩大范围。

## Resume and Execution Handoff

1. This Program plan is completed historical orchestration and must not be selected as an EXECUTE anchor.
2. Archived path: `process/features/paper-daily-mvp/completed/completed_paper_daily_mvp_PROGRAM_PLAN_31-07-26.md`.
3. Phase 00–04D completed plans live in `process/features/paper-daily-mvp/completed/`; phase reports/harness remain under `reports/`.
4. Final production-readiness summary: `process/features/paper-daily-mvp/reports/phase-04-production_REPORT_31-07-26.md`.
5. `process/features/paper-daily-mvp/README.md` is the closed-feature routing surface.
6. Future adjacent work starts from `process/features/paper-daily-mvp/backlog/deferred-production-hardening.md` and requires fresh research plus a new selected plan.
7. No commit or push is implied by Program archival.

## Cursor Plan + RIPER-5 Guidance

- The scoped Paper Daily MVP phase program is complete and archived.
- No active execute anchor remains in this feature.

**Next Step**：select a backlog item and begin a new RESEARCH/PLAN cycle only when the user wants post-MVP expansion.
