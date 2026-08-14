# Phase 02：期刊优先的 OpenAlex 增强、领域匹配与日报

**Date**: 2026-07-31
**Last revised**: 2026-08-01
**Complexity**: COMPLEX — Phase Program Stage 02
**Status**: ✅ VERIFIED — Stages 1–5, automated/live gates and explicit desktop/mobile user acceptance pass
**Parent**: `paper_daily_mvp_PROGRAM_PLAN_31-07-26.md`
**Depends on**: Phase 01 `✅ VERIFIED`
**Report target**: `process/features/paper-daily-mvp/reports/phase-02-openalex-feeds_REPORT_31-07-26.md`

## Overview

把产品从“用户选择 Crossref/OpenAlex 数据源后订阅”修正为期刊优先流程：用户输入期刊名称、确认期刊、选择 OpenAlex Domain/Field/Subfield/Topic 与自定义包含/排除标签，平台先从本地公共论文库返回匹配结果；冷数据通过共享 Source Watch 异步补齐，然后用户基于同一条件保存订阅。Crossref 与 OpenAlex 是后台自动协作的证据源，不是普通用户需要理解的产品选项。

OpenAlex 使用已核实的免费层有界收敛方案：按 Source ID 查询、按 `publication_date` 发现近期论文、任务内 cursor、重叠日期窗口、周期性最近记录重扫。系统明确不宣称具备免费层不存在的完整 `created_date/updated_date` change stream。

## Quick Links

