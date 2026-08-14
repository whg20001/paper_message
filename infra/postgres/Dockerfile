# syntax=docker/dockerfile:1.7
FROM postgres:16-alpine@sha256:57c72fd2a128e416c7fcc499958864df5301e940bca0a56f58fddf30ffc07777 AS prepare

RUN rm -f /usr/local/bin/gosu /usr/local/bin/su-exec && \
    apk add --no-cache su-exec=0.3-r0 && \
    cp /sbin/su-exec /usr/local/bin/gosu && \
    rm -rf /var/cache/apk/*

FROM scratch AS production
COPY --from=prepare / /

ENV LANG=en_US.utf8 \
    PG_MAJOR=16 \
    PG_VERSION=16.14 \
    PGDATA=/var/lib/postgresql/data \
    PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin

VOLUME ["/var/lib/postgresql/data"]
EXPOSE 5432
STOPSIGNAL SIGINT
ENTRYPOINT ["docker-entrypoint.sh"]
CMD ["postgres"]
