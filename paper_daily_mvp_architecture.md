# 论文日报平台 MVP 技术架构方案

> 版本：v1.1
> 日期：2026-08-11（同步已验证 Phase 03）
> 产品边界：仅聚合公开书目元数据，不采集或展示论文摘要、正文、图表及 PDF。

---

## 1. 项目目标

建设一个面向科研人员的论文日报平台。用户可以：

1. 从期刊订阅或预印本发现等产品入口开始，不直接选择数据平台；
2. 选择指定期刊、OpenAlex 领域或经用户确认的 arXiv 官方分类；
3. 配置包含关键词、排除关键词和主题标签；
4. 获取最新论文的书目信息；
5. 查看论文 DOI 和出版商官方地址；
6. 按日查看或接收个性化论文日报。

MVP 展示字段：

- 论文题目；
- 作者；
- 作者公开机构信息，可选；
- 作者关键词或平台主题词；
- 平台提供的学科分类；
- 平台内部生成的主题标签；
- 在线发表时间、正式发表时间；
- 期刊或来源名称；
- 卷、期、页码或文章编号；
- DOI、PMID、arXiv ID 等标识符；
- DOI 官方跳转地址；
- 数据来源与采集时间；
- 开放获取状态，可选。

### 1.1 MVP 不做的功能

- 不抓取论文正文；
- 不抓取或展示摘要；
- 不下载、缓存或转发 PDF；
- 不使用高校账号、Cookie、校园网代理或机构订阅；
- 不绕过登录、验证码、付费墙或反爬措施；
- 不直接抓取 Web of Science、Scopus、知网等商业数据库的完整检索结果；
- 不在第一期引入全文 LLM 总结；
- 不在第一期建设 Kafka、Elasticsearch 或 Kubernetes 集群。

---

## 2. MVP 数据源选择

普通用户不直接选择“数据平台”；产品入口决定后台来源协作方式。后台将平台分为：

- **发现源**：负责发现新论文；
- **元数据主源**：负责补全 DOI、作者、期刊、日期等；
- **主题增强源**：负责补充主题、关键词和分类；
- **访问状态源**：负责判断是否开放获取。

## 2.1 推荐首期支持的平台

| 平台 | MVP角色 | 适用领域 | 主要字段 | 是否建议首期接入 |
|---|---|---|---|---|
| Crossref | 元数据主源、期刊轮询 | 综合学科、具有 DOI 的期刊论文 | DOI、题名、作者、期刊、ISSN、日期、卷期、官方 URL | 必选 |
| OpenAlex | 发现与主题增强 | 综合学科 | DOI、来源、作者、主题、关键词、开放状态 | 必选 |
| PubMed | 生物医学发现源 | 医学、生命科学 | PMID、DOI、题名、作者、期刊、日期、MeSH、关键词 | 推荐 |
| Europe PMC | 生物医学补充源 | 医学、生命科学 | PMID、PMCID、DOI、题名、作者、期刊、关键词 | 推荐 |
| arXiv | 预印本发现源 | 计算机、数学、物理、统计等 | arXiv ID、题名、作者、分类、提交日期、DOI（如有） | 推荐 |
| DOAJ | 开放获取期刊校验 | 开放获取期刊 | ISSN、期刊信息、开放许可、文章元数据 | 可选 |
| Unpaywall | 开放获取状态增强 | 具有 DOI 的论文 | OA 状态、开放版本位置、许可 | 可选 |

### 2.2 推荐的用户选择方式

前端不要求用户理解每个 API 的差异，而是提供场景化产品入口：

| 用户入口 | 后台数据源组合 |
|---|---|
| 期刊订阅 | Crossref + OpenAlex 自动协作 |
| 预印本发现 | arXiv 分类 Watch；DOI 只用于连接已存在或后续发现的正式论文 |
| 生物医学等未来扩展 | 必须先研究并通过新计划决定 PubMed/Europe PMC 等来源组合 |

不提供普通用户“自定义勾选数据源”入口。

### 2.3 数据源优先级

同一论文在多个平台出现时，按照以下规则合并：

1. DOI 与 DOI 官方地址：Crossref；
2. PMID、MeSH、PubMed Publication Type：PubMed；
3. arXiv ID、arXiv 分类、首次提交时间：arXiv；
4. OpenAlex Topic、Keyword、Source ID：OpenAlex；
5. 开放获取状态：Unpaywall、OpenAlex、DOAJ；
6. 出版商官方落地页：DOI 解析地址优先；
7. 各字段始终保存来源证据，不覆盖后无法追溯。

---

## 3. MVP 总体架构

MVP 推荐采用“模块化单体 + 异步任务队列”，而不是立即拆成大量微服务。

