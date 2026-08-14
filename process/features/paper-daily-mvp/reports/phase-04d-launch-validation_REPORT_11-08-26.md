# Phase 04D 供应链加固、上线验证与故障演练报告

**报告时间**：2026-08-13—2026-08-14
**执行计划**：`process/features/paper-daily-mvp/completed/completed_phase_04d_launch_validation_PLAN_11-08-26.md`
**执行基线**：`903b8ddc251e1f8afbf92c397b4c7723fbf5b2ea`，`main` 领先 `origin/main` 8 commits
**当前结论**：`✅ VERIFIED — USER APPROVED; ACCEPTANCE CLEANUP COMPLETE; REVISED RUNTIME OPTION A PASS; ARCHIVED BY UPDATE PROCESS`
**用户决定**：用户于 2026-08-14 明确 `APPROVE` 单服务器就绪，并接受无 backup/restore/retention/encryption/disaster-recovery/RPO/RTO 边界。
**重要边界**：UPDATE PROCESS 已将 Phase 04D/Phase 04/Program 标记 `✅ VERIFIED` 并归档计划；本报告仍不授权 commit/push。原 feed-only Runtime Option A 正确阻塞后，批准的 PLAN 修订通过不可变 `B0`、历史因果闭包和 `O0 → O1` 只读观察完成最终门禁。
**数据保护披露**：当前没有 backup、restore、retention、encryption、disaster recovery、RPO 或 RTO 能力。服务器或卷丢失可能造成永久数据丢失。

## 1. 实现结果

### 1.1 供应链与最小运行镜像

- Node full tree：Critical 0 / High 0。
- Node production tree：Critical 0 / High 0。
- Python lock：0 known vulnerabilities。
- API、Web、PostgreSQL、Redis、Caddy：每个镜像 Critical 0 / High 0。
- 固定 Trivy `0.69.3` scanner digest：`sha256:7228e304ae0f610a1fad937baa463598cadac0c2ac4027cc68f3a8b997115689`。
- 固定 vulnerability DB digest：`sha256:8a40991c4950c8bd75b7c01514d58d5bf00fc7af526432800d7e745aa0fa1c4c`；schema 2；扫描时 freshness 有效。
- 没有使用 `.trivyignore`、VEX、ignore-unfixed、severity downgrade 或风险接受。

运行时保留：Python 3.12.13、Node 24.18.1、PostgreSQL 16.14、Redis 7.4、Caddy 2.11.4。

API 镜像使用固定 Python Alpine digest；Web final stage 删除 npm/npx/Corepack/pnpm/Yarn；PostgreSQL 16 使用 flattened scratch runtime，以 `su-exec` 替代 gosu 并通过 fresh init、file Secret、restart persistence 和 `pg_isready`；所有应用进程保持非 root 合同。

### 1.2 Caddy wrapper-module build

`infra/caddy/Dockerfile` 现在使用批准的 unchanged-entrypoint wrapper module：

```text
wrapper main module: paper-daily.local/caddy-build
Caddy dependency: github.com/caddyserver/caddy/v2 v2.11.4
Go: 1.26.5
x/net: v0.56.0
x/text: v0.39.0
gRPC: v1.82.1
source commit: e2eee6a7fce366321294c9c2a79f3146891dcbdf
```

验证结果：

- archive、`cmd/caddy/main.go`、`modules/standard/imports.go` 和 module checksum 全部固定并验证；
- 无 mutable clone、xcaddy、plugin、本地 replace、workspace、vendor 或 `GOPROXY=direct`；
- `caddy list-modules --packages` 与官方 package-attributed baseline 逐字相等；134 行、132 standard modules、无 non-standard/unknown；
- inventory SHA-256：`a1c284daaf8de92b91c54b8fbe2f7fc4c2ce5ed810d1405b28cc6bf27a5db722`；
- Caddy binary SHA-256：`b1ad73fba628d715fddfe5e5f224e54e0e56c5480452fe19b4e2e9747ce4012a`；
- staging/server Caddyfile 均通过 validation；scratch final image 无 shell。

一次 `--no-cache` rebuild 因 `proxy.golang.org` transitive module connection reset 停止；同一 immutable input 的 bounded cache-assisted rebuild 重跑 checksum/build-info/inventory assertions 后通过。这不是 dependency/version/inventory drift。

### 1.3 Durable release commands

根命令现包括：

```text
pnpm test:a11y
pnpm security:scan
pnpm compliance:scan
pnpm production:config:check
pnpm production:smoke
pnpm production:failure-injection
```

脚本合同：

