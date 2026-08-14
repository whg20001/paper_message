# Phase 04A 来源弹性、恢复与可观测性实施与验证报告

**报告时间**：2026-08-11 16:35 +08:00
**计划**：`process/features/paper-daily-mvp/completed/completed_phase_04a_resilience_observability_PLAN_11-08-26.md`
**当前结论**：`✅ VERIFIED` — 实现、自动化、隔离故障注入、运行时技术检查、Phase 00–03 代表性回归和用户明确验收全部通过。
**用户验收**：用户于 2026-08-11 明确回复“确认Phase 04A验收”。
**执行提交**：`ed95a33 feat(paper-daily): add source resilience and observability`；尚未推送。
**外部来源请求**：04A 故障与验收验证新增 `0` 次；所有故障均使用 MockTransport、`paper_daily_test`、Redis `/3`–`/5` 或隔离 Compose。验收完成后按已声明的 closeout 步骤恢复 Beat，既有到期 Crossref/OpenAlex Watch 各完成 1 个正常页面、processed `0 / 0`；没有 arXiv 请求，`ARXIV_LIVE_ENABLED=false`。

## 1. 实现结果

### 1.1 Schema 与有界配置

新增 migration `20260801_0006_source_resilience.py`：

- `source_watches.paused_at`；
- `source_watches.resume_at`；
- `source_watches.pause_reason_code`；
- `source_checkpoints.last_recovered_at`；
- pause/resume/reason check constraints；
- `ix_source_watches_due_state` due/circuit index。

配置新增且由 Pydantic 限定上下界：

- `SOURCE_CIRCUIT_ERROR_THRESHOLD=5`；
- `SOURCE_CIRCUIT_COOLDOWN_SECONDS=900`；
- `SOURCE_GLOBAL_FAILURE_WINDOW_SECONDS=60`；
- `SOURCE_GLOBAL_FAILURE_THRESHOLD=10`；
- `SOURCE_STALE_RECOVERY_SECONDS=600`；
- `METRICS_ENABLED=true`。

Migration 在 `paper_daily_test` 完成 `0005 -> 0006 -> 0005 -> 0006`，`alembic check` 返回 `No new upgrade operations detected`。运行时 head 为 `20260801_0006`。

### 1.2 双层 circuit 与安全恢复

- `enabled` 继续表达用户/订阅意图；自动暂停只写入独立 pause 字段。
- retryable error 统一经过 `record_watch_error()`；连续错误达到阈值后保持 `enabled=true`，进入有界 cooldown。
- Redis per-source keys 只含固定 source label：`source-policy:failures:{source}` 与 `source-policy:circuit:{source}`，使用 failure-window/cooldown TTL。
- source circuit 在 Adapter 调用前检查；打开时只暂停对应 Watch，不进入 transport。
- Crossref、OpenAlex、arXiv 原有 Adapter limiter、`Retry-After`、quota、single-flight 和 arXiv pacing 均未替换。
- due claim 增加 600 秒有界 lease，长于 Celery 330 秒 hard limit，避免正常任务尚未结束时被每分钟重复派发。
- `source.recover_stale` 每 300 秒运行；只释放到期 pause、修复 stale `next_run_at` 和记录 `last_recovered_at`，不修改 high-water、pending window 或业务数据。
- 成功 poll 清除 Watch pause 与 failure burst counter；一个 source 的 Redis circuit 不影响其他 source。

隔离故障测试以阈值 2 注入 Crossref timeout：前两次进入 transport，第二次打开 Watch/global circuit；第三次返回 `inactive`，transport call 总数保持 2。checkpoint high-water 未前进，pending window 未清除，Watch 仍 `enabled=true`。并发 10 次 Crossref failure update 打开 Crossref circuit，同时 OpenAlex circuit 保持关闭。

### 1.3 Correlation 与日志边界