```mermaid
flowchart LR
    U[用户浏览器] --> FE[Next.js / Vue 前端]
    FE --> API[FastAPI 业务 API]

    API --> PG[(PostgreSQL)]
    API --> R[(Redis)]

    BEAT[Celery Beat 调度器] --> R
    R --> WORKER[Celery Worker]

    WORKER --> CR[Crossref Adapter]
    WORKER --> OA[OpenAlex Adapter]
    WORKER --> PM[PubMed Adapter]
    WORKER --> EP[Europe PMC Adapter]
    WORKER --> AX[arXiv Adapter]
    WORKER --> DJ[DOAJ / Unpaywall Adapter]

    CR --> NORM[标准化与去重]
    OA --> NORM
    PM --> NORM
    EP --> NORM
    AX --> NORM
    DJ --> NORM

    NORM --> PG
    PG --> MATCH[领域匹配与订阅匹配]
    MATCH --> FEED[日报生成]
    FEED --> PG

    API --> FE
```

### 3.1 技术栈

| 层级 | 推荐方案 |
|---|---|
| 前端 | Next.js + TypeScript，或 Vue 3 + TypeScript |
| 后端 | Python 3.12 + FastAPI |
| ORM/迁移 | SQLAlchemy 2 + Alembic |
| 数据库 | PostgreSQL 16+ |
| 搜索 | PostgreSQL Full Text Search + `pg_trgm` |
| 异步任务 | Celery |
| 队列/缓存 | Redis |
| HTTP 客户端 | httpx |
| 定时调度 | Celery Beat |
| 数据校验 | Pydantic |
| 部署 | Docker Compose + Nginx/Caddy |
| 监控 | Prometheus 指标或简化版日志与健康检查 |
| 错误追踪 | Sentry，可选 |

### 3.2 为什么不在 MVP 使用 Elasticsearch

MVP 数据规模通常不需要独立搜索集群。PostgreSQL 可以完成：

- 标题全文检索；
- 作者检索；
- DOI 精确查询；
- 期刊、时间、标签过滤；
- `pg_trgm` 模糊匹配；
- 日报分页与排序。

当论文记录达到数百万级、复杂检索成为瓶颈时，再增加 OpenSearch/Elasticsearch。

---

## 4. 核心设计原则

### 4.1 不按用户重复轮询

错误方式：

```text
每个用户 × 每个期刊 × 每个数据源 = 一个轮询任务
```

正确方式：

```text
每个唯一数据源与期刊组合只轮询一次
→ 论文进入全局论文库
→ 再匹配所有用户订阅
```

例如，1000 个用户都订阅同一个 ISSN，后台只轮询一次该 ISSN。

### 4.2 用内部事件代替出版商 Webhook

出版商通常不会向普通第三方平台提供“有新论文时调用你的 Webhook”的能力。MVP 采用：

```text
定时增量轮询
→ 发现新记录
→ 创建 PaperDiscovered 内部事件
→ 标准化、补全、分类、匹配、生成日报
```

可以用 Celery 任务链实现，不需要第一期引入 Kafka。

### 4.3 发现时间与发表时间分离

数据库必须区分：

- `source_created_at`：记录在外部数据源创建的时间；
- `source_updated_at`：外部记录更新时间；
- `first_seen_at`：本平台首次发现时间；
- `published_online_at`：在线发表时间；
- `published_print_at`：纸质发表时间；
- `issued_at`：数据源提供的 issued 时间。

轮询依据应优先使用外部数据源的创建或更新时间；日报排序优先使用在线发表时间。不能只用论文发表日期作为增量游标，因为出版日期可能补录或回填。

---

## 5. 用户订阅模型

用户创建一个订阅时，填写：

```json
{
  "name": "蛋白质结构预测日报",
  "source_platforms": [
    "crossref",
    "openalex",
    "pubmed"
  ],
  "journals": [
    {
      "name": "Nature Methods",
      "issn": "1548-7091"
    }
  ],
  "include_keywords": [
    "protein structure prediction",
    "protein folding",
    "AlphaFold"
  ],
  "exclude_keywords": [
    "review",
    "editorial"
  ],
  "topic_ids": [
    "openalex-topic-id"
  ],
  "pubmed_mesh_terms": [
    "Protein Folding"
  ],
  "language": [
    "en"
  ],
  "daily_item_limit": 30,
  "timezone": "Asia/Shanghai",
  "delivery_time": "08:00",
  "delivery_channels": [
    "web"
  ]
}
```

## 5.1 两种订阅模式

### 模式 A：指定期刊 + 指定领域

适合用户明确关注某些期刊。

```text
期刊 ISSN
+ 包含关键词
+ 排除关键词
+ 平台主题标签
```

### 模式 B：指定领域 + 指定平台

适合用户关注全领域最新进展。

```text
平台
+ 学科分类
+ 关键词
+ 时间窗口
```

MVP 优先完成模式 A，模式 B 可在同一期提供简化版本。

---

## 6. 轮询与数据处理流程

```mermaid
sequenceDiagram
    participant S as Scheduler
    participant A as Source Adapter
    participant Q as Redis/Celery
    participant N as Normalizer
    participant D as PostgreSQL
    participant M as Matcher
    participant F as Feed Generator

    S->>A: 读取 SourceWatch 与 checkpoint
    A->>A: 调用官方 API 增量查询
    A->>Q: 提交原始元数据记录
    Q->>N: 标准化字段
    N->>D: DOI/来源 ID 幂等写入
    N->>M: 触发 PaperUpserted
    M->>D: 匹配用户订阅
    M->>F: 生成或更新日报条目
    F->>D: 保存 FeedItem
```

