# Phase 04C：生产部署、安全边界与备份恢复

**Date**: 2026-08-11
**Complexity**: COMPLEX — Phase 04 subphase
**Status**: ⏳ PLANNED — Phase 04B verified/archived; fresh 04C RESEARCH and destructive-preflight review required
**Parent**: `phase_04_production_readiness_PLAN_31-07-26.md`
**Depends on**: Phase 04B `✅ VERIFIED`
**Execute anchor**: `process/features/paper-daily-mvp/active/phase_04c_production_deployment_backup_PLAN_11-08-26.md`
**Report target**: `process/features/paper-daily-mvp/reports/phase-04c-production-deployment-backup_REPORT_11-08-26.md`
**Harness target**: `process/features/paper-daily-mvp/reports/harness/phase-04c/`

## Overview

创建参数化 production Compose 和完全隔离的 staging 验收环境，加入 HTTPS、安全 headers、代理与 ASGI 双层 request-body cap、最小权限容器、Secret 文件加载、migration-before-start、备份/校验/加密/恢复。没有真实域名或远程备份目标时，不伪装真实上线，只证明配置与流程可在隔离环境工作。

## Phase Completion Rules

只有 Integration、Manual、Data Verification、Error Handling、User Confirmation 和 Phase 00–04B 回归全部通过时才可标记 `✅ VERIFIED`。

生产演练必须使用独立 Compose project、端口、卷、数据库和备份目录；不得触碰当前 `paper-daily-mvp` runtime。

## Scope

### In Scope

- `infra/docker-compose.prod.yml` 和 production image targets；
- dedicated migration service；
- staging/internal TLS 和参数化真实域名 TLS；
- HSTS、CSP、Permissions-Policy 等 headers；
- 64 KiB 全局 request-body cap（proxy + ASGI）；
- internal/edge/data 网络、resource/PID/cap/read-only/tmpfs hardening；
- Docker Secret/file-based configuration；
- encrypted PostgreSQL backup、retention、checksum、isolated restore；
- deployment/operations/backup/migration runbooks；
- isolated production smoke 基础脚本。

### Out of Scope

- 真实 DNS/VPS/证书签发变更；
- 多主机 HA 或远程对象存储集成；
- 持续 arXiv live；
- 最终全套故障注入和 launch sign-off（04D）。

## Approved Architecture Decisions

1. **Staging-first**：默认 profile 使用独立 project name、loopback alternate port、独立卷和 Caddy internal TLS。真实模式要求显式 domain/TLS contact。
2. **arXiv production fail closed**：production config 在没有未来批准合同前拒绝 `ARXIV_LIVE_ENABLED=true`。
3. **Body cap**：`REQUEST_BODY_MAX_BYTES=65536`；Caddy 在读完整 body 前拒绝，ASGI middleware 作为绕过代理时的第二道边界，统一安全 413 envelope。
4. **Migration service**：one-shot `migrate` 使用 production API image 执行 `alembic upgrade head`；API/worker/beat 等待 migration 成功，不在多个服务启动时竞态迁移。
5. **Network split**：reverse proxy/Web 使用 edge；API 跨 edge/data；worker/beat/Postgres/Redis 仅 data；数据库和 Redis 无 host port。
6. **Least privilege**：app services non-root、`cap_drop: ALL`、`no-new-privileges`、read-only root + required tmpfs；Postgres/Redis 仅保留必要可写 volume。
7. **Secret file loading**：production secrets 通过 mounted files 读取；不得进入 image、Compose rendered output、日志或报告。`.env` 只放非 secret knobs/secret file paths。
8. **Backup**：daily custom-format `pg_dump`，先加密后计算 SHA-256；默认 staging retention 7 days。加密 key 只从 Secret file 读取。
9. **Restore**：只允许新建且名称以 `_restore_test` 结尾的数据库；拒绝 runtime DB、默认 volume 或已存在非空目标。
10. **Security headers**：HSTS 仅 HTTPS profile；CSP 使用当前 Next.js production build 实测兼容的最小策略，不能为变绿而禁用全部限制。
11. **保留 04A 日志/metrics 边界**：production entrypoint 不得重新启用 Uvicorn raw access log；如 Caddy 增加 access log，必须验证 query/path IDs 脱敏。`/metrics` 继续只在 internal network 或显式受保护 route 可达，并保持 04A 精确低基数指标名。

