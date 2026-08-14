# Phase 03 arXiv 预印本发现实施与验证报告

**报告时间**：2026-08-11 12:26 +08:00
**计划**：`process/features/paper-daily-mvp/completed/completed_phase_03_arxiv_preprints_PLAN_31-07-26.md`
**当前结论**：`✅ VERIFIED` — 自动化、Section 17 SetSpec 修正、修正后的 Stage 13 live gate、合规扫描及明确桌面/390px 用户验收全部通过；UPDATE PROCESS 已归档并同步 Phase 04 handoff。
**真实 OAI 请求**：首次失败 gate `2 / 2`，修正后 Stage 13 `1 / 2`；累计 3 次；持久化 arXiv records `0`；运行时 `ARXIV_LIVE_ENABLED=false`。

## 1. 已批准方向

Phase 03 保留 Phase 02 的期刊入口，新增独立“预印本发现”入口，并将两类订阅汇入共享日报。用户选择 arXiv 研究分类和可选包含/排除标签，不选择 Crossref、OpenAlex 或 arXiv 平台，也不建立 OpenAlex → arXiv taxonomy 映射。

身份与关系边界保持如下：

- arXiv 基础 ID 对应一个独立 Preprint Paper；`v1/v2/...` 是 `paper_versions`，不是多个 Paper；
- arXiv 报告的 DOI 只作为 `PUBLISHED_AS` 关系证据，不进入 Preprint DOI identity；
- 只持久化 `PREPRINT --PUBLISHED_AS--> JOURNAL_ARTICLE`，反向关系查询时推导；
- 精确标题、作者和年份只能形成 candidate，不能确认或合并；
- 摘要、comments、submitter、journal reference、source type/size、PDF/source 内容链接和原始 XML 不越过 Adapter seam。

## 2. 官方约束与目录

RESEARCH 于 2026-08-01 核对以下官方资料：

- <https://info.arxiv.org/help/api/tou.html>
- <https://info.arxiv.org/help/api/index.html>
- <https://info.arxiv.org/help/api/user-manual.html>
- <https://info.arxiv.org/help/oa/index.html>
- <https://info.arxiv.org/help/category_taxonomy.html>
- <https://info.arxiv.org/help/arxiv_identifier.html>
- <https://info.arxiv.org/help/arxiv_identifier_for_services.html>
- <https://info.arxiv.org/help/withdraw.html>
- <https://info.arxiv.org/help/license/index.html>
- <https://arxiv.org/OAI/arXivRaw.xsd>

实现采用官方 OAI-PMH category set、固定 datestamp window、任务内 resumption token 和 `arXivRaw` 修订索引。所有受控实例共享一个 Redis single-flight，请求间隔至少 3 秒。目录快照 `arxiv-taxonomy-2026-07-30` 含 155 个 active 分类，来源固定为官方 taxonomy 页面；运行时不会抓取分类页。

UI 显示原文：

> Thank you to arXiv for use of its open access interoperability.

仅生成 `https://arxiv.org/abs/{base-id}`，没有 PDF 操作或背书式品牌样式。

## 3. 实现结果

### 3.1 Schema 与迁移

新增 `20260801_0004_arxiv_preprints.py`：

- `subscription_type`、`record_kind` 与来源 active/deleted 状态；
- 无 Journal 的 arXiv category Watches 和 OAI date checkpoints；
- arXiv group/archive/category taxonomy 节点；
- `paper_versions`、`paper_relations`；
- FeedItem 的 `paper_version_id`；
- 数据库 check、unique、foreign-key 与安全 downgrade。

`0004 → 0003 → 0004` 在 `paper_daily_test` 完成，Phase 02 sentinel Paper 保留。自然语言扩展随后新增 `20260801_0005_preprint_topic_recommendations.py`；`0004 → 0005 → 0004 → 0005` 和 `alembic check` 通过，运行时 head 为 `20260801_0005`。

### 3.2 OAI Adapter 与安全 XML

`ArxivClient` 具备：

