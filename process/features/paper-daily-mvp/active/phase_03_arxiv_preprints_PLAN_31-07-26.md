# Phase 03：arXiv 发现与预印本关系

**Date**: 2026-07-31
**Last revised**: 2026-08-01 after verified Phase 02
**Complexity**: COMPLEX — Phase Program Stage 03
**Status**: ⏳ PLANNED
**Parent**: `paper_daily_mvp_PROGRAM_PLAN_31-07-26.md`
**Depends on**: Phase 02 `✅ VERIFIED`
**Report target**: `process/features/paper-daily-mvp/reports/phase-03-arxiv_REPORT_31-07-26.md`

## Overview

先重新研究 arXiv 发现如何融入已验证的期刊优先产品：独立预印本发现入口、期刊 taxonomy 到 arXiv category 的映射，或其他来源隐藏方案均需在 RESEARCH/INNOVATE 后选择，不能预设普通用户直接选择数据平台。获批后再通过 arXiv 官方 API/OAI-PMH 允许的机器访问方式发现预印本，保证 arXiv ID/version 幂等，并以关系而非覆盖/删除方式关联正式 DOI 论文。UI 必须明确标记“预印本”并显示 arXiv 来源致谢。

## Context and Goals

### Objective

- RESEARCH/INNOVATE 明确 arXiv 与期刊优先 UX 的产品入口；普通用户不得被迫理解 Crossref/OpenAlex/arXiv 平台差异。
- 若获批方案包含分类选择，用户选择的是预印本研究范围而非底层数据源开关。
- 全局 category watch 增量发现题目、作者、分类、首次提交/更新时间和可选 DOI。
- arXiv 记录进入既有 matcher/feed，不被错误标记为正式发表。
- DOI 对应的期刊版本与预印本保持独立身份并建立 `PUBLISHED_AS` 候选/确认关系。

### Out of Scope

下载 PDF、获取摘要、抓取 arXiv HTML、全文版本比较、自动声称预印本和期刊论文完全等价。

## Phase Completion Rules

只有 Integration Test、Manual Test、Data Verification、Error Handling、User Confirmation，以及 Phase 00–02 重叠表面的代表性回归均通过时才标记 `✅ VERIFIED`。

状态：⏳ PLANNED / 🔨 CODE DONE / 🧪 TESTING / ✅ VERIFIED / 🚧 BLOCKED。

## Architecture Decisions

1. **Product and access path**：先比较独立预印本入口、现有期刊 taxonomy 映射和来源隐藏分类选择；用户批准产品方向后，再依据当前条款在官方 API 与 OAI-PMH 中选择增量方案。禁止直接复用旧“用户选择平台”假设和 HTML 抓取。
2. **Identity**：规范化 arXiv ID 去除 URL/前缀和版本后缀作为 work ID，版本号另存；`arXiv:xxxx.v2` 更新同一 paper 的 source evidence/version history，不制造重复论文。
3. **Record type**：`record_kind=PREPRINT`；UI/Feed 始终显式显示预印本。
4. **Dates**：保存首次提交、最近更新、来源创建/更新时间；展示优先首次提交或明确标注更新时间，不伪装为期刊 online date。
5. **Relations**：`paper_relations` 表示 `PUBLISHED_AS/PREPRINT_OF/VERSION_OF`，包含 confidence、evidence、status；仅 DOI 明确证据可自动确认，标题候选只进入 review 状态。
6. **Compliance**：持久化前移除 Atom/OAI 中摘要内容，官方落地页使用 `https://arxiv.org/abs/{id}`，不存 PDF URL。

## Touchpoints

### Backend

```text
apps/api/app/adapters/arxiv.py
apps/api/app/services/{normalization,relations,matching,feeds}.py
apps/api/app/models/{paper_relation,paper_version}.py
apps/api/app/tasks/{source,paper}.py
apps/api/app/api/v1/{catalog,subscriptions,papers,feeds}.py
apps/api/alembic/versions/...
apps/api/tests/{unit,integration,contract}/...
```

### Frontend

```text
apps/web/components/subscriptions/arxiv-category-picker.tsx
apps/web/components/papers/preprint-badge.tsx
apps/web/components/papers/paper-relations.tsx
apps/web/components/sources/arxiv-attribution.tsx
apps/web/app/(dashboard)/papers/...
apps/web/app/(dashboard)/feeds/...
packages/api-client/...
```

## Public Contracts

以下契约均为 Stage 0 研究后的候选，不是当前已批准 API：