- JSON formatter 增加 `task_id` 与 `correlation_id`，保留 `request_id` 和既有 redaction。
- HTTP request ID 只有通过 ASCII、长度和字符 allowlist 才被接受，否则生成 UUID。
- Celery task signals 只接受同一 opaque-ID allowlist；不安全 header 回退到 task ID。
- API、source、subscription、feed、paper/relation task dispatch 统一传播安全 correlation header，不把 metadata、查询或外部标识写入 payload/header。
- Docker API entrypoints 增加 `--no-access-log`，避免 Uvicorn 原始 URL、query string 和 path ID 绕过结构化日志边界。
- 运行时发送带 `PHASE04A-LOG-SENTINEL` query 的安全探针后，API logs 命中数为 0。

### 1.4 内部 Prometheus metrics

API 容器内 `GET /metrics` 返回 Prometheus text，base Caddy host `/metrics` 保持 404。实现精确指标：

- `paper_daily_http_requests_total{method,route,status_class}`；
- `paper_daily_source_poll_total{source,outcome}`；
- `paper_daily_source_retry_total{source,error_class}`；
- `paper_daily_source_circuit_open{source}`；
- `paper_daily_source_watch_state{source,state}`；
- `paper_daily_task_failure_open_total{source}`；
- `paper_daily_metrics_dependency_up{dependency}`。

HTTP route 使用 FastAPI route template，不使用 raw path。Counter 存在 Redis 固定 hashes；Watch/circuit/failure gauges 从数据库聚合。Redis/DB 读取均有短 timeout；部分依赖不可用时 endpoint 仍返回 bounded dependency state，不输出 exception、DSN 或 URL。

运行时结果：

- internal API `/metrics`：200，`text/plain; version=0.0.4; charset=utf-8`，`Cache-Control: no-store`；
- host `http://127.0.0.1:8080/metrics`：404；
- query sentinel 在 metrics 中命中 0；
- Redis DB `/2` 扫描 2 keys、3 metric fields，forbidden findings 0。

## 2. 验证结果

| 门禁 | 结果 |
|---|---|
| `pnpm lint` | PASS；Web ESLint + Ruff/format，115 Python files formatted |
| `pnpm typecheck` | PASS；Web/client TypeScript + Mypy 108 source files |
| `pnpm api:test` | PASS；68 unit/contract |
| `pnpm api:test:integration` | PASS；20，`paper_daily_test` + Redis `/3`–`/5` |
| Phase 04A focused integration | PASS；4 |
| OpenAPI drift | PASS |
| Migration round-trip | PASS；`0006 -> 0005 -> 0006` |
| Alembic autogenerate check | PASS；no new operations |
| `@foundation` Playwright | PASS；1/1 |
| `@crossref` Playwright | PASS；1/1 |
| `@feeds` Playwright | PASS；2/2 |
| `@arxiv` Playwright | PASS；9/9 |
| Isolated Web production build | PASS；10 routes |
| Runtime migration/readiness | PASS；head 0006；API/Web/Worker healthy；Beat registration verified |
| Internal/public metrics | PASS；200 / 404 |
| Recovery task registration | PASS；`source.recover_stale` in Worker and 300s Beat schedule |
| Runtime recovery dry result | PASS；验收前直接检查 `resumed=0`, `rescheduled=0` |
| Post-acceptance Beat resume | PASS；7 services；scheduled recovery `resumed=0`, `rescheduled=1`；下一分钟 due dispatch 0 |
| Post-acceptance normal source polls | PASS；Crossref/OpenAlex 各 1 page，processed `0 / 0`，无错误/暂停/数据计数漂移 |

Playwright 在独立 `paper-daily-phase04a-e2e` project、独立 PostgreSQL/Redis volumes 和 host port `18080` 中运行；完成后执行 `down -v`。该 project 的 enabled source Watches 为 0，Worker logs 没有收到 `source.poll`，因此没有外部来源请求。

## 3. 故障、重投递与隔离证据

现有 Adapter fixture 加上 04A orchestration tests 覆盖：