## 6.1 建议任务

```text
source.poll
paper.normalize
paper.enrich
paper.classify
subscription.match
feed.materialize
notification.deliver
source.retry_failed
```

### 6.2 推荐轮询频率

| 来源 | MVP频率 | 说明 |
|---|---:|---|
| Crossref | 每 30–60 分钟 | 使用 ISSN + 更新时间过滤 |
| OpenAlex | 每 1–3 小时 | 免费 API 配额有限，优先批量查询 |
| PubMed | 每 1–3 小时 | 用时间条件搜索并批量拉取 |
| Europe PMC | 每 1–3 小时 | 生物医学补充 |
| arXiv | 默认关闭；获批运行时按每日固定窗口 | OAI 单连接且请求间隔至少 3 秒；持续 live 需要单独计划/授权 |
| DOAJ | 每日 | 主要用于 OA 期刊状态增强 |
| Unpaywall | 新 DOI 入库时查询一次，之后低频刷新 | 不用于发现论文 |

轮询间隔是产品策略，不表示外部平台保证在该时间内完成元数据更新。

---

## 7. 各数据源 Adapter 设计

所有 Adapter 实现统一接口：

```python
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol


@dataclass
class PollRequest:
    source_watch_id: int
    journal_issn: str | None
    source_id: str | None
    query: str | None
    checkpoint: dict


@dataclass
class RawPaper:
    source: str
    source_record_id: str
    payload: dict
    source_created_at: datetime | None
    source_updated_at: datetime | None


@dataclass
class PollResult:
    records: list[RawPaper]
    next_checkpoint: dict


class SourceAdapter(Protocol):
    async def poll(self, request: PollRequest) -> PollResult:
        ...
```

### 7.1 Crossref Adapter

用途：

- 按 ISSN 轮询指定期刊；
- 获取 DOI、题目、作者、期刊、日期、卷期；
- 提供 DOI 官方跳转基础；
- 使用 `from-update-date` 或 `from-index-date` 做增量；
- 使用 cursor 分页；
- 请求中带平台联系邮箱；
- 读取限流响应头并处理 HTTP 429。

概念查询：

```text
/journals/{ISSN}/works
?filter=from-update-date:{checkpoint}
&select=DOI,title,author,container-title,ISSN,issued,published-online,published-print,URL,subject,type,created,indexed
&rows=100
&cursor=*
```

MVP 明确忽略 Crossref 返回的 `abstract` 字段。

### 7.2 OpenAlex Adapter

用途：

- 根据 Source ID 或 ISSN 筛选期刊；
- 根据 Topic、Keyword 和发布时间查询；
- 补充 OpenAlex Topic、Keyword、Source ID；
- 补充 DOI、来源和开放获取状态；
- 作为跨领域发现源。

注意事项：

- 使用免费 API Key；
- 监控每日免费额度；
- 通过批量过滤减少请求；
- DOI 单条查询适合元数据补全；
- 不使用其全文内容接口。

### 7.3 PubMed Adapter

用途：

- 面向生物医学用户；
- 使用 ESearch 查询最近更新记录；
- 使用 ESummary 或 EFetch 批量获得元数据；
- 提取 PMID、DOI、题名、作者、期刊、日期、MeSH 和作者关键词；
- 保存 PubMed 查询式，便于审计和复现。

示例查询逻辑：

```text
("Nature Medicine"[jour])
AND
("machine learning"[Title/Abstract] OR "artificial intelligence"[MeSH Terms])
AND
("last 7 days"[dp])
```

平台本身不展示摘要；查询表达式中使用摘要字段，只是让 PubMed 执行检索，不代表平台获取或保存摘要。

### 7.4 Europe PMC Adapter

用途：

- 补充 PubMed/PMC 标识符；
- 生物医学文献发现；
- 补充关键词、期刊和发表日期；
- 当 PubMed 数据延迟或字段不完整时作为补充源。

### 7.5 arXiv Adapter

用途：

- 用户以自然语言研究意图获得本地、确定性、可解释的产品建议，再显式确认官方 arXiv 分类；也可浏览完整官方目录；
- 通过 OAI-PMH 固定 category/datestamp window 获取严格投影的题目、保守作者展示、分类、版本标签/日期和可选 DOI 关系证据；
- 使用版本无关 arXiv ID 标识一个 Preprint，v1..vN 作为同一 Paper 的 Revision；
- DOI 只能产生 `PREPRINT --PUBLISHED_AS--> JOURNAL_ARTICLE` 关系证据，不能把两种身份合并。

注意：

- OAI transport 必须使用精确 `/oai`、catalog-owned `group:archive:CATEGORY` SetSpec、任务内 resumption token、全局单连接和至少 3 秒 pacing；
- `ARXIV_LIVE_ENABLED=false` 默认在 transport 前 fail closed，任何持续 live 需要新计划；
- arXiv 是预印本平台，不应在 UI 中统一标注为“已正式发表”；
- 页面显示“预印本”、Revision、关系状态与 arXiv 来源致谢；
- 仅生成验证后的 `https://arxiv.org/abs/{id}`，不提供 PDF/source 操作，也不通过普通网页抓取。

