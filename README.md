# 知枢工作台 2.0 · Zhishu Knowledge Studio

> 多平台知识脱水 · 5:5 正反思辨 · GTD 行动落地 · 本地优先的三端轻量联动

知枢把散落在视频、文章、收藏夹、剪贴板和群聊里的信息，整理成**能速读、能核查、能执行、能带走**的本地知识资产。

Windows 桌面端负责知识引擎与长期存储；iPhone PWA 和 Android 原生端负责速读、投递与日程；Cloudflare 或 `relay-go` 只在你主动启用时承担队列与快照中转。

## 文档入口

- **[客户使用手册](docs/release/USER_MANUAL.md)**：安装、30 秒上手、核心工作流、三端配置、备份与 FAQ。
- **[v2.0.0 发布说明](docs/release/RELEASE_NOTES_v2.0.md)**：功能清单、升级说明与当前边界。
- **[Boss 5 分钟验收清单](docs/release/BOSS_ACCEPTANCE_CHECKLIST.md)**：桌面、核心链路、三端、合规与发售决策。
- **[隐私政策](PRIVACY.md)** · **[开源与使用条款](TERMS.md)** · **[MIT License](LICENSE)**

## 核心能力

| 模块 | 已实现的仓库能力 |
|---|---|
| 知识总览 | Bento / 紧凑列表、Light / Dark / 跟随系统、密度分档、娱乐预览隔离、搜索筛选与 `Ctrl+K` 指令面板。 |
| 多源收录 | Quick Ingest 接收链接、分享口令、群通知和本地文件；渠道适配覆盖抖音、B 站、公众号、网页、小红书、知乎、YouTube、X、Facebook 等。 |
| 搬运分拣台 | 来源容器、条目流、详情 / 待搬箱三栏；先预览筛选，再单条或批量确认入库。 |
| 跨端剪贴板 | 每 15 秒轮询 TieZ 与 Windows / 搜狗云剪贴板，分类降噪；本地隐私盾拦截识别到的验证码、密钥、密码等信息。 |
| 落地工作台 | 可调 5:5 分栏、事实核查与反方边界、SOP 拆解、方案评估、跨篇专题合成、Markdown 交付物。 |
| GTD | 步骤勾选、送入收集箱、步骤转串行项目、情境 / 精力 / 项目筛选与准备事项联动。 |
| 群秘书 | 微信合并文本、OneBot 只读 JSON、结构化 Turns；区分正式日程与准备截止，识别改期并导出 RFC-5545 `.ics`。 |
| 设置中心 | 基础分类、平台规则、媒体抽帧、模型路由、界面偏好、云端与移动端六区；脱敏导出与安全导入。 |

## 技术架构

```text
┌──────────────────────────────────────────────────────────┐
│ Windows：Rust + Tauri 2 壳 / 系统 WebView2 / 托盘 / 更新 │
└──────────────────────────┬───────────────────────────────┘
                           │ 本机 IPC + 动态端口 + Token
┌──────────────────────────▼───────────────────────────────┐
│ Python 本地引擎：HTTP 服务、异步队列、适配器、脱水、GTD │
│ SQLite + Markdown Vault + 本地资产                        │
└──────────────────────────▲───────────────────────────────┘
                           │ 可选：投递队列 / 速读与日程快照
          ┌────────────────┴─────────────────┐
          │ Cloudflare Worker + D1 / 可选 R2 │
          │ 或 relay-go + AES-256-GCM E2EE   │
          └────────────────▲─────────────────┘
                           │ HTTPS + Bearer；E2EE 模式另加密内容
             ┌─────────────┴──────────────┐
             │ iPhone PWA / Android 原生端│
             └────────────────────────────┘
```

- **桌面知识默认留在本机**：主库、分拣库、笔记、交付文档和资产都在 `data/`。
- **BYOK 按需增强**：无 API Key 可使用示范卡、本地收录、检索、步骤、GTD 与本地日程规则；实时 AI 脱水 / 思辨由用户自配模型服务。
- **同步边界清晰**：Relay 不同步整个 SQLite 或 Vault，只承担手机投递队列及桌面主动推送的速读 / 日程快照。

## 目录地图

| 路径 | 说明 |
|---|---|
| `khub/` | 本地 HTTP 服务、后台 Worker、平台适配器、脱水与分拣、5:5 工作台、GTD、群秘书、设置 Schema 和桌面前端。 |
| `desktop-tauri/` | Rust + Tauri 2 Windows 壳、单实例、托盘、本地进程协调、HTTP 代理与 Updater 配置。 |
| `android/` | Kotlin / Jetpack Compose 原生 App，含系统分享、Room 离线队列、WorkManager、Keystore、E2EE 与宽屏双栏。 |
| `cloudflare/` | Worker、D1 Schema、可选 R2 资产存储、iPhone PWA、Wrangler 配置与 iOS 使用指南。 |
| `relay-go/` | Go 标准库静态中继，兼容 V1 协议，提供 AES-256-GCM E2EE、TTL 物理清理、限流和磁盘配额。 |
| `scripts/` | 便携 Python 装配、桌面构建、Cloudflare 部署、Android 检查与 Windows 签名脚本。 |
| `docs/` | 发布更新、商业化蓝图、平台接入与本次客户 / 验收文档。 |
| `docs/release/` | 客户手册、v2.0.0 发布说明、Boss 验收清单。 |
| `khub_main.py` | Python CLI：`serve`、`ingest`、`status`、`sync`、`test`。 |
| `requirements-bundle.txt` | 精简本地运行时核心依赖；浏览器自动化、OCR、Whisper 与模型权重按需另装。 |

