# Phase 01：Crossref 核心垂直链路

**Date**: 2026-07-31
**Complexity**: COMPLEX — Phase Program Stage 01
**Status**: ✅ VERIFIED — automated, live Crossref and explicit user product gates pass
**Parent**: `paper_daily_mvp_PROGRAM_PLAN_31-07-26.md`
**Depends on**: Phase 00 `✅ VERIFIED`
**Selected direction**: Approach A — 合规优先、可重放优先
**Decision record target**: `PHASE_01_APPROACH_A_DECISIONS.md`
**Report target**: `process/features/paper-daily-mvp/reports/phase-01-crossref_REPORT_31-07-26.md`

## Overview

交付第一个可用产品闭环：用户注册/登录，按 ISSN 创建 Crossref 订阅；后台为全局唯一监控项执行增量轮询、严格字段投影、合规清理、标准化和幂等写入；用户在页面查看最新论文书目数据、来源与 DOI 官方链接。

Approach A 接受较低吞吐和窗口重放，优先保证：禁存字段不进入领域/队列/数据库、checkpoint 不因临时 cursor 失效而丢数据、watch 不因 ISSN 别名或 nullable UNIQUE 产生重复、认证与 ownership 边界可证明。

## Context and Goals

### Objective

```text
注册/登录 -> 添加 ISSN -> 解析 Journal + ISSN aliases
-> 生成唯一 SourceWatch -> Celery 增量轮询 Crossref
-> HTTP select allowlist -> 边界 sanitizer -> 标准化/幂等入库
-> 用户查看当前期刊记录与 DOI 官方链接
```

### In Scope

- 邮箱密码注册/登录/退出、可撤销数据库会话、登录前与登录后 CSRF。
- 用户 ownership、Redis 限流、通用认证失败响应。
- Crossref 期刊查询、ISSN 校验/别名归并、订阅 CRUD。
- 唯一 `condition_key` watch、持久时间窗口 checkpoint、临时 cursor。
- Crossref allowlist 元数据、DOI/日期/作者/主题规范化及幂等入库。
- 期刊结果列表、论文详情、来源证据和 DOI 官方链接。

### Out of Scope

- OpenAlex、关键词评分、materialized 日报、arXiv、管理后台、通知渠道。
- OAuth、MFA、邮箱验证、密码找回、remember-me。
- 生产 TLS、真实域名、HSTS 和端到端 HTTPS 传输证明；这些仍归 Phase 04。
- Publisher 页面抓取、摘要、正文、图表、表格、PDF、认证参数或机构凭证。

## Phase Completion Rules

只有以下条件全部成立时才标记 `✅ VERIFIED`：

1. Integration Test：认证、订阅、Crossref ingestion、Web 和任务链协同工作。
2. Manual Test：用户完成注册、登录、订阅、受控轮询、查看论文与退出。
3. Data Verification：唯一性、ownership、checkpoint 和禁存扫描符合预期。
4. Error Handling：认证失败、CSRF、429/403/5xx、超时、崩溃重放可诊断且不泄密。
5. Regression：Phase 00 健康检查、迁移、foundation E2E 和 `system.ping` 通过。
6. User Confirmation：用户明确确认完整闭环。
7. High-risk evidence：`reports/harness/phase-01/` 证据包和 reviewer decision 存在。

状态：⏳ PLANNED / 🔨 CODE DONE / 🧪 TESTING / ✅ VERIFIED / 🚧 BLOCKED。

## Decision Summary

- **Chosen approach**: Approach A — 合规优先、可重放优先。
- **Rejected Approach B**: 完整响应与高并发会扩大禁存字段、限流和 cursor 恢复风险。
- **Rejected Approach C**: 拆分 Phase 01A/01B 会增加阶段管理成本；本计划使用内部独立门禁控制认证与采集风险。
- **Key rationale**: MVP 数据量不要求高吞吐；合规、认证安全、数据不丢失和幂等优先于充分利用 Crossref 并发配额。

## Locked Architecture Decisions