---

## 8. 标准化与去重

## 8.1 标识符标准化

### DOI

统一处理：

```text
HTTPS://DOI.ORG/10.1000/XYZ
doi:10.1000/XYZ
10.1000/xyz
```

存储为：

```text
10.1000/xyz
```

官方跳转地址动态生成：

```text
https://doi.org/{normalized_doi}
```

### 其他标识符

```text
PMID: 12345678
PMCID: PMC123456
arXiv: 2607.12345
OpenAlex: W1234567890
```

## 8.2 去重优先级

```text
1. DOI 完全相同
2. PMID 完全相同
3. arXiv ID 完全相同
4. 来源平台 + 来源记录 ID
5. 标准化标题 + 第一作者 + 年份的候选匹配
```

MVP 中第 5 种只生成“疑似重复”，不自动合并，避免错误合并同名论文。

## 8.3 预印本与正式论文

预印本和正式论文拥有不同身份。当前 MVP 只自动建立单向 `PUBLISHED_AS` 关系；Revision 属于同一 Preprint，不使用关系表表示版本，也不因 DOI 合并身份。

```text
PREPRINT --PUBLISHED_AS--> JOURNAL_ARTICLE
```

不要直接删除预印本记录；candidate 与 confirmed 关系状态必须保留可解释证据。

---

## 9. 领域筛选与标签生成

MVP 不需要使用 LLM 完成分类。优先使用可解释、成本低的规则分类。

## 9.1 标签来源

```text
author_keyword      作者关键词
publisher_subject   出版商或 Crossref Subject
openalex_topic      OpenAlex Topic
openalex_keyword    OpenAlex Keyword
mesh_term           PubMed MeSH
arxiv_category      arXiv 分类
system_tag          平台自定义标签
```

## 9.2 MVP 匹配评分

建议评分：

| 匹配位置 | 分值 |
|---|---:|
| 题目精确短语匹配 | +5 |
| 题目普通关键词匹配 | +3 |
| 作者关键词匹配 | +3 |
| MeSH/OpenAlex Topic/arXiv Category 匹配 | +3 |
| 期刊学科分类匹配 | +1 |
| 排除关键词命中 | 直接排除 |
| 文献类型被排除 | 直接排除 |

示例：

```python
def score_paper(paper, subscription) -> int | None:
    searchable_title = paper.title.casefold()
    score = 0

    for phrase in subscription.exclude_keywords:
        if phrase.casefold() in searchable_title:
            return None

    for phrase in subscription.include_keywords:
        normalized = phrase.casefold()
        if normalized in searchable_title:
            score += 5 if " " in normalized else 3

    score += 3 * count_intersection(
        paper.author_keywords,
        subscription.include_keywords,
    )
    score += 3 * count_intersection(
        paper.topic_codes,
        subscription.topic_ids,
    )

    return score
```

达到订阅阈值后进入日报。每条日报记录应保存：

```text
match_score
matched_rules
matched_keywords
classifier_version
```

方便解释“为什么推荐这篇论文”。

---

## 10. 数据库设计

下面是 MVP 的核心表。

```mermaid
erDiagram
    USERS ||--o{ SUBSCRIPTIONS : owns
    SUBSCRIPTIONS ||--o{ SUBSCRIPTION_SOURCES : selects
    SUBSCRIPTIONS ||--o{ SUBSCRIPTION_JOURNALS : watches
    SUBSCRIPTIONS ||--o{ SUBSCRIPTION_FILTERS : contains
    SOURCE_WATCHES ||--o{ SOURCE_CHECKPOINTS : tracks
    PAPERS ||--o{ PAPER_AUTHORS : has
    PAPERS ||--o{ PAPER_KEYWORDS : has
    PAPERS ||--o{ PAPER_TOPICS : has
    PAPERS ||--o{ PAPER_SOURCE_RECORDS : comes_from
    PAPERS ||--o{ SUBSCRIPTION_MATCHES : matches
    SUBSCRIPTIONS ||--o{ SUBSCRIPTION_MATCHES : receives
    SUBSCRIPTIONS ||--o{ DAILY_FEEDS : generates
    DAILY_FEEDS ||--o{ FEED_ITEMS : contains
    PAPERS ||--o{ FEED_ITEMS : appears_in
```

## 10.1 `papers`

```sql
CREATE TABLE papers (
    id                  BIGSERIAL PRIMARY KEY,
    doi                 TEXT UNIQUE,
    title               TEXT NOT NULL,
    normalized_title    TEXT NOT NULL,
    journal_name        TEXT,
    journal_issn_l       TEXT,
    article_type        TEXT,
    language            TEXT,

    published_online_at DATE,
    published_print_at  DATE,
    issued_at           DATE,

    volume              TEXT,
    issue               TEXT,
    pages               TEXT,
    article_number      TEXT,

    official_url        TEXT NOT NULL,
    access_status       TEXT DEFAULT 'UNKNOWN',

    first_seen_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
    last_verified_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    created_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT now()
);
```

## 10.2 `paper_source_records`

