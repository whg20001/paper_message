# Phase 02：OpenAlex 增强、领域匹配与日报

**Date**: 2026-07-31
**Complexity**: COMPLEX — Phase Program Stage 02
**Status**: ⏳ PLANNED
**Parent**: `paper_daily_mvp_PROGRAM_PLAN_31-07-26.md`
**Depends on**: Phase 01 `✅ VERIFIED`
**Report target**: `process/features/paper-daily-mvp/reports/phase-02-openalex-feeds_REPORT_31-07-26.md`

## Overview

接入 OpenAlex 作为发现和主题增强源，完成关键词/排除词/Topic 的版本化可解释匹配、订阅预览和 materialized 日报。阶段结束后，用户可为指定期刊配置领域并查看当日与历史推荐，以及“为什么推荐”。

## Context and Goals

### Objective

```text
Crossref/OpenAlex records -> evidence-aware merge
-> normalized keywords/topics -> subscription matcher
-> subscription_matches -> daily_feeds/feed_items
-> preview + today/history UI
```

### Out of Scope

arXiv 分类、预印本关系、邮件通知、向量检索、LLM 分类、OpenSearch。

## Phase Completion Rules

只有 Integration Test、Manual Test、Data Verification、Error Handling、User Confirmation，以及 Phase 00/01 重叠表面的代表性回归均通过时才标记 `✅ VERIFIED`。

状态：⏳ PLANNED / 🔨 CODE DONE / 🧪 TESTING / ✅ VERIFIED / 🚧 BLOCKED。

## Architecture Decisions

1. **OpenAlex role**：按 Source ID/ISSN 发现或补全；优先 DOI 合并；保存 Work、Source、Topic、Keyword ID。
2. **Field provenance**：DOI/官方 URL 仍优先 Crossref；OpenAlex 主题与关键词不得覆盖其他证据，使用关联表累积。
3. **Matcher**：纯规则、确定性、版本化；标题短语 +5、单词 +3、关键词 +3、Topic +3、期刊分类 +1，排除词直接排除。
4. **Normalization**：Unicode NFKC + casefold + 空白规范化；不做语言翻译或模糊同义词扩展。
5. **Preview**：只查询最近已入库数据，不触发大范围外部 API。
6. **Feed**：按订阅时区计算 `feed_date`；数据库时间统一 UTC；`(subscription_id,paper_id,feed_date)` 唯一。
7. **Determinism**：同一 classifier version 与输入产生相同结果；相同分数按发表日期、first_seen、paper_id 稳定排序。

## Touchpoints

### Backend

```text
apps/api/app/adapters/openalex.py
apps/api/app/services/{enrichment,matching,feeds,dates}.py
apps/api/app/tasks/{source,paper,subscription,feed}.py
apps/api/app/models/{paper_topic,subscription_filter,subscription_match,daily_feed,feed_item}.py
apps/api/app/api/v1/{catalog,subscriptions,feeds,papers}.py
apps/api/alembic/versions/...
apps/api/tests/{unit,integration,contract}/...
```

### Frontend

```text
apps/web/src/app/(dashboard)/subscriptions/{new,[id]}/...
apps/web/src/app/(dashboard)/feeds/{page,[date]}/...
apps/web/src/components/subscriptions/...
apps/web/src/components/feeds/...
apps/web/src/components/papers/source-provenance.tsx
packages/api-client/...
```

## Public Contracts

- `GET /api/v1/catalog/topics?platform=openalex&q=`
- `POST /api/v1/subscriptions/{id}/preview`
- `GET /api/v1/feeds/latest`
- `GET /api/v1/feeds/{date}`
- `GET /api/v1/subscriptions/{id}/feed`
- 订阅 create/patch 增加 `include_keywords`、`exclude_keywords`、`topic_ids`、`daily_item_limit`、`timezone`、`delivery_time`。

日报 item 至少返回：paper ID、title、authors、journal/source、display date、DOI/official URL、keywords、system tags、source platforms、match score、match reason、provenance summary。

## Data Model

新增或完成：

- `paper_topics`：topic ID/name/type/source 唯一证据
- `subscription_filters`：typed filters，保留原值和 normalized value
- `subscription_matches`：score、matched_rules、matched_keywords、classifier_version
- `daily_feeds`：subscription、feed_date、timezone、materialized_at、status
- `feed_items`：feed、paper、rank、score、reason snapshot