- `production-preflight.sh` 检查 exact Phase 04D identity、镜像、Caddy build/module、scheduler registration、Secret metadata、scanner lock 和 server/staging visibility timeout；
- `security-scan.sh` 使用 digest-keyed cache、hash/schema/freshness validation，区分 finding 与 scanner failure；
- `compliance-scan.sh` 支持 current/acceptance 两个明确模式，输出 count-only；
- `smoke-production.sh` 只使用预扫描镜像、无 Beat、随机生成 disposable fixture identities、重复 migration、HTTPS/body/browser/a11y 验证；
- `failure-injection.sh` 只接受 canonical acceptance project/database/ports，验证 Compose labels，并拒绝 `paper-daily-mvp`、`paper_daily`、`paper_daily_test` 和 `default`。

## 2. Fresh isolated acceptance

固定 identity：

```text
project=paper_daily_phase04d_acceptance
database=paper_daily_phase04d_staging
http=127.0.0.1:18086
https=127.0.0.1:18444
Beat=omitted
ARXIV_LIVE_ENABLED=false
```

Stage 1 全绿前 acceptance 不存在；Stage 1 通过后才创建 fresh volumes/project。

最终 smoke：

| Gate | Result |
|---|---|
| Production preflight | PASS；8 service definitions；only Caddy published；scheduler profile registered |
| Long-running services | PASS；PostgreSQL、Redis、API、Worker、Web、Caddy 共 6 |
| Beat | PASS；0 running |
| Migration | PASS；重复执行，head `20260801_0007` |
| Enabled Watches | PASS；0 |
| Active arXiv Watches | PASS；0 |
| Source execution-shaped logs | PASS；0 |
| HTTP redirect | PASS；301 |
| Public/internal metrics | PASS；404 / 200 |
| Production docs | PASS；404 |
| Body 65536 / 65537 | PASS；application 422 / proxy 413；User count 不变 |
| Request ID | PASS；客户端值被 UUID 覆盖 |
| Browser/a11y smoke | PASS；9/9 |

Caddy 在 proxy seam 删除 incoming Referer；production Uvicorn 使用 warning logger，避免保留本地 startup URL。Disposable contact/user/admin identity 和 key 每次运行随机生成，未硬编码真实或固定 credential value。

## 3. Accessibility、keyboard 与完整浏览器回归

新增 `@axe-core/playwright 4.13.0` 和 Phase 04D production-aware suite。

结果：

- Full Chromium：31/31 passed。
- Dedicated `@a11y`：5/5 passed。
- Production smoke `@phase04d|@a11y`：9/9 passed。
- serious violations：0。
- critical violations：0。
- keyboard traps：0。
- global skip link target/focus：pass。
- desktop 与 390px horizontal overflow：0 failures。

窄修复：login/register/subscription-feed 的 `#main-content`；subscription row entrance animation 移除 opacity fade，避免动画采样期间对比度下降；Axe 等待 finite animations 结束。

保留的 Phase 04D 视觉证据：

- `production-home-desktop.png`
- `production-feed-desktop.png`
- `production-admin-desktop.png`
- `production-privacy-mobile.png`

人工视觉检查确认仅包含 fixture public metadata，无 email/password/cookie/token/Secret path/value。Full browser suite 改写的 Phase 02/03 历史截图已从 HEAD 恢复。

## 4. Fixture-only source fault matrix

`apps/api/tests/integration/test_phase04d_integration.py` 覆盖：

```text
Crossref: 429 / 503 / timeout
OpenAlex: 429 / 503 / timeout
arXiv: 429 / 503 / timeout
```

全部 9/9 passed，只使用 `paper_daily_test`、Redis `/3` 和 `httpx.MockTransport` 的 `.invalid` host。没有真实来源请求。

验证：

- affected Watch 保持 enabled；
- consecutive error 与 safe error code 正确；
- unaffected sources state 不变；
- high-water 不前进；
- pending window/date 仅 affected source 建立；
- exact source poll/retry metric classes 正确。

窄 observability 修复：`timed out` 映射 timeout、`unavailable` 映射 network、arXiv 429 与 503 使用可区分的安全 message；不改变 retry/checkpoint/API/transport contract。

## 5. Worker loss、Redis/PostgreSQL 与 migration rehearsal

使用现有 `subscription.match`、固定 task ID `phase04d-worker-redelivery-0001` 和与应用一致的 PostgreSQL transaction advisory key。

实际结果：