```sql
CREATE TABLE paper_source_records (
    id                  BIGSERIAL PRIMARY KEY,
    paper_id            BIGINT NOT NULL REFERENCES papers(id),
    source_platform     TEXT NOT NULL,
    source_record_id    TEXT NOT NULL,
    source_record_url   TEXT,
    source_created_at   TIMESTAMPTZ,
    source_updated_at   TIMESTAMPTZ,
    retrieved_at        TIMESTAMPTZ NOT NULL,
    raw_metadata        JSONB NOT NULL,
    metadata_license    TEXT,
    UNIQUE(source_platform, source_record_id)
);
```

`raw_metadata` 只保存书目元数据，并在 Adapter 层移除摘要、正文及全文链接中的敏感认证参数。

## 10.3 `paper_authors`

```sql
CREATE TABLE paper_authors (
    id                  BIGSERIAL PRIMARY KEY,
    paper_id            BIGINT NOT NULL REFERENCES papers(id),
    author_order        INTEGER NOT NULL,
    display_name        TEXT NOT NULL,
    given_name          TEXT,
    family_name         TEXT,
    orcid               TEXT,
    public_affiliation  TEXT,
    source_platform     TEXT,
    UNIQUE(paper_id, author_order)
);
```

不采集作者私人邮箱、电话或地址。

## 10.4 `paper_keywords`

```sql
CREATE TABLE paper_keywords (
    id                  BIGSERIAL PRIMARY KEY,
    paper_id            BIGINT NOT NULL REFERENCES papers(id),
    keyword             TEXT NOT NULL,
    keyword_normalized  TEXT NOT NULL,
    keyword_type        TEXT NOT NULL,
    source_platform     TEXT NOT NULL,
    UNIQUE(paper_id, keyword_normalized, keyword_type, source_platform)
);
```

## 10.5 `source_watches`

```sql
CREATE TABLE source_watches (
    id                  BIGSERIAL PRIMARY KEY,
    source_platform     TEXT NOT NULL,
    watch_type          TEXT NOT NULL,
    journal_issn        TEXT,
    source_id           TEXT,
    category_code       TEXT,
    source_query        TEXT,
    poll_interval_sec   INTEGER NOT NULL,
    next_run_at         TIMESTAMPTZ NOT NULL,
    enabled             BOOLEAN NOT NULL DEFAULT TRUE,
    paused_at           TIMESTAMPTZ,
    resume_at           TIMESTAMPTZ,
    pause_reason_code   VARCHAR(64),
    UNIQUE(
        source_platform,
        watch_type,
        journal_issn,
        source_id,
        category_code,
        source_query
    )
);
```

## 10.6 `source_checkpoints`

```sql
CREATE TABLE source_checkpoints (
    source_watch_id     BIGINT PRIMARY KEY REFERENCES source_watches(id),
    checkpoint          JSONB NOT NULL,
    last_success_at     TIMESTAMPTZ,
    last_attempt_at     TIMESTAMPTZ,
    consecutive_errors  INTEGER NOT NULL DEFAULT 0,
    last_error          TEXT,
    last_recovered_at   TIMESTAMPTZ
);
```

## 10.7 `subscription_matches`

```sql
CREATE TABLE subscription_matches (
    subscription_id     BIGINT NOT NULL REFERENCES subscriptions(id),
    paper_id            BIGINT NOT NULL REFERENCES papers(id),
    match_score         INTEGER NOT NULL,
    matched_rules       JSONB NOT NULL,
    matched_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
    dismissed_at        TIMESTAMPTZ,
    PRIMARY KEY(subscription_id, paper_id)
);
```

---

## 11. 后端 API

## 11.1 数据源与期刊目录

```http
GET /api/v1/catalog/platforms
GET /api/v1/catalog/journals?q=nature
GET /api/v1/catalog/topics?q=protein&limit=10
GET  /api/v1/catalog/arxiv-categories
POST /api/v1/catalog/arxiv-topic-suggestions
GET  /api/v1/catalog/mesh-terms?q=protein
```

## 11.2 订阅

```http
POST   /api/v1/subscriptions
POST   /api/v1/subscriptions/preprints/preview
POST   /api/v1/subscriptions/preprints
GET    /api/v1/subscriptions
GET    /api/v1/subscriptions/{id}
PATCH  /api/v1/subscriptions/{id}
DELETE /api/v1/subscriptions/{id}
POST   /api/v1/subscriptions/preview
```

`preview` 使用最近已有数据进行预览，不立即触发大范围外部 API 查询。

## 11.3 日报

```http
GET /api/v1/feeds/latest
GET /api/v1/feeds/{date}
GET /api/v1/subscriptions/{id}/feed
```

示例响应：

```json
{
  "date": "2026-07-30",
  "subscription": {
    "id": 12,
    "name": "蛋白质结构预测日报"
  },
  "items": [
    {
      "paper_id": 10001,
      "title": "Example paper title",
      "authors": [
        "Author A",
        "Author B"
      ],
      "journal": "Example Journal",
      "published_online_at": "2026-07-29",
      "doi": "10.1000/example",
      "official_url": "https://doi.org/10.1000/example",
      "author_keywords": [
        "protein folding"
      ],
      "system_tags": [
        "蛋白质结构预测"
      ],
      "source_platforms": [
        "crossref",
        "openalex"
      ],
      "match_reason": [
        "标题命中 protein folding",
        "OpenAlex Topic 命中"
      ]
    }
  ]
}
```

