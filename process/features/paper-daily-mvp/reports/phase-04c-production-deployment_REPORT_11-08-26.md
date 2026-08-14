# Phase 04C Production Compose 与服务器就绪实施报告

**报告时间**：2026-08-12
**历史计划**：`process/features/paper-daily-mvp/completed/completed_phase_04c_production_deployment_backup_PLAN_11-08-26.md`
**执行提交**：`96decec feat(paper-daily): add production deployment boundary`
**当前结论**：`✅ VERIFIED` — 实现、隔离 staging、回归、安全证据、用户验收和 UPDATE PROCESS 归档全部完成。
**用户验收**：用户于 2026-08-12 明确确认 Phase 04C，并接受当前无 backup/restore/RPO/RTO 能力。
**验收边界**：仅在本机隔离 staging 验证；未连接 VPS，未修改 DNS，未申请公网证书。
**重要披露**：本阶段没有 backup、restore、retention、backup encryption、RPO 或 RTO 能力。服务器或生产卷丢失可能导致不可恢复的数据丢失。

## 1. 实现结果

### 1.1 独立 Production Compose

新增 `infra/docker-compose.prod.yml`，可单独调用，不继承开发 Compose。服务为：

- PostgreSQL、Redis；
- 一次性 `migrate`；
- API、Worker、`scheduler` profile 下的 Beat；
- Next.js Web；
- bundled Caddy reverse proxy。

只有 Caddy 发布 host ports。API 位于 `edge` 与 `data`，Worker/Beat/PostgreSQL/Redis/migrate 位于 `data`，Web 位于 `edge`。持久卷只有 PostgreSQL、Redis、Caddy data/config；没有 backup volume 或 backup directory。

`migrate` 是唯一 Alembic writer。API、Worker、Beat 只运行 production config validation 后启动进程，并通过 `service_completed_successfully` 等待 migration。

### 1.2 File-backed Secret 深模块

新增 `apps/api/app/core/secret_files.py`：

- production 固定读取 `/run/secrets/*`；
- 拒绝 missing、symlink/non-regular、empty、oversized、NUL 和错误路径；
- 错误只包含变量名，不输出内容；
- PostgreSQL URL 在内存中按 host/port/database/user/password 构造并正确转义；
- production 拒绝 `DATABASE_URL` 和直接 Secret 环境变量。

四个 Secret：PostgreSQL password、Crossref contact email、OpenAlex API key、audit IP hash key。Compose render、镜像、受控日志和 harness 的 count-only 扫描均为 0 个 Secret value/path/query marker。

### 1.3 Production fail-closed 配置

Production validation 现在拒绝：

- 不匹配的 deployment mode/domain/origin/trusted host；
- insecure Session Cookie；
- source base host 漂移；
- `REQUEST_BODY_MAX_BYTES != 65536`；
- `ARXIV_LIVE_ENABLED=true`；
- 直接 Secret 值或不在固定 `/run/secrets` 路径的 file 配置。

Production FastAPI docs 被禁用，OpenAPI artifact 保持不漂移。

### 1.4 Caddy、TLS、Request ID 与 headers

新增：

- `infra/caddy/Caddyfile.common`
- `infra/caddy/Caddyfile.staging`
- `infra/caddy/Caddyfile.server`

Staging 使用 `paper-daily.localhost` + Caddy internal TLS；server 模式要求明确域名与 TLS contact。server Caddyfile 只做离线配置验证，没有发起证书申请。

Caddy 覆盖客户端 `X-Request-ID`，生成 UUID，向 API/Web 传播并返回。验证了安全 headers、兼容当前 Next.js inline scripts 的 baseline CSP、HTTP→HTTPS redirect、public `/metrics` 404、internal `/metrics` 200、production docs 404。代表性浏览器流程 CSP/page error 为 0。

### 1.5 双层 64 KiB request-body 边界

Caddy 和纯 ASGI streaming middleware 均执行精确 `65536` 字节限制：

- 65536 字节到达 application consumer；具体 register schema 返回正常 422；
- 65537 字节：413；
- chunked 65537：413；
- invalid Content-Length：400；
- 400/413 使用 safe JSON envelope 和 request ID；
- oversized register/login/admin/correction/subscription/watch 请求对 UserSession、AuditLog、AdminCommand、CorrectionRequest、Subscription、Watch 均零 mutation。

### 1.6 容器 hardening

API/Web/Worker/Beat/migrate 使用 UID/GID `10001:10001`；应用服务 drop all capabilities、`no-new-privileges`、read-only rootfs、bounded tmpfs、CPU/memory/PID 和 restart contract。

PostgreSQL、Redis、Caddy 仍由上游 image entrypoint 使用 image-default user，并只增加启动/低端口所需的最小 capability。全部服务均有 read-only、resource/PID 与 restart 合同。配置和 runtime inspect 证据见 `reports/harness/phase-04c/compose-summary.json`。

### 1.7 Runbooks 与自动化

新增：

- `scripts/production-preflight.sh`
- `scripts/smoke-production.sh`
- `docs/deployment.md`
- `docs/migrations.md`
- `docs/secrets.md`
- `docs/operations.md`
- root scripts `production:config:check` 与 `production:smoke`

Runbook 明确了 fresh server prerequisites、Secret ownership、migration、scheduler profile、status/log count-only 检查、stop conditions，以及“无 backup/restore 保证”。

## 2. 隔离 Staging 验证