OpenAlex evidence 仍进入 `paper_source_records`；不得在 `papers` 中保存无法追踪来源的派生主题。

## Blast Radius

- 多来源 merge 可能改变 Phase 01 已有论文字段，必须保证来源优先级和 DOI 身份稳定。
- 订阅 API schema 扩展影响前端表单和生成客户端。
- 用户时区与 feed_date 影响所有日报查询和唯一键。
- 匹配器版本变化可能重排结果，必须保留历史 reason snapshot。
- OpenAlex API 配额影响轮询调度和批量策略。

## Implementation Checklist

### Stage 0 — Pre-Phase Research

- [ ] 读取已归档 Phase 01 plan、Phase 01 report/security evidence、真实论文 schema、ingestion service、`source.poll` 事务测试和 OpenAPI 约定。
- [ ] 核实 OpenAlex 当前认证、免费额度、cursor、filter、select、Source/Topic/Keyword 字段、DOI 和时间过滤格式；不得复用未经验证的 Crossref 参数语法。
- [ ] 使用真实脱敏样本评估 ISSN/Source ID 映射、deleted/updated work 和缺失 DOI。
- [ ] 评审每来源 checkpoint/cursor 语义、session advisory lock 的事务边界，以及包含 API key/contact/query identity 的 HTTP 日志策略。
- [ ] 评审匹配 Unicode、短语边界、时区/DST 和历史重算策略。
- [ ] 展示发现、Phase 01 回归矩阵和必要计划修订，暂停等待执行批准。

### Stage 1 — OpenAlex Adapter and Enrichment

- [ ] 实现 OpenAlex API key 配置、来源独立限流、批量过滤、source-specific cursor/checkpoint；持久状态不得盲目复用 Crossref cursor/时间格式。
- [ ] 建立脱敏 fixtures，覆盖 DOI/无 DOI、多 topic、分页、429、deleted work 和精确请求参数格式。
- [ ] 实现 OpenAlex sanitizer/normalizer 与证据写入。
- [ ] 按字段优先级 merge，不改变稳定 paper ID/DOI；记录冲突而非静默覆盖。
- [ ] 注册 OpenAlex `source.poll`/`paper.enrich` 任务，并用真实 `_poll_source` 集成测试证明 advisory lock、page commit 和 checkpoint 在 worker 事务边界内持久化。
- [ ] 验证 `httpx/httpcore` 不记录 API key、contact 或完整敏感 query URL。

### Stage 2 — Subscription Filters and Matcher

- [ ] 添加 filter/topic/match schema 与迁移、索引和约束。
- [ ] 实现可测试的文本规范化、短语边界、排除词和评分函数。
- [ ] 保存 matcher input evidence、reason、version，并支持幂等重算。
- [ ] 实现 topic catalog 搜索和四步订阅向导的关键词/排除词/Topic 步骤。

### Stage 3 — Preview and Materialized Feeds

- [ ] Preview 只读最近库内数据，设置条数/时间上限并返回可解释原因。
- [ ] 实现 subscription.match 与 feed.materialize 任务，事务 upsert feed/items。
- [ ] 正确处理 IANA timezone、DST、item limit 和稳定排序。
- [ ] 实现 latest/date/subscription feed API 与授权。

### Stage 4 — Feed UI and Provenance

- [ ] 实现今日论文、历史日期、订阅筛选、empty/error/loading 状态。
- [ ] 卡片展示题目、作者、日期、期刊、关键词、标签、DOI、推荐原因和来源平台。
- [ ] 来源展开显示字段级 provenance 和 first seen/retrieved time。
- [ ] 完成 responsive、键盘导航、基本 WCAG AA 对比度和 E2E。

## Test Procedure

### Automated

```bash
pnpm lint && pnpm typecheck
pnpm test
pnpm api:test -- -m 'not live_api'
pnpm openapi:check
pnpm build
pnpm test:e2e --grep @matching
pnpm test:e2e --grep @feeds
```

关键属性测试：大小写/Unicode 变体得分一致；排除词永远优先；重算不重复；时区日期在 DST 边界正确。

### Data Verification