## 11.4 论文详情

```http
GET /api/v1/papers/{paper_id}
GET /api/v1/papers/by-doi/{doi}
```

论文详情页仅展示元数据和外部官方链接。

---

## 12. 前端 MVP 页面

### 12.1 登录与账户

- 邮箱登录；
- 用户时区；
- 日报默认数量；
- 后期再接企业微信、钉钉或邮件通知。

### 12.2 创建订阅

产品提供两条独立向导：

```text
期刊订阅：确认期刊 → 选择 OpenAlex Topic → 配置包含/排除标签 → 预览并保存
预印本发现：输入研究方向 → 显式应用/编辑 arXiv 分类和标签 → 选择 broad/focused → 预览并保存
```

普通用户不选择 Crossref、OpenAlex 或 arXiv 平台。

### 12.3 今日论文

卡片展示：

```text
论文题目
作者
期刊 / 预印本来源
发表时间
作者关键词
系统标签
推荐原因
DOI
[查看原论文]
```

“查看原论文”直接打开：

```text
https://doi.org/{doi}
```

无 DOI 的 arXiv 论文打开 arXiv 官方落地页。

### 12.4 来源说明

每条论文支持展开“数据来源”：

```text
题目来源：Crossref
作者来源：Crossref / PubMed
主题来源：OpenAlex
MeSH来源：PubMed
首次发现：2026-07-30 06:20
```

---

## 13. 调度、限流与错误恢复

## 13.1 每个来源独立限流

来源 transport policy 必须保留平台特定语义，而不是由一个通用 token bucket 覆盖：

```text
Crossref -> polite-pool contact + response-header pacing + global single-flight
OpenAlex -> API key/quota reset + global single-flight
arXiv    -> one global connection + at least 3-second pacing
```

Redis per-source burst circuit 只负责短时集中失败抑制；key 仅包含固定 source label，不能包含用户、Watch condition、查询或论文标识。不要将所有来源共用一个并发/失败状态。

## 13.2 处理 HTTP 429

```text
读取 Retry-After
→ 保留 fixed pending window/high-water
→ 指数退避
→ 加随机抖动
→ 连续 retryable error 达到阈值后写入 per-Watch pause
→ per-source burst 达到阈值后打开 Redis circuit
→ cooldown 到期由 recovery 安全释放
```

建议退避：

```text
30 秒 → 2 分钟 → 10 分钟 → 30 分钟 → 2 小时
```

## 13.3 幂等

任务的幂等键：

```text
source_platform + source_record_id
```

论文的主要幂等键：

```text
normalized_doi
```

FeedItem 的幂等键：

```text
subscription_id + paper_id + feed_date
```

任何任务重试都不能生成重复论文或重复日报。

## 13.4 恢复、Correlation 与内部 Metrics

Phase 04A 已验证以下运行合同：

- `enabled` 只表示用户/订阅意图；自动暂停使用 `paused_at/resume_at/pause_reason_code`；
- `source.recover_stale` 每 5 分钟释放到期自动 pause 或修复 stale scheduling，只更新恢复字段，不改 high-water/pending window/业务数据；
- due claim lease 默认 600 秒，长于 Celery 330 秒 hard limit，减少任务仍在执行时的重复派发；
- HTTP/Celery correlation 只接受有界 opaque ID；容器关闭 Uvicorn raw access log，避免 query/path ID 绕过脱敏；
- API 内网 `/metrics` 输出低基数 `paper_daily_*` HTTP/source/retry/circuit/Watch/failure 指标；base Caddy `/metrics` 保持 404；
- DB/Redis 指标依赖失败时只输出 bounded dependency gauge，不泄漏 exception、DSN 或 URL。

Phase 04B 已验证管理员手动 pause/retry：manual pause 使用 `resume_at=NULL`，source success/error/circuit/stale finalizer 不能覆盖 `admin_manual`；retry 先持久化 Recovery Request，再经既有 due claim、lease、advisory lock、Watch pause 和 source circuit 调度，不从 HTTP 直接派发 Celery。

---

## 14. 数据质量规则

入库最低要求：

```text
title 必须存在
至少存在一个 source_record_id
official_url 必须存在
journal 或 source 至少存在一个
发表时间缺失时必须保留 first_seen_at
```

### 14.1 日期优先级

页面显示“发表时间”时：

```text
published_online_at
→ issued_at
→ published_print_at
→ source_created_at
→ first_seen_at，并标记为“平台发现时间”
```

### 14.2 官方链接优先级

```text
DOI 解析地址
→ 出版商 landing page
→ PubMed 页面
→ Europe PMC 页面
→ arXiv 页面
→ OpenAlex 页面
```

不直接提供来源不明的 PDF 下载链接。

---

## 15. 合规与安全边界

### 15.1 采集范围

允许：

