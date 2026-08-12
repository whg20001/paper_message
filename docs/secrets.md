# Production Secrets

Production reads credentials from files mounted at fixed paths under `/run/secrets`. Secret values must not appear in `.env`, Compose environment, image layers, logs, reports or shell history.

## Required Files

- `postgres_password`
- `crossref_contact_email`
- `openalex_api_key`
- `audit_ip_hash_key` — at least 32 bytes

Host paths are configured through the corresponding `*_FILE` variables. Files must be outside the repository, regular files, non-empty, at most 4096 bytes and not world-readable.

## Local Docker Compose Ownership

File-backed Compose secrets are bind mounts. Local Compose does not implement `uid`, `gid` or `mode` remapping for a file source. Application containers run as UID/GID `10001:10001`; make the source file readable by that identity without making it world-readable.

A portable Docker-based ownership step is:

```bash
umask 077
mkdir -p /absolute/path/to/paper-daily-secrets
printf '%s' '<secret>' > /absolute/path/to/paper-daily-secrets/postgres_password
chmod 600 /absolute/path/to/paper-daily-secrets/postgres_password

docker run --rm \
  -v /absolute/path/to/paper-daily-secrets:/secrets \
  postgres:16-alpine@sha256:57c72fd2a128e416c7fcc499958864df5301e940bca0a56f58fddf30ffc07777 \
  sh -c 'chown 10001:0 /secrets/* && chmod 640 /secrets/*'
```

The Phase 04C smoke script creates only disposable staging Secrets under `/tmp`, applies the same ownership rule and never prints their values.

## Rotation

1. Write the replacement to a new temporary file with `umask 077`.
2. Validate its size and ownership.
3. Set owner/group to `10001:0` and mode `0640` through the pinned container command above.
4. Atomically replace the configured file.
5. Recreate services that consume it.
6. For PostgreSQL, coordinate the database role password change before replacing the application file.
7. Scan logs count-only; never display a matching line.

## Prohibited Locations

- the repository or build context
- `.env` values
- `process/` plans/reports/harness
- Dockerfile `ARG` or `ENV`
- shell command arguments that may appear in process listings
- Celery arguments/results or Redis values

Production startup rejects direct Secret environment variables and unsafe file paths.
