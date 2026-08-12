# Phase 04C：独立生产部署与安全运行边界

**Date**: 2026-08-11
**Last revised**: 2026-08-12 after implementation, isolated verification and user acceptance
**Complexity**: COMPLEX — Phase 04 subphase
**Status**: ✅ VERIFIED — independent Production Compose implemented; isolated staging passed; user accepted the no-backup/restore/RPO/RTO boundary
**Parent**: `phase_04_production_readiness_PLAN_31-07-26.md`
**Depends on**: Phase 04B `✅ VERIFIED`
**Historical execute anchor**: `process/features/paper-daily-mvp/completed/completed_phase_04c_production_deployment_backup_PLAN_11-08-26.md` (archived; not executable)
**Compatibility note**: filename retains the historical `backup` token to preserve active-plan links; backup/restore is no longer in scope.
**Report target**: `process/features/paper-daily-mvp/reports/phase-04c-production-deployment_REPORT_11-08-26.md`
**Harness target**: `process/features/paper-daily-mvp/reports/harness/phase-04c/`

## Quick Links

- [Overview](#overview)
- [Decision Summary and Scope Change](#decision-summary-and-scope-change)
- [Phase Completion Rules](#phase-completion-rules)
- [Research Reconciliation](#research-reconciliation)
- [Scope](#scope)
- [Final Architecture Decisions](#final-architecture-decisions)
- [Data and Request Flow](#data-and-request-flow)
- [Public Contracts](#public-contracts)
- [Touchpoints](#touchpoints)
- [Implementation Checklist](#implementation-checklist)
- [Verification Strategy](#verification-strategy)
- [Verification Evidence](#verification-evidence)
- [Acceptance Criteria](#acceptance-criteria)
- [Resume and Execution Handoff](#resume-and-execution-handoff)

## Overview

交付一个不继承开发 Compose 的、完整且可审计的单机 Production Compose。该配置在本机完全隔离的 staging project 中验证，并可在未来服务器上通过替换非敏感参数和 Secret 文件直接使用。

本阶段包括 dedicated migration、Caddy internal/server TLS 模式、安全 headers、代理与 ASGI 双层 64 KiB request-body cap、file-backed Secret、生产配置 fail-closed、容器权限/资源约束、内部 metrics 隔离、部署/迁移/Secret/运维 runbook，以及 isolated production smoke。

本阶段不连接真实服务器，不修改 DNS，不申请公网证书，也不实现数据库 backup、retention、encryption 或 restore。Phase 04C 的绿色结论只证明“生产配置可在单机环境安全启动并运行”，不证明数据灾难恢复能力。

## Decision Summary and Scope Change

### Chosen Approach

- 使用独立、完整的 `infra/docker-compose.prod.yml`；不得通过 `-f infra/docker-compose.yml -f ...` 继承开发配置。
- 使用同一组 API/Web Dockerfile 的 production targets，但 Production Compose 自己声明全部 service、network、volume、Secret、healthcheck、resource 和 startup ordering。
- 默认验证目标是本机 isolated staging；不连接真实服务器。

### Rejected Alternatives

- **Base Compose + override**：Compose merge 会追加 ports 并保留 base environment Secret，容易误带开发 API/Postgres/Redis host ports、明文 Secret 和 API 自迁移行为。
- **服务器外部 TLS proxy**：无法在仓库内完整验证 TLS、headers、body cap、request ID 和 public metrics 隔离。

### Scope Change Classification

| Change | Type | Effect |
|---|---|---|
| 移除 backup/encryption/retention/restore | Scope removal | 删除所有 backup CLI、restore DB、backup directory、恢复验证和 04D backup gate |
| Production Compose 改为独立文件 | Architecture refinement | 不再依赖 Compose override merge 语义 |
| staging-only execution target | Deployment constraint | 只做本地 isolated proof；真实服务器/DNS/certificate issuance 均不执行 |
| 明确无备份保证 | Operational contract | runbook 与用户验收必须披露当前没有灾难恢复能力 |

## Phase Completion Rules

Phase 04C 只有以下证据全部完成时才可标记 `✅ VERIFIED`：

1. **Integration Test** — 独立 Production Compose、migration、API/Web/Worker/Caddy/Postgres/Redis 真实协作；
2. **Manual Test** — 用户可通过 staging HTTPS 完成规定的登录、受保护页面和管理/纠错代表性流程；
3. **Data/State Verification** — isolated DB migration head、零 enabled Watches、Cookie、headers、ports、networks、caps、resources 和 metrics exposure 符合合同；
4. **Error Handling** — Secret/config/migration/TLS/body overflow/unsafe target 失败均 fail closed 且不泄露值；
5. **User Confirmation** — 用户明确确认服务器就绪配置与“无 backup 能力”披露；
6. **Regression Check** — Phase 00–04B 与代理、auth、admin、source resilience、metrics 重叠的代表性回归通过。

状态含义：

- `⏳ PLANNED` — 未实施；
- `🔨 CODE DONE` — 代码完成但端到端证据不完整；
- `🧪 TESTING` — 正在验证；
- `✅ VERIFIED` — 全部门禁和用户确认通过；
- `🚧 BLOCKED` — 存在阻止完成的事实。

代码存在、Compose 能 render、build 成功、单个 curl 200 或仅有 internal TLS certificate 均不构成 `✅ VERIFIED`。

## Execution Brief

### Stage 0–1：Production Config、Secret 与 Migration Foundation

**What happens**：建立生产配置/Secret 深模块和独立 Compose，消除明文生产 Secret、开发端口继承和多服务 migration race。

**Integration points**：Pydantic Settings、Alembic、Postgres official image、API/Worker/Beat startup、Compose `service_completed_successfully`。

**Done when**：production config 只接受 file-backed Secret；`migrate` 是唯一 schema writer；rendered Compose 不含 Secret value、DB/Redis/API/Web host ports或开发 target。

### Stage 2：TLS、Request Boundary 与 Security Headers

**What happens**：Caddy staging/server 双模式；Caddy 生成 bounded request ID 并传给 API；proxy 和 ASGI 都执行 65536-byte cap；添加实测兼容 CSP 和其他 headers。

**Integration points**：Caddy、FastAPI middleware、Next.js standalone build、Session Cookie、现有 error envelope/metrics。

**Done when**：HTTPS、redirect、Cookie、headers、65536/65537/chunked tests、zero mutation 和 public `/metrics` 404 全部成立。

### Stage 3：Container Hardening、Runbooks 与 Guarded Smoke

**What happens**：为服务添加最小用户/能力、read-only/tmpfs、resource/PID、network 和 restart 合同；提供 guarded preflight/smoke/cleanup 与部署运维文档。

**Integration points**：Docker Engine/Compose、Caddy data volumes、Next runtime cache、Celery scheduler profile、existing base runtime isolation。

**Done when**：isolated staging 完整启动、重复 migration/start 幂等、zero external source request 证据成立、cleanup 只删除 isolated identifiers。

### Expected Outcome

- 一份完整且独立的 Production Compose；
- staging 与未来 server 模式均有明确配置入口；
- production Secret 只从文件读取；
- API/Worker 保持来源 egress，DB/Redis 不公开；
- production 默认 arXiv live-off，staging 默认无 Beat、无 enabled Watches；
- HTTPS、headers、Cookie、body cap、metrics 隔离和容器约束有动态证据；
- 操作者能按 runbook 在单机服务器部署；
- 文档明确声明没有 backup/restore 能力。

## Research Reconciliation

### Verified Upstream

- Phase 04B archive：`process/features/paper-daily-mvp/completed/completed_phase_04b_admin_audit_compliance_PLAN_11-08-26.md`；
- Phase 04B execution commit：`9463a32`；
- runtime migration head：`20260801_0007`；
- host `/metrics` 404、internal `/metrics` 200；
- `ARXIV_LIVE_ENABLED=false`；
- current tracked worktree was clean at research entry except untracked `.agents/` and `skills-lock.json`。

### Runtime Entry Snapshot

Fresh research observed the normal development scheduler advance historical 04B counts. The latest research snapshot was：

```text
Papers 614
PaperSourceRecords 640
DailyFeeds 7
FeedItems 140
SourceWatches 8
Enabled Watches 2 (Crossref 1, OpenAlex 1)
Active arXiv Watches 0
Manual pauses 0
Open SourceRunFailures 0
Active RecoveryRequests 0
```

These are an entry observation, not immutable Phase 04C expected values. The existing runtime Beat remains active and may legitimately advance counts during the phase. Non-interference proof therefore uses project/container/volume/database identifiers, migration head, health, arXiv live-off, absence of staging sentinels and disclosed count deltas—not false exact-count equality while the scheduler is running.

### Confirmed Gaps

- no independent Production Compose, production Caddy, deployment runbook or smoke script；
- API currently runs `alembic upgrade head` itself；
- current Compose injects Secret values into service environment/rendered model；
- production config accepts `ARXIV_LIVE_ENABLED=true`；
- production allowed origins/trusted hosts default to local HTTP values；
- no global request-byte middleware；
- no TLS/HSTS/CSP/Permissions-Policy；
- one flat network and no CPU/memory/PID/read-only/cap controls；
- current Next production page contains inline scripts without nonce；strict nonce CSP would widen Web architecture；
- Caddy `request_body max_size` returns 413 only when a downstream handler reads overflow, so its error handling must be dynamically tested；
- Compose file-backed secrets preserve host ownership and do not implement uid/gid/mode remapping。

## Scope

### In Scope

- independent `infra/docker-compose.prod.yml`；
- API and Web production image targets；
- dedicated one-shot `migrate` service；
- staging internal TLS and parameterized real-server TLS configuration；
- HSTS, CSP, Permissions-Policy, nosniff, frame and referrer headers；
- Caddy-generated request ID propagated to API；
- proxy + ASGI `REQUEST_BODY_MAX_BYTES=65536`；
- explicit file-secret loader and production direct-secret rejection；
- production source-host, origin, trusted-host, Cookie and arXiv-live validation；
- edge/data network segmentation without host-published DB/Redis/API/Web ports；
- service users/caps/no-new-privileges/read-only/tmpfs/resource/PID/restart controls；
- scheduler profile: real server starts Beat explicitly; staging smoke leaves Beat off；
- deployment, operations, migration and Secret runbooks；
- guarded production preflight/smoke/cleanup scripts；
- Phase 04C unit/integration/E2E/security evidence and user confirmation。

### Out of Scope

- PostgreSQL backup, dump, encryption, checksum, retention or restore；
- disaster recovery, RPO/RTO or remote object storage；
- real VPS/SSH access, DNS change or public certificate issuance；
- multi-host HA, orchestration platform or external ingress；
- strict nonce/SRI CSP conversion；
- continuous arXiv live enablement；
- final dependency/image zero-High gate and full fault injection（Phase 04D）。

## Final Architecture Decisions

1. **Independent Production Compose**
   - `infra/docker-compose.prod.yml` is complete and must be invoked alone；
   - it has no top-level fixed project name；operators must supply `-p`/`COMPOSE_PROJECT_NAME`；
   - it may reuse Dockerfile source but not service definitions from `infra/docker-compose.yml`；
   - config tests fail if the command includes the development Compose file。

2. **Two deployment modes, one bundled proxy surface**
   - `DEPLOYMENT_MODE=staging|server`；
   - staging selects tracked `infra/caddy/Caddyfile.staging` and `paper-daily.localhost` with `tls internal`；
   - server selects tracked `infra/caddy/Caddyfile.server`, requires a non-local domain and TLS contact, and uses Caddy automatic public TLS；
   - shared routes/headers live in one imported Caddy fragment to prevent behavioral drift；
   - Phase 04C dynamically executes staging only; server mode receives render/config validation with non-routable example inputs and performs no certificate request。

3. **Deep file-secret module**
   - a single application module owns bounded file reading, whitespace normalization, regular-file validation, required/optional rules, safe error names and DSN assembly；
   - production forbids direct `DATABASE_URL`, `POSTGRES_PASSWORD`, `CROSSREF_CONTACT_EMAIL`, `OPENALEX_API_KEY` and `AUDIT_IP_HASH_KEY` values；
   - production requires fixed in-container `*_FILE` paths under `/run/secrets/`；
   - development/test retain current direct-value compatibility；
   - Secret content never re-enters container environment, Compose rendered output, logs, reports or command output；
   - source files are outside the repository, non-world-readable, and owned so UID 10001 can read them; runbook records the local Compose ownership limitation。

4. **Database configuration without password-bearing environment URL**
   - production application DB settings use host, port, database, user and password file；
   - the Settings module constructs the SQLAlchemy URL in memory with correct escaping；
   - Postgres receives the same mounted secret via official `POSTGRES_PASSWORD_FILE`；
   - the final DSN remains `repr=False` and may never be logged or emitted by validators。

5. **Dedicated migration ordering**
   - only `migrate` runs `alembic upgrade head`；
   - API/Worker/Beat never run migrations in production commands；
   - API/Worker/Beat depend on successful completion of `migrate` plus healthy Postgres/Redis as applicable；
   - repeated migrate runs are idempotent and remain at `20260801_0007` unless a later approved migration exists。

6. **Network model**
   - `edge`: reverse-proxy, Web, API；
   - `data`: API, Worker, Beat, migrate, Postgres, Redis；
   - data is not marked `internal: true` because API catalog paths and Worker source polling require external Crossref/OpenAlex egress；
   - Postgres and Redis expose no host ports；API/Web expose no host ports；only Caddy publishes HTTP/HTTPS；
   - arXiv still rejects in application code before transport。

7. **Scheduler profile and no-live staging**
   - Beat belongs to explicit Compose profile `scheduler`；
   - server runbook includes `--profile scheduler`；
   - Phase 04C staging smoke omits the profile；
   - staging uses a fresh empty database and must show enabled Watches `0` before and after validation；
   - no test invokes a live source catalog/preview path; source behavior remains fixture/MockTransport based。

8. **Unified request ID seam**
   - Caddy overwrites untrusted incoming `X-Request-ID` with its bounded UUID for all public requests；
   - the same value is forwarded to Web/API and returned in the response；
   - direct internal API calls retain the existing safe incoming-ID-or-generate behavior；
   - Caddy-generated error responses use the same ID shape；
   - query text, Paper/User/Watch identifiers and emails never become request IDs。

9. **Two-layer request-body cap**
   - exact cap is `65536` bytes；production rejects any other configured value；
   - Caddy wraps public request bodies before proxying；
   - a pure ASGI middleware counts streamed `http.request` chunks without buffering the complete body；
   - valid `Content-Length > 65536` returns 413 before application routing；
   - absent length is allowed but streamed bytes are counted；invalid/negative length returns safe 400；
   - exact boundary reaches a test consumer; overflow returns the stable safe envelope and creates zero domain/audit/session/correction rows；
   - request content is never echoed or logged。

10. **Compatible baseline CSP**
    - use current production build-compatible CSP rather than nonce conversion；
    - minimum directives: `default-src 'self'`, `base-uri 'self'`, `object-src 'none'`, `frame-ancestors 'none'`, `form-action 'self'`, `connect-src 'self'`, `img-src 'self' data:`, `font-src 'self'`, `script-src 'self' 'unsafe-inline'`, `style-src 'self' 'unsafe-inline'`；
    - no wildcard source, `unsafe-eval`, external script host or data-script allowance；
    - browser verification must show zero CSP console violations on representative routes；
    - strict nonce/SRI remains future work。

11. **Container hardening with explicit exceptions**
    - API/Worker/Beat/migrate/Web run as UID/GID `10001:10001`；
    - app services use `cap_drop: ALL`, `no-new-privileges`, read-only root and bounded tmpfs；
    - Web receives tmpfs for `/tmp` and the exact Next runtime cache path required by the production image；
    - Caddy is restricted to the minimum privilege needed to bind 80/443, read config and write its named data/config volumes; any root/`NET_BIND_SERVICE` exception is documented and verified rather than hidden；
    - Postgres/Redis keep only required writable data/runtime paths and receive bounded capabilities/resources；
    - every long-running service has `cpus`, `mem_limit`, `pids_limit` and restart policy; migrate has no restart。

12. **Resource defaults**

| Service | CPUs | Memory | PIDs |
|---|---:|---:|---:|
| Postgres | 1.0 | 1 GiB | 256 |
| Redis | 0.5 | 256 MiB | 128 |
| migrate | 0.5 | 512 MiB | 128 |
| API | 1.0 | 768 MiB | 256 |
| Worker | 2.0 | 1 GiB | 512 |
| Beat | 0.25 | 256 MiB | 128 |
| Web | 1.0 | 512 MiB | 256 |
| Caddy | 0.5 | 256 MiB | 128 |

Defaults may be overridden only through documented non-secret variables. Render/config tests require every value to be positive and bounded.

13. **Metrics and logging preservation**
    - Caddy does not route public `/metrics` and does not enable request access logs in Phase 04C；
    - Uvicorn remains `--no-access-log`；
    - internal `/metrics` preserves exact Phase 04A metric names/labels；
    - runtime logs are scanned count-only for query/path sentinel, Secret values and forbidden metadata；
    - Caddy runtime errors must not print request body or query values。

14. **No backup contract**
    - no backup/restore script, container, directory, encryption key, retention job or restore database is created；
    - deployment and operations docs explicitly state there is no disaster-recovery guarantee；
    - Phase 04C/04D cannot claim RPO/RTO, restore readiness or data-loss protection；
    - future backup work requires a separate approved plan。

## Data and Request Flow

### Startup

```text
operator preflight
  -> validate non-secret env + secret file metadata
  -> render independent Production Compose
  -> postgres/redis healthy
  -> migrate validates config + alembic upgrade head -> exit 0
  -> api/worker/(optional beat) start
  -> web waits for API ready
  -> caddy waits for API/Web health
```

### Public Request

```text
HTTP client
  -> Caddy creates X-Request-ID
  -> HTTP redirect to HTTPS
  -> HTTPS security headers + 64 KiB proxy cap
  -> /api/* or /health/* -> FastAPI ASGI cap -> route/dependencies
  -> all other paths -> Next.js
  -> response carries same request ID
```

### Secret Resolution

```text
host secret file outside repo
  -> Compose read-only secret mount
  -> fixed /run/secrets/<name>
  -> one bounded application secret-file module
  -> validated in-memory value / constructed DB URL
  -> never exported, rendered or logged
```

### Source Scheduling

```text
staging: no Beat profile + fresh DB + enabled Watches 0 -> no scheduled source transport
server: --profile scheduler -> Beat -> existing due dispatcher -> Worker -> existing source policy
arXiv: ARXIV_LIVE_ENABLED=false -> fail before transport
```

## Public Contracts

### Operator Inputs

Non-secret configuration:

```text
COMPOSE_PROJECT_NAME=<required; deny paper-daily-mvp>
DEPLOYMENT_MODE=staging|server
APP_DOMAIN=paper-daily.localhost|<real-domain>
PUBLIC_BIND_IP=127.0.0.1|0.0.0.0
HTTP_PORT=18085|80
HTTPS_PORT=18443|443
TLS_CONTACT_EMAIL=<required only in server mode>
CADDY_CONFIG_FILE=./caddy/Caddyfile.staging|./caddy/Caddyfile.server
ENVIRONMENT=production
REQUEST_BODY_MAX_BYTES=65536
POSTGRES_DB=<non-secret name>
POSTGRES_USER=<non-secret role>
ARXIV_LIVE_ENABLED=false
SESSION_COOKIE_SECURE=true
METRICS_ENABLED=true
```

Host Secret file paths:

```text
POSTGRES_PASSWORD_FILE=<absolute host path>
CROSSREF_CONTACT_EMAIL_FILE=<absolute host path>
OPENALEX_API_KEY_FILE=<absolute host path>
AUDIT_IP_HASH_KEY_FILE=<absolute host path>
```

Inside application containers these resolve to fixed `/run/secrets/*` paths. Only paths and logical Secret names may appear in rendered config; values may not.

### Mode Validation

Staging mode requires：

- exact project `paper_daily_phase04c_acceptance` for the acceptance script；
- loopback bind only；
- ports `18085` and `18443`；
- domain `paper-daily.localhost`；
- staging Caddyfile；
- scheduler profile absent；
- fresh database `paper_daily_phase04c_staging`；
- no real domain/TLS contact requirement。

Server mode requires：

- non-default project name；
- non-localhost, non-IP domain；
- ports 80/443 unless explicitly documented otherwise；
- non-empty valid TLS contact email；
- server Caddyfile；
- scheduler profile included for normal operation；
- no certificate request occurs during Phase 04C validation。

### HTTP

- HTTP redirects to configured HTTPS authority；
- HTTPS responses include：
  - `Strict-Transport-Security: max-age=31536000`
  - CSP defined above
  - `Permissions-Policy: camera=(), microphone=(), geolocation=(), payment=(), usb=()`
  - `X-Content-Type-Options: nosniff`
  - `X-Frame-Options: DENY`
  - `Referrer-Policy: strict-origin-when-cross-origin`
- production Session Cookie is `__Host-paper_daily_session`, `Secure`, `HttpOnly`, `SameSite=Lax`, path `/`, no Domain；
- 65537-byte or chunked-overflow body returns 413 with safe error code/message/request ID and no body echo；
- invalid Content-Length returns safe 400；
- public `/metrics` is 404；internal API `/metrics` is 200；
- production `/api/docs` is disabled；OpenAPI behavior remains compatible unless separately revised。

### Durable Root Commands

```text
pnpm production:config:check
pnpm production:smoke
```

Operational script interfaces：

```text
./scripts/production-preflight.sh --env-file <path> --project <name> [--mode staging|server]
./scripts/smoke-production.sh --env-file <path> --project paper_daily_phase04c_acceptance
./scripts/smoke-production.sh --cleanup --env-file <path> --project paper_daily_phase04c_acceptance
```

All scripts support `--help`, reject unknown options, use exact project/path guards and never print Secret values。

## Touchpoints

```text
infra/docker-compose.prod.yml
infra/caddy/Caddyfile.common
infra/caddy/Caddyfile.staging
infra/caddy/Caddyfile.server
apps/api/Dockerfile
apps/web/Dockerfile
apps/api/app/core/config.py
apps/api/app/core/secret_files.py
apps/api/app/core/middleware.py
apps/api/app/main.py
apps/api/app/validate_config.py
apps/api/tests/unit/test_phase04c.py
apps/api/tests/integration/test_phase04c_integration.py
apps/web/playwright.config.ts
apps/web/tests/e2e/phase04c-production.spec.ts
scripts/production-preflight.sh
scripts/smoke-production.sh
docs/deployment.md
docs/operations.md
docs/migrations.md
docs/secrets.md
.env.example
package.json
process/features/paper-daily-mvp/reports/phase-04c-production-deployment_REPORT_11-08-26.md
process/features/paper-daily-mvp/reports/harness/phase-04c/
```

No Alembic schema migration, product API route or backup file is planned。

## Implementation Checklist

### Stage 0 — Execution and Isolation Preflight

1. [x] Re-read this exact anchor, Phase 04 umbrella, archived 04B plan/report/harness, `process/context/all-context.md` and `process/context/tests/all-tests.md`.
2. [x] Confirm HEAD remains based on `212d250`, no unapproved tracked changes exist, and `.agents/`/`skills-lock.json` remain untracked/excluded.
3. [x] Snapshot current runtime project, containers, volume IDs, database name/head, health, published ports, arXiv-live state and bounded table counts without printing sensitive values.
4. [x] Confirm current runtime may experience normal scheduler count drift; define non-interference evidence as identity/config/sentinel invariants plus disclosed count delta.
5. [x] Reserve and re-check exact isolated identifiers:
   - project `paper_daily_phase04c_acceptance`；
   - DB `paper_daily_phase04c_staging`；
   - ports `127.0.0.1:18085` and `127.0.0.1:18443`；
   - derived volumes `paper_daily_phase04c_acceptance_postgres-data`, `redis-data`, `caddy-data`, `caddy-config`；
   - temp dirs `/tmp/paper-daily-phase04c-acceptance-{secrets,evidence}`。
6. [x] Present exact build/up/down/volume-removal/temp-directory cleanup commands before running isolated staging; never run `docker system prune`.

### Stage 1 — Secret and Production Configuration Module

7. [x] Add `apps/api/app/core/secret_files.py` as the only interface for reading bounded Secret files and constructing production DB credentials; reject missing, non-regular, empty, oversized, NUL-containing or non-`/run/secrets/` production paths by variable name only.
8. [x] Refactor `Settings` so development/test direct values remain compatible while production requires file-backed Postgres/Crossref/OpenAlex/audit values and rejects direct Secret environment variables.
9. [x] Construct production `database_url` in memory from bounded `POSTGRES_HOST/PORT/DB/USER` and password file with correct URL escaping; keep all password-bearing fields `repr=False`.
10. [x] Add production validation for `DEPLOYMENT_MODE`, domain/origin/trusted-host consistency, secure Cookie, approved source hosts, exact body cap and `ARXIV_LIVE_ENABLED=false`.
11. [x] Preserve `python -m app.validate_config` redaction: missing/invalid output contains variable names or one generic invalid message, never paths plus content, DSN, email, key or password.
12. [x] Add unit tests covering file ownership-independent reads inside the container, direct-value rejection, file/path/content failures, database URL escaping, staging/server mode, insecure origin/Cookie/source host, arXiv true and redacted output.

### Stage 2 — Independent Compose and Production Images

13. [x] Add a complete `infra/docker-compose.prod.yml` invoked alone, with pinned images/build contexts and production targets for Postgres, Redis, migrate, API, Worker, Beat, Web and Caddy.
14. [x] Ensure the API production command validates then starts Uvicorn with `--no-access-log` and never runs Alembic; Worker/Beat similarly validate without schema mutation.
15. [x] Add one-shot `migrate` using the API production image; configure `service_completed_successfully` dependencies so application services cannot race migrations.
16. [x] Add a named `scheduler` profile to Beat; document and test that staging omits it and server normal startup includes it.
17. [x] Declare edge/data network memberships exactly as specified and prove only Caddy has host-published ports.
18. [x] Declare persistent volumes only for Postgres, Redis, Caddy data and Caddy config; no backup volume/directory exists.
19. [x] Mount four explicitly granted read-only Secrets only into services that need them; rendered Compose contains paths/logical names but no values.
20. [x] Apply service user, cap, security-opt, read-only/tmpfs, resource/PID and restart settings; document Caddy/Postgres/Redis minimum-capability exceptions in the Compose comments/runbook.
21. [x] Add or rename Dockerfile production stages so both API and Web are targetable and contain no tests, local `.env`, process artifacts or Secret files.
22. [x] Add config checks that fail on development target, development Compose inclusion, host DB/Redis/API/Web ports, missing resource bounds, missing Secret grants, direct Secret environment, migration in API command, Beat without profile or arXiv true.

### Stage 3 — Caddy TLS, Headers and Request Identity

23. [x] Add shared Caddy routes/headers in `Caddyfile.common`, a staging site using internal TLS, and a server site using explicit domain/TLS contact and automatic TLS.
24. [x] Configure staging HTTP redirect to the external acceptance HTTPS authority including port `18443`; configure server redirect to standard HTTPS authority.
25. [x] Configure Caddy to replace incoming `X-Request-ID` with `{http.request.uuid}`, forward it and return it on normal/error responses.
26. [x] Add the exact security headers/CSP contract and keep public `/metrics` unrouted/404.
27. [x] Keep Caddy request access logging disabled; validate adapted config contains no public metrics route or access logger.
28. [x] Add Caddy `request_body max_size 65536` and 413 error handling that returns the safe JSON envelope with the generated request ID and no request content.
29. [x] Validate both Caddyfiles with the pinned Caddy image; server validation must not issue or request a certificate.

### Stage 4 — ASGI Streaming Body Boundary

30. [x] Add a pure ASGI request-body middleware that enforces exact `65536`, performs early Content-Length validation and counts streamed chunks without full buffering.
31. [x] Order middleware so request ID exists before body-limit rejection and rejected requests do not reach route logic; preserve CORS/trusted-host/error/metrics behavior.
32. [x] Add unit tests for 0, 65535, 65536, 65537, absent Content-Length, chunked overflow, invalid/negative length, disconnect and safe 400/413 envelope/header behavior.
33. [x] Add integration tests proving oversized register/login/admin/correction/subscription payloads create zero UserSession, AuditLog, AdminCommand, CorrectionRequest, Subscription or source-Watch mutation.
34. [x] Verify exact-boundary test payload reaches a test-only consumer while route-specific schema may still return its normal 4xx.

### Stage 5 — Guarded Operations and Documentation

35. [x] Add `scripts/production-preflight.sh` with exact project denylist, mode/domain/port checks, Secret metadata checks, Compose/Caddy validation and count-only summary.
36. [x] Add `scripts/smoke-production.sh` with `--help`, strict project `paper_daily_phase04c_acceptance`, loopback-port guards, isolated secret/evidence dirs, no scheduler profile, zero-Watch assertion and deterministic cleanup.
37. [x] Ensure staging Secret preparation writes outside the repo, uses `umask 077`, creates no stdout Secret output and applies UID 10001/GID 0 non-world-readable ownership required by local Compose file mounts.
38. [x] Add root scripts `production:config:check` and `production:smoke` without changing existing development commands.
39. [x] Write `docs/deployment.md` for fresh single-server prerequisites, Secret preparation, config render, build/start, scheduler profile, health and domain/TLS transition.
40. [x] Write `docs/migrations.md` for one-shot forward migration, repeated run, failure stop condition and application rollback without automatic downgrade.
41. [x] Write `docs/secrets.md` for file ownership/mode, rotation/recreate, local Compose uid/gid limitation and prohibited output/storage locations.
42. [x] Write `docs/operations.md` for start/stop/status/log count-only checks, metrics access, worker/beat handling, incident stop conditions and explicit no-backup/data-loss disclosure.
43. [x] Update `.env.example` with non-secret production knobs and placeholder Secret paths only; do not add any usable credential.

### Stage 6 — Isolated Staging Verification

44. [x] Run static/unit/contract/build gates before starting staging.
45. [x] Render independent staging Compose and produce a count-only summary of services, targets, users, caps, read-only, tmpfs, resources, networks, ports, Secret names and commands.
46. [x] Build production images and start isolated project without Beat; require migrate success and healthy Postgres/Redis/API/Web/Worker plus running Caddy.
47. [x] Run migrate a second time and verify the staging database remains at the same Alembic head with no duplicate schema operation.
48. [x] Verify enabled Watches `0`, active arXiv Watches `0`, `ARXIV_LIVE_ENABLED=false` and Worker/Compose logs contain zero source transport attempts during the controlled window.
49. [x] Extract the staging internal CA root into the temp evidence directory and verify HTTPS with `curl --cacert` plus `--resolve`; do not use `-k` as the sole TLS proof.
50. [x] Verify HTTP redirect, all security headers, public metrics 404, internal metrics 200, production docs disabled and Caddy/API request ID equality.
51. [x] Verify 65536 accepted by the boundary consumer, 65537/content-length overflow/chunked overflow 413, invalid length 400 and zero protected-domain mutations.
52. [x] Verify login Cookie flags and complete representative Phase 00/04B browser flows over HTTPS; capture desktop/390px evidence and zero CSP/page errors.
53. [x] Run Phase 04A and 04B focused integrations, OpenAPI drift, compliance scan and the narrowest Phase 00–03 representative regressions overlapping proxy/auth/source/metrics.
54. [x] Scan rendered config, production images, API/Worker/Caddy logs, Redis and evidence files count-only for Secret/query/path/forbidden metadata markers.
55. [x] Capture final isolated state and then remove only the acceptance project and its derived volumes/temp directories using the pre-disclosed exact commands.
56. [x] Re-check current `paper-daily-mvp` project/container/volume/database identities, migration head, health, arXiv-live state and absence of staging sentinels; disclose any normal scheduler count drift.
57. [x] Produce report/harness artifacts and present manual URLs/evidence plus the no-backup disclosure for explicit user confirmation.

## Verification Strategy

### Static and Unit Gate

```bash
pnpm lint
pnpm typecheck
pnpm test
pnpm api:test
pnpm openapi:check
pnpm build
pnpm production:config:check
```

### Focused Integration

```bash
./scripts/run-api-integration.sh tests/integration/test_phase04a_integration.py -q
./scripts/run-api-integration.sh tests/integration/test_phase04b_integration.py -q
./scripts/run-api-integration.sh tests/integration/test_phase04c_integration.py -q
```

Integration continues to use only `paper_daily_test` and Redis `/3`–`/5`。

### Isolated Production Smoke

```bash
./scripts/production-preflight.sh \
  --env-file .env.phase04c-staging \
  --project paper_daily_phase04c_acceptance \
  --mode staging

./scripts/smoke-production.sh \
  --env-file .env.phase04c-staging \
  --project paper_daily_phase04c_acceptance
```

The scripts must refuse：

- project `paper-daily-mvp` or empty/default project；
- database `paper_daily` or `paper_daily_test`；
- ports 8080/8000/3000/15432/16379；
- non-loopback staging bind；
- any existing non-acceptance volume/path；
- scheduler profile in staging；
- Secret files under the repository；
- `ARXIV_LIVE_ENABLED=true`；
- body cap other than 65536。

### Required Boundary Matrix

| Scenario | Expected |
|---|---|
| HTTP staging URL | Redirect to `https://paper-daily.localhost:18443` |
| trusted internal CA | `curl --cacert` succeeds with correct hostname |
| public HTTPS `/` | 200 + security headers + request ID |
| public `/metrics` | 404 |
| internal API `/metrics` | 200 Prometheus text/no-store |
| production `/api/docs` | disabled/not found |
| 65536 bytes | middleware permits downstream consumption |
| 65537 Content-Length | 413 before route mutation |
| chunked 65537 | 413 during stream read, safe envelope |
| invalid/negative length | safe 400 |
| client-supplied request ID | replaced at Caddy, bounded UUID returned/forwarded |
| login | `__Host-` Secure/HttpOnly/SameSite=Lax Cookie |
| CSP | no representative browser CSP violation; no wildcard/unsafe-eval |
| rendered Compose | zero Secret values; only Caddy host ports |
| staging DB | migration head; enabled Watches 0 |
| logs | zero raw access/query/Secret/forbidden markers |
| production arXiv true | preflight/startup failure before transport |

### Regression Checkpoint

Record each result in the Phase 04C report：

```text
Regression: Phase 00 readiness/foundation — PASS|FIXED|BLOCKED
Regression: Phase 01 auth/CSRF/session — PASS|FIXED|BLOCKED
Regression: Phase 02 feed/matching representative path — PASS|FIXED|BLOCKED
Regression: Phase 03 arXiv live-off/recommendation privacy — PASS|FIXED|BLOCKED
Regression: Phase 04A circuit/metrics/correlation — PASS|FIXED|BLOCKED
Regression: Phase 04B admin/audit/recovery/correction — PASS|FIXED|BLOCKED
```

A real regression that requires API/schema/auth/source redesign returns to PLAN or blocks 04C; it is not hidden as a production-config tweak。

## Failure Modes

| Failure | Required behavior |
|---|---|
| Secret file missing/unreadable/empty/oversized | startup fails naming only the variable; no content/path dump |
| direct production Secret env provided | startup/preflight fails |
| production database URL includes password env | startup/preflight fails |
| migration fails | API/Worker/Beat do not start |
| second migrate run | exits 0 at same head |
| server mode missing domain/contact | preflight fails without Caddy certificate request |
| staging binds non-loopback/default port | preflight refuses |
| production arXiv true | fails before source transport |
| proxy body overflow | safe 413, no route mutation |
| direct API body overflow | same safe envelope class/request ID contract |
| Caddy/Web/API hardening prevents required write | phase remains testing/blocked; do not weaken controls silently |
| staging Watch becomes enabled | stop smoke, capture evidence, no source request claim |
| source request marker appears | disclose and block zero-live acceptance; do not erase logs |
| cleanup target ambiguity | cleanup refuses; manual review required |
| existing runtime count changes normally | disclose scheduler-correlated delta; require identities/config/sentinels unchanged |
| strict CSP would require nonce/dynamic conversion | keep approved baseline CSP; do not widen scope |
| backup requested during execution | return to PLAN/new phase; no ad hoc dump/restore |

## Security Posture

- Secret values never appear in image layers, Compose environment/config output, logs, reports or harness JSON；
- Caddy is the only public host-port surface；
- PostgreSQL/Redis/API/Web remain unexposed to host/public network；
- state-changing auth/admin/correction contracts remain enforced by existing API；
- request body is bounded before route logic and again at proxy；
- request IDs are opaque bounded UUIDs and cannot carry user/query identifiers；
- CSP blocks object/frame/base/form abuse while retaining current Next inline-script compatibility；
- containers have bounded resources, PID limits and capabilities；
- no live arXiv and no unapproved live source gate；
- no claim of backup, restore, RPO or RTO readiness。

## Verification Evidence

Required harness files：

```text
process/features/paper-daily-mvp/reports/harness/phase-04c/risk-gate.json
process/features/paper-daily-mvp/reports/harness/phase-04c/context-snippets.json
process/features/paper-daily-mvp/reports/harness/phase-04c/security-audit.json
process/features/paper-daily-mvp/reports/harness/phase-04c/adversarial-validation.json
process/features/paper-daily-mvp/reports/harness/phase-04c/verification.json
process/features/paper-daily-mvp/reports/harness/phase-04c/review-decision.json
```

Evidence must include：

- independent rendered Compose summary with no values；
- Caddy staging/server validation summaries；
- production image target/user/size summary；
- service users/caps/security opts/read-only/tmpfs/resources/PIDs/networks/ports；
- migration first-run and repeat-run evidence；
- TLS CA/hostname/redirect/header matrix；
- request ID and body-cap matrix；
- zero mutation SQL counts for rejected bodies；
- Cookie attributes and browser CSP/page-error evidence；
- enabled Watch/source-log controlled-window counts；
- internal/public metrics and exact Phase 04A metric names；
- config/image/log/Redis Secret/query/forbidden count-only scans；
- current runtime identity/config before/after comparison and disclosed count delta；
- exact cleanup result；
- deployment/migration/Secret/operations runbooks；
- explicit user confirmation including no-backup disclosure。

No Secret file, certificate private key, database row, email, query, external URL or request body may enter evidence。

## Acceptance Criteria

- [x] `infra/docker-compose.prod.yml` is complete and works without development Compose inheritance.
- [x] Production images use targetable production stages and exclude test/local process artifacts.
- [x] One dedicated migration service gates API/Worker/Beat startup; application services never migrate concurrently.
- [x] Production Secret values are file-mounted, loaded through one deep module and absent from environment/rendered config/image/log/report.
- [x] Production rejects direct Secret values, insecure Cookie/origin/host/source settings, body cap drift and arXiv live true.
- [x] Staging internal TLS, HTTP redirect, trusted CA verification and parameterized server Caddy config validation pass.
- [x] Security headers and approved baseline CSP pass with zero representative browser violations.
- [x] Caddy and API enforce the same 65536-byte boundary; overflow is safe and mutation-free.
- [x] Caddy-generated request ID is propagated/returned and cannot be client-controlled.
- [x] Only Caddy publishes host ports; DB/Redis/API/Web are internal to Compose networks.
- [x] Services have explicit user/cap/security-opt/read-only/tmpfs/resource/PID/restart contracts with documented minimum exceptions.
- [x] Staging runs without Beat, has zero enabled Watches and produces zero real source requests in the controlled window.
- [x] Public `/metrics` is 404; internal metrics remain 200 with Phase 04A low-cardinality contract.
- [x] Existing Phase 00–04B representative regressions pass.
- [x] Current runtime project/container/volume/database identities and configuration are untouched; any normal scheduler count drift is disclosed.
- [x] Deployment, migration, Secret and operations runbooks are complete and explicitly state no backup/restore guarantee.
- [x] User explicitly confirms Phase 04C server-readiness result and no-backup scope on 2026-08-12.

## Blocker Rules

Phase 04C is blocked if：

- production config must inherit development Compose to function；
- Secret values appear in environment, render, image, log or evidence；
- local file-secret permissions require world-readable files；
- migration can race or application starts after migration failure；
- API/Worker cannot retain required Crossref/OpenAlex egress without exposing DB/Redis；
- TLS/header/body-cap behavior is only statically configured and not dynamically proven；
- 413 reaches protected route mutation or echoes body content；
- Caddy request ID remains attacker-controlled；
- hardening is silently removed to make containers start；
- staging starts Beat, enables Watches or makes an external source request；
- destructive command can match `paper-daily-mvp` runtime identifiers；
- real domain/server/certificate becomes mandatory without user input；
- implementation adds backup/restore despite the approved scope removal；
- a reachable Critical/High security finding is introduced；
- required report/harness or user confirmation is missing。

## Blast Radius

**Risk level: Critical but isolated.**

Affected surfaces：production startup, migration ownership, Secret loading, database connectivity, origins/trusted hosts, Cookie names, proxy routing, TLS, headers, request streaming, Next runtime writes, Celery scheduling, Docker networks, capabilities and resource limits。

Potential impact：all production services fail to start, login/CSRF breaks behind HTTPS, source workers lose egress, oversized bodies reach routes, metrics become public, Secret values leak through Compose, or cleanup targets the development runtime。

Mitigation：independent project/file, exact denylist/allowlist guards, no scheduler profile, fresh empty database, loopback alternate ports, dynamic evidence, representative regressions and explicit cleanup review。

## Rollback and Recovery

- Base `infra/docker-compose.yml` and current runtime behavior remain unchanged；
- isolated staging can be removed with exact guarded `down -v --remove-orphans` plus temp-dir cleanup；
- production application rollback means returning to the previous application image/checkout only when the current schema is forward compatible；
- migrations are forward-only in this phase; no production downgrade is automated；
- Secret/config failure is corrected at the file/config layer, then affected services are recreated；
- no database disaster recovery path exists in this scope；data-loss recovery requires future backup work。

## Change Management

Return to PLAN before continuing if execution requires：

- inheritance from the development Compose；
- external ingress instead of bundled Caddy；
- nonce/SRI CSP or broad Next rendering changes；
- new schema/API/auth behavior；
- egress proxy, firewall or multi-host network design；
- enabling arXiv live；
- backup/restore or RPO/RTO claims；
- stopping/migrating/recreating the existing runtime；
- a Secret mechanism that exports values into process environment。

Minor test-file splits, helper names and internal Caddy snippet organization may vary only if all public contracts, startup ordering, isolation, security and evidence remain identical and the deviation is recorded。

## Resume and Execution Handoff

- Feature：`paper-daily-mvp`；
- historical archived plan：`process/features/paper-daily-mvp/completed/completed_phase_04c_production_deployment_backup_PLAN_11-08-26.md`；
- filename is historical compatibility only; current scope excludes backup；
- report target：`process/features/paper-daily-mvp/reports/phase-04c-production-deployment_REPORT_11-08-26.md`；
- upstream archive：`process/features/paper-daily-mvp/completed/completed_phase_04b_admin_audit_compliance_PLAN_11-08-26.md`；
- upstream report/harness：`process/features/paper-daily-mvp/reports/phase-04b-admin-audit-compliance_REPORT_11-08-26.md` and `reports/harness/phase-04b/`；
- current runtime identifiers that must never be reused：project `paper-daily-mvp`, DB `paper_daily`, volumes `paper-daily-mvp_postgres-data` and `paper-daily-mvp_redis-data`, ports 8080/8000；
- isolated acceptance identifiers are fixed in Stage 0；
- RESEARCH：✅ complete；
- INNOVATE：✅ independent Production Compose selected；
- PLAN：✅ reconciled；
- EXECUTE：✅ complete in `96decec`；
- VERIFY：✅ isolated staging, regression and user acceptance complete；
- UPDATE PROCESS：✅ archived after durable context/plan reconciliation；
- 04D fresh RESEARCH is the next valid state；04D EXECUTE remains unapproved。

## Cursor Plan + RIPER-5 Guidance

Cursor/EXECUTE must import the numbered checklist from this file and implement only this phase. Stop if any architecture decision changes. Do not execute the Phase 04 umbrella or 04D simultaneously。

Implementation, validation, execution commit `96decec`, user confirmation and UPDATE PROCESS archival are complete。

**Next Step**：enter fresh Phase 04D RESEARCH using `process/features/paper-daily-mvp/active/phase_04d_launch_validation_PLAN_11-08-26.md`. This archived plan is historical evidence and must not be selected for EXECUTE again。