- 标题；
- 作者；
- 公开机构；
- DOI、PMID、PMCID、arXiv ID；
- 发表日期；
- 期刊、卷期、页码；
- 作者关键词；
- 平台主题词；
- 系统生成标签；
- 官方落地页；
- 数据来源与开放获取状态。

MVP 默认丢弃：

```text
abstract
full_text
body
pdf
figures
tables
private_email
publisher_session
authentication_cookie
```

### 15.2 数据来源规则

- 优先使用官方 API、RSS、Atom 或 OAI-PMH；
- 不抓普通网页作为首期数据源；
- 不绕过任何技术措施；
- 不使用校园网订阅权限；
- 不向用户提供代理下载；
- 保存数据来源、获取时间和元数据许可；
- 提供作者姓名、机构和论文信息纠错入口；
- 不使用期刊 Logo 暗示官方合作；
- arXiv 页面按照其 API 要求添加来源致谢；
- 对 API 条款和限流政策变更建立定期复查任务。

### 15.3 用户数据

- 订阅内容属于普通账户数据；
- 密码使用成熟身份认证服务或强哈希；
- 不保存高校账号；
- 不要求用户上传论文；
- 日志不记录 API Key、用户令牌和完整认证头；
- 管理端操作写入审计日志。

---

## 16. 部署方案

MVP 单机 Docker Compose：

```mermaid
flowchart TB
    INTERNET[Internet] --> PROXY[Nginx / Caddy]
    PROXY --> WEB[Frontend Container]
    PROXY --> API[FastAPI Container]
    API --> PG[(PostgreSQL)]
    API --> REDIS[(Redis)]
    WORKER[Celery Worker] --> REDIS
    WORKER --> PG
    BEAT[Celery Beat] --> REDIS
```

建议容器：

```text
frontend
api
worker
beat
postgres
redis
reverse-proxy
```

生产环境要求：

- PostgreSQL 每日备份；
- 数据库和 Redis 不暴露公网；
- 外部 API Key 使用环境变量或 Secret；
- HTTPS；
- 容器只读文件系统，可行时；
- 统一 UTC 存储时间，前端按用户时区显示；
- 健康检查和自动重启；
- 出站域名白名单，可选。

---

## 17. 项目目录建议

```text
paper-daily/
├── apps/
│   ├── web/
│   │   ├── app/
│   │   ├── components/
│   │   └── lib/
│   └── api/
│       ├── app/
│       │   ├── api/
│       │   ├── core/
│       │   ├── models/
│       │   ├── schemas/
│       │   ├── repositories/
│       │   ├── services/
│       │   ├── adapters/
│       │   │   ├── crossref.py
│       │   │   ├── openalex.py
│       │   │   ├── pubmed.py
│       │   │   ├── europe_pmc.py
│       │   │   ├── arxiv.py
│       │   │   └── oa_status.py
│       │   ├── tasks/
│       │   └── main.py
│       ├── alembic/
│       └── tests/
├── packages/
│   └── shared-types/
├── infra/
│   ├── docker-compose.yml
│   ├── nginx/
│   └── monitoring/
├── scripts/
├── docs/
└── .env.example
```

---

## 18. 四周 MVP 实施计划

## 第 1 周：基础设施与 Crossref

- 搭建前后端项目；
- PostgreSQL、Redis、Celery；
- 用户、订阅、期刊和论文表；
- Crossref Adapter；
- DOI 标准化与幂等入库；
- 基础论文列表页。

交付结果：

```text
用户可以添加 ISSN
→ 后台轮询 Crossref
→ 页面显示最新论文元数据和 DOI 链接
```

## 第 2 周：OpenAlex 与领域匹配

- OpenAlex Adapter；
- Topic/Keyword 映射；
- 包含词、排除词；
- 评分与推荐原因；
- 订阅预览；
- 日报 Materialized Feed。

交付结果：

```text
用户可以为指定期刊配置领域
→ 系统只展示符合规则的最新论文
```

## 第 3 周：PubMed、Europe PMC 或 arXiv

根据目标用户选择一条领域路线：

### 生物医学产品

- PubMed；
- MeSH；
- Europe PMC；
- PMID/DOI 合并。

### 计算机/物理产品

- arXiv；
- Category；
- 预印本/正式论文关系。

不建议第 3 周同时做完全部平台。

## 第 4 周：稳定性与上线

- ✅ Phase 04A：限流复用、退避、checkpoint、双层 circuit、异常恢复、correlation 和内部 metrics；
- ✅ Phase 04B：CLI-only admin role、privacy-safe audit、幂等 AdminCommand、durable source-window recovery、管理后台、纠错与合规 UX；
- 数据来源详情；
- 隐私政策与纠错入口；
- 日报页面；
- Docker Compose 生产部署；
- API 和端到端测试。

---

## 19. MVP 验收标准

### 功能

- 用户可以从期刊订阅和预印本发现两个产品入口开始，无需选择数据平台；
- 用户可以通过 ISSN 或名称选择期刊，也可通过自然语言建议或完整目录确认 arXiv 分类；
- 用户可以配置包含关键词和排除关键词；
- 系统可以增量发现新论文；
- 同一 DOI 或版本无关 arXiv ID 不重复入库；
- 同一论文可记录多个来源；Preprint Revision 保持同一 Paper，正式版本通过关系连接；
- 页面展示标题、作者、日期、期刊、关键词、标签、DOI；
- DOI 可以正确跳转官方地址；
- 每篇推荐显示匹配原因；
- 用户可以查看当天日报和历史日报。