## Touchpoints

```text
infra/docker-compose.prod.yml
infra/caddy/Caddyfile.prod
infra/backup/
apps/api/Dockerfile
apps/web/Dockerfile
apps/api/app/core/{config,middleware}.py
apps/api/app/validate_config.py
scripts/{backup,restore,smoke-production}.sh
docs/{deployment,operations,backup-restore,migrations,secrets}.md
.env.example
package.json
apps/api/tests/
apps/web/tests/e2e/
```

## Public Contracts

### Configuration

```text
ENVIRONMENT=production
PRODUCTION_DOMAIN=<required in real mode>
TLS_CONTACT_EMAIL=<required in real mode>
STAGING_TLS_INTERNAL=true|false
REQUEST_BODY_MAX_BYTES=65536
BACKUP_DIRECTORY=/var/backups/paper-daily
BACKUP_RETENTION_DAYS=7
BACKUP_ENCRYPTION_KEY_FILE=/run/secrets/backup_key
POSTGRES_PASSWORD_FILE=/run/secrets/postgres_password
CROSSREF_CONTACT_EMAIL_FILE=/run/secrets/crossref_contact
OPENALEX_API_KEY_FILE=/run/secrets/openalex_api_key
AUDIT_IP_HASH_KEY_FILE=/run/secrets/audit_ip_hash_key
ARXIV_LIVE_ENABLED=false
```

Required production values fail validation by variable name only; never print content.

### HTTP

- HTTP redirects to HTTPS in prod/staging TLS profile；
- `Strict-Transport-Security` only on HTTPS；
- `X-Content-Type-Options`, `X-Frame-Options`/`frame-ancestors`, `Referrer-Policy`, `Permissions-Policy`, CSP；
- request body above cap returns 413 before route logic and creates no session/audit/correction row；
- `/metrics` is reachable only on internal network or explicit protected monitoring route；
- API docs remain disabled in production。

### Backup CLI

```bash
./scripts/backup.sh --project <isolated-or-approved-project>
./scripts/restore.sh --backup <file> --target-db <name_ending_restore_test>
```

Output: safe stage/status/count/checksum filename only; never DB URL/password/key.

## Implementation Checklist

### Stage 0 — Target and Destructive Preflight

- [ ] Re-read `process/context/all-context.md`, `process/context/tests/all-tests.md`, parent plan and 04B report/harness; confirm current tracked worktree clean.
- [ ] Confirm no real domain/VPS/remote backup target was supplied; select isolated staging mode.
- [ ] Allocate unique project name, loopback port, volume names, restore DB and temp backup directory.
- [ ] Snapshot current runtime container/volume/database identifiers and forbid them in scripts.
- [ ] Confirm at least required disk headroom; do not run `docker system prune` automatically.
- [ ] Present exact destructive commands and cleanup behavior before implementation testing.

### Stage 1 — Production Compose, Secrets and Migration

- [ ] Add prod override using production Docker targets and dedicated `migrate` service.
- [ ] Add edge/data network segmentation, resource/PID limits and restart policy.
- [ ] Apply non-root/cap-drop/no-new-privileges/read-only/tmpfs where compatible.
- [ ] Add file-based secret loading with strict startup validation and redacted errors.
- [ ] Reject insecure production cookie/source host/arXiv-live combinations.
- [ ] Add Compose config tests proving DB/Redis have no host ports and secrets are not rendered as values.

### Stage 2 — HTTPS, Headers and Body Cap

- [ ] Add production Caddy config for real TLS and internal staging TLS.
- [ ] Add redirect, HSTS and tested security headers.
- [ ] Add Caddy request-body cap and ASGI streaming/counting middleware with stable 413 envelope.
- [ ] Test content-length, chunked body, missing content-length and boundary-size requests.
- [ ] Prove rejected requests cause zero route/session/audit/correction changes.
- [ ] Keep current local base Compose behavior unchanged.

### Stage 3 — Backup, Restore and Runbooks

- [ ] Add backup container/script using `pg_dump --format=custom` against an approved project.
- [ ] Encrypt output using a pinned available tool and key file; write SHA-256 and restrictive permissions.
- [ ] Implement retention with dry-run and path/project safety guards.
- [ ] Add restore script that creates only a new `_restore_test` DB, verifies checksum, decrypts and restores.
- [ ] Compare schema head, row counts and constraints; run read-only smoke against restored DB.
- [ ] Add deployment, secrets, migration, backup/restore and rollback/forward runbooks.