1. **Durable checkpoint**：持久状态只保存更新时间窗口；Crossref cursor 仅在一次连续 `source.poll` 中存在，不跨调度周期持久化。
2. **Window replay**：任务失败时保持原 `pending_window_end`，从窗口起点重新请求；数据库唯一约束吸收重复。只有整个窗口完成后推进 high-water。
3. **Crossref projection**：请求使用固定 `select` allowlist，即使长 select 比完整响应慢；MVP 合规优先于查询吞吐。
4. **Sanitizer boundary**：HTTP 响应 item 必须先经过 allowlist + recursive denylist，之后才可成为 `RawPaper`。Celery 消息只携带 ID，不携带外部 payload。
5. **Rate truth**：`x-rate-limit-*`、`x-concurrency-limit` 是运行时事实；Phase 01 对 Crossref 强制全局单 in-flight 请求，并按响应头调整间隔。
6. **Retry semantics**：存在 `Retry-After` 时遵守；缺失时指数退避 + jitter。429/5xx/网络超时可重试；400/401 不重试；403 记录可能封锁并禁用 watch，等待人工处理。
7. **Journal identity**：内部 `journals` 表代表期刊；`journal_issns` 保存 print/electronic aliases。优先 electronic ISSN 为 canonical，缺失时 print，再缺失时使用规范化 ISSN 字典序首项。
8. **Watch identity**：唯一键为 `(source_platform, watch_type, condition_key)`，`condition_key` 非空；Crossref journal watch 使用内部 journal ID 生成稳定条件键，不依赖多个 nullable 列。
9. **Password security**：使用 `argon2-cffi==25.1.0` Argon2id，显式参数至少 `m=19456 KiB, t=2, p=1`；密码 15–256 Unicode code points、NFC、无字符组合规则、拒绝本地常见/上下文密码。
10. **Email identity**：`email-validator==2.3.0` 负责语法/IDNA 规范化；应用对规范化邮箱执行 case-insensitive 唯一身份，并在注册和登录使用同一函数。
11. **Session model**：Cookie 只保存高熵随机 token 原文；数据库只保存 SHA-256 token hash、CSRF token hash、idle/absolute expiry、revocation 和 last-seen。
12. **CSRF model**：使用 stateful synchronizer token。未认证请求使用 Redis 短期 pre-session；登录成功销毁 pre-session并创建全新 authenticated session，防止 session fixation。
13. **Cookie environments**：development/test 可显式 `Secure=false`；production 配置必须拒绝 `Secure=false`。Phase 01 验证 production `Set-Cookie` 属性，但不声称已完成真实 HTTPS 传输验证。
14. **Task delivery**：`source.poll` 使用 late ACK、worker-lost redelivery 和幂等写入；同一 watch 使用 PostgreSQL session advisory lock，连接终止自动释放。
15. **Official URL**：Crossref work 必须有合法 DOI；页面只生成 `https://doi.org/{normalized_doi}`，不信任 payload 的 `URL`、`link` 或 `resource`。
16. **Migration baseline**：不得修改 `20260731_0001`；所有 schema 变化通过新的可逆 additive revision 完成。
17. **Ownership response**：用户不存在、密码错误使用同一状态/消息/timing 类别；访问他人资源统一为 404，避免对象枚举。
18. **Scope integrity**：Phase 01 不注册 `paper.normalize` 外部 Celery payload 任务；normalization 在 `source.poll` 内作为纯服务调用，禁止 selected metadata 越过 sanitizer 前入队。

## Decision Record Deliverable

用户要求根目录存在 `PHASE_01_APPROACH_A_DECISIONS.md`。由于 PLAN 模式只能修改 plan artifact，该文件是 EXECUTE 的第一项文档任务；内容必须逐字等价覆盖：

- 十项冲突的事实背景；
- Approach A/B/C 比较；
- 上述 18 项 locked decisions；
- 选择 A 的理由、被拒绝方案和 green-check 边界；
- 官方来源链接与检索日期 2026-07-31。

创建后必须在实现代码前提交到同一 Phase 01 execution diff，并由 reviewer 检查与本计划无漂移。

## Dependencies and Configuration

### Python Dependencies

- Add `argon2-cffi==25.1.0`.
- Add `email-validator==2.3.0`.
- Continue using pinned `httpx==0.28.1`, SQLAlchemy/Psycopg, Redis and Celery versions.
- Do not add JWT, OAuth, scraping or browser automation dependencies to the API.

### Required Environment

Add and validate:

| Variable | Requirement |
|---|---|
| `CROSSREF_CONTACT_EMAIL` | Required valid real contact before any live call |
| `CROSSREF_BASE_URL` | Default `https://api.crossref.org`; overridable only in test |
| `CROSSREF_ROWS` | Default 100; range 1–1000 |
| `CROSSREF_CONNECT_TIMEOUT_SECONDS` | Default 5 |
| `CROSSREF_READ_TIMEOUT_SECONDS` | Default 30 |
| `CROSSREF_INITIAL_LOOKBACK_DAYS` | Default 7 |
| `SESSION_COOKIE_SECURE` | False only in development/test; mandatory true in production |
| `SESSION_IDLE_SECONDS` | 1800 |
| `SESSION_ABSOLUTE_SECONDS` | 28800 |
| `PRE_SESSION_SECONDS` | 600 |

`CROSSREF_CONTACT_EMAIL` is operational contact data, not an API secret, but must not be hardcoded. No live Crossref call may occur with placeholder/example email.

## Touchpoints

### Root Documentation

```text
PHASE_01_APPROACH_A_DECISIONS.md
README.md
.env.example
```

### Backend

```text
apps/api/pyproject.toml
apps/api/uv.lock
apps/api/app/core/{config,database,errors,logging}.py
apps/api/app/security/{passwords,sessions,csrf,rate_limit}.py
apps/api/app/dependencies/auth.py
apps/api/app/api/v1/{auth,catalog,subscriptions,papers}.py
apps/api/app/schemas/{auth,catalog,subscription,paper}.py
apps/api/app/models/{user,journal,subscription,source_watch,paper,task_failure}.py
apps/api/app/repositories/{users,sessions,journals,subscriptions,watches,papers}.py
apps/api/app/services/{auth,csrf,watch,normalization,ingestion}.py
apps/api/app/adapters/{base,crossref}.py
apps/api/app/tasks/{source,celery_app}.py
apps/api/alembic/versions/20260731_0002_crossref_vertical.py
apps/api/tests/{unit,integration,contract,fixtures}/...
```

### Frontend and Contract

```text
apps/web/src/app/(auth)/{register,login}/page.tsx
apps/web/src/app/(dashboard)/{subscriptions,papers}/...
apps/web/src/components/{auth,subscriptions,papers,sources}/...
apps/web/src/lib/{api,auth,csrf}.ts
apps/web/tests/{unit,e2e}/...
packages/api-client/openapi/openapi.json
packages/api-client/src/schema.d.ts
```

### Runtime

```text
infra/docker-compose.yml
```

No new production service is introduced. PostgreSQL remains truth; Redis DB `/2` stores pre-sessions and short-lived rate/HTTP pacing keys only.

## Public Contracts

All errors retain the Phase 00 envelope and request ID. Route response schemas must be declared in FastAPI so OpenAPI is authoritative.

### Authentication

| Method | Path | Contract |
|---|---|---|
| GET | `/api/v1/auth/csrf` | Return `{csrf_token}` with `Cache-Control: no-store`; bind to pre-session or authenticated session |
| POST | `/api/v1/auth/register` | Require pre-session CSRF; return generic 202 for new/existing email; never auto-login |
| POST | `/api/v1/auth/login` | Require pre-session CSRF; generic 401 on failure; on success rotate into authenticated session and set cookie |
| POST | `/api/v1/auth/logout` | Require authenticated CSRF; revoke server session and expire cookie; return 204 |
| GET | `/api/v1/auth/me` | Return current public user or generic 401 |

Production cookie: host-only, `Path=/`, `Secure`, `HttpOnly`, `SameSite=Lax`, no Domain. Development/test retains all attributes except the explicit Secure exception.

### Catalog and Subscriptions

| Method | Path | Contract |
|---|---|---|
| GET | `/api/v1/catalog/platforms` | Return Crossref only in Phase 01 |
| GET | `/api/v1/catalog/journals?platform=crossref&q=` | q length 2–100; limit 20; return title, publisher, normalized ISSNs and canonical ISSN |
| POST | `/api/v1/subscriptions` | Auth + CSRF; body contains name, `source_platform=crossref`, selected ISSN |
| GET | `/api/v1/subscriptions` | Current user's subscriptions only |
| GET | `/api/v1/subscriptions/{id}` | Owner or 404 |
| PATCH | `/api/v1/subscriptions/{id}` | Auth + CSRF; change name/enabled only |
| DELETE | `/api/v1/subscriptions/{id}` | Auth + CSRF; delete bindings; disable orphan watch without deleting checkpoint |

Creation re-fetches `/journals/{issn}` server-side, resolves all aliases transactionally, then upserts one journal, subscription and shared watch. Client-supplied title/publisher/alias sets are never authoritative.

