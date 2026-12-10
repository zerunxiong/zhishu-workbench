# Zhishu Relay Go (`relay-go`)

零第三方依赖（仅 Go 1.22+ 标准库）、单静态二进制、低内存占用的商业级知识中继服务端，专为**直接丢到借来的闲置小服务器**运行而设计。

核心特性：

- **零外部依赖 & 无 CGo**：`CGO_ENABLED=0` 单文件交叉编译，不依赖 SQLite/C 库/Redis，可直接丢到任意 Linux/Windows 机器运行。
- **100% 兼容 V1 协议 (`cloudflare/worker.js`)**：支持当前 Python 桌面端、iPhone PWA、Android 客户端无缝切换，无需改客户端协议。
- **Zero-Trust E2EE 盲传端点 (`/api/v1/e2ee/*`)**：面向借用服务器场景，强制校验 `schema_version=1` 与 `enc=aes-256-gcm`（严禁 `enc=none` 降级），支持 `ZHISHU_REQUIRE_E2EE=true` 一键关闭明文 V1 投递。
- **物理阅后即焚 & 防爆盘**：`ack` 确认后立刻 `os.Remove` 物理删除密文与 Blob；后台清道夫按 TTL 物理扫盘，过期读取直接清理并返回 `410 Gone`；全局 `ZHISHU_MAX_STORAGE_MB` 磁盘硬配额超限返回 `507 Insufficient Storage`。
- **安全基线**：SHA-256 归一化 + `crypto/subtle.ConstantTimeCompare` 恒定时间 Bearer 鉴权、启动强制要求非空 `ZHISHU_API_TOKEN`、按 `X-Device-Id` / IP 令牌桶限流、零敏感日志（绝不记录 Token/Header/Query/明文荷载）。

---

## 一、一条命令编译与测试

需要 Go 1.22+（或 Docker）。

### 本地编译与单测

```bash
cd relay-go
go test -race -v ./...
CGO_ENABLED=0 go build -trimpath -ldflags="-s -w" -o zhishu-relay ./cmd/zhishu-relay
```

### 交叉编译到 Linux 借用小服务器（从 Windows / macOS）

```powershell
# PowerShell (Windows -> Linux amd64)
cd relay-go
$env:CGO_ENABLED = "0"
$env:GOOS = "linux"
$env:GOARCH = "amd64"
go build -trimpath -ldflags="-s -w" -o zhishu-relay-linux-amd64 ./cmd/zhishu-relay
```

```bash
# Linux / macOS -> Linux arm64
cd relay-go
CGO_ENABLED=0 GOOS=linux GOARCH=arm64 go build -trimpath -ldflags="-s -w" -o zhishu-relay-linux-arm64 ./cmd/zhishu-relay
```

### Docker 极简镜像（`scratch` 多阶段构建）

```bash
cd relay-go
docker build -t zhishu-relay:latest .
docker run -d --name zhishu-relay \
  -p 127.0.0.1:8787:8787 \
  -v zhishu-relay-data:/data \
  -e ZHISHU_API_TOKEN="$(openssl rand -hex 32)" \
  -e ZHISHU_REQUIRE_E2EE=true \
  -e ZHISHU_MAX_STORAGE_MB=512 \
  zhishu-relay:latest
```

---

## 二、丢到借用服务器 30 秒启动

1. 上传单二进制 `zhishu-relay` 到借用服务器（建议配合 Caddy / Nginx 提供 HTTPS 反向代理）。
2. 生成高熵 Bearer Token 并启动：

```bash
export ZHISHU_API_TOKEN="$(openssl rand -hex 32)"
export ZHISHU_LISTEN_ADDR="127.0.0.1:8787"
export ZHISHU_DATA_DIR="./data"
export ZHISHU_REQUIRE_E2EE="true"       # 借用服务器强烈建议开启，拒绝未加密明文 /api/push
export ZHISHU_MAX_STORAGE_MB="512"
export ZHISHU_MAX_TTL_HOURS="168"
./zhishu-relay
```

3. 生产常驻推荐参考 [`deploy/zhishu-relay.service.example`](./deploy/zhishu-relay.service.example) 配置 systemd（非 root 运行 + 64 MiB 内存上限 + 只读根文件系统保护）。

---

## 三、环境变量清单