### Stage 4 — Isolated Staging Verification

- [ ] Build/up/migrate isolated prod profile without touching current runtime.
- [ ] Verify HTTPS/redirect/headers/cookies/body cap/internal metrics and network ports; prove public access logs do not retain query/path sentinels.
- [ ] Run backup → checksum → restore → row/constraint comparison.
- [ ] Stop/remove only isolated staging project and temporary restore DB/volume after evidence capture.
- [ ] Confirm current runtime counts, volumes and health are unchanged.
- [ ] Run Phase 00–04B representative regressions and receive user confirmation.

## Test Procedure

```bash
docker compose --env-file .env.staging \
  -p paper_daily_phase04c_acceptance \
  -f infra/docker-compose.yml \
  -f infra/docker-compose.prod.yml config

PROJECT_NAME=paper_daily_phase04c_acceptance ./scripts/smoke-production.sh
```

The smoke script must refuse project name `paper-daily-mvp` and any non-loopback host port in staging mode.

### Required Boundary Tests

- `65536` bytes accepted when route schema permits；
- `65537` bytes returns 413；
- chunked overflow returns 413；
- 413 response contains request ID but no body content；
- HTTP redirects to HTTPS；
- HTTPS session Cookie is `Secure`, `HttpOnly`, `SameSite=Lax`, `__Host-`；
- DB/Redis host-published ports count is zero；
- `/metrics` cannot be reached from public proxy unless explicitly protected；
- production API keeps raw Uvicorn access logging disabled; any edge access log passes query/path sentinel scans；
- all 04A metric names remain present internally with no resource-ID labels；
- production with arXiv live true fails startup before transport。

### Recovery Verification

```sql
SELECT version_num FROM alembic_version;
SELECT count(*) FROM users;
SELECT count(*) FROM papers;
SELECT count(*) FROM subscriptions;
SELECT count(*) FROM paper_source_records;
SELECT count(*) FROM audit_logs;
```

Compare source and restored target counts without printing user or metadata rows.

## Verification Evidence

Required:

- rendered Compose summary with secret values omitted；
- service users, caps, read-only, resources, networks and ports；
- TLS/headers/body-cap matrix；
- backup filename/checksum/size/permissions and restore duration；
- schema/row-count/constraint comparison；
- current runtime before/after invariants；
- negative guards for project/database/path misuse；
- runbooks and user confirmation。

## Acceptance Criteria

- [ ] Production profile uses production image targets and one migration service.
- [ ] Secrets are file-mounted and absent from image/config/log/report.
- [ ] HTTPS redirect, HSTS and security headers pass in isolated staging.
- [ ] Proxy and ASGI body caps agree and reject before mutation.
- [ ] DB/Redis are internal only; containers have bounded privileges/resources.
- [ ] Backup is encrypted, checksummed, retained and restorable to a new DB.
- [ ] Restore cannot target runtime or a non-test DB.
- [ ] Current base runtime remains unchanged and healthy.
- [ ] arXiv remains live-off.
- [ ] User explicitly confirms 04C.

## Blocker Rules

Block if a real domain/remote destination becomes mandatory without user input, scripts can target current runtime, TLS/body cap is untested, secrets appear in rendered config, backup cannot restore, container hardening breaks migrations/health, or production requires arXiv live.

## Blast Radius

Critical: proxy, Cookie, startup order, Secret loading, database migration and backup/restore. All dynamic proof must run in isolated staging only.

## Resume and Execution Handoff

- 04B is verified and archived at `process/features/paper-daily-mvp/completed/completed_phase_04b_admin_audit_compliance_PLAN_11-08-26.md`；execution commit `9463a32`.
- This file is the only valid 04C execute anchor.
- Before destructive verification, present exact isolated identifiers and cleanup plan.
- After verification: execution commit → UPDATE PROCESS → archive → select 04D.

## Cursor Plan + RIPER-5 Guidance

**Next Step**: enter fresh 04C RESEARCH, re-read the archived 04B plan/report/harness and current runtime, then present exact isolated project/database/volume/port/backup cleanup identifiers. Do not execute until this plan is reviewed and explicitly selected.