### Papers

| Method | Path | Contract |
|---|---|---|
| GET | `/api/v1/subscriptions/{id}/feed?limit=20&offset=0` | Owner only; max limit 100; `materialized=false`; newest allowed metadata first |
| GET | `/api/v1/papers/{paper_id}` | Authenticated user must have a bound subscription containing the paper; otherwise 404 |
| GET | `/api/v1/papers/by-doi/{doi:path}` | Same visibility rule; DOI normalized before lookup |

Responses expose only allowed bibliographic metadata, retrieval/source evidence and DOI URL. No endpoint returns `raw_metadata` directly.

### Internal Tasks

- `source.dispatch_due`: beat-triggered, finds due enabled watches and enqueues watch IDs.
- `source.poll`: receives only `source_watch_id`; owns advisory lock, HTTP paging, sanitizer, normalization and transactional upsert.
- `system.ping`: unchanged Phase 00 regression surface.

## Data Model Contract

### Existing Tables

- `users.email` stores the normalized identity value; existing unique index remains authoritative.
- Extend `user_sessions` additively with `csrf_token_hash`, `idle_expires_at`, `last_seen_at`; preserve `expires_at` as absolute expiry.

### Journal Identity

- `journals`: internal ID, display name, publisher, canonical ISSN, timestamps.
- `journal_issns`: normalized ISSN primary/unique key, journal FK, media type (`print|electronic|unknown`), source.
- Every ISSN must pass modulus-11 validation before persistence.
- If an incoming alias already belongs to another journal, transaction aborts and records a safe reconciliation failure; rows are not silently merged.

### Subscription and Watch

- `subscriptions`: UUID, user FK, name, enabled, timestamps.
- `subscription_sources`: `(subscription_id, source_platform)` composite PK.
- `subscription_journals`: `(subscription_id, journal_id)` composite PK.
- `source_watches`: BIGSERIAL ID, platform, type, non-null `condition_key`, journal FK, interval, next run, enabled, timestamps; unique `(source_platform, watch_type, condition_key)`.
- `subscription_watches`: composite PK; two users subscribing to aliases of one journal bind the same watch.
- Last binding deletion sets watch `enabled=false`; a later equivalent subscription re-enables it and preserves checkpoint.

### Checkpoint

- `source_checkpoints`: watch PK, `high_water_updated_at`, `pending_window_end`, last attempt/success, consecutive errors and safe error code/message.
- Initial window starts `now - CROSSREF_INITIAL_LOOKBACK_DAYS`.
- Each attempt fixes `pending_window_end` before the first request.
- Query bounds use inclusive `from-update-date=high_water` and `until-update-date=pending_window_end`; boundary duplicates are expected.
- Empty or final short page completes the window. A returned `next-cursor` alone never proves another page exists.
- On success set high-water to pending end, clear pending end, reset errors and compute next run.
- On any retryable failure high-water remains unchanged and pending end remains fixed.

### Papers and Evidence

- `papers`: BIGSERIAL, normalized nullable DOI unique, title, normalized title, journal fields, type, allowed dates, volume/issue/pages/article number, official DOI URL, first-seen/verified/update timestamps.
- Phase 01 Crossref records require a valid DOI and non-empty title; invalid records enter safe task failure tracking and do not create a paper.
- `paper_source_records`: unique `(source_platform, source_record_id)`, paper FK, allowed selected raw metadata JSONB, source timestamps and retrieved time.
- `paper_authors`: unique `(paper_id, author_order)`; missing author array is valid.
- `paper_keywords`: Crossref subjects only; unique normalized value/type/source.
- `task_failures`: watch/source record ID, stable error code, retryable flag, attempt count and redacted message; never store payload, auth values or connection URLs.

## Crossref Adapter Contract

### Request Projection

Use only these Crossref selectable fields:

```text
DOI,title,author,container-title,ISSN,issn-type,issued,published,
published-online,published-print,volume,issue,page,article-number,type,
created,deposited,indexed,subject
```

Do not request `abstract`, `URL`, `link`, `resource`, `reference`, `license`, assertions or authentication-related data.

### Paging

- `/journals/{canonical_issn}/works` with update date bounds, rows and `cursor=*`.
- URL parameters are encoded by HTTPX; no cursor string concatenation.
- Continue with `next-cursor` only while the previous page returned exactly `rows` items.
- Cursor is never stored in PostgreSQL, Redis, logs, task arguments or reports.

