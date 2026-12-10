# syntax=docker/dockerfile:1

FROM golang:1.22-alpine AS builder

WORKDIR /src
COPY go.mod ./
COPY cmd ./cmd
COPY internal ./internal

RUN mkdir -p /data \
    && CGO_ENABLED=0 GOOS=linux go build -trimpath -ldflags="-s -w" -o /out/zhishu-relay ./cmd/zhishu-relay

FROM scratch

COPY --from=builder /out/zhishu-relay /zhishu-relay
COPY --from=builder --chown=65532:65532 /data /data

USER 65532:65532
ENV ZHISHU_LISTEN_ADDR=:8787 \
    ZHISHU_DATA_DIR=/data \
    ZHISHU_MAX_STORAGE_MB=512 \
    ZHISHU_MAX_TTL_HOURS=168 \
    ZHISHU_SWEEP_INTERVAL=5m

VOLUME ["/data"]
EXPOSE 8787

ENTRYPOINT ["/zhishu-relay"]
