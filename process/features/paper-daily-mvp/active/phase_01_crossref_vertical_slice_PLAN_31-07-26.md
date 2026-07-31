# Phase 01：Crossref 核心垂直链路

**Date**: 2026-07-31
**Complexity**: COMPLEX — Phase Program Stage 01
**Status**: ⏳ PLANNED
**Parent**: `paper_daily_mvp_PROGRAM_PLAN_31-07-26.md`
**Depends on**: Phase 00 `✅ VERIFIED`
**Report target**: `process/features/paper-daily-mvp/reports/phase-01-crossref_REPORT_31-07-26.md`

## Overview

交付第一个可用产品闭环：用户注册/登录，按 ISSN 创建 Crossref 订阅；后台为唯一监控项增量轮询、合规清理、标准化和幂等写入；用户在页面查看最新论文书目数据、数据来源与 DOI 官方链接。

## Context and Goals

### Objective

```text
注册/登录 -> 添加 ISSN -> 生成全局 SourceWatch
-> Celery 轮询 Crossref -> 清理/标准化/去重
-> 论文和来源证据入库 -> Web 展示最新记录
```

### Out of Scope

OpenAlex 增强、关键词评分、日报 materialization、arXiv、生产管理后台。此阶段的“订阅结果”只按期刊和来源过滤，不承诺领域匹配。

## Phase Completion Rules

只有 Integration Test、Manual Test、Data Verification、Error Handling、User Confirmation 和 Phase 00 代表性回归均通过时才标记 `✅ VERIFIED`。

状态：⏳ PLANNED / 🔨 CODE DONE / 🧪 TESTING / ✅ VERIFIED / 🚧 BLOCKED。

## Architecture Decisions

1. **Auth**：邮箱规范化唯一；Argon2id；随机高熵会话令牌只在客户端保存原文，数据库保存哈希；安全 Cookie + CSRF；注册/登录限流。
2. **Watch sharing**：`source_watches` 按来源、watch type 和规范化条件唯一；`subscription_watches` 多对多绑定，删除最后一个订阅后仅禁用/延迟清理 watch，不丢 checkpoint。
3. **Checkpoint**：Crossref 使用可重放 cursor + 高水位更新时间；整页事务成功后推进，不以论文发表时间作游标。
4. **Sanitization**：Raw payload 采用字段 allowlist 与递归 denylist 双保险，明确丢弃 `abstract` 及认证参数。
5. **Idempotency**：规范化 DOI 唯一；无 DOI 使用来源记录唯一约束；来源证据 upsert，不覆盖无法追踪。
6. **Official URL**：有 DOI 始终动态使用 `https://doi.org/{normalized_doi}`；无 DOI 时只接受 Crossref 官方 landing URL。
7. **Migration baseline**：Phase 00 的 `20260731_0001` 已创建 `users` 和 `user_sessions`；本阶段只能通过新的 additive Alembic revision 扩展它们，不得修改已验证的基础 revision。

## Touchpoints

### Backend

```text
apps/api/app/api/v1/auth.py
apps/api/app/api/v1/catalog.py
apps/api/app/api/v1/subscriptions.py
apps/api/app/api/v1/papers.py
apps/api/app/models/{user,session,subscription,source_watch,paper,...}.py
apps/api/app/schemas/...
apps/api/app/repositories/...
apps/api/app/services/{auth,watch,normalization,ingestion}.py
apps/api/app/adapters/{base,crossref}.py
apps/api/app/tasks/{source,paper}.py
apps/api/alembic/versions/...
apps/api/tests/{unit,integration,contract}/...
```

### Frontend

```text
apps/web/src/app/(auth)/{register,login}/...
apps/web/src/app/(dashboard)/subscriptions/...
apps/web/src/app/(dashboard)/papers/...
apps/web/src/components/{auth,subscriptions,papers,sources}/...
apps/web/tests/...
packages/api-client/...
```

## Public Contracts

### Auth

- `POST /api/v1/auth/register`
- `POST /api/v1/auth/login`
- `POST /api/v1/auth/logout`
- `GET /api/v1/auth/me`
- `GET /api/v1/auth/csrf`

统一错误 envelope 不区分“邮箱存在/密码错误”等可枚举细节。

### Catalog and Subscriptions