### Rate and Failure Classes

- One global Crossref HTTP call in flight across all worker processes.
- Default pace is at most one request/second until response headers provide a stricter interval.
- HTTP timeouts are always explicit.
- 429: retry, honor valid `Retry-After` when present, otherwise exponential jitter; no checkpoint advance.
- 5xx/network timeout: retry with bounded exponential jitter; no checkpoint advance.
- 400/401: stable non-retryable configuration/request failure.
- 403: disable watch, record potential block without response body, require operator review.
- Malformed individual item: record safe item failure and continue; never retain full rejected payload.

## Security Posture

### Passwords and Enumeration

- Hash/verify work runs outside the async event loop.
- Missing-user login executes one dummy Argon2 verify.
- Registration new/existing responses have the same status and public message.
- Apply local common/context password blocklist without transmitting passwords externally.
- Rate keys use normalized email hash and client IP; raw email/password never enters Redis keys or logs.
- Initial limits: login 5 attempts/account/5 minutes and 20/IP/5 minutes; registration 5/IP/hour. Return safe 429 with retry duration.

### Sessions and CSRF

- Raw session/CSRF tokens use CSPRNG and never enter logs/database.
- Token comparisons use constant-time comparison.
- Pre-session Redis TTL is 10 minutes; authenticated idle expiry 30 minutes; absolute expiry 8 hours.
- Session last-seen writes are coalesced to at most once per 5 minutes.
- GET/HEAD/OPTIONS do not mutate product state; POST/PATCH/DELETE require CSRF unless explicitly documented as machine-only, and Phase 01 has no machine-only public mutations.
- Validate allowed Origin when present and reject cross-site Fetch Metadata on unsafe methods as defense in depth.

### Ownership and Output

- Repository queries include `user_id` ownership rather than fetching then checking in Python.
- Other-user and missing objects are indistinguishable externally.
- Official URL is generated from normalized DOI.
- `raw_metadata` remains internal and sanitizer-controlled.

## Failure and Recovery Semantics

### At-Least-Once Task Flow

```text
late-ACK task -> acquire watch advisory lock -> fix/reuse pending window
-> page requests under global Crossref limiter
-> sanitize -> per-page transaction upsert
-> final short page -> advance high-water
-> release lock -> ACK
```

- Crash before high-water: message redelivers or next dispatcher retries the same fixed window.
- Crash after some page commits: same window replays; upserts and unique constraints prevent growth.
- Lock contention: second task exits without HTTP request and records no failure.
- Hard/soft timeout: high-water remains unchanged.
- No claim of exactly-once processing is permitted.

### Rollback

- Downgrade `20260731_0002` removes only Phase 01 tables/columns and restores the Phase 00 schema.
- Never downgrade a shared/production database as a test.
- Auth/Crossref code must tolerate the migration only at matching application version; deployment ordering remains migration before API/worker startup.
- If live Crossref is blocked, disable only Crossref watches; authentication and Phase 00 health remain available.

## Implementation Checklist

### Stage 0 — Durable Decision and Preflight

- [x] Read Phase 00 completed plan/report, context, migration and error envelope patterns.
- [x] Verify Crossref cursor expiry, date filters, select behavior, rate headers, catalog shape and ISSN format from primary sources.
- [x] Select Approach A and lock the architecture decisions in this plan.
- [x] Create root `PHASE_01_APPROACH_A_DECISIONS.md` exactly matching the approved research/decision record before product code.
- [x] Obtain and locally validate a real `CROSSREF_CONTACT_EMAIL`; the value remains uncommitted and redacted from current service logs.
- [x] Create `reports/harness/phase-01/risk-gate.json` with auth, migration, API, external integration and trust-boundary risk classes.

### Stage 1 — Authentication and Authorization Gate

- [x] Add exact auth dependencies and configuration; validate production refuses insecure cookies.
- [x] Add reversible `20260731_0002` user-session columns and all Phase 01 schema without editing `0001`.
- [x] Implement email/password, pre-session, authenticated session, CSRF, rate-limit and ownership modules.
- [x] Implement auth routes and generated response schemas with generic enumeration-safe behavior.
- [x] Implement register/login/logout/protected UI and generated-client CSRF handling.
- [x] Add unit/integration/E2E tests for normalization, Argon2, dummy timing class, CSRF, rotation, expiry, revocation, rate limits and ownership.
- [x] Validate Auth Gate: automated ownership/cookie/session checks pass and user explicitly confirmed registration/login/logout behavior.