- `GET /api/v1/catalog/arxiv-categories`
- Subscription 可增加来源隐藏的 preprint discovery/category 配置；不得在 RESEARCH 前锁定 `platform=arxiv` 为普通用户表单字段。
- Paper/feed response 增加 `record_kind`, `arxiv_id`, `arxiv_version`, `relations`, `source_attribution`。
- `GET /api/v1/papers/{paper_id}` 返回关系证据，但不将候选关系描述为已确认。

## Data Model

- `papers` 增加/确认 `record_kind`, `arxiv_id` 唯一可空字段。
- `paper_versions`：paper、source、version label、submitted_at、updated_at、source evidence。
- `paper_relations`：from/to paper、relation_type、status、confidence、evidence JSON、唯一方向约束。
- `source_watches` 使用 `watch_type=category`、`category_code`。

迁移必须保持 Phase 01/02 既有论文默认语义；旧数据可安全回填为 `JOURNAL_ARTICLE` 或 `UNKNOWN`，不得假定所有 DOI 都是正式期刊论文。

## Blast Radius

- 论文 identity 和 record kind 影响所有详情、feed、排序和过滤。
- 日期优先级变化可能影响历史日报顺序。
- 关系模型会连接已有 DOI 论文，错误自动合并风险高。
- arXiv 来源节奏和 ToU 影响调度频率。
- 禁止摘要/PDF 的清理器需要覆盖 XML/Atom 输入。

## Implementation Checklist

### Stage 0 — Pre-Phase Research

- [ ] 读取 archived Phase 02 plan/report、真实 journal-first wizard、matcher/feed/identity 代码和 context。
- [ ] 重新研究并比较：独立预印本发现入口、期刊/OpenAlex taxonomy 到 arXiv category 映射、来源隐藏分类选择；说明各自对现有订阅与日报的影响。
- [ ] 核实 arXiv 当前 API/OAI-PMH ToU、访问间隔、分页/重同步、分类 taxonomy 和 attribution 要求。
- [ ] 收集不含持久化摘要的测试 fixtures：旧/新 ID、版本、DOI、有无 journal reference、跨分类。
- [ ] 评审 ID/version 规范化、日期语义、关系自动确认阈值和迁移回填。
- [ ] 展示产品入口与访问方案的 RESEARCH 结论，进入 INNOVATE 比较并暂停；没有用户批准不得实现候选契约。

### Stage 1 — Schema and Catalog

- [ ] 添加 record kind、arXiv ID、version、relation schema/迁移与索引。
- [ ] 安全回填既有数据并验证无错误分类。
- [ ] 建立版本化 arXiv category catalog 和选择 API。
- [ ] 扩展订阅表单与 watch 共享逻辑。

### Stage 2 — arXiv Adapter

- [ ] 实现官方机器接口 client、明确 User-Agent、节流、超时、分页和 checkpoint。
- [ ] 解析 XML/Atom 时在落库前丢弃 summary、PDF link 和非允许字段。
- [ ] 标准化 arXiv ID/version、分类、作者、日期、可选 DOI 和官方 abs URL。
- [ ] 测试重复版本、乱序更新、撤回/缺失记录、429/503、解析错误和断点续传。

### Stage 3 — Relations and Matching

- [ ] DOI 明确相同时建立可审计 relation，不直接删除/覆盖预印本。
- [ ] 标题+作者+年份仅生成候选 relation，禁止自动确认。
- [ ] 将 arXiv Category 接入 matcher，记录 reason 与 classifier version。
- [ ] 保证 feed 去重策略不会隐藏用户需要区分的预印本/正式版本；展示关系提示。

### Stage 4 — UI and Attribution

- [ ] 分类选择器支持搜索/分组并保存 category code。
- [ ] Feed/详情显示预印本 badge、arXiv ID/version、首次提交/更新时间。
- [ ] 官方链接仅打开 arXiv abs 页面；不生成 PDF 按钮。
- [ ] 按当前 ToU 显示来源致谢和关系置信状态。
- [ ] 完成响应式、无障碍和 E2E。

## Test Procedure

### Automated

```bash
pnpm lint && pnpm typecheck
pnpm test
pnpm api:test
pnpm api:test:integration
pnpm openapi:check
pnpm build
pnpm test:e2e --grep @arxiv
```

属性/fixture 测试覆盖：ID 前缀/URL/版本规范化；同 work 多版本幂等；summary/PDF 永不持久化；候选关系不自动确认。

### Data Verification