- `GET /api/v1/catalog/platforms`
- `GET /api/v1/catalog/journals?platform=crossref&q=`
- `POST /api/v1/subscriptions`
- `GET /api/v1/subscriptions`
- `GET /api/v1/subscriptions/{id}`
- `PATCH /api/v1/subscriptions/{id}`
- `DELETE /api/v1/subscriptions/{id}`

### Papers

- `GET /api/v1/subscriptions/{id}/feed`（本阶段为实时期刊结果视图，响应注明 `materialized=false`）
- `GET /api/v1/papers/{paper_id}`
- `GET /api/v1/papers/by-doi/{doi:path}`

### Adapter

实现架构文档中的 `PollRequest`、`RawPaper`、`PollResult` 和异步 `SourceAdapter.poll()` 契约。

## Data Model

新增或完成：

- `users`, `user_sessions`
- `subscriptions`, `subscription_sources`, `subscription_journals`
- `source_watches`, `source_checkpoints`, `subscription_watches`
- `papers`, `paper_source_records`, `paper_authors`, `paper_keywords`
- 必要的 `task_failures` 最小表，仅记录可安全展示的失败信息

关键约束：规范化 email/DOI 唯一；`(source_platform, source_record_id)` 唯一；`(paper_id, author_order)` 唯一；绑定关系复合主键。

## Blast Radius

- Auth/Cookie/CSRF 影响全部后续 Web API 调用。
- 核心论文 schema 和 DOI 标准化影响所有后续来源合并。
- SourceWatch/checkpoint 事务语义影响可靠性和 API 配额。
- Raw metadata 清理影响合规底线。
- OpenAPI 响应变化影响 Web 类型和 E2E。

## Implementation Checklist

### Stage 0 — Pre-Phase Research

- [ ] 读取已归档的 Phase 00 计划、Phase 00 report、真实 context 路由、迁移和错误 envelope 模式。
- [ ] 使用官方文档核实 Crossref filters、cursor、select、polite pool、限流头和联系邮箱要求。
- [ ] 核实 ISSN 规范化/校验规则、Crossref 样本中日期和作者边界情况。
- [ ] 给出 schema/认证/Adapter 研究结论和偏差，暂停等待执行批准。

### Stage 1 — Authentication and Authorization

- [ ] 通过新的 additive migration 扩展现有 `users`/`user_sessions` 并实现仓储；密码和会话只存安全哈希，不修改 Phase 00 revision。
- [ ] 实现 register/login/logout/me、CSRF、速率限制和 Cookie 属性。
- [ ] 添加资源 ownership 依赖并覆盖越权测试。
- [ ] 完成注册、登录和保护路由 UI。

### Stage 2 — Subscription and Watch Model

- [ ] 实现订阅、来源、期刊、watch、checkpoint 和绑定迁移。
- [ ] 实现 ISSN 校验、Crossref 期刊搜索和订阅 CRUD。
- [ ] 使用数据库唯一约束/事务确保多用户共用同一 watch。
- [ ] 完成创建订阅的“平台 + 期刊”最小 UI。

### Stage 3 — Crossref Ingestion

- [ ] 实现 HTTP client 超时、User-Agent/mailto、来源级限流、重试分类。
- [ ] 实现 cursor 分页和更新时间 checkpoint；测试空页、重复页、429、5xx、超时和 malformed payload。
- [ ] 实现 metadata sanitizer、DOI/标题/ISSN/日期标准化及作者提取。
- [ ] 用事务 upsert papers、authors、keywords 和 source evidence；整页成功后推进 checkpoint。
- [ ] 注册 `source.poll`、`paper.normalize` 任务并防止并发轮询同一 watch。

### Stage 4 — Product Surface

- [ ] 实现论文列表、详情、来源展开和 DOI 官方链接。
- [ ] 列表明确显示“当前期刊记录”，避免误称领域推荐日报。
- [ ] 添加 loading、empty、partial metadata 和来源故障状态。
- [ ] 重新生成 API client 并完成 E2E。

## Test Procedure

### Automated

```bash
pnpm lint && pnpm typecheck
pnpm test
pnpm api:test -- -m 'not live_api'
pnpm openapi:check
pnpm build
pnpm test:e2e --grep @crossref
```

Crossref 测试使用 `respx`/MockTransport 和脱敏 fixture；live smoke 仅在显式环境变量开启时运行一次小查询。

### Data Verification