### Stage 2 — Journal, Subscription and Watch Gate

- [x] Implement journal/ISSN alias, subscription, watch, checkpoint and binding models/repositories.
- [x] Implement ISSN modulus-11 validation and Crossref catalog/journal lookup with timeout and contact identity.
- [x] Implement transactional alias resolution, canonical ISSN selection and unique condition-key watch upsert.
- [x] Implement subscription CRUD and UI; deletion disables only orphan watches and preserves checkpoint.
- [x] Add concurrency tests proving print/electronic ISSNs and simultaneous users converge to one journal/watch.
- [x] Validate Watch Gate: concurrency/SQL evidence passes and user explicitly confirmed live subscribe/pause/resume/delete behavior.

### Stage 3 — Crossref Ingestion Gate

- [x] Implement selected-field client, immediate sanitizer, normalized `RawPaper` and safe error taxonomy.
- [x] Implement DOI/title/date/author/subject normalization and PostgreSQL upserts with explicit update timestamps.
- [x] Implement fixed-window checkpoint, ephemeral cursor termination, per-watch advisory lock and global Crossref request limiter.
- [x] Register `source.dispatch_due` and late-ACK `source.poll`; task messages contain watch ID only.
- [x] Add fixtures/tests for boundary duplicates, replayed window, page/cursor behavior, missing author, partial dates, invalid title/DOI, 429 with/without Retry-After, 403, 5xx, timeout and malformed JSON.
- [x] Execute identical selected fixture twice and simulate restart before completion; prove counts stable and high-water advances only after complete recovery.
- [x] Validate automated Ingestion Gate, including forbidden-key scans of database/logs and ID-only task contract.

### Stage 4 — Product Surface Gate

- [x] Implement subscription feed, visible paper detail and DOI lookup with ownership-filtered queries.
- [x] Implement papers/feed UI with loading, empty, partial metadata, safe source evidence and DOI link.
- [x] Label output as “当前期刊记录” and `materialized=false`; do not call it matched recommendation/daily materialization.
- [x] Regenerate OpenAPI artifacts and update typed Web calls without handwritten duplicate DTOs.
- [x] Add unit/component/integration/E2E coverage for login, subscription bindings, empty/populated feed, source evidence, DOI target and cross-user denial.
- [x] Validate Product Gate: desktop/mobile artifacts exist and user explicitly confirmed feed/detail/DOI and responsive behavior.

### Stage 5 — Full Validation and Closeout

- [x] Run static, unit, integration, migration, contract, production build and Compose gates.
- [x] Run controlled live Crossref catalog/works/poll with real contact email, low-volume ISSN, replay-stable counts and no persisted forbidden fields.
- [x] Run Phase 00 representative regressions.
- [x] Produce Phase 01 report, screenshots and complete high-risk harness pack.
- [x] Obtain final reviewer approval and explicit user confirmation before `✅ VERIFIED`.
- [x] Keep plan active while live-contact and user-confirmation gates remain unresolved.

## Test Procedure

### Static and Unit

```bash
pnpm install --frozen-lockfile
pnpm lint
pnpm typecheck
pnpm test
pnpm api:test
pnpm openapi:check
pnpm build
```

Pass: all commands exit 0; auth/Crossref unit suites include success and failure branches; generated contract has no drift.

### Container Integration

```bash
pnpm compose:up
pnpm api:test:integration
pnpm test:e2e --grep @crossref
pnpm test:e2e --grep @foundation
pnpm compose:ps
```

Pass: all seven services remain healthy; Phase 01 and foundation browser paths pass through `127.0.0.1:8080`.

### Migration

Against isolated local `paper-daily-mvp` only:

```bash
docker compose --env-file .env -f infra/docker-compose.yml exec api alembic current
docker compose --env-file .env -f infra/docker-compose.yml exec api alembic downgrade 20260731_0001
docker compose --env-file .env -f infra/docker-compose.yml exec api alembic upgrade head
```

Pass: downgrade preserves Phase 00 `users`/`user_sessions`; re-upgrade restores all Phase 01 tables/columns and readiness 200.

### Data Verification

Required zero-row violations:

```sql
SELECT source_platform, watch_type, condition_key, count(*)
FROM source_watches GROUP BY 1,2,3 HAVING count(*) > 1;

SELECT issn, count(*) FROM journal_issns GROUP BY issn HAVING count(*) > 1;

SELECT doi, count(*) FROM papers
WHERE doi IS NOT NULL GROUP BY doi HAVING count(*) > 1;

SELECT source_platform, source_record_id, count(*)
FROM paper_source_records GROUP BY 1,2 HAVING count(*) > 1;

SELECT paper_id, author_order, count(*)
FROM paper_authors GROUP BY 1,2 HAVING count(*) > 1;
```

Additional assertions:

- Print/electronic aliases for one Crossref result reference one journal ID.
- Two users selecting either alias reference one watch ID.
- Replayed fixture does not increase paper/source/author/keyword counts.
- Failed window retains prior high-water and fixed pending end.
- Recovered window advances high-water exactly once and clears pending end.
- Revoked/expired sessions cannot authenticate.

### Compliance Verification

Scan JSONB, API responses, task arguments/results, fixture outputs and recent service logs for:

```text
abstract|full_text|body|pdf|figures|tables|cookie|authorization|token|resource|link
```

Pass: zero prohibited keys/values outside explicit security-test literals; no connection URLs, session/CSRF values, passwords or raw external payloads in logs. Confirm generated paper output contains only allowed bibliographic fields.

### Error and Adversarial Matrix

| Scenario | Expected result |
|---|---|
| Existing vs new email registration | Same public status/message class; no auto-login |
| Missing user vs wrong password | Same 401/message and Argon2 verification path class |
| Missing/invalid CSRF | 403; no state mutation |
| Pre-session reused after login | Rejected; authenticated session is new |
| Revoked/idle/absolute-expired session | 401 and cookie expiry |
| Other user's subscription/paper | 404 |
| Concurrent alias subscriptions | One journal/watch, two bindings |
| Two poll tasks same watch | One advisory-lock owner; one performs zero HTTP calls |
| 429 with Retry-After | Bounded retry at/after delay; unchanged high-water |
| 429 without Retry-After | Exponential jitter; unchanged high-water |
| 403 | Watch disabled; safe operator-facing failure |
| Worker crash after page commit | Window replay; no duplicate rows; eventual single high-water advance |
| Cursor expires/restart | Fresh cursor from fixed time window; no persisted cursor |
| Crossref adds unexpected/forbidden fields | Removed before `RawPaper`; not queued/logged/stored |

### Manual Test

1. Use local-only `.env` with real Crossref contact email; start stack from README.
2. Fetch pre-session CSRF, register two users, log each in, verify session rotation and generic duplicate registration response.
3. Subscribe user A with print ISSN and user B with electronic ISSN from the same catalog result.
4. Confirm SQL shows one journal, both aliases, one watch and two user bindings.
5. Trigger one controlled `source.poll`; wait for the current fixed window to complete.
6. Confirm both users see allowed paper metadata, source retrieval time and `https://doi.org/...`; neither can access the other's subscription object.
7. Repeat the poll and confirm counts do not grow unexpectedly.
8. Logout, reload protected page and confirm 401/login transition.
9. Inspect desktop/mobile UI and logs; user explicitly confirms the complete flow.

## Phase 00 Regression Check

- `GET /health/live` returns 200.
- `GET /health/ready` returns 200 with database/Redis ready.
- Alembic from empty database upgrades through `0001` and `0002`.
- `pnpm test:e2e --grep @foundation` passes.
- Celery `system.ping` returns expected result.
- Base Compose still publishes only Caddy on loopback 8080.

## Acceptance Criteria

- [x] Root Approach A decision record exists and matches this plan.
- [x] Password hashing, generic auth responses, pre-session rotation, revocation, CSRF, rate limiting and ownership tests pass.
- [x] Production config cannot emit an insecure session cookie; local exception is explicit and not overclaimed as HTTPS proof.
- [x] User live flow can create, update and delete a Crossref journal subscription through generated contracts.
- [x] Print/electronic aliases and concurrent users converge to one journal and one enabled watch in integration evidence.
- [x] No durable checkpoint contains a Crossref cursor; failure replays a fixed update window.
- [x] Live Crossref calls are globally single-flight, identified by real contact email and dynamically paced; live headers reported limit 10 per 1s.
- [x] DOI/source/author/subject upserts and task redelivery contracts are idempotent.
- [x] Forbidden fields never cross into `RawPaper`, Celery payload, database, API, UI or logs in automated evidence.
- [x] Page displays only allowed bibliographic metadata, source evidence and DOI official links.
- [x] 429/403/5xx/timeout/replay paths do not incorrectly advance high-water.
- [x] Phase 00 representative regressions pass.
- [x] Final reviewer approval and explicit user confirmation exist.