- `ARXIV_LIVE_ENABLED=false` fail-closed 门禁；
- approved HTTPS host、禁止 redirect、单连接；
- Redis 全局 single-flight 和至少 3 秒 pacing；
- connect/read/whole-response timeout 与 32 MiB decoded-body cap；
- 精确 `ListRecords` 参数和 task-local token；
- 429/503/5xx、timeout、OAI error、token expiry、oversize 和 malformed XML 安全分类；
- DTD/entity、错误 root/namespace、未知 element/attribute 和 schema drift fail closed；
- 严格字段投影后才构造 `RawPaper`。

fixture 覆盖现代四/五位 ID、legacy ID、v1/v2、DOI/no DOI、cross-list、tombstone、gapped Revision、DTD/entity、未知字段、响应上限和完整错误矩阵。全局 pacing fixture 观测相邻请求不少于 2.9 秒，对应配置下限 3 秒。

### 3.3 Identity、Revision 与关系

- 并发、重复 arXiv ingest 收敛为一个 Preprint、一个 arXiv identifier 和连续 Revisions；
- Preprint 始终 DOI-null；
- tombstone 仅更新来源状态并保留 Paper/Revision；
- Journal Article DOI 目标产生 confirmed relation；未知 kind DOI 不确认；
- 标题/作者/年份只产生 candidate；
- target merge 重定向并去重 relation，candidate 可升级 confirmed；
- `paper.relate` 使用 late ACK、`reject_on_worker_lost=True`，任务参数仅 `paper_id`。

### 3.4 订阅、匹配、日报与访问

- 新增 category catalog、preprint preview/create API；
- preview/create 使用认证、CSRF 与限流；未知分类返回 422；
- 多用户共享 category Watch，preview lease 到期且无订阅绑定时自动禁用；
- matcher 升级为 `ruleset-2026-08-01-v2`，`arxiv_category` 原因保持来源特定且不重复计分；
- preprint match、直接 relation-linked Paper 可见，其他用户资源保持 404；
- materialized FeedItem 保存入选时 Revision，历史日报可区分 selected 与 current Revision。

### 3.5 Web 产品

新增 `/subscriptions/preprints/new`，并更新统一关注列表、设置、日报、详情和来源证据。浏览器 fixture 覆盖：

- syncing → partial → ready；
- ready-empty；
- failed；
- 保存 preprint subscription；
- mixed feed、selected/current Revision、confirmed relation；
- Paper detail、官方 abs action、attribution；
- 390×844 无横向溢出。

截图位于 `process/features/paper-daily-mvp/reports/harness/phase-03/`。

## 4. 自动验证结果

| 门禁 | 结果 |
|---|---|
| Ruff / format | PASS，108 Python 文件 |
| Mypy strict | PASS，102 source files |
| API unit + contract | PASS，62 |
| guarded API integration | PASS，16；`paper_daily_test` + Redis 3/4/5 |
| Web Vitest | PASS，14 |
| Playwright full | PASS，14，经 Caddy |
| OpenAPI drift | PASS |
| Next production build | PASS，10 routes |
| Docker Web build | PASS |
| migration round-trip / check | PASS |
| Compose readiness | PASS，7 services |
| Python production audit | PASS，52 dependencies，0 known vulnerabilities |
| Node production audit | PASS，0 vulnerabilities |

生产 audit 初次发现 Next 继承的 sharp/PostCSS advisories；workspace overrides 固定为 sharp `0.35.0` 和 PostCSS `8.5.25` 后，重新完成 Web unit/type/build/Docker/E2E，最终 audit 为 0。

### 4.1 用户验收发现：分类器升级后的空日报

用户在运行中的期刊订阅看到 `ready` 但 0 项的今日日报。按 `vc-debug` 的证据优先流程检查后确认：采集正常，目标期刊已有 502 个 Papers，Crossref/OpenAlex Watches 均无错误，所选 OpenAlex Topic 直接覆盖 124 个 Papers；但 124 条现有 Match 仍属于 `ruleset-2026-08-01-v1`，Phase 03 日报已按 `ruleset-2026-08-01-v2` 查询，因此被错误物化为空。

修复内容：