```sql
SELECT subscription_id, paper_id, count(*)
FROM subscription_matches GROUP BY 1,2 HAVING count(*) > 1;

SELECT subscription_id, paper_id, feed_date, count(*)
FROM feed_items fi JOIN daily_feeds df ON df.id = fi.daily_feed_id
GROUP BY 1,2,3 HAVING count(*) > 1;

SELECT classifier_version, count(*) FROM subscription_matches GROUP BY 1;

SELECT p.doi, psr.source_platform, count(*)
FROM papers p JOIN paper_source_records psr ON psr.paper_id=p.id
WHERE p.doi IS NOT NULL GROUP BY 1,2 ORDER BY 1;
```

重复执行 enrich、match 和 materialize 后，唯一计数稳定，reason snapshot 不丢失。

### Error Handling

- OpenAlex 配额耗尽/429：只暂停对应来源，Crossref 继续。
- Topic 已失效：订阅保留可诊断状态，不删除用户配置。
- 无效 timezone：API 拒绝；DST 切换日只生成一个指定 feed_date。
- 单条 enrichment 冲突：记录冲突证据，不破坏已验证 Crossref 字段。
- Preview 结果过大：受硬限制约束，不触发外部扫描。

### Manual Test

1. 编辑既有 Crossref 订阅，添加包含词、排除词和 OpenAlex Topic。
2. 预览最近库内论文，检查命中和排除原因。
3. 触发 OpenAlex 增强与匹配；打开今日论文并切换历史日期。
4. 抽样手算至少五篇分数，与保存 score/reason 一致。
5. 展开来源，确认 DOI 来源优先级、OpenAlex Topic 证据和获取时间。
6. 用户确认移动端/桌面端核心流程可用。

### Regression Check

- Phase 00：健康检查、空库迁移、foundation smoke。
- Phase 01：登录/CSRF/ownership、同 ISSN 共享 watch、Crossref 幂等 fixture、真实 worker 事务持久化、日期过滤格式及 contact/mailto 日志扫描。

## Acceptance Criteria

- [ ] OpenAlex 按 Source/ISSN 增量获取并遵守当前认证和配额策略。
- [ ] 同 DOI 的 Crossref/OpenAlex 记录合并到同一论文且证据均保留。
- [ ] 用户可设置包含词、排除词和 OpenAlex Topic。
- [ ] 匹配得分确定、版本化、可解释，排除词优先。
- [ ] Preview 不触发外部大查询。
- [ ] 今日、历史和订阅日报 API/UI 正确处理时区、排序和数量限制。
- [ ] Feed 重算、任务重试和并发执行不产生重复 item。
- [ ] 来源详情与推荐原因可见且不包含禁存内容。
- [ ] 上游回归检查通过，用户确认领域日报闭环。

## Verification Evidence

Report 记录 OpenAlex 契约样本、限流/429、字段优先级冲突、匹配 truth table、DST 边界、幂等 SQL、E2E trace/截图、回归结果和用户确认。公共 API/迁移风险证据放入 `reports/harness/phase-02/`。

## Blocker Rules

OpenAlex 许可/配额不能支持计划用法；字段 merge 会破坏稳定身份；匹配无法稳定重现；feed_date 在支持时区下不确定；合规扫描失败。出现任一项即 `🚧 BLOCKED`。

## What Green Proves

Green 证明 Crossref + OpenAlex 多来源证据合并、规则匹配、预览和 Web 日报成立；不证明 arXiv 预印本流程或生产运维就绪。

## Resume and Execution Handoff

- 先读 umbrella、本文件、归档 Phase 01 plan、Phase 01 report/security evidence、`process/context/all-context.md` 及其数据/测试路由。
- Phase 01 已验证并归档于 `process/features/paper-daily-mvp/completed/completed_phase_01_crossref_vertical_slice_PLAN_31-07-26.md`；执行提交为 `e5cd105`。
- 当前只允许 Stage 0 RESEARCH；后续唯一 execute anchor 才是本文件，且仍需新的明确 EXECUTE 批准。
- 完成后先提交实现和 UPDATE PROCESS，再选择 `phase_03_arxiv_preprints_PLAN_31-07-26.md`。

## Cursor Plan + RIPER-5 Guidance

Stage 0 必须重新验证 OpenAlex 当前官方契约并暂停。不得在本阶段实现 arXiv。

**Next Step**：进入本阶段 RESEARCH，核实 OpenAlex 官方契约与 Phase 01 后真实代码边界；展示研究结论并暂停，获批后才可进入 PLAN/EXECUTE。