# Single-Server Launch Checklist

Use this checklist with `docs/deployment.md`, `docs/operations.md` and `docs/incident-response.md`.

## Supply Chain

- [ ] `pnpm install --frozen-lockfile` succeeds.
- [ ] Node full-tree audit: Critical 0, High 0.
- [ ] Node production audit: Critical 0, High 0.
- [ ] Python lock vulnerabilities: 0.
- [ ] API image: Critical 0, High 0.
- [ ] Web image: Critical 0, High 0.
- [ ] PostgreSQL image: Critical 0, High 0.
- [ ] Redis image: Critical 0, High 0.
- [ ] Caddy image: Critical 0, High 0.
- [ ] Pinned Trivy scanner and database digests/freshness recorded.
- [ ] No waiver, ignore, VEX or severity downgrade used.

## Runtime Identity

- [ ] Python 3.12.x, Node 24.18.1, PostgreSQL 16.x, Redis 7.4 and Caddy 2.11.4 confirmed.
- [ ] Caddy build-info reports `paper-daily.local/caddy-build`, Go 1.26.5, Caddy v2.11.4, x/net v0.56.0, x/text v0.39.0 and gRPC v1.82.1.
- [ ] Caddy sorted `list-modules --packages` exactly matches the locked 134-line inventory.
- [ ] Web runtime has no npm, npx, Corepack, pnpm or Yarn.
- [ ] Only Caddy publishes host ports.
- [ ] File-backed Secrets are outside the repository and direct Secret environment variables are absent.
- [ ] Server `CELERY_VISIBILITY_TIMEOUT_SECONDS=3600`.
- [ ] `ARXIV_LIVE_ENABLED=false`.

## Application

- [ ] Migration runs repeatedly and remains at `20260801_0007`.
- [ ] `/health/live` is 200.
- [ ] `/health/ready` is 200.
- [ ] Public `/metrics` is 404; internal `/metrics` is 200.
- [ ] Production API docs are 404.
- [ ] HTTP redirects to HTTPS.
- [ ] HSTS/CSP/Permissions-Policy/X-Content-Type-Options/X-Frame-Options/Referrer-Policy are present.
- [ ] Client `X-Request-ID` is replaced.
- [ ] Request body 65536 reaches application handling and 65537 returns 413 without mutation.
- [ ] Secure host-only Session Cookie verified.

## Regression and Accessibility

- [ ] Lint, typecheck, unit/contract tests, all guarded integrations, OpenAPI drift and build pass.
- [ ] Full Chromium suite passes.
- [ ] Production HTTPS suite passes.
- [ ] Accessibility serious/critical violations: 0.
- [ ] Skip link, visible focus and keyboard-only flows pass.
- [ ] 390px layouts have no horizontal overflow.

## Recovery Evidence

The Phase 04D acceptance environment—not the server—must have proved:

- [ ] fixture-only Crossref/OpenAlex/arXiv 429/503/timeout isolation;
- [ ] existing `subscription.match` received before SIGKILL;
- [ ] exit 137 observed only on the labeled acceptance worker;
- [ ] same task ID redelivered and completed;
- [ ] duplicate Match/Feed rows remain zero;
- [ ] Redis readiness 503→200;
- [ ] PostgreSQL readiness 503→200;
- [ ] migration replay and strict acceptance counts/checkpoints preserved.

## Compliance

- [ ] Database/API/UI/Redis/Celery/log/evidence scans report zero prohibited or Secret findings.
- [ ] Retained screenshots contain fixture-only content.
- [ ] No raw service logs, cookies, CSRF, passwords, contact emails, full URLs/query strings or private TLS material retained.
- [ ] Current development runtime remained unchanged under Runtime Option A.

## Data Protection Decision

- [ ] Decision maker has read and accepts: there is no backup, restore, retention, encryption, disaster-recovery, RPO or RTO capability.
- [ ] Permanent data loss from host/volume failure is understood.
- [ ] Deployment is described as single-server ready only, not disaster-recovery ready.

## Final Decision

- [ ] **APPROVE** single-server readiness with the no-backup boundary.
- [ ] **REJECT / HOLD** and record the blocking reason.

Do not start or promote the server until exactly one final decision is recorded.
