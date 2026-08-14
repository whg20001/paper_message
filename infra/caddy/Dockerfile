# syntax=docker/dockerfile:1.7
FROM golang:1.26.5-alpine3.24@sha256:0178a641fbb4858c5f1b48e34bdaabe0350a330a1b1149aabd498d0699ff5fb2 AS build

ARG CADDY_COMMIT=e2eee6a7fce366321294c9c2a79f3146891dcbdf
ARG CADDY_VERSION=v2.11.4
ARG CADDY_MAIN_SHA256=ac320c3ac47ad8abed7a0d2595639d78f9ff55cf1dba8494a66cd8851c5d076e
ARG CADDY_STANDARD_IMPORTS_SHA256=207228f0ff1537602d5e1ba12e91d48928c2e91d808df0c418267c10137602d1
ARG CADDY_MODULE_SUM='h1:XKxkMTgNSizEvKG6QHue6cAsFOteU2qA61w2tKkCWi0='
ARG CADDY_GOMOD_SUM='h1:zXCl032uTaF5/TpgU38axqFD41jqzxomTDNqK7BzMeI='
ARG WRAPPER_MODULE=paper-daily.local/caddy-build
ARG X_NET_VERSION=v0.56.0
ARG X_TEXT_VERSION=v0.39.0
ARG GRPC_VERSION=v1.82.1

ENV CGO_ENABLED=0 \
    GOPROXY=https://proxy.golang.org \
    GOSUMDB=sum.golang.org

WORKDIR /src
ADD --checksum=sha256:a593bd7077c76102ca76d19287a5e247d4e359dd67eddbc933f865afd3c131eb \
    https://codeload.github.com/caddyserver/caddy/tar.gz/e2eee6a7fce366321294c9c2a79f3146891dcbdf \
    /tmp/caddy.tar.gz
RUN tar -xzf /tmp/caddy.tar.gz --strip-components=1 -C /src && \
    rm /tmp/caddy.tar.gz && \
    test -s go.mod && \
    test -s go.sum && \
    test -s cmd/caddy/main.go && \
    test -s modules/standard/imports.go && \
    echo "${CADDY_MAIN_SHA256}  cmd/caddy/main.go" | sha256sum -c - && \
    echo "${CADDY_STANDARD_IMPORTS_SHA256}  modules/standard/imports.go" | sha256sum -c -

WORKDIR /build/caddy
RUN cp /src/cmd/caddy/main.go ./main.go && \
    echo "${CADDY_MAIN_SHA256}  main.go" | sha256sum -c - && \
    go mod init "${WRAPPER_MODULE}" && \
    go get "github.com/caddyserver/caddy/v2@${CADDY_VERSION}" && \
    grep -Fqx "github.com/caddyserver/caddy/v2 ${CADDY_VERSION} ${CADDY_MODULE_SUM}" go.sum && \
    grep -Fqx "github.com/caddyserver/caddy/v2 ${CADDY_VERSION}/go.mod ${CADDY_GOMOD_SUM}" go.sum && \
    go get \
      "golang.org/x/net@${X_NET_VERSION}" \
      "golang.org/x/text@${X_TEXT_VERSION}" \
      "google.golang.org/grpc@${GRPC_VERSION}" && \
    go mod tidy && \
    go mod verify && \
    test "$(find . -maxdepth 1 -type f | sed 's#^./##' | LC_ALL=C sort | tr '\n' ' ')" = "go.mod go.sum main.go " && \
    test ! -e go.work && \
    test ! -e vendor && \
    ! grep -Eq '^(replace|exclude)([[:space:]]|\()' go.mod && \
    test -z "$(go list -m -f '{{if .Replace}}{{.Path}} => {{.Replace.Path}}{{end}}' all)" && \
    test "$(go list -m -f '{{.Path}}')" = "${WRAPPER_MODULE}" && \
    test "$(go list -m -f '{{.Version}}' github.com/caddyserver/caddy/v2)" = "${CADDY_VERSION}" && \
    test "$(go list -m -f '{{.Version}}' golang.org/x/net)" = "${X_NET_VERSION}" && \
    test "$(go list -m -f '{{.Version}}' golang.org/x/text)" = "${X_TEXT_VERSION}" && \
    test "$(go list -m -f '{{.Version}}' google.golang.org/grpc)" = "${GRPC_VERSION}" && \
    grep -Fqx "github.com/caddyserver/caddy/v2 ${CADDY_VERSION} ${CADDY_MODULE_SUM}" go.sum && \
    grep -Fqx "github.com/caddyserver/caddy/v2 ${CADDY_VERSION}/go.mod ${CADDY_GOMOD_SUM}" go.sum && \
    mkdir -p /out && \
    go build -trimpath -buildvcs=false \
      -ldflags "-s -w -X github.com/caddyserver/caddy/v2.CustomVersion=${CADDY_VERSION}" \
      -o /out/caddy .

