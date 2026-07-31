# Phase 00：项目基础设施与可验证底座

**Date**: 2026-07-31
**Complexity**: COMPLEX — Phase Program Stage 00
**Status**: ✅ VERIFIED — automated/runtime evidence and user confirmation complete
**Parent**: `paper_daily_mvp_PROGRAM_PLAN_31-07-26.md`
**Report target**: `process/features/paper-daily-mvp/reports/phase-00-foundation_REPORT_31-07-26.md`

## Overview

从只有架构文档的空目录建立可重复的开发、测试和容器运行底座。此阶段不接入真实数据源，也不实现完整订阅业务；它只证明 Next.js、FastAPI、PostgreSQL、Redis、Celery、Alembic、OpenAPI 契约和测试工具能作为一个系统工作。

## Context and Goals

### Objective

- 建立 pnpm monorepo、Python `uv` 环境和版本锁。
- 启动 Web、API、PostgreSQL、Redis、worker 和 beat。
- 建立配置、日志、健康检查、迁移、OpenAPI 客户端和测试基线。
- 创建最小领域模型骨架，后续迁移可增量扩展。
- 根据真实脚手架创建 `process/context/all-context.md` 与 `process/context/tests/all-tests.md`。

### Dependencies

无。当前仓库只有 `paper_daily_mvp_architecture.md`，且没有 Git 元数据、代码或本地 context 文档。

### Out of Scope

认证 UI、Crossref 调用、论文业务列表、订阅向导、生产域名和云部署。

## Phase Completion Rules

本阶段只有在 Integration Test、Manual Test、Data Verification、Error Handling、User Confirmation 和回归检查（首阶段无上游回归，需明确记录跳过原因）均完成后才可标记 `✅ VERIFIED`。

- ⏳ PLANNED：未开始
- 🔨 CODE DONE：代码存在但未完成验证
- 🧪 TESTING：正在验证
- ✅ VERIFIED：门禁和用户确认均通过
- 🚧 BLOCKED：存在有证据的阻塞

## Architecture Decisions

1. **Workspace**：pnpm 管理 JavaScript 工作区；Python 使用 `uv.lock`，根脚本统一封装常用命令。
2. **Web**：Next.js App Router、TypeScript strict、Tailwind CSS；版本在执行前查官方支持矩阵并锁定。
3. **API**：Python 3.12、FastAPI、Pydantic Settings、SQLAlchemy 2 async、Alembic、PostgreSQL 驱动。
4. **Queue**：Celery + Redis；任务模块与 API 共用 `apps/api/app` 领域代码。
5. **Contract**：FastAPI OpenAPI 为源，生成前端 TypeScript 类型客户端；CI 检测漂移。
6. **Configuration**：`.env.example` 只提供占位符；启动时校验必需变量；日志默认 JSON 且脱敏。
7. **Testing**：Pytest、Vitest/Testing Library、Playwright；集成测试使用隔离数据库和 Redis。

## Touchpoints

### Create

```text
package.json
pnpm-workspace.yaml
pnpm-lock.yaml
.env.example
.gitignore
apps/web/{app,components,lib,tests}/...
apps/api/pyproject.toml
apps/api/uv.lock
apps/api/app/{api,core,models,schemas,repositories,services,adapters,tasks}/...
apps/api/alembic/...
apps/api/tests/...
packages/api-client/...
infra/docker-compose.yml
infra/caddy/Caddyfile
scripts/...
process/context/all-context.md
process/context/tests/all-tests.md
```

### Expected foundational models

- `users`
- `user_sessions`
- `schema_metadata` only if needed; business tables remain for later migrations unless a shared base class requires them.

## Public Contracts

- `GET /health/live`：进程存活，不依赖下游。
- `GET /health/ready`：检查数据库和 Redis，可返回非 2xx。
- `GET /api/v1/system/info`：返回非敏感版本与环境标识。
- OpenAPI JSON 可稳定生成，前端不得手写与其重复的响应类型。
- Celery 注册最小 `system.ping` 任务用于集成验证。

## Blast Radius

- 根目录脚本和锁文件影响所有后续开发命令。
- Compose 网络、端口、卷与健康检查影响所有阶段。
- SQLAlchemy Base/Alembic 命名约定影响全部迁移。
- OpenAPI 生成方式影响前端所有 API 调用。
- 配置和日志模块属于全局安全边界。

## Implementation Checklist

### Stage 0 — Pre-Phase Research

- [x] 核实本机 Node、pnpm、Python、uv、Docker 与 Compose 可用版本。
- [x] 查阅 Next.js、FastAPI、SQLAlchemy、Celery 当前官方兼容版本；记录在 phase report，不盲用 latest。
- [x] 决定开发端口且检测冲突，推荐 Web `3000`、API `8000`、PostgreSQL `5432`、Redis `6379`。
- [x] 展示研究结论、版本矩阵、风险和精确文件清单，暂停等待执行批准。

### Stage 1 — Workspace and Applications

- [x] 初始化 pnpm workspace、根脚本、锁文件与 `.gitignore`。
- [x] 创建 Next.js strict TypeScript 应用和最小状态页。
- [x] 创建 FastAPI 包、设置、结构化日志、异常 envelope 和路由版本前缀。
- [x] 创建 `.env.example`，确认无真实密钥。