```text
first receive observed: yes
acceptance worker SIGKILL exit: 137
same task ID receives: 2
final task state: SUCCESS
duplicate Match/Feed rows: 0
Redis readiness: 503 -> 200
PostgreSQL readiness: 503 -> 200
migration replay: 20260801_0007
strict failure pre/post counts equal: yes
checkpoint snapshot equal: yes
Redis unacked messages: 0
```

容器级 SIGKILL 不触发 Celery child-process reject，而是依赖 Redis visibility timeout。为保持演练 bounded：

- canonical acceptance 固定 `CELERY_VISIBILITY_TIMEOUT_SECONDS=10`；
- server mode preflight/config 强制 3600；
- harness 观察 exit 137 后显式启动 exact labeled acceptance worker；
- Redis 在 10 秒后 redeliver 同一个 task ID；
- 没有新增测试专用生产 task/endpoint。

## 6. Full repository matrix

| Gate | Result |
|---|---|
| Frozen install | PASS |
| Lint / format | PASS |
| Typecheck | PASS；Mypy 138 source files |
| Web unit | PASS；17 |
| API unit/contract | PASS；90 |
| Guarded API integration | PASS；40 |
| OpenAPI drift | PASS |
| Next production build | PASS；16 routes |
| Full Chromium | PASS；31 |
| Dedicated a11y | PASS；5 |
| Security scan | PASS；all Critical/High zero |
| Acceptance compliance after full E2E | PASS；failure count 0 |
| Current runtime compliance | PASS；failure count 0 |

## 7. Runtime Option A：原 feed-only blocker 已由批准的因果闭包协议解决

Stage 5 仅执行只读 runtime inspection、PostgreSQL repeatable-read snapshot、Celery/Redis metadata observation 和报告更新；没有发送 task、HTTP request、signal、migration 或 current-runtime cleanup。

### 7.1 不可变 `B0` 与 strict identity

`B0` 保持原 pre-approval 值，没有 rebaseline：

```text
migration=20260801_0007
users=7
subscriptions=1
papers=614
paper_source_records=640
paper_versions=0
paper_relations=0
subscription_matches=370
daily_feeds=8
feed_items=160
source_watches=8; enabled=2
source_checkpoints=8
audit_logs=13
corrections/open failures/active recoveries/admin commands/manual pauses/active arXiv=0
```

保留的 `expected-current-runtime-ids.tsv` 与 `O0` 逐项比较：七个 service 的 container ID 和 image ID 全部相等。Network、两个 volume 的 identity/creation/labels、DB `paper_daily`/`paper_daily_test`、Redis broker/result/application `/0`/`/1`/`/2` 和 published ports 8000/8080 保持。Acceptance containers/volumes/networks/18086/18444/temp paths 仍全部为 0。

### 7.2 `H = B0 → O0` 历史因果闭包

`O0` 捕获于 `2026-08-14T04:38:47.219873Z`。历史 count delta 保持显式：

```text
papers: +1
paper_source_records: +1
daily_feeds: +1
feed_items: +20
paper_versions / paper_relations / subscription_matches: 0
source_watches / source_checkpoints / audit/admin/correction state: 0
```

Exact scheduler root `source.dispatch_due[e26d3713-8954-4d42-bba4-13e0b6323133]` dispatch 2 个 child：

- Crossref Watch 2：`source.poll[545a7e54-5dfe-453c-a0de-d337bb066721]`，4 receives、3 retries、最终 `processed=2, failed=0`；
- OpenAlex Watch 3：`source.poll[d8dd7e91-891c-4af1-9cec-d9eb175a30ea]`，5 receives、4 retries、最终 `processed=0, failed=0`。

Celery result backend 保留 exact `parent_id` 和 root `children` arrays。Crossref task 的五个 children 全部 SUCCESS：Paper 633/636 各自的 `paper.match`、`paper.relate`，以及 Subscription `8bd3d597-9b9a-4ee0-aa7a-afb497107ea5` 的 `subscription.match`。OpenAlex 的一个 `subscription.match` child 也 SUCCESS。

数据库安全 row evidence 与 task/checkpoint window 一致：

- existing Paper 633 与 source row 1151 在 `03:48:36Z` 更新；
- new Paper 636 与 source row 1154 在 `03:48:36Z` 创建；
- Crossref Watch 2 `last_success_at=03:48:36.542379Z`；
- OpenAlex Watch 3 `last_success_at=03:48:44.139284Z`；
- Feed 243 在 `03:48:49.153053Z` 收敛为 20 items。

因此 `processed=2` 精确覆盖一个 existing update 和一个 new row；两个 correlated subscription refresh 解释 DailyFeeds `8→9`、FeedItems `160→180`，并保持 Match count 370、relation count 0 和 duplicate violations 0。没有删除或修改 checkpoint 来制造相等。