COPY infra/caddy/modules-v2.11.4.txt /expected-modules.txt
RUN test "$(sha256sum /expected-modules.txt | cut -d' ' -f1)" = "a1c284daaf8de92b91c54b8fbe2f7fc4c2ce5ed810d1405b28cc6bf27a5db722" && \
    test "$(wc -l < /expected-modules.txt)" = "134" && \
    test "$(/out/caddy version | awk '{print $1}')" = "${CADDY_VERSION}" && \
    /out/caddy build-info | awk -F '\t' -v module="${WRAPPER_MODULE}" '$1 == "path" && $2 == module { found=1 } END { exit !found }' && \
    /out/caddy build-info | awk -F '\t' -v module="${WRAPPER_MODULE}" '$1 == "mod" && $2 == module && $3 == "(devel)" { found=1 } END { exit !found }' && \
    /out/caddy build-info | awk -F '\t' '$1 == "go" && $2 == "go1.26.5" { found=1 } END { exit !found }' && \
    /out/caddy build-info | awk -F '\t' -v version="${CADDY_VERSION}" '$1 == "dep" && $2 == "github.com/caddyserver/caddy/v2" && $3 == version { found=1 } END { exit !found }' && \
    /out/caddy build-info | awk -F '\t' -v version="${X_NET_VERSION}" '$1 == "dep" && $2 == "golang.org/x/net" && $3 == version { found=1 } END { exit !found }' && \
    /out/caddy build-info | awk -F '\t' -v version="${X_TEXT_VERSION}" '$1 == "dep" && $2 == "golang.org/x/text" && $3 == version { found=1 } END { exit !found }' && \
    /out/caddy build-info | awk -F '\t' -v version="${GRPC_VERSION}" '$1 == "dep" && $2 == "google.golang.org/grpc" && $3 == version { found=1 } END { exit !found }' && \
    /out/caddy list-modules --packages | LC_ALL=C sort > /actual-modules.txt && \
    test "$(wc -l < /actual-modules.txt)" = "134" && \
    grep -Fqx '  Standard modules: 132' /actual-modules.txt && \
    ! grep -Fq 'Non-standard modules:' /actual-modules.txt && \
    ! grep -Fq 'Unknown modules:' /actual-modules.txt && \
    cmp /expected-modules.txt /actual-modules.txt

FROM alpine:3.24@sha256:28bd5fe8b56d1bd048e5babf5b10710ebe0bae67db86916198a6eec434943f8b AS runtime-files
RUN apk add --no-cache ca-certificates=20260611-r0 && \
    mkdir -p /rootfs/config /rootfs/data /rootfs/etc/ssl/certs /rootfs/srv /rootfs/usr/bin && \
    cp /etc/ssl/certs/ca-certificates.crt /rootfs/etc/ssl/certs/ca-certificates.crt && \
    printf 'root:x:0:0:root:/root:/sbin/nologin\n' > /rootfs/etc/passwd && \
    printf 'root:x:0:\n' > /rootfs/etc/group
COPY --from=build /out/caddy /rootfs/usr/bin/caddy

FROM scratch AS production
COPY --from=runtime-files /rootfs/ /

LABEL org.opencontainers.image.title="Caddy" \
      org.opencontainers.image.version="v2.11.4" \
      org.opencontainers.image.source="https://github.com/caddyserver/caddy" \
      org.opencontainers.image.revision="e2eee6a7fce366321294c9c2a79f3146891dcbdf" \
      org.opencontainers.image.licenses="Apache-2.0" \
      org.opencontainers.image.description="Paper Daily Caddy 2.11.4 wrapper-module rebuild with pinned security dependency updates"

ENV XDG_CONFIG_HOME=/config \
    XDG_DATA_HOME=/data

WORKDIR /srv
EXPOSE 80 443 443/udp 2019
CMD ["caddy", "run", "--config", "/etc/caddy/Caddyfile", "--adapter", "caddyfile"]