### Stage 2 — Persistence and Tasks

- [x] 配置 SQLAlchemy async engine、session、Alembic 命名约定和首个迁移。
- [x] 配置 Redis、Celery app、队列路由、worker/beat 启动与 `system.ping`。
- [x] 实现 live/readiness 健康检查和明确超时。
- [x] 写迁移升级/降级测试与数据库连接失败测试。

### Stage 3 — Contract and Web Integration

- [x] 输出确定性 OpenAPI 文档并生成 `packages/api-client` 类型。
- [x] Web 通过类型化客户端读取 `/api/v1/system/info`，处理 loading/error/success。
- [x] 添加 CORS/可信主机策略；开发环境只允许明确 origin。
- [x] 添加契约漂移检查脚本。

### Stage 4 — Containers, Tests and Context

- [x] 创建 Compose 服务：web、api、worker、beat、postgres、redis、reverse-proxy。
- [x] 添加健康检查、非 root 用户、持久卷和开发/生产边界说明。
- [x] 建立 Pytest、Vitest 和 Playwright smoke 测试。
- [x] 创建 `process/context/all-context.md` 路由和 `process/context/tests/all-tests.md` 命令真相源。
- [x] 补充 README 的本地启动、迁移、测试和清理步骤。

## Test Procedure

### Automated

```bash
pnpm install --frozen-lockfile
pnpm lint
pnpm typecheck
pnpm test
pnpm api:test
pnpm openapi:check
pnpm build
docker compose -f infra/docker-compose.yml up -d --build
pnpm test:e2e --grep @foundation
```

预期：所有命令退出码为 0；E2E 从反向代理访问 Web，Web 成功读取 API system info。

### Data Verification

```bash
cd apps/api && uv run alembic current
cd apps/api && uv run alembic downgrade -1 && uv run alembic upgrade head
docker compose -f infra/docker-compose.yml exec postgres \
  psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c '\dt'
```

确认迁移可回滚/重放，数据库中只有计划内表，Redis/数据库不暴露到生产代理公网入口。

### Error Handling

- 停止 PostgreSQL：`/health/live` 仍存活，`/health/ready` 明确失败。
- 停止 Redis：readiness 失败，API 不泄露连接串。
- 使用缺失必需变量启动：进程快速失败并只报告变量名。
- 让 Web 请求不可达 API：页面显示可恢复错误而非白屏。

### Manual Test

1. 复制 `.env.example` 为本地环境文件并使用非生产值。
2. 一条 Compose 命令启动整个栈。
3. 浏览器访问代理首页，确认状态卡显示 API、数据库、Redis 可用。
4. 检查容器日志无密钥、密码、连接 URL 或异常堆栈泄露。
5. 用户确认可按 README 在干净环境重复操作。

## Acceptance Criteria

- [x] 锁定并记录受支持的 Node/pnpm/Python/uv/框架版本。
- [x] 六个运行服务和反向代理可由 Compose 启动并通过健康检查。
- [x] Alembic 首个迁移可 upgrade、downgrade、re-upgrade。
- [x] Web 使用生成契约调用 API，无重复手写 DTO。
- [x] Celery worker 成功执行 `system.ping`。
- [x] 单元、集成、构建和 foundation E2E 全部通过。
- [x] 缺失依赖和配置时错误安全且可诊断。
- [x] `process/context/all-context.md` 与测试文档反映真实命令。
- [x] 用户完成手工启动并明确确认。

## Verification Evidence

在 report 中记录：版本矩阵、完整命令及退出码、容器 `ps`、健康响应、迁移 revision、Celery task ID/result、Playwright trace/截图、错误注入结果和用户确认。高风险容器/迁移证据写入 `reports/harness/phase-00/`。

## Blocker Rules

以下情况标记 `🚧 BLOCKED`：Docker/端口策略无法满足隔离要求；框架版本互不兼容；迁移不能在空库稳定重放；OpenAPI 生成不可确定；配置必须依赖真实生产密钥才能测试。

## What Green Proves

Green 只证明开发和测试底座可重复、服务能通信、迁移/契约基线成立；不证明认证、真实论文采集或订阅功能可用。

## Resume and Execution Handoff

- 本计划已完成验证，并在 Phase 00 执行提交后通过 UPDATE PROCESS 归档。
- 执行事实与偏差见 `process/features/paper-daily-mvp/reports/phase-00-foundation_REPORT_31-07-26.md`。
- 本文件仅作为历史 execute anchor，不得再次用于执行。
- Phase 01 后续已完成并归档至 `process/features/paper-daily-mvp/completed/completed_phase_01_crossref_vertical_slice_PLAN_31-07-26.md`。

## Cursor Plan + RIPER-5 Guidance

Phase 00 已 `✅ VERIFIED` 并关闭。其 green check 只证明基础设施、迁移、契约和测试底座，不包含 Crossref 或认证行为。

**Next Step**：读取 Phase 00 report 和当前 context，然后针对 Phase 01 进入 RESEARCH；未获新的执行批准前不得实现 Phase 01。
