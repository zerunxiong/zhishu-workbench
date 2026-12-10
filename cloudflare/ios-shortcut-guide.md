# 知枢 V2 零成本云中转 & 无 Mac iPhone 指南

> 适用场景：家里只有 Windows 主机、外出仅带 iPhone（无 Mac、无 $99 苹果开发者账号），希望实现 **1 秒分享投递、异地速读与日程查看，且永不掉签**。

---

## 一、0 元部署 Cloudflare 中转（约 5 分钟）

1. 登录 [Cloudflare Dashboard](https://dash.cloudflare.com/)（免费账号包含 D1 每日 500 万次读取、R2 10GB 存储、Workers 每日 10 万次请求）。
2. 在本机执行：
   ```bash
   cd cloudflare
   npx wrangler login
   npx wrangler d1 create khub
   npx wrangler r2 bucket create khub-assets
   ```
3. 把返回的 `database_id` 填入 `cloudflare/wrangler.toml`，然后初始化表结构并配置密钥：
   ```bash
   npx wrangler d1 execute khub --remote --file=./schema.sql
   npx wrangler secret put API_TOKEN
   npx wrangler deploy
   ```
4. **国内直连提示**：`*.workers.dev` 在国内常被干扰，建议在 Cloudflare 绑定一个便宜的个人域名（自定义域 `relay.你的域名.com`）并把 `mobile-pwa/` 部署到 Cloudflare Pages。

---

## 二、iPhone 免编译安装知枢 PWA（永不掉签）

1. 用 iPhone **Safari** 打开部署好的 `mobile-pwa` 地址。
2. 点击底部中间「分享」图标 → 选择 **「添加到主屏幕」** → 确认。
3. 从桌面打开「知枢」App 图标，点击右上角 **「连接设置」**，填入你的 Worker 域名与 `API_TOKEN` 并点击「保存并测试连通」。

---

## 三、4 步配置「分享到知枢」iOS 快捷指令（1 秒投递）

无需 Xcode，系统原生分享菜单任意 App 内一键转发（小红书 / 抖音 / 公众号 / 截图）：

1. 打开 iPhone 自带 **「快捷指令」** App → 右上角 `+` 新建 → 命名为 **「分享到知枢」**。
2. 点击顶部名称下拉 → 开启 **「在共享表单中显示」**，接收类型勾选：**文本、URL、图像**。
3. 依次添加以下 3 个动作：
   - **判断是否有图像**：若「快捷指令的输入」包含图像 → 添加 **「Base64 编码」**（输入：快捷指令输入中的图像）；
   - **获取 URL 内容**：
     - URL：`https://你的域名/api/push`
     - 方法：`POST`
     - 请求头：`Authorization` = `Bearer 你的API_TOKEN`
     - 请求体：`JSON`，字段填 `text`（文本）、`url`（URL）、`image_base64`（若传图）、`source_app` = `ios_shortcut`；
   - **显示通知**：内容填 `已投递到知枢云端中转站`。
4. 电脑端在「知枢工作台 → 设置 → 云端与移动端」填入相同的域名与 Token 后，开机或手动点击同步即可自动拉回全部手机投递内容。