- 分类器版本变化或新日期产生 `building` Feed 时，派发完整 `subscription.match`，不再直接物化可能尚无新版本 Match 的 Feed；
- `subscription.match` 在同一事务中串行重算 Match 并物化当前本地日期 Feed；
- 每个来源页提交后，为该 Watch 绑定的 active/ready Subscriptions 派发最终全量刷新，避免新 Papers 到达后保留旧的 `ready` 快照；
- 使用 Subscription advisory transaction lock 收敛重复/并发重算；
- `0004` 仅使升级时的当前本地日期旧分类器 Feed 失效，历史日报与 reason snapshots 保持不可变；
- 增加 classifier `v1 → v2` 回归测试：先证明旧实现返回 Feed ID 并失败，再验证新实现返回 Subscription refresh target，恢复一个 Match/FeedItem 且历史快照不被重算。

修复后重新通过当时的 API unit/contract、guarded integration、Ruff、format、strict Mypy、migration round-trip 和 `alembic check`。该通用刷新契约随后继续支撑 v2 → v3：本地运行时得到 124 条 v3 Matches，今日日报状态 `ready`，按 daily limit 物化 20 项；没有发起新的外部请求。

### 4.2 自然语言主题推荐扩展

用户确认原分类代码优先体验不可接受后，Phase 03 返回 PLAN 并新增 Section 16；本次 EXECUTE 完成：

- checked-in `arxiv-topic-recommendations-2026-08-01-v1`：固定 20 个中英文主题、62 个 aliases、42 个分类引用、21 个唯一官方分类、41 个建议标签和 5 个歧义缩写；
- authenticated `POST /catalog/arxiv-topic-suggestions`：请求意图放在 body，不进入 URL；只使用本地严格目录，按 exact/prefix/token/substring/bounded typo 排序；
- `BCI`、`脑机接口`、`MI`、拼写错误和 unknown intent 均有确定性行为；`MI` 显示歧义警告，未知主题转向完整官方分类浏览；
- 推荐卡在用户点击“使用建议”前不修改表单；分类/标签去重，超过 10/20 限制时原子失败；
- 新增完整 group/archive 分类浏览，仍保留官方代码/英文名直接选择；
- Migration `0005` 增加 `match_mode = broad | focused`；现有订阅 backfill broad，Journal 只能 broad；
- matcher 升级 `ruleset-2026-08-01-v3`：focused 要求分类和至少一个包含标签同时命中，broad 保持既有行为，排除始终优先；
- 新 Web 默认 focused，明确说明 arXiv 标签通常只匹配标题且不读取摘要；Preprint settings 可切换模式；
- 20 个推荐主题不构成 arXiv 官方 taxonomy，也不使用 OpenAlex crosswalk、LLM、embedding、向量库或外部推荐请求。

隐私验证：5 个服务 14 项日志检查为 0；推荐命名空间 Redis 查询内容匹配为 0；broker/result 71 keys、76 values 的禁止字段/查询匹配为 0。一次全 Redis 宽泛词扫描命中旧 `openalex:topic-search` cache，命名空间复核证明与新推荐接口无关。

新增浏览器证据：

- `topic-recommendation-desktop.png`
- `focused-preview-desktop.png`
- `category-browser-mobile.png`

### 4.3 用户验收发现：过期会话直接显示认证错误

用户在研究方向输入 `BCI` 后看到 `Authentication required`。证据表明 BCI 目录与排序没有失败：同一时刻 `/arxiv-categories` 和 `/arxiv-topic-suggestions` 均返回 401，数据库会话的 30 分钟 idle expiry 已过，但静态预印本向导没有先验证会话，因而仍渲染并发起受保护请求。

修复：

- 向导先请求 `/auth/me`，认证完成前不挂载推荐和分类组件；
- 过期会话直接跳转 `/login`，不再把后端英文错误显示给用户；
- 页面打开后会话过期时，建议、分类、preview 和 save 的 401 同样跳转登录；
- 非认证故障显示中文可重试状态；
- 新增“过期会话跳转且零受保护 catalog 请求”Playwright 回归。

修复后 Web unit、Phase 03 Playwright 和完整 Playwright 全部通过，production/Docker build 与运行时 health 通过；截至该修复完成时真实 arXiv 请求仍为 0，后续受控 gate 见 7.1。