固定验收身份：

```text
project=paper_daily_phase04c_acceptance
database=paper_daily_phase04c_staging
http=127.0.0.1:18085
https=127.0.0.1:18443
```

结果：

| 门禁 | 结果 |
|---|---|
| Production preflight | PASS；8 services、1 published service、4 file Secrets、Caddy valid |
| Production build/start | PASS；Postgres/Redis/API/Web/Worker healthy，Caddy running |
| Dedicated migration | PASS；head `20260801_0007`；重复执行幂等 |
| Scheduler isolation | PASS；Beat omitted；enabled Watches 0；active arXiv Watches 0 |
| Source transport | PASS；受控窗口 `source.poll` execution 0；`ARXIV_LIVE_ENABLED=false` |
| Trusted TLS | PASS；CA root 通过 `curl --cacert` + `--resolve` 验证 |
| Proxy contract | PASS；redirect、headers、CSP、request ID、metrics/docs exposure |
| Body boundary | PASS；65536/65537/chunked/invalid-length 和零 mutation |
| Browser | PASS；10 个 Phase 00/01/04B/04C 代表性 Chromium 流程；Phase 04C 3/3 |
| Data restart | PASS；PostgreSQL/Redis restart 后 counts 保持，服务恢复 healthy |
| Cleanup | PASS；project、4 volumes、ports、Secret/evidence temp dirs、ignored env 全部消失 |

浏览器证据：

- `reports/harness/phase-04c/production-home-desktop.png`
- `reports/harness/phase-04c/production-subscriptions-desktop.png`
- `reports/harness/phase-04c/production-privacy-mobile.png`

验收站点已按计划精确销毁，因此当前没有可继续访问的 staging URL。需要复验时使用 `docs/deployment.md` 中的固定 staging 命令重新创建。

## 3. Regression 与 Security Evidence

| 门禁 | 结果 |
|---|---|
| `pnpm typecheck` | PASS；TypeScript + Mypy 136 source files |
| `pnpm lint` | PASS；ESLint + Ruff + format |
| Web unit | PASS；17 |
| API non-integration | PASS；82；31 integration deselected |
| Phase 04A–04C focused integration | PASS；15；仅 `paper_daily_test` + Redis `/3`–`/5` |
| OpenAPI drift | PASS |
| Next production build | PASS；16 routes |
| Compliance scan | PASS；failure count 0 |
| Python dependency audit | PASS；0 vulnerabilities |
| Node audit | 0 Critical；5 High transitive advisories仍由 Phase 04D zero-High gate 处理 |
| Reachable deployment security findings | Critical 0 / High 0 |

Harness：

- `risk-gate.json`
- `context-snippets.json`
- `security-audit.json`
- `adversarial-validation.json`
- `verification.json`
- `review-decision.json`
- `compose-summary.json`

## 4. 开发 Runtime 非干扰证明

既有 `paper-daily-mvp` 全程未停止。最终 container IDs 与进入验收前一致；开发卷创建时间仍为 `2026-07-31T17:28:02+08:00`；端口仍为 8000/8080；DB 仍为 `paper_daily`，migration head 为 `20260801_0007`。

最终 count-only snapshot：

```text
Users 7
Papers 614
PaperSourceRecords 640
SourceWatches 8; enabled 2; active arXiv 0; manual pauses 0
Open SourceRunFailures 0; active RecoveryRequests 0
DailyFeeds 7; FeedItems 140
AuditLogs 13
ARXIV_LIVE_ENABLED=false
```

相对 04B 归档历史 snapshot，正常开发 scheduler 已产生 +1 Paper、+1 SourceRecord、+1 DailyFeed、+20 FeedItems；这些数值在 Phase 04C 入场 snapshot 时已经存在，Phase 04C 隔离 staging 没有使用或修改开发 database/volumes。

## 5. 执行偏差与修正

1. 首次 smoke 的 log matcher 把 Celery registered-task 列表中的 `source.poll` 名称误判为执行；实现没有 source request。matcher 已改为只匹配 received/succeeded/failed/retry 形态，受控窗口结果为 0。
2. Data-service restart 验证后，一次手工 `uv run alembic` 在 read-only rootfs 下暴露 `/nonexistent/.cache/uv` 依赖；production migrate command 已改为绝对 `.venv/bin/alembic`，随后重复 migration 与 readiness 均通过。
3. Playwright APIRequestContext 不能直接消费 Caddy internal root；浏览器验收使用 leaf SPKI pin + host resolution，并开启 Playwright 的 TLS-error compatibility，同时独立以 `curl --cacert` 完成 CA trust proof。
4. 第一次尝试下载独立 Playwright container 超时，未创建容器、未影响 runtime；改用本地主机既有 Chromium 完成验收。

## 6. 用户验收

用户于 2026-08-12 明确确认：

1. Phase 04C 已达到“独立 Production Compose + 本机服务器就绪 staging 验证”的目标；
2. 接受当前**没有 backup/restore/RPO/RTO 能力**，生产数据在服务器或卷丢失时可能不可恢复。

Phase 04C 标记为 `✅ VERIFIED`，执行提交为 `96decec`，历史计划已通过 UPDATE PROCESS 归档。其后 Phase 04D 已完成并归档至 `process/features/paper-daily-mvp/completed/completed_phase_04d_launch_validation_PLAN_11-08-26.md`；当前 scoped Program 已关闭。
