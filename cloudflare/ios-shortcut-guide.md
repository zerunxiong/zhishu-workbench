# 知枢 Bento iPhone PWA 使用指南

> 适用场景：家里只有 Windows 主机、外出只带 iPhone（无 Mac、无 $99 苹果开发者账号），实现 **1 秒分享投递、异地速读关键帧卡片、群秘书日程一键入日历，且永不掉签**。
>
> 本指南对应的移动端页面已统一为 **方案 C（Bento 现代灵动知识操作系统）**：深海钴蓝 `#2563EB` + 智识紫 `#7C3AED` 的 Bento 方格品牌图标，四大底部 Tab（速读 / 投递 / 日程 / 设置），Light / Dark 双主题。

---

## 一、0 元部署 Cloudflare 中转（约 5 分钟）

1. 登录 [Cloudflare Dashboard](https://dash.cloudflare.com/)（免费账号包含 D1 每日 500 万次读取、R2 10GB 存储、Workers 每日 10 万次请求）。
2. 在本机 `cloudflare/` 目录执行：
   ```bash
   npx wrangler login
   npx wrangler d1 create khub
   npx wrangler r2 bucket create khub-assets
   ```
3. 把返回的 `database_id` 填入 `cloudflare/wrangler.toml`，然后初始化表结构、配置密钥并部署：
   ```bash
   npx wrangler d1 execute khub --remote --file=./schema.sql
   npx wrangler secret put API_TOKEN
   npx wrangler deploy
   ```
4. **国内直连提示**：`*.workers.dev` 在国内常被干扰，建议绑定一个便宜的个人域名（自定义域 `relay.你的域名.com`），并把 `mobile-pwa/`（`index.html`、`manifest.json`、`icon.svg`）部署到 Cloudflare Pages，Worker 路由绑定该自定义域。

---

## 二、iPhone 免编译安装「知枢」PWA（永不掉签）

1. 用 iPhone **Safari** 打开部署好的 `mobile-pwa/index.html` 地址。
2. 点击底部中间「分享」图标 → 选择 **「添加到主屏幕」** → 确认。
3. 从桌面打开「知枢」图标：此时是**桌面级独立窗口体验**——无 Safari 地址栏、无工具栏，底部为四格 Bento 主导航（速读 / 投递 / 日程 / 设置），顶部与底部自动避让 iPhone 刘海与 Home 指示条（`viewport-fit=cover` + `env(safe-area-inset-*)`）。
4. 首次使用进入「设置」Tab，填入 Worker 域名与 `API_TOKEN`，点「保存配置」，再点「测试连接（GET /api/health）」看到 **连接成功（已鉴权）** 即完成。

> 说明：`icon.svg` 为矢量图标，iOS 会以主屏幕图标渲染；如需更细腻的桌面图标，可自行追加 192×192 / 512×512 的 PNG 到 `manifest.json` 的 `icons` 数组。

---

## 三、iOS「快捷指令」接入：分享菜单一键投递

无需 Xcode，系统原生分享菜单任意 App 内一键转发（小红书 / 抖音 / 公众号 / 截图）：

1. 打开 iPhone 自带 **「快捷指令」** App → 右上角 `+` 新建 → 命名为 **「分享到知枢」**。
2. 点击顶部名称下拉 → 开启 **「在共享表单中显示」**，接收类型勾选：**文本、URL、图像**。
3. 依次添加动作（**两种提交方式二选一**）：

   **方式 A · 文本 / 网址（JSON）**
   - **获取 URL 内容**：
     - URL：`https://你的域名/api/push`
     - 方法：`POST`
     - 请求头：`Authorization` = `Bearer 你的API_TOKEN`，`Content-Type` = `application/json`
     - 请求体：`JSON`，字段填 `text`（文本）或 `url`（网址）、`source_app` = `ios_shortcut`

   **方式 B · 图片（Multipart 表单，≤ 8 MiB）**
   - **判断是否有图像**：若「快捷指令的输入」包含图像，则用 **「获取 URL 内容」** 提交：
     - URL：`https://你的域名/api/push`
     - 方法：`POST`
     - 请求头：`Authorization` = `Bearer 你的API_TOKEN`（**不要**手动设 Content-Type，快捷指令会自动带 multipart 边界）
     - 请求体：`表单`，字段填 `text`（可选文字）、`image` = 快捷指令输入中的图像、`source_app` = `ios_shortcut`

   - 最后添加 **显示通知**：内容填 `已投递到知枢云端中转站`。

4. 图片上限为 **8 MiB**、仅 `png / jpg / webp / gif`；超大图会被 Worker 拒绝（返回 `413 image_too_large`），请先压缩。
5. 电脑端在「知枢工作台 → 设置 → 云端与移动端」填入相同域名与 Token，开机或手动同步即可自动拉回全部手机投递内容。

---

## 四、在 PWA 中速读关键帧卡片流 & 导出 .ics 写入日历

1. **速读 Tab**：拉取 `GET /api/mobile/feed`，顶部为 6 大受控分类胶囊 + 独立的「娱乐 · 隔离」胶囊（娱乐内容分区显示、不与知识主类混排）。卡片为 Bento 风格：来源胶囊、AI 短标题、一句话脱水结论、信息密度评分与更新时间；卡片带真实关键帧缩略图。
2. **关键帧图片鉴权**：`/api/asset/<key>` 受 Bearer Token 保护，页面会以 `Authorization: Bearer <token>` 异步取回并转为本地 blob URL 显示，普通 `<img>` 不会泄露鉴权；刷新/换列表时自动 `revokeObjectURL` 释放内存。
3. **卡片详情**：点击卡片弹出底部抽屉，查看分类 / 平台 / 来源子通道 / 摘要 / 密度，点「打开原始链接 ↗」外跳（仅放行 `http:` / `https:`）。
4. **日程 Tab**：拉取 `GET /api/mobile/schedule`，以时间线区分「正式日程」与「前置准备」两类卡片。点击顶部 **「导出 .ics 到 iPhone 日历」**，会按 RFC-5545 转义规范生成 `.ics` 并触发下载；在 iPhone Safari 中打开下载文件即可一键把日程写入系统日历。

---

## 五、离线与投递的边界

- **1 秒投递**定义为「粘贴 / 分享后 1 秒内得到本机已受理反馈」，不是承诺 1 秒完成联网抓取、转写或 AI 脱水。
- **网络失败自动暂存**：投递失败或离线时，原文与图片会暂存到本机 `localStorage` 待重试队列，可在「投递」Tab 一键重发或删除；不要把「静态 Pages 已打开」误报为「后端已收到」。
- 密钥仅保存在本机 Safari `localStorage`，不进入静态资源、日志或截图；生产环境务必为 Worker 配置高强度 `API_TOKEN`。