### 7.3 `O0 → O1` observation closure

Accepted `O1`：`2026-08-14T04:41:34.756143Z`；window `167.536` 秒。

- 33 个 public tables 的 count 和 canonical row-set SHA-256 全部相等；changed tables `[]`。
- Window 内三个 `source.dispatch_due` roots 全部 SUCCESS、`dispatched=0`。
- O0、O1 和 closing re-check 的 active/reserved/scheduled/queued/unacked 均为 0。
- O1 后第一个 scheduler root 在 `04:42:23.527909Z`，严格晚于 accepted boundary，属于窗口外。
- Migration、enabled Watch IDs、strict control-plane hashes、zero states 和全部 duplicate/domain checks 保持通过。
- `unclassified_mutations=[]`；`open_tasks_at_close=[]`。

Revised Runtime Option A 因此 PASS：原 `B0` 未被覆盖，全部历史 count delta 已通过 exact task graph/checkpoint/row timestamps 关闭，live observation 内无任何 DB 或 identity drift。

## 8. Compliance and retained evidence

Current 与 acceptance 均为：

```text
audit unsafe/unknown/IP-hash failures=0
duplicate admin/recovery/manual-pause/schema failures=0
metrics/privacy/sources/admin exposure failures=0
Redis sensitive marker hits=0
runtime log prohibited marker hits=0
runtime exact Secret hits=0
acceptance evidence prohibited/exact Secret hits=0
source exact Secret/pattern hits=0
dependency scanner execution failures=0
Critical/High/vulnerable dependencies=0
compliance failures=0
```

仅 Celery 固定 `_kombu.binding.celery.pidbox` control binding 的 routing identity 从 email-shape scan 中按 exact key 排除；其他 Redis key/value 仍全部扫描。Current-mode 仅对 exact local Uvicorn wildcard-bind startup banner 做结构化替换；任何其他 URL/email/credential marker 仍失败。这两项不是 Secret waiver。

Required harness 已写入 `reports/harness/phase-04d/`：risk gate、context、verification、review、adversarial、security、dependency/image、failure、runtime 和 accessibility summaries。

## 9. Narrow fixes and deviations

1. Smoke Secret host/container ownership/traversal：改为 runtime files UID 10001、host group readability；seed one-shot 使用 invoking non-root UID/GID；directory 仍 0700。
2. SQLAlchemy seed count formatter：`Row` 转 tuple，仅 evidence formatting。
3. Accessibility animation contrast：移除 decorative opacity；无业务行为变更。
4. Worker restart semantics：Docker manual SIGKILL 不自动 restart；harness 明确观察 exit 137 后 exact Compose start；同 task redelivery 仍来自 Redis visibility timeout。
5. Full E2E 新增两个 disposable users/audits；failure pre/post strict equality 在其之前已证明；final acceptance counts 将 browser regression state 单独分类。
6. Current runtime compliance 的唯一 URL-shaped marker是 local Uvicorn startup banner；current-mode only exact structural replacement 后其余扫描保持 strict。

没有 schema migration、REST/OpenAPI、auth redesign、major runtime upgrade、live source request、Caddy plugin 或 vulnerability waiver。

## 10. Operations documentation

更新/新增：

- `docs/deployment.md`
- `docs/operations.md`
- `docs/incident-response.md`
- `docs/launch-checklist.md`
- root `README.md`

文档明确：server visibility 3600、acceptance 10、only-Caddy publication、no-build scanned-image start、scanner zero gate、acceptance-only failure harness、no `docker system prune`，以及无 backup/restore/retention/encryption/RPO/RTO 的永久数据丢失风险。

## 11. User approval、cleanup 与最终 closeout 状态

已完成：

1. 用户明确 `APPROVE` 单服务器就绪；
2. 用户明确接受无 backup/restore/retention/encryption/disaster-recovery/RPO/RTO 边界；
3. exact acceptance cleanup 已执行；
4. acceptance project、containers、4 volumes、2 ports、temporary Secret/evidence locations 和 ignored staging env 均已证明不存在；
5. current seven service/container/image identities、volume/network identity、ports 和 health 保持；
6. revised Runtime Option A causal-closure gate PASS；
7. `unclassified_mutations=[]`、`open_tasks_at_close=[]`。

Phase 04D 现在是：

```text
✅ VERIFIED — ARCHIVED
```

UPDATE PROCESS 已同步 umbrella/Program、context、README、最终 Phase 04 report 和 completed plan paths。Commit/push 仍需单独明确授权。