```sql
SELECT source_platform, watch_type, journal_issn, count(*)
FROM source_watches GROUP BY 1,2,3 HAVING count(*) > 1;

SELECT doi, count(*) FROM papers
WHERE doi IS NOT NULL GROUP BY doi HAVING count(*) > 1;

SELECT source_platform, source_record_id, count(*)
FROM paper_source_records GROUP BY 1,2 HAVING count(*) > 1;

SELECT checkpoint, last_success_at, consecutive_errors
FROM source_checkpoints;
```

预期前三个查询均为 0 行；重复执行同一 fixture 后论文、作者和来源记录计数不增长。

### Compliance Verification

对所有 JSONB 和 API 响应扫描禁存键及 URL query：`abstract|full_text|body|pdf|cookie|authorization|token`，结果必须为 0；人工抽样确认页面不显示摘要或 PDF。

### Error Handling

- 429 + `Retry-After`：任务重试，checkpoint 不前进。
- 某页部分记录无标题：记录安全失败，不提交错误 checkpoint。
- 两个 worker 同时轮询：只有一个获得锁，数据不重复。
- 未登录、CSRF 缺失、访问其他用户 subscription：分别返回正确 401/403/404 策略。

### Manual Test

1. 注册两个用户并分别登录。
2. 两个用户订阅同一 ISSN，确认只生成一个 Crossref watch。
3. 触发受控轮询，页面出现论文题目、作者、日期、期刊、DOI 和来源。
4. 打开 DOI，确认跳到 `doi.org`；来源详情显示 retrieved time。
5. 刷新/重试任务，确认记录无重复；第二用户不能访问第一用户订阅。

### Regression Check

- `/health/live`、`/health/ready`。
- Alembic 从空库 upgrade head。
- foundation Playwright smoke。
- Celery `system.ping`。

## Acceptance Criteria

- [ ] 邮箱密码认证、会话撤销、CSRF 和 ownership 测试通过。
- [ ] 用户可按有效 ISSN 创建、修改和删除 Crossref 订阅。
- [ ] 多用户相同条件只产生一个启用的 watch。
- [ ] Crossref 增量轮询遵守 cursor、更新时间、联系邮箱和来源限流。
- [ ] DOI、来源记录、作者和任务重试均幂等。
- [ ] 页面只展示允许的书目元数据和官方链接。
- [ ] 429/5xx/超时不丢 checkpoint，失败可诊断但不泄密。
- [ ] 禁存内容扫描结果为 0。
- [ ] Phase 00 回归检查通过，用户确认完整闭环。

## Verification Evidence

Report 记录测试输出、迁移 revision、OpenAPI diff、幂等 SQL、共享 watch SQL、429 注入、合规扫描、E2E trace/截图和用户确认。认证/迁移/API 风险证据写入 `reports/harness/phase-01/`。

## Blocker Rules

Crossref 官方增量语义与计划不符；无法安全推进 checkpoint；合规清理无法证明；认证风险门禁失败；唯一约束导致不可恢复数据冲突。任一情况均标记 `🚧 BLOCKED`，不得用降低安全性绕过。

## What Green Proves

Green 证明 Crossref 单来源核心闭环、认证隔离、幂等和合规边界成立；不证明 OpenAlex 增强、关键词匹配或 materialized 日报成立。

## Resume and Execution Handoff

- 先读 umbrella、本文件、`process/features/paper-daily-mvp/completed/completed_phase_00_foundation_PLAN_31-07-26.md`、Phase 00 report、`process/context/all-context.md` 及测试文档。
- Phase 00 已 `✅ VERIFIED`、提交并完成 UPDATE PROCESS；本阶段现可进入 RESEARCH，但尚未获得 EXECUTE 批准。
- 唯一 execute anchor：本文件。
- 完成后先提交实现并进入 UPDATE PROCESS，再转到 `phase_02_openalex_matching_feeds_PLAN_31-07-26.md`。

## Cursor Plan + RIPER-5 Guidance

逐 Stage 执行，Stage 0 研究必须单独展示并暂停。不得提前实现 OpenAlex 或日报。

**Next Step**：进入本阶段 RESEARCH，读取 Phase 00 证据并核实认证、迁移、Crossref cursor/限流/联系邮箱要求；展示结论获批后，用户再明确输入 `ENTER EXECUTE MODE`。