```sql
SELECT arxiv_id, count(*) FROM papers
WHERE arxiv_id IS NOT NULL GROUP BY 1 HAVING count(*) > 1;

SELECT paper_id, source_platform, version_label, count(*)
FROM paper_versions GROUP BY 1,2,3 HAVING count(*) > 1;

SELECT from_paper_id, to_paper_id, relation_type, status, confidence
FROM paper_relations ORDER BY created_at;

SELECT record_kind, count(*) FROM papers GROUP BY 1;
```

重复 ingest v1/v2/v2 后只存在一个 paper、两个版本证据；明确 DOI relation 可确认，标题相似 relation 仍为 candidate。

### Compliance Verification

扫描 JSONB、页面响应和日志中的 `summary|abstract|pdf|/pdf/`；允许的代码/测试键名需与持久化结果分开评估，生产数据命中必须为 0。检查 abs URL 与 attribution。

### Error Handling

- 服务节流/503：checkpoint 不推进，使用来源独立退避。
- XML 单条 malformed：安全记录并允许批次策略按研究结论处理，不静默丢游标。
- v2 先于 v1：最终版本历史仍稳定。
- DOI 指向既有论文但元数据冲突：保留独立 paper + relation evidence，不破坏已有记录。
- 分类下线：既有订阅保留并显示诊断状态。

### Manual Test

1. 按 Stage 0 获批的来源隐藏产品入口创建预印本发现配置，并确认相同 category watch 跨用户共享。
2. 轮询受控 fixture/live smoke，查看预印本进入 feed。
3. 检查 badge、版本、分类、日期、arXiv abs 链接和来源致谢。
4. 检查有 DOI 的预印本与期刊论文关系，确认两条记录仍可分别查看。
5. 确认页面、API 和数据库没有摘要或 PDF URL。

### Regression Check

- Phase 00：健康、迁移、Compose smoke。
- Phase 01：认证/权限、Crossref 幂等、共享 watch、合规扫描。
- Phase 02：OpenAlex merge、匹配 truth table、preview/feed materialization、时区边界。

## Acceptance Criteria

- [ ] 用户可选择有效 arXiv 分类并创建/更新订阅。
- [ ] arXiv 增量访问遵守当前官方 ToU、节奏和 attribution。
- [ ] arXiv ID/version 规范化和重试保持幂等。
- [ ] 预印本在 API/UI 中不会被标记为正式发表。
- [ ] DOI 明确证据建立关系；低置信度标题匹配不自动合并或确认。
- [ ] 分类参与可解释匹配并保存 reason/version。
- [ ] 仅提供 arXiv 官方 abs 链接，不展示/存储摘要或 PDF。
- [ ] 上游回归检查通过，用户确认 arXiv 闭环。

## Verification Evidence

Report 记录官方条款/节奏依据、解析 fixtures、ID/version truth table、迁移回填、relation SQL、合规扫描、E2E trace/截图、回归结果和用户确认。schema/API 风险证据放入 `reports/harness/phase-03/`。

## Blocker Rules

当前 ToU 不支持计划访问方式；无法可靠增量；摘要/PDF 无法在落库前证明已清理；迁移误分类既有记录；关系逻辑会错误合并。任一项均标记 `🚧 BLOCKED`。

## What Green Proves

Green 证明 arXiv 分类发现、预印本身份、版本和关系模型可与既有日报共存；不证明生产部署、长期恢复或安全上线门禁已完成。

## Resume and Execution Handoff

- 先读 umbrella、本文件、Phase 02 report、`process/context/all-context.md` 及数据源/测试文档。
- Phase 02 已验证并归档；先读取 `process/features/paper-daily-mvp/completed/completed_phase_02_openalex_matching_feeds_PLAN_31-07-26.md`、Phase 02 report/harness 和 execution commit `5125567`。
- Integration tests 必须使用 guarded `paper_daily_test` 与 Redis 3/4/5；不得清空 runtime 用户/订阅。
- 唯一 execute anchor：本文件，但 Stage 0 后必须按获批产品/访问结论修订本计划再进入 EXECUTE。
- 完成后先提交实现和 UPDATE PROCESS，再选择 `phase_04_production_readiness_PLAN_31-07-26.md`。

## Cursor Plan + RIPER-5 Guidance

Stage 0 必须基于当时官方 arXiv 文档重新研究并暂停。不得通过 HTML/PDF 捷径实现。

**Next Step**：进入 Phase 03 RESEARCH，先回答 arXiv 如何融入期刊优先 UX 和当前官方机器访问约束；RESEARCH 后必须经过 INNOVATE/PLAN 与明确 `ENTER EXECUTE MODE`，不得直接实现。