- [Context and Goals](#context-and-goals)
- [Phase Completion Rules](#phase-completion-rules)
- [Execution Brief](#execution-brief)
- [Architecture Decisions](#architecture-decisions-final)
- [Data Model](#data-model)
- [Public Contracts](#public-contracts)
- [Implementation Checklist](#implementation-checklist)
- [Verification Strategy](#verification-strategy)
- [Resume and Execution Handoff](#resume-and-execution-handoff)

## Context and Goals

### Product Flow

```text
journal name/ISSN search
-> select one resolved journal
-> choose OpenAlex taxonomy nodes and custom include/exclude labels
-> local cache preview
-> if cache is cold, acquire a short preview lease and asynchronously poll shared watches
-> refresh preview until ready/partial/failed
-> create subscription with exactly the previewed configuration
-> match new papers deterministically
-> materialize per-subscription local-date feeds
-> aggregate today/history feeds for the user
```

### Goals

1. 用户不需要选择 Crossref/OpenAlex；搜索入口只表达“期刊名称或 ISSN”。
2. 用户在订阅前看到该期刊中符合领域和标签的最新论文，并能看到匹配原因。
3. 冷期刊预览不阻塞 HTTP 等待外部 Works 扫描；轮询结果按状态逐步出现。
4. Crossref DOI/官方 URL 与 OpenAlex Source/Topic/Keyword 证据合并时不互相破坏。
5. OpenAlex 无 DOI Work 仍有来源原生身份、可重复获取的官方 OpenAlex 记录链接和稳定内部访问路径。
6. Matcher 对同一输入、filter version 和 classifier version 产生相同 score、reason 和排序。
7. 日报按 IANA timezone 的本地 `feed_date` 物化；本阶段没有精确 `delivery_time` 承诺。
8. 数据库、API、任务和 UI 继续只处理允许的公开书目元数据。

### Success Metrics

- 已缓存期刊的 preview 不发起外部 Works 请求，并返回已匹配的最新论文。
- 冷期刊 preview 首次返回 `syncing` 或 `partial`，后台成功后在相同请求配置下返回 `ready`；不同用户复用同一组全局 watches。
- OpenAlex 同一 Source/Work 重放后 Journal、Paper、SourceRecord、Identifier、Topic、Keyword、Match 和 FeedItem 计数稳定。
- 同 DOI 的 Crossref/OpenAlex 证据最终指向同一 canonical Paper；旧内部 Paper ID 在合并后仍可通过 alias 解析。
- 排除词命中时论文永不进入 preview、subscription match 或 feed。
- 用户能完成“搜索期刊 → 选领域/标签 → 看匹配最新论文 → 订阅 → 看今日/历史日报”的桌面和移动流程。

### In Scope

- OpenAlex API key、Source/Topic/Keyword/Work adapter 和独立额度控制。
- 期刊 Source ID 映射、免费层 publication-date 有界发现、最近记录重扫。
- DOI/来源 ID、无 DOI Paper、Paper alias 和多来源 additive evidence。
- OpenAlex taxonomy catalog、订阅领域/包含/排除过滤器。
- 本地 preview、异步冷启动状态、共享 preview lease。
- 版本化 matcher、subscription matches、materialized feeds。
- 期刊优先订阅向导、今日/历史 feed、匹配原因和 provenance UI。
- Phase 00/01 代表性回归与完整 Phase 02 evidence。

### Out of Scope

- OpenAlex Premium、Institutional、Partner 计划和 daily changefiles。
- 声称完整捕获旧记录回填、任意历史 metadata update 或 deletion tombstone。
- arXiv、预印本关系、邮件/即时消息通知、精确本地发送时间。
- 摘要、正文、PDF、Location content URL、付费墙资源和通用网页抓取。
- 模糊标题合并、翻译、同义词扩展、向量检索、LLM 分类、OpenSearch。
- 删除历史用户 Feed 后重新按新 classifier 改写 reason snapshot。

## Phase Completion Rules

Phase 02 只有满足以下全部条件才可标记 `✅ VERIFIED`：

1. **Integration Test**：OpenAlex adapter、worker 事务、preview、subscribe、match 和 feed 跨组件工作。
2. **Manual Test**：用户能从期刊搜索完成领域选择、预览、订阅和日报查看。
3. **Data Verification**：迁移、唯一键、证据合并、重放、match 和 feed SQL 检查通过。
4. **Error Handling**：401/429/5xx、冷启动中断、冲突、无 DOI、无效时区和部分来源失败可预测。
5. **User Confirmation**：用户明确确认桌面和移动核心流程符合期刊优先产品意图。
6. **Regression Check**：Phase 00 readiness/foundation 与 Phase 01 auth/ownership/Crossref/worker transaction 回归通过。
7. **Compliance/Security**：OpenAlex key、完整外部 URL、摘要/PDF/location/auth 数据在日志和持久化扫描中为零。

状态含义：

- ⏳ PLANNED — 尚未实现
- 🔨 CODE DONE — 代码存在但尚未端到端验证
- 🧪 TESTING — 正在完成集成、数据、错误和手工验证
- ✅ VERIFIED — 所有证据通过且用户确认
- 🚧 BLOCKED — 有证据的阻塞项使阶段不能完成

每个内部执行阶段结束都记录：测试、数据库状态、错误、偏差和下一阶段资格。内部阶段通过不等于整个 Phase 02 `✅ VERIFIED`。

## Execution Brief

### Stage 1 — Schema, Identity and Phase 01-safe Refactor

**What happens**：新增 OpenAlex/source identity、taxonomy、filter、match 和 feed schema；把 Crossref 写入改为只替换自身 evidence，并建立无 DOI/alias 规则。
**Integration points**：Alembic → SQLAlchemy models → repositories → existing Paper API。
**Test**：迁移往返、旧数据回填、Crossref replay、source-specific author/keyword replace、DOI/no-DOI merge truth table。
**Verify**：Phase 01 数据仍存在；既有 DOI/URL/Journal/Watch 不变；没有重复 identifiers。
**Done when**：schema 和 identity gate 全绿，旧 Phase 01 feed/detail 仍可读取。

### Stage 2 — OpenAlex Adapter, Watch Dispatch and Cold Cache

**What happens**：实现安全 OpenAlex client、Source mapping、bounded bootstrap/incremental polling、quota/error 分类和 platform dispatch。
**Integration points**：Settings/Redis → OpenAlex adapter → `source.poll` → ingestion → PostgreSQL checkpoint。
**Test**：固定 fixtures、精确参数、任务内 cursor、301、无 DOI、429 分类、advisory-lock transaction、重放。
**Verify**：在新 session 中确认 rows/checkpoint 持久；OpenAlex 失败不影响 Crossref watch。
**Done when**：受控 adapter/worker 路径可重放且无禁存内容或 key 日志泄露。

### Stage 3 — Taxonomy, Preview, Subscription and Matcher

**What happens**：提供 Topic 搜索/缓存、期刊优先 preview、preview lease、subscription filters 和版本化 matcher。
**Integration points**：Catalog API → preview service → source watches → matching service → subscription repository。
**Test**：Unicode/CJK/边界 truth table、排除优先、ownership/CSRF/rate limit、并发 preview 和 filter-version 重算。
**Verify**：preview 不持久化 match；subscribe 后保存完全相同的 filters；共享 watch 无重复。
**Done when**：API 能从缓存/冷启动返回可解释匹配并保存订阅。

### Stage 4 — Materialized Feed and History

**What happens**：实现 eager match、按需 materialization、15 分钟预热 sweep、per-subscription feed 和用户聚合 today/history。
**Integration points**：paper ingest → match tasks → daily feeds/feed items → feed APIs。
**Test**：并发/retry 幂等、DST 日期、filter edits、same-paper multi-subscription aggregate、empty/partial/failed。
**Verify**：唯一键无重复，reason snapshot 与 classifier/filter version 固定。
**Done when**：今日和历史 API 只返回 owned subscriptions 的物化结果。

### Stage 5 — Journal-first Web Flow and Full Verification

**What happens**：替换数据源优先 dashboard，增加订阅向导、同步状态、preview、feed/history/provenance UI。
**Integration points**：FastAPI OpenAPI → generated client → Next.js routes/components → Playwright。
**Test**：unit、contract、build、`@matching`、`@feeds`、Phase 00/01 regression、移动/桌面手工验收。
**Verify**：API/UI/DB/log compliance scans、live low-volume acceptance、截图/trace/report。
**Done when**：用户确认期刊优先闭环，报告和 harness evidence 完整。

### Expected Outcome

- 普通用户只看到期刊、领域、标签、匹配结果和订阅，不需要理解来源选择。
- 冷数据通过可见同步状态异步补齐，不用长时间等待一个 HTTP 请求。
- Crossref 与 OpenAlex 证据可追溯、可重放、不会互删。
- 最新结果按发表日期和稳定 tie-break 排序。
- 日报按本地日期稳定物化并可查看历史。

## Architecture Decisions Final

### AD-201：期刊优先、来源隐藏

搜索和订阅以内部 Journal/ISSN identity 为中心。Crossref 用于 catalog/DOI canonical metadata，OpenAlex 用于独立发现和 taxonomy evidence。`source_platform` 不再是新建订阅的用户输入；API 仍在 provenance 和诊断响应中公开实际来源。

### AD-202：最新语义是发表日期

“最新论文”按以下 display-date 优先级排序：`published_online_date`、`published_print_date`、`published_date`、`issued_date`，无日期时使用 `first_seen_at`。OpenAlex Work 映射到 `published_date`。OpenAlex `updated_date` 仅作为来源证据，不决定产品最新顺序。

### AD-203：缓存优先、异步冷启动

Preview 总是先查询本地库。缓存不足或 watch 过期时，API 只延长短期 preview lease、提交内部 watch ID 任务并返回 `syncing/partial`；不在请求内等待 Works 扫描。重复 preview 请求复用 Journal 和全局 watches。

### AD-204：免费层有界收敛

- OpenAlex Source singleton 由任一验证过的 Journal ISSN 解析并保存 Source ID。
- Bootstrap 查询该 Source 的最新 publication-date 排序记录，`per_page=100`，最多 5 页，即最多 500 条近期记录。
- 正常 poll 使用固定 `[high_water_publication_date - 7 days, current UTC date]` publication-date 窗口。
- 每 7 天重扫最新最多 500 条，刷新近期 Work/Topic/Keyword evidence。
- 增量窗口最多 100 页；触达上限时记录 `openalex_window_capacity`、不推进 checkpoint、停止该 OpenAlex watch 等待诊断。
- Cursor 只存在于一次任务内；失败从固定窗口和新 cursor 重放。
- 不调用免费计划不可用的 `from_created_date`、`from_updated_date`、精确 `updated_date` filter 或 `sort=updated_date`。

该策略对近期发表记录最终收敛，但不承诺完整历史 change stream。

### AD-205：来源特定 checkpoint

Crossref 继续使用 update-time high-water/pending end。OpenAlex 使用 publication-date high-water、固定 pending start/end、bootstrap flag 和 last-rescan time。`source_checkpoints.high_water_updated_at` 改为可空，但 Crossref service 必须在运行前断言其非空；OpenAlex 不读取该列。

### AD-206：稳定 Paper identity 与 alias

- DOI 规范化后仍是 canonical 跨来源标识。
- 每个 DOI 和 OpenAlex Work ID 同时写入 `paper_identifiers`。
- 无 DOI OpenAlex Work 创建 Paper，官方链接仅生成为 `https://openalex.org/{work-id}`。
- 后续 DOI 出现时，优先选择已有 DOI Paper 为 survivor；若无已有 DOI Paper，则给来源原生 Paper 增加 DOI。
- 两个 Paper 必须收敛时，在单事务内移动 additive evidence，写 `paper_id_aliases`，删除 loser；旧 ID 的详情请求解析到 survivor。
- 不做标题相似自动合并。无法无损处理的 identifier conflict 写安全诊断并保持两条记录不变。

### AD-207：Crossref canonical、OpenAlex additive

Crossref 保持 DOI、DOI URL、标题、期刊、卷期页码和 canonical authors 的优先级。OpenAlex 可以为 OpenAlex-only Paper 提供题目、作者和日期，但对于已有 Crossref Paper 只更新 OpenAlex source record、identifiers、OpenAlex authors、keywords 和 topics。每次来源重放只能删除并重建该来源的 author/keyword/topic rows。

### AD-208：OpenAlex taxonomy hierarchy

`taxonomy_nodes` 保存 OpenAlex Domain → Field → Subfield → Topic 的 ID、名称和父关系。Work 只通过最深 Topic 关联，matcher 可沿父链判断用户选择的 Domain/Field/Subfield/Topic。Topic catalog search 返回完整层级路径；不使用已弃用 Concepts/text aboutness endpoint。

### AD-209：Matcher v1

Classifier version 固定为 `ruleset-2026-08-01-v1`。匹配文本每次使用 NFKC、casefold、空白折叠；不改变 Phase 01 `papers.normalized_title` 的历史 NFC 语义。

- 排除词先检查 title 和 source keywords；任一命中即排除。
- 多 token phrase 在 title 中连续 token 命中：每个 filter +5，最多一次。
- 非 CJK 单 token 在 title 中完整 token 命中：每个 filter +3，最多一次。
- 含 Han/Hiragana/Katakana/Hangul 的 filter 使用规范化 substring title match：每个 filter +5，最多一次。
- 与完整规范化 source keyword 相等：每个 include filter +3，最多一次。
- 选择的 taxonomy node 等于或祖先覆盖任一 Paper Topic：每个不重复选择 +3；同一祖先链同时选择多个节点时只计最深节点。
- 同一 include filter 可分别获得 title 和 keyword evidence。
- score 必须大于 0 才是结果；不再使用“期刊分类 +1”。
- 排序为 score desc、display date desc、first_seen_at desc、paper_id desc。

Reason 保存命中规则、filter ID/value、taxonomy path 和分值，不保存外部完整 payload。

### AD-210：Filter version 与历史 snapshot

Subscription 从 `filter_version=0` 开始；新订阅创建为 version 1。任何 include/exclude/taxonomy 语义变化原子递增 version。Matches 以 subscription、paper、filter version、classifier version 唯一；FeedItem 保存当时 reason snapshot。历史 Feed 不随新 matcher/filter 改写。

### AD-211：按本地日期物化，不做精确发送时间

Subscription 保存有效 IANA timezone 和 item limit，不保存 `delivery_time`。每 15 分钟后台 sweep 为 enabled/configured subscriptions 创建其当前本地日期 Feed；首次读取若缺少 Feed，则幂等创建 `building` 状态并排队。DST 只参与 UTC instant 到 local date 的转换，不构造不存在或重复的本地发送时间。

### AD-212：Phase 01 兼容

既有订阅迁移为 `configuration_status=needs_filters`、timezone `UTC`、filter version 0。它们继续通过 current-records endpoint 查看 Phase 01 记录，但不会生成 personalized feed，直到用户完成领域设置。旧 `/subscriptions/{id}/feed` 暂时保留为 deprecated current-records alias；新 UI 使用 `/subscriptions/{id}/records` 和 `/feeds/*`。

### AD-213：外部安全边界

OpenAlex key 为 secret query parameter，Settings 中 `repr=False`，不进入任务参数、错误、日志或 metadata。`httpx/httpcore` 保持 WARNING。只允许一跳、同 `api.openalex.org` host 的 301 merged-ID redirect。Work/Source/Topic 均使用根级 select 和嵌套 allowlist；禁止 abstract、locations、content、PDF、URL/auth/raw affiliation 字段越过 Adapter。

## High-Level Data Flow

```text
Authenticated browser
  -> source-neutral journal catalog search
  -> selected ISSN + taxonomy/labels
  -> POST local preview
       -> resolve/reuse Journal
       -> query local papers and run matcher
       -> if cold: extend preview lease + enqueue source.poll(internal watch IDs)
  <- syncing | partial | ready + matched latest papers
  -> POST subscription with same validated filter config
       -> bind Crossref/OpenAlex global watches
       -> persist filters/filter_version
       -> enqueue subscription.match(internal subscription ID)

Beat/API dispatch
  -> source.poll(watch ID)
       -> platform dispatcher
       -> Crossref or OpenAlex adapter
       -> sanitize -> normalize -> identity merge -> source-specific evidence
       -> commit page
       -> enqueue subscription.match(paper ID)

subscription.match
  -> owned journal subscriptions + deterministic matcher
  -> subscription_matches

feed.materialize(subscription ID, feed date)
  -> current filter/classifier matches
  -> stable rank/item limit
  -> daily_feeds + feed_items/reason snapshots

GET feeds/latest|date
  -> ownership-filtered per-subscription feeds
  -> deduplicated aggregate response
```

## Data Model

Create additive revision `apps/api/alembic/versions/20260801_0003_openalex_matching_feeds.py`. Never edit `20260731_0001` or `20260731_0002`.

### Altered Tables

| Table | Change | Constraint/Backfill |
|---|---|---|
| `subscriptions` | add `timezone`, `daily_item_limit`, `filter_version`, `configuration_status` | existing rows: `UTC`, 20, 0, `needs_filters`; item limit 1–50; statuses `needs_filters/ready` |
| `source_watches` | add nullable `preview_lease_until` | expired lease alone must not keep an orphan watch enabled |
| `source_checkpoints` | make `high_water_updated_at` nullable; add publication high-water/pending dates, `bootstrap_complete`, `last_rescan_at` | pending start/end both null or both non-null; Crossref rows preserve values |
| `paper_source_records` | add nullable `source_updated_at` | OpenAlex `updated_date` evidence only |
| `paper_authors` | add `source_platform` | backfill `crossref`; replace unique `(paper_id,author_order)` with `(paper_id,source_platform,author_order)` |

`papers.doi` is already nullable and `official_url` remains non-null. OpenAlex-only Paper uses generated OpenAlex entity URL; no upstream location URL is accepted.

### New Tables

#### `journal_source_identifiers`

- `journal_id`, `source_platform`, `source_id`, `retrieved_at`.
- Unique `(journal_id, source_platform)` and `(source_platform, source_id)`.
- OpenAlex Source ID is the only Phase 02 new mapping.

#### `paper_identifiers`

- `paper_id`, `scheme`, `normalized_value`, `source_platform`, `created_at`.
- Unique `(scheme, normalized_value)`; index `paper_id`.
- Backfill every existing DOI as `scheme=doi`, `source_platform=crossref`.

#### `paper_id_aliases`

- `old_paper_id` primary key without FK, `canonical_paper_id` FK to Paper, `reason`, `created_at`.
- Service forbids alias chains and self-aliases; detail lookup resolves at most one alias.

#### `taxonomy_nodes`

- bigint ID, `source_platform`, `node_type`, `source_id`, `display_name`, nullable `parent_id`, timestamps.
- Node types: `domain`, `field`, `subfield`, `topic`.
- Unique `(source_platform,node_type,source_id)`.
- Parent constraints enforced by service: domain none; field→domain; subfield→field; topic→subfield.

#### `paper_topics`

- `paper_id`, `taxonomy_node_id`, `source_platform`, `score`, `retrieved_at`.
- Only topic nodes may be referenced.
- Unique `(paper_id,taxonomy_node_id,source_platform)`.

#### `subscription_filters`

- bigint ID, `subscription_id`, `filter_type`, `raw_value`, `normalized_value`, timestamps.
- Types `include_keyword` and `exclude_keyword`.
- Unique `(subscription_id,filter_type,normalized_value)`.

#### `subscription_taxonomy_filters`

- `subscription_id`, `taxonomy_node_id` composite primary key, `display_name_snapshot`.
- At least one taxonomy node is required for every new/ready subscription.

#### `subscription_matches`

- bigint ID, `subscription_id`, `paper_id`, `filter_version`, `classifier_version`, `score`, `matched_rules` JSONB, `evaluated_at`.
- Unique `(subscription_id,paper_id,filter_version,classifier_version)`.
- `matched_rules` is an application-generated bounded reason list, never upstream metadata.

#### `daily_feeds`

- bigint ID, `subscription_id`, `feed_date`, `timezone`, `filter_version`, `classifier_version`, `status`, nullable `materialized_at`, nullable safe error code/message.
- Statuses `building`, `ready`, `failed`.
- Unique `(subscription_id,feed_date)`.

#### `feed_items`

- bigint ID, `daily_feed_id`, `paper_id`, `rank`, `score`, `reason_snapshot` JSONB.
- Unique `(daily_feed_id,paper_id)` and `(daily_feed_id,rank)`.

### Downgrade and Rollback

- The migration downgrade removes Feed/Match/Filter/Taxonomy/Identifier tables, OpenAlex watches/evidence/authors/keywords, and OpenAlex-only Papers before restoring Phase 01 constraints. It is intentionally data-destructive for Phase 02 data and may run only on disposable/local databases after an explicit backup.
- Production rollback prefers a forward application fix. Rolling the application back to Phase 01 while OpenAlex watches or multi-source subscriptions remain enabled is unsupported.
- Migration verification uses the isolated Compose database and the documented `0003 → 0002 → head` round trip after fixture reset.

## OpenAlex Adapter Contract

### Configuration

Add documented settings without real values:

- `OPENALEX_API_KEY` optional at process startup but required before any live OpenAlex request and Phase 02 acceptance.
- `OPENALEX_BASE_URL=https://api.openalex.org`; production requires HTTPS and the exact approved host.
- rows 100; connect timeout 5 seconds; read timeout 30 seconds.
- publication overlap 7 days; bootstrap max pages 5; incremental max pages 100; rescan interval 7 days; poll interval 10,800 seconds.

The key is never printed. Empty key causes safe `openalex_configuration`, performs zero network calls and advances no checkpoint. It disables only the OpenAlex watch until configuration is corrected; Crossref remains operational.

### Fixed Work Projection

The Work request projection is exactly:

```text
id,doi,title,publication_date,type,authorships,topics,keywords,created_date,updated_date
```

Nested allowlists retain only:

- authorship position and dehydrated author ID/display name/ORCID;
- institution display names needed for public affiliation display;
- topic ID/display name/score plus domain/field/subfield ID and display name;
- keyword ID/display name/score.

Reject recursively: abstract, full text, body, content, PDF, locations, landing/resource/link URL fields, raw author/affiliation strings, email, token, Cookie and authorization material.

### Request and Paging Rules

- Source resolve tries validated ISSN aliases deterministically, records the first valid singleton Source, and detects conflicting Source IDs instead of silently replacing the mapping.
- Work filter is `primary_location.source.id:{source-id}`.
- Bootstrap adds `sort=publication_date:desc`, `cursor=*`, and stops after end-of-results or 5 pages.
- Incremental adds verified `from_publication_date` and `to_publication_date`, fixed pending dates and task-local cursor.
- Every page commit occurs inside the existing session advisory-lock connection boundary.
- A failed page retains pending dates and restarts with `cursor=*`; cursor is never persisted or sent through Celery.

### Error Taxonomy

| Condition | Classification | Watch/checkpoint behavior |
|---|---|---|
| missing/invalid key, 401 | configuration, non-retryable | disable OpenAlex watch; no progress |
| `429 Plan upgrade required` | unsupported plan, non-retryable | disable OpenAlex watch; safe operator diagnosis |
| budget/rate 429 with reset or Retry-After | retryable quota | schedule only OpenAlex after reset; no progress |
| 5xx, timeout, network error, malformed JSON | retryable | bounded exponential backoff; no progress |
| 301 merged ID | one-hop same-host resolution | retain old/new identifiers and continue |
| 404 Source | mapping failure | mark OpenAlex watch failed; Crossref continues |
| 404 Work on refresh | missing evidence, not deletion proof | retain existing Paper/evidence; record safe diagnosis |
| per-window page capacity reached | capacity blocker | no high-water advance; disable affected watch |

Response headers are runtime quota truth. Error messages never include request URL, API key, query values or raw body.

## Matching Specification

### Filter Bounds

- Include keywords: 0–20; exclude keywords: 0–20.
- Each keyword: 1–100 Unicode code points after trim; normalized duplicates rejected.
- Taxonomy nodes: 1–10 for a ready/new subscription.
- Daily item limit: 1–50, default 20.
- Timezone: IANA key up to 64 characters; invalid/unknown keys return 422.
- Preview candidates: newest 500 Papers in the selected Journal before matching; response returns at most requested item limit.

### Unicode and Boundary Rules

- NFKC → casefold → whitespace collapse → trim.
- Token is a maximal run of Unicode Letter or Number categories; punctuation and symbols are separators.
- Multi-token filter requires a contiguous token sequence.
- Non-CJK single-token filter requires exact token equality, so `ai` does not match `said`.
- Filters containing Han, Hiragana, Katakana or Hangul use normalized substring semantics because whitespace tokenization is insufficient.
- Source keyword matching uses complete normalized value equality.
- Raw user text remains available for display; only normalized values participate in equality and uniqueness.

### Recompute Rules

- Preview invokes the same pure matcher but writes no `subscription_matches`.
- New Paper commit queues internal Paper ID for all ready subscriptions bound to that Journal.
- Subscription create/filter edit queues internal Subscription ID to recompute its 500 newest Journal candidates.
- Repeating the same task replaces the same current-version row and creates no duplicate.
- Old match versions may remain for historical evidence but are excluded from current materialization.

## Feed Specification

### Per-subscription Materialization

- Convert current UTC instant to Subscription IANA timezone and take local calendar date.
- Acquire a transaction advisory lock derived from subscription ID and feed date.
- Upsert one `daily_feeds` row.
- Select only current filter/classifier matches, apply stable ordering, and cap at daily item limit.
- Replace FeedItems within one transaction and then set Feed ready/materialized timestamp.
- Empty Feed is a valid ready Feed.
- Retry of building/failed Feed is idempotent and cannot create duplicate paper/rank rows.

### User Aggregate Feed

- `/feeds/latest` and `/feeds/{date}` load only Feeds owned by the authenticated user.
- Optional subscription filter narrows to one owned subscription.
- If the same Paper occurs in multiple subscriptions, return one aggregate item using maximum score and include a bounded list of matched subscription IDs/names/reasons.
- Aggregate order uses maximum score, display date, first seen and Paper ID.
- If one subscription is building and another ready, response status is `partial`; ready items remain visible.

### DST Semantics

The system never constructs a local `delivery_time`. It only converts an existing UTC instant to a local date. Spring gaps and autumn folds therefore cannot create two Feed rows; `(subscription_id,feed_date)` remains the final idempotency guard.

## Public Contracts

All routes require authentication. State-changing preview/create/update/delete routes require the existing authenticated CSRF contract and same-origin behavior.

### Catalog

- `GET /api/v1/catalog/journals?q=`: source-neutral journal search; `platform` is no longer required. An optional legacy `platform=crossref` query remains accepted but deprecated.
- `GET /api/v1/catalog/topics?q=&limit=`: OpenAlex Topic search returning selectable taxonomy nodes and full Domain/Field/Subfield/Topic path; query 2–100 characters, limit 1–20.
- `GET /api/v1/catalog/platforms`: retained for compatibility/diagnostics, but new Web UI does not present it as a subscription decision.

### Preview

`POST /api/v1/subscriptions/preview` accepts:

- `journal_issn`
- `include_keywords`
- `exclude_keywords`
- `taxonomy_node_ids`
- `timezone`
- `daily_item_limit`

Response includes:

- resolved Journal identity and ISSNs;
- `sync_state`: `syncing`, `partial`, `ready`, or `failed`;
- per-source state with safe code, last-success time and freshness, never credentials/URL;
- `retry_after_seconds` when polling is useful;
- candidate/match counts and matched Paper items with score/reasons/provenance;
- `is_complete=false` whenever a source is not fresh or bootstrap is intentionally bounded.

Repeated calls are idempotent, extend a 15-minute global preview lease and do not persist a user Subscription or Match.

### Subscriptions

- `POST /api/v1/subscriptions`: accepts preview-equivalent configuration plus name; source platform input is ignored/deprecated and never trusted.
- `GET /api/v1/subscriptions` and `GET /{id}`: return Journal identity, `source_platforms`, filters, taxonomy paths, timezone, item limit, filter version and configuration status.
- `PATCH /api/v1/subscriptions/{id}`: atomically updates name/enabled/filter configuration/timezone/item limit; semantic filter change increments filter version.
- `DELETE /api/v1/subscriptions/{id}`: existing ownership/CSRF behavior; a Watch remains enabled only when an enabled Subscription or unexpired preview lease references its Journal/platform.

### Current Records and Papers

- `GET /api/v1/subscriptions/{id}/records`: unfiltered current Journal records for diagnostics/Phase 01 compatibility.
- Existing `GET /api/v1/subscriptions/{id}/feed`: deprecated alias to current records for Phase 02 compatibility.
- `GET /api/v1/papers/{id}`: resolves one Paper alias and returns canonical Paper.
- `GET /api/v1/papers/by-doi/{doi}`: unchanged DOI route.
- Paper response makes DOI nullable; official URL remains generated and non-null; adds keywords, taxonomy topics, match-independent provenance and generated source record URLs.

### Materialized Feeds

- `GET /api/v1/feeds/latest?subscription_id=`: aggregate current local-date Feed or one owned subscription Feed.
- `GET /api/v1/feeds/{date}?subscription_id=`: ISO-date historical Feed.
- Missing current Feed creates/queues an idempotent build and returns HTTP 202 with `building/partial` state; ready returns 200.
- A historical date is never silently regenerated under a newer classifier; missing history returns 404.

### Task Contracts

Celery messages contain internal scalar IDs/dates only:

- `source.poll(source_watch_id)`
- `subscription.match(subscription_id)`
- `paper.match(paper_id)`
- `feed.materialize(daily_feed_id)`
- `feed.materialize_due()`

No upstream payload, API key, user filter text or raw metadata enters broker messages/results.

## Security Posture

- Preview and Topic search receive independent opaque per-user and per-IP Redis limits; preview allows 30 requests/minute and at most 5 new cold bootstraps per 10 minutes per user; Topic search allows 30/minute per user.
- Journal/Topic external queries are bounded; arbitrary host, URL, select, filter or cursor input is never accepted from clients.
- All subscription/feed/detail queries include `user_id` ownership predicates and inaccessible resources return 404.
- OpenAlex query/API key and Crossref contact are redacted before any dependency logging; full external request URLs are prohibited.
- Source evidence URLs are generated from validated DOI/OpenAlex IDs only.
- `matched_rules` and `reason_snapshot` are bounded server-generated structures and do not contain HTML or raw upstream payloads.
- API responses never expose raw_metadata, abstract, location, content/PDF URL, API key, quota identity or external error body.
- `vc-security` audit scope includes adapters, source/preview/feed routes, ownership repositories, JSONB reason payloads and generated links.

## Error and State Matrix

| Scenario | Severity | Expected behavior |
|---|---|---|
| Two users cold-preview same ISSN concurrently | High | one Journal and one watch per platform; both see shared progress |
| User abandons preview | Medium | lease expires; orphan watches disable; public metadata remains |
| Preview repeated after ready | Low | cache-only match; no Works task when freshness threshold holds |
| OpenAlex unavailable, Crossref ready | Medium | `partial`, Crossref papers visible, subscribe allowed with warning |
| Both sources unavailable and no cache | High | `failed`, safe retry guidance, no fabricated empty-ready result |
| Plan-upgrade 429 mistaken for quota retry | High | forbidden: classify non-retryable and disable only OpenAlex watch |
| Worker crashes after page commit | Critical | replay fixed window; no duplicate evidence; checkpoint not falsely advanced |
| Same DOI resolves two Papers | Critical | deterministic transactional merge or recorded conflict; no silent overwrite |
| OpenAlex Work lacks DOI | High | source-native Paper and generated OpenAlex record URL remain readable |
| Crossref replay after OpenAlex enrichment | Critical | only Crossref author/keyword rows replaced; OpenAlex evidence survives |
| Include `AI` with title `said` | High | no title token match |
| CJK keyword without spaces | High | documented normalized substring matching |
| Include and exclude both hit | High | exclude wins; no match/feed row |
| Topic removed upstream | Medium | saved node/snapshot remains diagnosable; no silent subscription deletion |
| Filter edited while feed builds | High | feed stores version it built; stale build cannot publish as current version |
| Two feed tasks race | High | advisory lock and unique constraints yield one Feed/item set |
| DST spring/fall date | High | exactly one Feed per local date |
| Other user requests preview/subscription/feed ID | Critical | 404; no existence leak |
| Malicious tags/Unicode extremes | High | bounded validation, escaped UI, deterministic normalization |
| API key appears raw or URL-encoded in logs | Critical | release blocked; zero-match scan required |
| External response contains abstract/location/PDF nested fields | Critical | sanitizer removes before domain object/database/task/log |

This matrix incorporates applicable `vc-scenario` dimensions: user types, input extremes, timing, scale, state transitions, environment, error cascades, authorization, data integrity, integration, compliance and free-tier business limits.

## Touchpoints

### Backend — Existing Files to Modify

```text
.env.example
apps/api/app/core/config.py
apps/api/app/core/logging.py
apps/api/app/adapters/base.py
apps/api/app/services/normalization.py
apps/api/app/services/ingestion.py
apps/api/app/services/watch.py
apps/api/app/tasks/celery_app.py
apps/api/app/tasks/source.py
apps/api/app/models/__init__.py
apps/api/app/models/{paper,source_watch,subscription}.py
apps/api/app/repositories/{journals,papers,subscriptions,watches}.py
apps/api/app/schemas/{catalog,paper,subscription}.py
apps/api/app/api/v1/{catalog,papers,subscriptions,router}.py
apps/api/tests/{unit,integration,contract}/...
```

### Backend — New Files

```text
apps/api/alembic/versions/20260801_0003_openalex_matching_feeds.py
apps/api/app/adapters/openalex.py
apps/api/app/models/{paper_identity,taxonomy,subscription_filter,subscription_match,feed}.py
apps/api/app/repositories/{taxonomy,matches,feeds}.py
apps/api/app/services/{enrichment,matching,feeds,dates,preview}.py
apps/api/app/tasks/{subscription,feed}.py
apps/api/app/schemas/{matching,feed}.py
apps/api/app/api/v1/feeds.py
apps/api/tests/fixtures/openalex/...
```

### Frontend and Generated Contract

```text
apps/web/src/app/(dashboard)/subscriptions/page.tsx
apps/web/src/app/(dashboard)/subscriptions/new/page.tsx
apps/web/src/app/(dashboard)/subscriptions/[id]/page.tsx
apps/web/src/app/(dashboard)/feeds/page.tsx
apps/web/src/app/(dashboard)/feeds/[date]/page.tsx
apps/web/src/app/(dashboard)/papers/[id]/page.tsx
apps/web/src/components/subscriptions/{subscription-dashboard,subscription-wizard,taxonomy-picker}.tsx
apps/web/src/components/feeds/{daily-feed,feed-history,feed-status}.tsx
apps/web/src/components/papers/{paper-card,paper-detail,source-provenance,match-reason}.tsx
apps/web/src/lib/api.ts
apps/web/src/app/globals.css
apps/web/tests/unit/...
apps/web/tests/e2e/{phase02-matching,phase02-feeds}.spec.ts
packages/api-client/openapi/openapi.json
packages/api-client/src/schema.d.ts
```

### Process Evidence Created During EXECUTE/VERIFY

```text
process/features/paper-daily-mvp/reports/phase-02-openalex-feeds_REPORT_31-07-26.md
process/features/paper-daily-mvp/reports/harness/phase-02/{risk-gate,context-snippets,security-audit,adversarial-validation,verification,review-decision}.json
process/features/paper-daily-mvp/reports/harness/phase-02/*.png
```

## Blast Radius

- **Database**：Paper identity、authors uniqueness、source checkpoints、subscriptions 和新 Feed tables；迁移/回滚高风险。
- **Worker**：`source.poll` 从 Crossref-only 变为 platform dispatch，必须保持已验证 connection transaction boundary。
- **API**：Subscription request/response、nullable DOI、新 preview/topic/feed contracts 影响 generated client。
- **Web**：Phase 01 source-centric dashboard 被期刊优先 wizard 替换；旧订阅需要 completion state。
- **Quota**：Preview、Topic search 和 rescan 共用 OpenAlex 免费预算；错误分类影响单来源可用性。
- **Security/compliance**：API key 在 query、Work nested fields、generated external links 和 JSONB reason 增加新泄漏面。
- **Phase 03**：arXiv 仍需重新研究如何融入来源隐藏的期刊优先 UX；本阶段不提前实现或决定。

## Implementation Checklist

### Stage 1 — Schema and Identity

1. [x] 在 `20260801_0003_openalex_matching_feeds.py` 实现本计划全部 schema、backfill、约束、索引和受限 downgrade；测试 upgrade `0002→0003`、downgrade `0003→0002`、re-upgrade head。
2. [x] 在 models 文件中映射新表/列并更新 `models/__init__.py`；添加 constraint-name 与 migration parity 测试。
3. [x] 在 `paper_identity.py` repository/service 实现 DOI/OpenAlex identifier lookup、survivor selection、alias resolution 和冲突结果；用 DOI-first、OpenAlex-first、late DOI、two-paper conflict fixtures 测试。
4. [x] 修改 `PaperAuthor` 写入为 source-specific replace，修改 Crossref keyword 删除为 `source_platform=crossref`；证明 Crossref replay 不删除 OpenAlex rows。
5. [x] 扩展 Paper repository/schema 以支持 nullable DOI、generated OpenAlex official URL、source-priority authors、topics/keywords/provenance 和 alias lookup；回归 Phase 01 DOI response。
6. [x] 运行 Stage 1 unit/integration/migration gate，并用新 session 检查 identifier/source uniqueness；失败则停止 Stage 2。

### Stage 2 — OpenAlex and Source Tasks

7. [x] 在 `config.py`、`.env.example`、`validate_config.py` 增加无真实值 OpenAlex 设置及 production HTTPS/host validation；测试 repr/error 不含 key。
8. [x] 在 `adapters/openalex.py` 实现 Source/Topic/Work requests、fixed select、nested allowlist、one-hop redirect、quota headers 和 safe error taxonomy；fixtures 必须断言精确 filter/sort/select/cursor。
9. [x] 在 normalization/enrichment 服务实现 DOI、OpenAlex ID、date、author、keyword 和 taxonomy normalization；覆盖无 DOI、无标题、100 authors 边界、partial hierarchy 和禁存嵌套字段。
10. [x] 重构 `tasks/source.py` 为 platform dispatcher，保留 Crossref 现有路径和异常语义；OpenAlex 只使用自身 checkpoint/window/client。
11. [x] 扩展 watch repository 的 source-specific prepare/complete/error 函数和 preview lease orphan logic；测试 lease expiry、shared watch 和单来源 disable。
12. [x] 实现 OpenAlex bootstrap、7-day overlap poll、7-day recent rescan、100-page capacity guard 和 task-local cursor replay。
13. [x] 扩展真实 `_poll_source` integration test：advisory lock 后 commit、page commit、checkpoint complete、unlock commit，随后新 session 断言 OpenAlex rows 持久。
14. [x] 运行 Crossref exact-date/cursor/transaction regression，证明 dispatcher 重构没有改变 Phase 01 行为。

### Stage 3 — Taxonomy, Preview, Subscriptions and Matcher

15. [x] 在 taxonomy repository/API 实现 OpenAlex Topic search/cache 和 hierarchy upsert；测试 query bounds、stale node、upstream outage、key absence 和 source response sanitization。
16. [x] 在 matching service 实现本计划精确定义的 NFKC/token/CJK/exclusion/scoring/reason/version；建立固定 truth table 单元测试。
17. [x] 在 preview service 实现 Journal resolve、local 500-candidate match、freshness state、15-minute lease、after-commit task dispatch 和 `syncing/partial/ready/failed` 聚合。
18. [x] 在 schemas/routes 增加 `POST /subscriptions/preview`，应用 CSRF、same-origin、opaque user/IP limits，并做 unauthorized/cross-user/concurrent cold preview integration tests。
19. [x] 重构 subscription create/update/view：source-neutral request、Crossref+OpenAlex watch bindings、typed filters/taxonomy、timezone/item limit、atomic filter-version increment。
20. [x] 迁移/呈现 existing `needs_filters` subscription；新增 current records route并保留 deprecated alias；回归 pause/resume/delete 与 orphan watch rules。
21. [x] 实现 `paper.match` 和 `subscription.match` 任务，只传内部 ID；测试 concurrent replay、filter edit 和 stale version 不进入 current results。
22. [x] 运行 Stage 3 contract/unit/integration gate；SQL 确认 filter/match/watch uniqueness 后才进入 Feed。

### Stage 4 — Materialized Feeds

23. [x] 在 dates service 实现 UTC instant → validated IANA local date；覆盖 UTC、Asia/Shanghai、America/New_York 和 Europe/Berlin 的 DST 边界。
24. [x] 在 feed repository/service 实现 per-subscription/date advisory lock、building/ready/failed state、stable rank、item limit 和 reason snapshot transaction replace。
25. [x] 实现 `feed.materialize`、`feed.materialize_due` 和 15-minute beat schedule；测试 worker loss/retry/concurrent execution 不重复。
26. [x] 实现 latest/date aggregate feed API、owned subscription filter、same-paper multi-subscription dedupe、202 building/partial 和 404 immutable missing history。
27. [x] 用 SQL 验证 one feed/date、one paper/feed、one rank/feed、current versions 和重算稳定性；完成 Stage 4 API/integration gate。

### Stage 5 — Web, Contract and Verification

28. [x] 重新生成 OpenAPI JSON/schema.d.ts，更新 typed calls；运行 generate/check/typecheck，禁止手写重复 DTO。
29. [x] 用 `vc-frontend-design` 指导实现 source-neutral dashboard 和 `/subscriptions/new` wizard：期刊确认、taxonomy path、include/exclude chips、timezone、sync states、preview 和 subscribe。
30. [x] 实现订阅详情设置、今日/历史 Feed、building/partial/empty/error、match reason 和 source provenance；所有外链只来自 generated DOI/OpenAlex URL。
31. [x] 更新 Paper card/detail 支持 nullable DOI、OpenAlex-only authors/topics/keywords；保留 Phase 01 DOI 视觉和响应式行为。
32. [x] 新增 Web unit tests 和 Playwright `@matching`/`@feeds` fixtures，覆盖冷启动、结果 A、订阅、今日/历史、ownership 和移动布局。
33. [x] 运行完整 static/unit/contract/build、Compose integration、migration round-trip、Phase 00/01 regression 和 Phase 02 E2E。
34. [x] 执行 `vc-security` STRIDE/OWASP audit 与 adversarial scenarios；Critical/High 未解决时保持 `🚧 BLOCKED`。
35. [x] 在明确批准且本地有真实 OpenAlex key/Crossref contact 后执行低频 live smoke、worker replay、quota summary 和 count-only secret/compliance scans。
36. [x] 写 Phase 02 report/harness evidence，向用户提供桌面/移动手工步骤；只有用户确认后标记 `✅ VERIFIED`。

## Verification Strategy

权威 runner 和环境规则：`process/context/tests/all-tests.md`。执行前重新读取 `process/context/all-context.md` 路由到当时最新代码。

### Static, Unit and Contract Gate

```bash
pnpm lint
pnpm typecheck
pnpm test
pnpm api:test
pnpm openapi:check
pnpm build
```

全部必须通过。新增关键测试至少覆盖：

- OpenAlex exact request grammar、select、cursor、redirect、429/401/5xx。
- sanitizer top-level/nested forbidden keys。
- DOI/OpenAlex/no-DOI identity merge 和 alias。
- source-specific author/keyword/topic replay。
- Unicode matcher truth table、filter version 和 deterministic ordering。
- timezone/DST、feed idempotency、aggregate dedupe。
- CSRF、rate-limit、ownership 和 nullable DOI OpenAPI contract。

### Container Integration and E2E

```bash
pnpm compose:up
pnpm api:test:integration
pnpm test:e2e --grep @matching
pnpm test:e2e --grep @feeds
pnpm test:e2e --grep @crossref
pnpm test:e2e --grep @foundation
pnpm compose:ps
```

只允许操作 Compose project `paper-daily-mvp`；唯一主机入口仍是 `127.0.0.1:8080`。

### Migration Verification

在 disposable Phase 02 fixture database：

```bash
docker compose --env-file .env -f infra/docker-compose.yml exec api alembic check
docker compose --env-file .env -f infra/docker-compose.yml exec api alembic downgrade 20260731_0002
docker compose --env-file .env -f infra/docker-compose.yml exec api alembic upgrade head
```

Pass conditions：0002 schema 可启动 Phase 01 fixture；re-upgrade 为 `20260801_0003 (head)`；backfills/constraints 正确；`alembic check` 无新操作；readiness 200。

### Data Verification

以下查询都必须返回 0 rows：

```sql
SELECT source_platform, watch_type, condition_key, count(*)
FROM source_watches GROUP BY 1,2,3 HAVING count(*) > 1;

SELECT scheme, normalized_value, count(*)
FROM paper_identifiers GROUP BY 1,2 HAVING count(*) > 1;

SELECT source_platform, source_record_id, count(*)
FROM paper_source_records GROUP BY 1,2 HAVING count(*) > 1;

SELECT paper_id, source_platform, author_order, count(*)
FROM paper_authors GROUP BY 1,2,3 HAVING count(*) > 1;

SELECT subscription_id, paper_id, filter_version, classifier_version, count(*)
FROM subscription_matches GROUP BY 1,2,3,4 HAVING count(*) > 1;

SELECT subscription_id, feed_date, count(*)
FROM daily_feeds GROUP BY 1,2 HAVING count(*) > 1;

SELECT daily_feed_id, paper_id, count(*)
FROM feed_items GROUP BY 1,2 HAVING count(*) > 1;

SELECT daily_feed_id, rank, count(*)
FROM feed_items GROUP BY 1,2 HAVING count(*) > 1;
```

Additional assertions：

- cursor 仍无 durable database column/value。
- OpenAlex fixed pending date window 在失败后不改变，成功后才推进。
- Crossref replay 后 OpenAlex authors/keywords/topics 计数不减少。
- OpenAlex replay、match replay 和 feed replay 前后计数/score/reasons 稳定。
- Alias 无 chain/self reference，旧 Paper ID 解析到唯一 survivor。
- Feed timezone/filter/classifier snapshot 与 materialization 时 Subscription 一致。

### Compliance and Secret Verification

对 selected JSONB、API payload、Celery args/results 和当前 logs 做 count-only 扫描：

```text
abstract|full_text|body|content|pdf|figure|table|location|cookie|authorization|token|resource|link|raw_affiliation|email
```

允许的 server-generated `official_url/source_url` 必须单独按 host allowlist 验证，不能把上游 `link/resource/location` 误判为允许内容。

日志中以下命中全部为零：

- OpenAlex key 原值和 URL-encoded 值；
- `api_key=` 后的未脱敏值；
- Crossref contact 原值/encoded/mailto；
- Cookie、CSRF、authorization、database password；
- 完整 OpenAlex/Crossref query URL。

扫描脚本只能输出计数，不能打印敏感匹配行。

### Controlled Live Acceptance

Live 不是默认测试。执行前必须有用户批准、有效 OpenAlex key 和已监看的 Crossref contact；真实值仅在 ignored `.env`。

- 使用已研究的低风险 JOSS ISSN `2475-9066`。
- 只执行 Source singleton、一个 Topic search、最多两页 Work 请求和一个真实 OpenAlex `source.poll`/replay。
- 输出安全状态、额度 headers 摘要和 sanitized counts，不输出 URL、key、contact、raw response。
- 新 session 验证 Source ID、Paper/Source/Identifier/Topic/Keyword rows 和 checkpoint。
- 立即 replay 必须零新增 duplicate rows。
- Live 后执行数据库/API/log secret 与 forbidden-field count-only scans。

### Manual Test

1. 注册或登录，在订阅页输入完整期刊名称并从同名候选中确认 ISSN。
2. 选择一个 OpenAlex taxonomy path，添加包含标签和排除标签。
3. 对冷期刊查看 `syncing/partial`，等待自动刷新；确认只显示匹配论文且每条有原因。
4. 手算至少五篇 fixture 论文的 title/keyword/topic score，并确认排除词论文不出现。
5. 保存订阅，打开今日 Feed；切换订阅筛选和历史日期。
6. 展开 Paper provenance，确认 DOI 使用 Crossref 优先，OpenAlex topics/keywords/source time 可见，无摘要/PDF/location URL。
7. 查看无 DOI fixture：显示 OpenAlex record link，详情可访问。
8. 编辑 filters 后确认 filter version 变化、今日重算使用新版本、历史 snapshot 不改写。
9. 暂停、恢复、删除订阅；确认共享 watch/preview lease 行为。
10. 在桌面和移动视口确认 wizard、sync/empty/error、Feed/history、键盘操作和文本对比度。
11. 用户明确回复流程和视觉结果符合预期。

## Acceptance Criteria

- [ ] 产品入口是期刊名称/ISSN，Web 不要求用户选择 Crossref/OpenAlex。
- [ ] 用户可选择 OpenAlex Domain/Field/Subfield/Topic 和自定义包含/排除标签。
- [ ] Preview 在订阅前只返回符合条件的最新论文并展示 score/reason。
- [ ] 冷 preview 使用共享异步 watch、可见状态和缓存复用，不执行无界同步外部扫描。
- [ ] OpenAlex 免费层 discovery 使用 publication-date bounded convergence，并准确披露非完整 change-stream 边界。
- [ ] 同 DOI 跨来源收敛；无 DOI OpenAlex Work 有稳定身份和安全 generated link。
- [ ] Crossref canonical 字段不被 OpenAlex 覆盖；任何来源 replay 不删除其他来源 evidence。
- [ ] Matcher NFKC/CJK/token/exclusion/version/order 行为符合固定 truth table。
- [ ] Subscription filters、matches、daily feeds 和 items 并发/重试后无重复。
- [ ] 今日/历史 Feed 按 IANA local date、当前 filter/classifier version 和稳定排序返回。
- [ ] Existing Phase 01 subscriptions 可查看 current records，并被明确引导完成领域配置。
- [ ] API/UI/DB/task/log 不含摘要、正文、PDF、location/content URL、key/contact/auth secrets。
- [ ] Phase 00/01 narrow regression、OpenAPI drift、build、integration 和 E2E 全绿。
- [ ] 用户确认桌面/移动期刊优先订阅与日报闭环。

## Risks and Mitigations

| Risk | Mitigation/Gate |
|---|---|
| 免费层遗漏旧回填/更新 | 明确 bounded semantics；7-day overlap + 7-day latest rescan；不做完整性声明 |
| OpenAlex 免费预算被 preview 消耗 | shared watch、freshness cache、single-flight、per-user/IP bootstrap limit、quota headers |
| API key query 泄露 | dependency logs WARNING、secret repr false、full URL ban、raw+encoded zero scan |
| Source ID/ISSN 冲突 | deterministic alias attempts；conflict diagnosis；不静默 remap |
| 无 DOI/late DOI 造成重复 | paper identifiers、transaction merge、alias、no fuzzy merge、truth table |
| Crossref replay 删除 OpenAlex | source-specific author/keyword/topic replacement regression |
| Matcher Unicode 误命中 | exact tokenizer/CJK rules、fixed truth table、reason snapshot |
| Filter edit/feed race | filter version snapshot、advisory lock、stale build gate |
| DST 重复或遗漏 Feed | UTC→local-date only、unique subscription/date、four-zone boundary tests |
| Existing subscriptions 行为突变 | `needs_filters` state、current records compatibility endpoint、migration tests |
| Phase size过大 | 五个内部 gates；任一 gate失败停止；不提前进入 arXiv/production work |

## Blocker Rules

出现任一项即标记 `🚧 BLOCKED`，不得以 partial success 关闭 Phase 02：

- 无有效 OpenAlex key，无法完成 approved live acceptance。
- 当前 OpenAlex 许可/费用不支持已锁定的 bounded requests。
- Source mapping 或 identity merge 可能静默破坏 DOI/Paper 稳定性。
- `_poll_source` 返回 completed 但新 session 中 rows/checkpoint 未持久。
- Matcher truth table 不确定或同输入产生不同 score/reason/order。
- Feed local date 在支持时区下可产生重复/遗漏。
- Critical/High security finding 未解决。
- key/contact/认证值或 forbidden metadata 进入日志、任务、数据库、API 或 UI。
- Phase 00/01 重叠表面回归无法修复或无法解释。

## Change Management

### Classification

- **Product scope modification**：数据源优先 → 期刊优先。
- **Contract modification**：preview 从已存在 subscription 改为订阅前配置；新增 async sync state。
- **Technical modification**：免费 updated-date 增量假设改为 publication-date bounded convergence。
- **Scope removal**：Phase 02 精确 `delivery_time`。
- **Scope addition**：无 DOI identity/alias、preview lease、existing-subscription completion state。

### Impact

- Phase 02 原 public contracts、data model、checklist、manual test 全部由本 revision 替换。
- Umbrella 的“用户选择平台”描述需要按来源隐藏原则解释；Phase 03 在开始前必须重新 INNOVATE arXiv 与期刊优先 UX 的关系。
- 若 EXECUTE 中发现需要 Premium 或完整历史 update stream，停止并返回 PLAN，不得静默改变 completeness/cost。
- 若用户要求通知或精确发送时间，创建后续 plan，不在本阶段扩展。

## Verification Evidence

Report 必须包含：

- OpenAlex 官方文档版本/URL、匿名/Key/paid capability 差异和 live safe header summary。
- exact request fixtures、forbidden-field sanitizer matrix、429 taxonomy 和 redirect evidence。
- migration upgrade/downgrade/re-upgrade、identity merge truth table 和 alias SQL。
- `_poll_source` fresh-session durability、window replay、Crossref/OpenAlex evidence coexistence。
- matcher Unicode/CJK/exclusion truth table和手算五篇结果。
- preview cold/warm/concurrent states、rate limits、ownership/CSRF evidence。
- timezone/DST、feed retry/concurrency、aggregate dedupe SQL。
- OpenAPI drift、full test commands、Phase 00/01 regression。
- STRIDE/OWASP audit、adversarial validation和所有 secret/compliance zero-count scans。
- desktop/mobile screenshots、Playwright trace 和用户确认原文摘要。

Harness files必须位于 `reports/harness/phase-02/`，不得写入 key、contact、Cookie、raw URLs 或 upstream payload。

## What Green Proves

Green 证明：用户可以按期刊搜索、选择 OpenAlex taxonomy/标签、预览匹配的最新公开书目记录、保存订阅并查看按时区物化的今日/历史日报；Crossref/OpenAlex evidence、DOI/no-DOI identity、worker replay 和解释理由在本 MVP 规模下成立。

Green 不证明：OpenAlex 免费层完整历史 change stream、deletion tombstone、arXiv、通知发送、长期大规模额度、生产 TLS/backup/admin/monitoring。

## Resume and Execution Handoff

本计划已完成并归档，不再是 EXECUTE anchor。历史实现由 execution commit `5125567`、Phase 02 report 和 `reports/harness/phase-02/` 证明。

未来回归应读取：

1. `process/context/all-context.md` 与 `process/context/tests/all-tests.md`。
2. 本 archived plan、Phase 02 report/harness 和 execution commit `5125567`。
3. migration `20260801_0003`、OpenAlex adapter、identity/matcher/preview/feed services 与 guarded integration runner。
4. 当前 umbrella 和 Phase 03 active plan。

不得重新执行本计划或把 Phase 03/04 scope 写回 Phase 02。发现 Phase 02 回归时，按 regression-found workflow 修复或创建明确 follow-up artifact。

## Cursor Plan + RIPER-5 Guidance

- RESEARCH：✅ 2026-07-31/2026-08-01 完成；确认 OpenAlex 免费层 updated-date 限制。
- INNOVATE：✅ 用户选择免费 bounded convergence、期刊优先、结果 A、OpenAlex taxonomy、cache-first async preview。
- PLAN：✅ 实现与验证规格已执行。
- EXECUTE：✅ Stage 1–5 完成，execution commit `5125567`。
- VERIFY：✅ 自动化、迁移、安全、受控 live replay 与桌面/移动用户验收通过。
- UPDATE PROCESS：✅ 计划已归档，context/umbrella/downstream handoff 已刷新。

**Historical Next Step**：Phase 03 已完成并归档至 `process/features/paper-daily-mvp/completed/completed_phase_03_arxiv_preprints_PLAN_31-07-26.md`。当前下一阶段为 `process/features/paper-daily-mvp/completed/completed_phase_04_production_readiness_PLAN_31-07-26.md` 的 RESEARCH。