### 4.4 用户验收发现：离线状态文案与建议卡视觉层级

用户预览 BCI 时看到“同步失败 / 结果可能继续增加”。数据库和 Worker 证明四个分类 Watch 均以 `arxiv_configuration` 明确停用，原因是受控 live gate 仍关闭；该状态不会自行增加结果，原文案不真实。修复：

- `ARXIV_LIVE_ENABLED=false` 时，Preprint Preview 不启用 Watch、不派发 `source.poll`，同步状态立即以 terminal configuration failure 返回且无 retry hint；
- UI 将其显示为“arXiv 同步当前不可用 / 当前环境未启用或未通过数据源检查”，并明确说明数据源可用后再预览；
- 普通 protocol failure 仍显示“同步失败”，但不再承诺结果继续增加；
- 新增 disabled-live zero-dispatch integration、copy unit 和 browser 回归。

“产品建议”卡同步重排为编辑式双栏：左侧官方分类、右侧标题标签、右上角匹配分、底部选择摘要和单一 Apply 动作。全局文本输入样式不再误作用于 checkbox/radio；控件固定约 1rem、使用项目绿色 accent，移动端恢复单栏。更新后的 `topic-recommendation-desktop.png` 已复核，无超大蓝色复选框。

修复后 API unit/contract 51、guarded integration 15、Web unit 14、完整 Playwright 14、Ruff、format、strict Mypy、ESLint、TypeScript、production/Docker build 全部通过；随后在单独批准下执行了 Section 10.7 受控 live gate，结果见 7.1。

## 5. Count-only 安全与数据检查

- 数据库：19 项 invariant/duplicate/compliance/post-live 检查，扫描 639 个现有 source records，合规失败 0；
- 当前运行时 arXiv source records / Revisions / relations：`0 / 0 / 0`；
- 服务日志与受控 gate 安全输出：Stage 13 post-live 5 个服务、15 项检查，SetSpec/query/XML/secret/forbidden 匹配 0；
- Redis `/0`–`/5`：Stage 13 扫描 73 keys、91 values，SetSpec、完整 OAI query、XML/token、secret 和禁止字段匹配 0；
- Host publish：仅 `127.0.0.1:8080`；
- API、Web、Worker、Beat 当前健康，migration head 为 `20260801_0005`；当前 v3 Matches 123、当前 FeedItems 20；arXiv Watches 共 5 个且启用 0 个。

Phase 04 仍负责全局 request-body cap、TLS/HSTS、durable audit sink、备份恢复、监控与生产演练。

## 6. 计划偏差与加固

没有改变获批产品、身份、关系或数据边界。执行期间增加四项安全/可靠性加固：

1. 增加 `ARXIV_LIVE_ENABLED=false`，防止 live gate 批准前由本地 UI 间接触发真实 OAI；
2. 增加 whole-response timeout 与未知 XML element/attribute 拒绝；
3. 修补并验证 sharp/PostCSS advisories；
4. 为 Web Docker dependency stage 增加 pnpm BuildKit cache mount，以缓解外部 registry 超时；最终标准 Docker build 已通过。

## 7. 尚未完成的门禁

### 7.1 Controlled live arXiv gate — FAILED SAFE

用户于 2026-08-11 明确批准 Section 10.7。执行严格限定为 `cs.DL`、一个固定 UTC 日期窗口和最多两个 OAI 请求；Beat 在 gate 期间暂停，输出仅包含状态与计数。

结果：

- 请求 1/2：HTTP 404，定位到客户端将精确 base path `/oai` 规范化成 `/oai/`；Adapter 改用 exact path，新增 MockTransport path assertion 并通过；
- 请求 2/2：HTTP transport 成功，但 OAI-PMH 返回 `badArgument`；事务路径安全禁用 Watch，没有推进 checkpoint、没有持久化 Paper/Revision/relation；
- 总请求 `2 / 2`，成功完成窗口 `0`，处理记录 `0`，item failures `0`；
- 运行时恢复 `ARXIV_LIVE_ENABLED=false`、默认 page/window 上限与 Beat；active arXiv Watches `0`；
- post-live 数据库、日志及 Redis count-only 扫描均为 0 个禁止/query/secret 泄漏。