- Crossref：429 + `Retry-After`、503、timeout、malformed response；
- OpenAlex：retryable server failure、429 plan terminal、quota reset bounds；
- arXiv：429、500、503 + `Retry-After`、timeout、malformed XML、token expiry、size cap；
- source-task repeated retryable fault：per-Watch/global circuit opening and no third transport call；
- concurrent per-source failure updates：Crossref open，OpenAlex unaffected；
- Celery：`acks_late=True`、`reject_on_worker_lost=True`，claim lease exceeds task hard limit；
- Phase 01–03 integration：Crossref/OpenAlex/arXiv replay and concurrent ingestion remain idempotent，no duplicate Paper。

没有在当前 runtime 注入 429/503/timeout、kill worker 或修改 Paper/checkpoint payload。Runtime 只进行了受控 image refresh 与 migration；故障注入全部在隔离依赖中完成。

## 4. 数据与合规验证

运行时前后核心 count 保持：

```text
Users 7
Papers 613
Subscriptions 1
PaperSourceRecords 639
PaperVersions 0
PaperRelations 0
SourceWatches 8
SubscriptionMatches 371
DailyFeeds 6
FeedItems 120
```

Watch state：

```text
arxiv disabled/unpaused 5
crossref enabled/unpaused 1
openalex disabled/unpaused 1
openalex enabled/unpaused 1
active arXiv Watches 0
paused Watches 0
```

安全检查：

- 639 个 `paper_source_records.raw_metadata` 递归 forbidden-key scan：0；
- runtime API/Worker/Beat recent logs：traceback/exception/error/query sentinel 0；
- Redis `/2` forbidden query/URL/secret/forbidden-metadata scan：0；
- metrics 没有 Watch/Paper/User/DOI/arXiv ID labels；
- migration/recovery 没有改变 high-water、pending window、Paper、Revision、Match 或 Feed counts；
- `.agents/` 与 `skills-lock.json` 仍未跟踪，未纳入实现。

04A 没有新增 dependency。Phase 04 Stage 0 已记录的 Node dev-tree 5 个 high advisories 仍属于 04D launch gate；本阶段没有扩大该风险，也没有伪装为已解决。

## 5. 计划偏差与加固

没有进入 04B–04D。两项实现加固仍在 04A 范围内：

1. due claim lease 使用现有 `SOURCE_STALE_RECOVERY_SECONDS`，确保大于 Celery hard limit，降低 redelivery storm；
2. 关闭容器 Uvicorn raw access log，避免 URL/query/path IDs 绕过 opaque correlation 与 redaction。

没有接入 Sentry、admin API、TLS、body cap、backup 或 prod Compose。

## 6. 用户验收与最终运行状态

用户于 2026-08-11 明确确认 Phase 04A 验收。按照验收前已声明的 closeout 步骤恢复 Beat 后：

- 7 个 Compose services 运行，API/Web/Worker healthy；
- `source.dispatch_due`、`source.recover_stale` 和 `feed.materialize_due` 正常派发；
- scheduled recovery 返回 `resumed=0`, `rescheduled=1`，与并发 due claim 安全收敛；下一分钟 due dispatch 为 0，没有形成重复调用风暴；
- 既有到期 Crossref/OpenAlex Watch 各完成一页正常 poll，processed `0 / 0`、failed `0 / 0`；
- source metrics 记录 Crossref/OpenAlex `completed=1`，retry/circuit 保持 0；
- 运行时核心 counts 仍为 `7 / 613 / 1 / 639 / 0 / 0 / 8 / 371 / 6 / 120`；
- paused Watches `0`，active arXiv Watches `0`，migration head `20260801_0006`；
- internal metrics 200，base Caddy metrics 404。

Phase 04A 现已 `✅ VERIFIED` 并归档。下一有效状态是进入 `process/features/paper-daily-mvp/completed/completed_phase_04b_admin_audit_compliance_PLAN_11-08-26.md` 的 RESEARCH；必须重新核对 04A pause/circuit/metrics 合同并获得新的 EXECUTE 批准。