### 稳定性

- 外部 API 429 不会丢失 checkpoint；
- Worker 重试不产生重复数据；
- 某个来源故障不影响其他来源；
- 任务失败能够在管理端查看；
- 数据库每日备份；
- 外部 API Key 不出现在日志中。

### 合规

- 数据库不保存摘要或正文；
- 页面不展示摘要或正文；
- 不下载 PDF；
- 不使用机构订阅；
- 每条记录可以追溯数据来源；
- 作者和机构信息具备纠错入口；
- 来源致谢与许可说明可见。

---

## 20. 上线后的扩展顺序

### Phase 1.1

- 邮件日报；
- 微信服务通知或企业微信；
- 收藏、已读、忽略；
- 多语言关键词同义词；
- 期刊推荐；
- Unpaywall OA 状态。

### Phase 1.2

- PostgreSQL 向量扩展；
- 题目向量分类；
- 相似论文；
- 主题趋势统计；
- 引用量更新；
- 撤稿和更正状态。

### Phase 2

- OpenSearch；
- Kafka 或 Redis Streams；
- 独立 Source Adapter 服务；
- 多租户；
- 组织级订阅；
- 用户自定义 API；
- 经过许可的摘要处理。

---

## 21. 最终推荐

最可行的 MVP 组合是：

```text
Next.js
+ FastAPI
+ PostgreSQL
+ Redis
+ Celery
+ Crossref
+ OpenAlex
+ arXiv
```

核心链路：

```text
用户选择期刊，或通过自然语言建议确认预印本分类
→ 后台按唯一 Watch 统一轮询已授权来源
→ 使用 DOI、版本无关 arXiv ID 和来源 ID 去重
→ 使用严格投影的公开元数据补全
→ 用关键词、OpenAlex Topic 或 arXiv Category 可解释匹配
→ 生成共享用户日报并保留 Revision/关系证据
→ 展示 DOI 或 arXiv 官方落地页
```

第一期不要做：

```text
HTML 通用爬虫
全文或摘要采集
PDF 下载
高校订阅接入
LLM 全文总结
Kafka
Elasticsearch
Kubernetes
```

该方案能够以较小的开发与运维成本验证三个核心假设：

1. 用户是否愿意配置并持续使用领域订阅；
2. 元数据与规则分类能否提供足够有价值的最新论文信息；
3. 用户是否愿意为筛选、聚合、提醒和检索能力付费。

---

## 22. 官方技术依据

1. Crossref REST API 支持按 ISSN 查询期刊作品，并支持日期过滤、字段选择和 cursor 分页；其绝大多数书目元数据可以复用，但摘要仍可能受出版商或作者版权约束。
   - https://www.crossref.org/documentation/retrieve-metadata/rest-api/
   - https://www.crossref.org/documentation/retrieve-metadata/rest-api/rest-api-filters/
   - https://www.crossref.org/documentation/retrieve-metadata/
   - https://www.crossref.org/documentation/retrieve-metadata/rest-api/access-and-authentication/

2. OpenAlex API 支持按来源、ISSN、发表日期和 Topic 过滤 Works，并提供 Topic、Keyword、来源和 DOI 等字段。2026 年起应使用 API Key，并关注其每日 API 使用额度。
   - https://developers.openalex.org/api-reference/works
   - https://developers.openalex.org/guides/filtering
   - https://developers.openalex.org/api-reference/authentication
   - https://help.openalex.org/hc/en-us/articles/24396686889751-About-us

3. PubMed 可通过 NCBI E-utilities 进行程序化检索和元数据获取；无 API Key 和有 API Key 的请求频率限制不同。
   - https://www.ncbi.nlm.nih.gov/books/NBK25497/
   - https://pubmed.ncbi.nlm.nih.gov/help/

4. Europe PMC 提供用于检索出版物及相关信息的 API。
   - https://dev.europepmc.org/developers
   - https://dev.europepmc.org/RestfulWebService

5. arXiv 提供正式 API 和 OAI-PMH 机器访问方式；连续调用时应遵守其访问节奏，并按照 API 要求进行来源致谢。
   - https://info.arxiv.org/help/api/index.html
   - https://info.arxiv.org/help/api/user-manual.html
   - https://info.arxiv.org/help/api/tou.html
   - https://info.arxiv.org/help/bulk_data.html

6. DOAJ 的文章元数据以 CC0 方式开放，并提供 API、OAI-PMH 和数据文件；免费 OAI 数据可能存在更新延迟，因此更适合作为 OA 状态与期刊信息增强源。
   - https://doaj.org/docs/faq/
   - https://doaj.org/docs/oai-pmh/

7. Unpaywall REST API 可以根据 DOI 返回开放获取状态和书目信息，可作为可选访问状态增强源。
   - https://unpaywall.org/products/api
   - https://unpaywall.org/data-format