## 快速开始

### 方式一：作为用户安装

从 [GitHub Releases](https://github.com/zerunxiong/zhishu-workbench/releases/latest) 获取 Windows NSIS 安装包，按 [客户使用手册](docs/release/USER_MANUAL.md) 完成安装。当前自动发布链路明确产出 NSIS；绿色 ZIP 应以发布方单独提供并验收的便携资产为准。

首次启动可直接体验 3 张示范卡，不必先注册或填写 API Key。

### 方式二：从源码运行 Python 本地引擎

建议使用 Python 3.12，在仓库根目录执行：

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-bundle.txt
python khub_main.py serve --open
```

`--open` 会打开独立应用窗口；本地服务默认使用回环地址与可用端口。精简依赖满足本地服务、存储、图像处理和视频抽帧，其他抓取 / OCR / 转写能力按需安装。

常用 CLI：

```powershell
python khub_main.py status
python khub_main.py sync
python khub_main.py ingest "https://example.com/article"
python khub_main.py test
```

### 方式三：运行或构建 Rust 桌面壳

需要 Rust、MSVC 构建工具、WebView2 与 Tauri CLI。先检查环境，再运行开发模式：

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\rust-desktop.ps1 -Action doctor
powershell -ExecutionPolicy Bypass -File .\scripts\rust-desktop.ps1 -Action run
```

一步装配便携 Python 并构建安装包：

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\rust-desktop.ps1 `
  -Action bundle -WithPortablePython
```

产物位于 `desktop-tauri/src-tauri/target/release/bundle/`。完整签名、更新密钥与 Release 流程见 [RELEASE_AND_UPDATER.md](docs/RELEASE_AND_UPDATER.md)。

### Android 开发验证

```powershell
Set-Location android
.\gradlew.bat testDebugUnitTest
.\gradlew.bat assembleDebug
Set-Location ..
```

正式 Release 还需仓库外签名配置和发布门禁，详见 [Boss 验收清单](docs/release/BOSS_ACCEPTANCE_CHECKLIST.md) 与 [商业化分发蓝图](docs/COMMERCIAL_BLUEPRINT.md)。

### 部署 Cloudflare 自选中继

需要 Node.js / npx 与 Cloudflare 账号：

```powershell
.\scripts\deploy-cloudflare.ps1 -Action login
.\scripts\deploy-cloudflare.ps1 -Action deploy
.\scripts\deploy-cloudflare.ps1 -Action deploy-pwa
```

脚本协助创建 D1、初始化 Schema、保存 API Token、部署 Worker / Pages 并测试健康检查。Cloudflare 免费额度可用于个人自建，但实际配额、费用和网络可达性以账号与当时政策为准。移动端手工配置见 [iPhone PWA 指南](cloudflare/ios-shortcut-guide.md)。

### 构建 `relay-go`

需要 Go 1.22+：

```powershell
Set-Location relay-go
go test -race -v ./...
$env:CGO_ENABLED = "0"
go build -trimpath -ldflags="-s -w" -o zhishu-relay.exe ./cmd/zhishu-relay
Set-Location ..
```

生产部署应配置 HTTPS、高熵 `ZHISHU_API_TOKEN`、存储配额与 TTL；借用服务器建议强制 `ZHISHU_REQUIRE_E2EE=true`。完整环境变量、Docker 与 systemd 示例见 [relay-go/README.md](relay-go/README.md)。

## 本地数据与备份

```text
data/
├── khub.db                 # 主知识库、步骤、GTD 与队列
├── triage.sqlite3          # 分拣容器与条目
├── settings.json           # 本机设置；含秘密时需妥善保护
├── backups/                # 界面创建的数据库备份
└── vault/
    ├── docs/               # 单篇脱水笔记
    ├── deliverables/       # 核查、评估、拆解交付物
    ├── topics/             # 专题综述
    └── assets/             # 关键帧与配图
```

迁移前请从托盘选择“彻底退出知枢”，再复制**整个 `data/` 目录**。仅复制主数据库或导出脱敏配置，都不等于完整备份。

可选脱敏遥测默认关闭；模型请求、网页抓取、更新与中继只有在对应功能启用时产生网络请求。详见 [隐私政策](PRIVACY.md)。

## 商业化状态说明

《[商业化分发蓝图](docs/COMMERCIAL_BLUEPRINT.md)》定义了 BYOK 免费 / 买断与 Pro 订阅的方向，但**蓝图不是已上线的授权或支付系统**。当前仓库也未实现 iPhone 一键配对码导入；PWA 使用 Relay URL + API Token 手动配置。

正式发售前请完成 [Boss 验收清单](docs/release/BOSS_ACCEPTANCE_CHECKLIST.md) 中的代码签名、Android 签名、中继部署、支付 / 授权与商务决策，不要将规划能力写成现有功能。

## 许可

代码以 [MIT License](LICENSE) 发布，版权归 Copyright (c) 2026 zerunxiong / Knowledge Studio。使用、修改与再分发请保留版权和许可声明，并遵守第三方平台及模型服务商条款。