## Verification Evidence

Create:

```text
process/features/paper-daily-mvp/reports/phase-01-crossref_REPORT_31-07-26.md
process/features/paper-daily-mvp/reports/harness/phase-01/risk-gate.json
process/features/paper-daily-mvp/reports/harness/phase-01/context-snippets.json
process/features/paper-daily-mvp/reports/harness/phase-01/verification.json
process/features/paper-daily-mvp/reports/harness/phase-01/review-decision.json
process/features/paper-daily-mvp/reports/harness/phase-01/adversarial-validation.json
```

Report exact versions, migration revision, commands/exits, auth/session/CSRF evidence, SQL counts, Crossref response-header summary without contact value, task IDs/results, replay/fault injection, compliance scans, screenshots/traces, Phase 00 regressions and user confirmation.

## Blast Radius

- Auth Cookie/CSRF affects every later browser mutation.
- User/email/session schema is foundational identity state.
- Journal aliases and condition key define watch sharing for later OpenAlex integration.
- Paper/DOI/source evidence schema defines future multi-source merge behavior.
- Checkpoint/late-ACK semantics affect quotas, duplicate processing and data loss.
- OpenAPI changes affect Web compilation and all E2E flows.
- Compose env changes affect API, worker and beat startup; missing config must fail safely.

## Blocker Rules

Mark `🚧 BLOCKED` and stop if any occurs:

- No real Crossref contact email is available for live/manual acceptance.
- Production permits `SESSION_COOKIE_SECURE=false`.
- Auth/CSRF/ownership high-risk review has Critical/High unresolved findings.
- ISSN aliases or concurrent subscriptions can create duplicate journals/watches.
- A failure path advances high-water before a complete window.
- Forbidden data reaches `RawPaper`, queue, database, response, UI or logs.
- Migration cannot downgrade to the Phase 00 revision and re-upgrade cleanly.
- Phase 00 representative regression fails.
- Implementation requires full Crossref payload, persistent cursor, new microservice, OpenAlex or materialized feeds without returning to PLAN.

## What Green Proves

Green proves:

- Database-backed email/password auth, revocable sessions, CSRF and user ownership work locally.
- Production cookie configuration is structurally secure, but real production TLS is not yet proven.
- Crossref single-source journal discovery and at-least-once ingestion are compliant, replay-safe and idempotent.
- ISSN aliases share one global watch and users see allowed current journal records.

Green does not prove OpenAlex enrichment, domain matching, materialized daily feeds, arXiv, admin recovery, backups or production deployment.

## Resume and Execution Handoff

- Read this plan, umbrella, root `PHASE_01_APPROACH_A_DECISIONS.md`, Phase 01 report/harness, completed Phase 00 plan/report, `process/context/all-context.md` and `process/context/tests/all-tests.md`.
- Completed plan archive: `process/features/paper-daily-mvp/completed/completed_phase_01_crossref_vertical_slice_PLAN_31-07-26.md`.
- Product implementation plus automated, live Crossref and user gates are complete; do not repeat or widen the verified phase.
- A real monitored `CROSSREF_CONTACT_EMAIL` is configured locally; never commit, echo or copy it into durable artifacts.
- Controlled live catalog/works/poll and replay completed for ISSN `2475-9066`; 12 papers/12 source records remained stable and forbidden-field scans returned zero.
- User explicitly confirmed registration/login, subscription, feed/detail/DOI, pause/resume/delete and desktop/mobile behavior on 2026-07-31.
- Execution commit `e5cd105` is complete; UPDATE PROCESS archived this plan and refreshed durable context before Phase 02.

## Cursor Plan + RIPER-5 Guidance

Cursor Plan has no unchecked implementation or acceptance item. Phase 01 is closed; future work must not reopen it to substitute persistent cursor, full Crossref payload or throughput-first behavior.

**Historical Next Step**: Phase 02 RESEARCH/EXECUTE is now complete and archived at `process/features/paper-daily-mvp/completed/completed_phase_02_openalex_matching_feeds_PLAN_31-07-26.md`. Current work routes to Phase 03 RESEARCH through the umbrella plan.