| 变量 | 必填 | 默认值 | 说明 |
|---|---|---|---|
| `ZHISHU_API_TOKEN` | **是** | 无（为空拒绝启动） | Bearer 鉴权密钥，建议至少 32 字节随机高熵字符串 |
| `ZHISHU_LISTEN_ADDR` | 否 | `:8787` | 监听地址（反代后建议 `127.0.0.1:8787`） |
| `ZHISHU_DATA_DIR` | 否 | `./data` | 本地持久化目录（`meta/`、`assets/`、`e2ee/`，权限 `0700`） |
| `ZHISHU_REQUIRE_E2EE` | 否 | `false` | 设为 `true` 时，`POST /api/push` 直接返回 `403 Forbidden` (`e2ee_required`)，仅允许 `/api/v1/e2ee/*` 密文盲传 |
| `ZHISHU_MAX_STORAGE_MB` | 否 | `512` | 全局磁盘硬配额（MB），超限返回 `507 Insufficient Storage` |
| `ZHISHU_MAX_TTL_HOURS` | 否 | `168` | 最大允许留存时长（小时，默认 7 天）；客户端传入更长的 `expires_at` 会被强制钳制 |
| `ZHISHU_DEFAULT_TTL_HOURS` | 否 | `24` | 客户端未提供 `expires_at` 时的默认留存时长（自动不超过 `ZHISHU_MAX_TTL_HOURS`） |
| `ZHISHU_SWEEP_INTERVAL` | 否 | `5m` | 后台物理 TTL 清道夫扫描周期（Go duration 格式，如 `5m`、`30s`） |
| `ZHISHU_ALLOWED_ORIGIN` | 否 | 空（不输出 CORS） | 可选 CORS 允许来源（如 `https://pwa.example.com` 或 `*`） |
| `ZHISHU_RATE_LIMIT_RPS` | 否 | `20` | 单设备/单 IP 令牌桶补充速率（请求/秒） |
| `ZHISHU_RATE_LIMIT_BURST` | 否 | `40` | 单设备/单 IP 突发令牌容量 |
| `ZHISHU_TRUST_PROXY` | 否 | `false` | 位于可信反代（Caddy/Nginx）后时设为 `true` 以读取 `X-Forwarded-For` / `X-Real-IP` |

---

## 四、HTTP API 路由总览

所有 `/api/*` 路由（含 `/api/health` 与 `/api/asset/{key}`）均强制要求 `Authorization: Bearer <ZHISHU_API_TOKEN>`。客户端推荐携带 `X-Zhishu-Protocol: 1` 与 `X-Device-Id: <random-uuid>`。

### 1. V1 兼容路由（对齐 `cloudflare/worker.js`）

| 方法与路径 | 说明 |
|---|---|
| `GET /api/health` | 返回 `{ ok, service: "zhishu-relay-go", protocol: 1, require_e2ee, ts, storage_used_bytes, storage_limit_bytes }` |
| `POST /api/push` | JSON 或 Multipart 投递（图片 `<= 8 MiB`，仅 `png/jpg/webp/gif`）；当 `ZHISHU_REQUIRE_E2EE=true` 时返回 `403` |
| `GET /api/pull?limit=50` | 拉取待处理队列（默认/上限 100），按 `created_at ASC` 排序 |
| `POST /api/ack` | `{ ids: [...] }`，物理清理已拉取项及孤儿图片文件并回收配额 |
| `POST /api/sync/snapshot` | 同步 `cards`（含可选 `thumb_base64`）与 `schedules` 快照 |
| `GET /api/mobile/feed` | 返回最新 30 条 `mobile_cards`（`items` 与 `results` 双字段兼容） |
| `GET /api/mobile/schedule` | 返回按 `start_at ASC` 排序的 `mobile_schedules` |
| `GET /api/asset/{key}` | 严格路径防穿越校验后返回图片及正确 `Content-Type` |

### 2. Zero-Trust E2EE 盲传路由（对齐架构规格 §7.3）

| 方法与路径 | 说明 |
|---|---|
| `POST /api/v1/e2ee/push` | 支持 JSON 信封或 Multipart（`envelope` JSON + 加密二进制 `blob`，总计 `<= 12 MiB`）。强制校验 `schema_version == 1`、`enc == "aes-256-gcm"`（拒绝 `enc == "none"`）、`nonce`/`aad`/`ciphertext`（或 `blob`）非空，并钳制 `expires_at <= now + ZHISHU_MAX_TTL_HOURS` |
| `GET /api/v1/e2ee/pull?limit=50` | 仅返回未过期的密文记录与路由元数据 |
| `GET /api/v1/e2ee/blob/{id}` | 下载加密二进制 Blob（`application/octet-stream`）；若已过期立刻物理删除文件并返回 `410 Gone` |
| `POST /api/v1/e2ee/ack` | `{ ids: [...] }`，立刻 `os.Remove` 物理删除 `.json` 密文与 `.blob` 文件并原子回收磁盘配额 |

---

## 五、安全模型与诚实边界

1. **三层防护相互独立**：
   - **TLS (HTTPS)**：防传输链路窃听与中间人篡改（生产部署务必经 Caddy/Nginx 终结 TLS，禁止公网裸奔明文 HTTP）。
   - **Bearer Token**：中继门禁，防陌生人滥用磁盘或探测接口，但**不是**端到端加密。
   - **客户端 AES-256-GCM E2EE**：真正的隐私屏障。借用服务器（及其宿主机管理员）无法读取正文、图片与密钥，仅可见密文体积、投递时间戳、TTL 与路由 ID。
2. **元数据可见性透明声明**：中继虽不解密荷载，但宿主机仍可观测到请求到达时间、密文包大小、来源 IP 与 `X-Device-Id` 频次；本服务不宣称提供 Tor 级流量匿名性。
3. **零敏感日志**：内置 `log/slog` 仅记录 HTTP 方法、无 Query 路径、状态码、字节数与耗时，绝不打印 `Authorization`、Token、Query 参数或荷载内容。