因此该 live gate 没有通过。`badArgument` 表明当时直接发送产品分类代码的 category-set 假设错误；Section 17 Stage 12 已按官方 `group:archive:CATEGORY` 规则完成修正，但旧 gate 结果不能改写为成功。

### 7.2 Section 17 Stage 12 — PASS AUTOMATED

实现：

- 在 `arxiv_catalog.py` 增加唯一 SetSpec mapping seam，产品分类与 OAI transport 标识保持分离；
- 155 个分类全部生成唯一合法 SetSpec：104 个 implicit-archive dotted、42 个 explicit-archive dotted、9 个 archive-only；
- `cs.DL → cs:cs:DL`，并覆盖 Computer Science、eess、q-bio、math、astro-ph、cond-mat、physics 和 archive-only truth tables；
- `ArxivClient.list_records_page()` 改为只接收已验证 `set_spec`；`source.poll` 保留产品 code 用于 normalization/Match evidence；
- mapping/catalog inconsistency 在创建 transport 和 checkpoint attempt 前 fail closed；
- OAI fixture 改为真实 group/archive/category SetSpec 层级，token 页仍只发送 token；
- 精确 `/oai` path、redirect 拒绝、单连接、全局 pacing、XML/size/schema 安全边界保持不变。

验证：API unit/contract 62、guarded integration 16、Web unit 14、Phase 03 Playwright 9、Ruff、format、strict Mypy、ESLint、TypeScript 和 OpenAPI drift 全部通过。运行时 `ARXIV_LIVE_ENABLED=false`、155/155 SetSpec 唯一、`cs.DL` truth PASS、active arXiv Watches 0、arXiv rows 0；数据库/日志/Redis SetSpec 和 query 泄漏均为 0。Stage 12 没有发起真实 OAI 请求。

### 7.3 Corrected Stage 13 live gate — PASS

用户明确要求执行 Stage 13。Gate 复用保留的 `cs.DL` 固定失败窗口，通过修正后的 catalog SetSpec seam 和真实 `_poll_source` 事务路径执行：

- Beat 仅在 gate 期间暂停；运行服务默认 live flag 未改变；
- 新预算最多 2 次请求，实际使用 `1 / 2`；
- 请求成功到达 OAI-PMH，返回合法空窗口结果，无 resumption token，因此没有发起第 2 次请求；
- task status `completed`，windows `1`，pages `1`，processed `0`，item failures `0`；
- checkpoint 正常完成，pending/error 清除；
- arXiv source records、Preprint Papers、Revisions、relations、task failures、duplicates 均为 `0`；
- `ARXIV_LIVE_ENABLED=false`、默认 limits、disabled Watches、Beat 和 7 个服务健康状态均恢复；
- post-live 数据库、5 服务日志及 Redis `/0`–`/5` count-only 扫描均为 0 个禁止/SetSpec/query/XML/token/secret 泄漏。

根据 Section 17.8，合法 `noRecordsMatch` 与已通过的 fixture ingestion/replay 证据共同满足 protocol live gate。该成功不授权持续 live harvesting，也不会把首次失败 gate 改写为成功。

### 7.4 用户验收 — PASS

用户于 2026-08-11 明确确认“Phase 03 验收完成”，覆盖桌面与 390px 移动布局中的 BCI/中文主题建议、歧义提示、未知主题分类浏览、focused/broad、preview 状态、共享日报、Revision、关系、官方链接、attribution，以及无摘要/PDF 内容或操作。验收后补跑 Phase 03 Playwright `@arxiv` 9 项，全部通过；此前共享订阅入口按钮等宽回归 `@crossref` 1 项亦通过。

## 8. 当前最优下一状态

Phase 03 已为 `✅ VERIFIED` 并归档，继续保持 `ARXIV_LIVE_ENABLED=false`。执行提交为 `b5fdc6f`；下一有效状态是进入 `process/features/paper-daily-mvp/completed/completed_phase_04_production_readiness_PLAN_31-07-26.md` 的 RESEARCH，先核对生产差距和风险，不得直接进入 Phase 04 EXECUTE。
