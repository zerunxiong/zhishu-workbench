# Windows 11 本机 Android 原生开发环境准备指南（知枢工作台）

> 目标：在 Boss 这台 Windows 11 主机上装好 **Android Studio**，用**真机 USB 或无线调试**跑「知枢」原生 Android 壳 / 调试 WebView。
>
> 写这份指南时已核对过本机实况（见「零、已就绪组件」），下面每一步都按「说人话、照做即可」来写。遇到分叉时，选**加粗**的那条默认路径。

---

## 零、本机已就绪组件（不要再重复下载）

先恭喜：最麻烦的 JDK 已经装好了，跳过网上那些「先装 JDK」的教程。

| 组件 | 状态 | 位置 / 版本 |
|---|---|---|
| OpenJDK | ✅ 已装 | `D:\APP\tools\jdk-21` |
| 版本 | ✅ | `21.0.6`（JetBrains Runtime `JBR-21.0.6+9-631.42-jcef`） |
| `JAVA_HOME` | ✅ 已配 | `D:\APP\tools\jdk-21` |
| Node.js | ✅ 已装（备用） | `v26.13.0` |
| Python | ✅ 已装（备用） | `D:\APP\DouyinFavStudy\python\python.exe`（3.12.10） |
| Android Studio / SDK / adb | ❌ 尚未装 | 按下方第一、二节装 |

> **重要**：Android Studio 自带的 JDK 就是 JetBrains Runtime，和你本机这套同源，二者不冲突。你不需要把 Studio 的 `jbr` 换掉，也不需要再下 Oracle JDK。保持 `JAVA_HOME` 指向 `D:\APP\tools\jdk-21` 即可。

---

## 一、官方下载与安装（正规军路线）

1. 打开 Android Studio 官网下载页：`https://developer.android.com/studio`（**只从这里下**，别点各种「高速下载站」）。
2. 下载 **Windows（64-bit）** 的 `.exe` 安装包（当前约 1.2 GB，耐心等）。
3. 双击安装：
   - **组件**：默认全勾（Android Studio + Android SDK + Platform-Tools + 虚拟设备），直接下一步。
   - **安装路径**：Studio 本体装默认盘即可；**SDK 建议装到非系统盘**（见下一步，系统盘紧张时尤其重要）。
   - 一路 Next / Finish，最后「Start Android Studio」。
4. 首次启动如果弹出导入旧配置，选 **Do not import settings**；随后让它自动下载 SDK 组件，或直接进 SDK Manager 手动勾选（见第二节）。

---

## 二、SDK Manager 必勾项（一个都不能少）

在 Android Studio 里打开 **Settings → Languages & Frameworks → Android SDK**（或欢迎页 Configure → SDK Manager）。

**SDK Platforms** 标签勾选：

- ✅ **Android 15.0 (API Level 35)**（知枢目标版本；也兼容向下到 Android 10）

**SDK Tools** 标签勾选：

- ✅ **Android SDK Build-Tools 35**（选最新 35.x 即可）
- ✅ **Android SDK Platform-Tools (adb)**（真机调试全靠它）
- ✅ **Google USB Driver**（Windows 连安卓真机的驱动）

点 **Apply / OK** 下载安装。

### 系统盘紧张：把 SDK 挪到别的盘

1. SDK 位置显示在 SDK Manager 顶部（默认 `C:\Users\你\AppData\Local\Android\Sdk`）。
2. 想挪：关闭 Studio → 手动把整个 `Sdk` 文件夹剪切到比如 `D:\APP\AndroidSdk` → 回 Studio 在 SDK Manager 顶部「Android SDK Location」改成 `D:\APP\AndroidSdk` → Apply。
3. 配环境变量（PowerShell 管理员执行一次即可）：
   ```powershell
   [Environment]::SetEnvironmentVariable("ANDROID_HOME", "D:\APP\AndroidSdk", "User")
   # 把 platform-tools 追加进 PATH（避免覆盖已有 PATH）
   $p = [Environment]::GetEnvironmentVariable("Path", "User")
   if ($p -notlike "*AndroidSdk\platform-tools*") {
     [Environment]::SetEnvironmentVariable("Path", "$p;D:\APP\AndroidSdk\platform-tools", "User")
   }
   ```
   > 装完**重开终端**让变量生效。`ANDROID_HOME` 与 `ANDROID_SDK_ROOT` 二选一即可，这里统一用 `ANDROID_HOME`。

---

## 三、安卓手机端开启真机调试

### 3.1 打开「开发者选项」（所有安卓通用）

1. 手机进 **设置 → 关于手机 / 我的设备**。
2. 找到 **版本号 / 软件版本号**，连续点击 **7 次**，直到提示「您已处于开发者模式」。
3. 返回设置，出现 **系统 → 开发者选项**（部分 ROM 在「更多设置」里）。

### 3.2 启用 USB 调试

1. 进 **开发者选项**，打开 **USB 调试**。
2. 用数据线连电脑（**优先原装线 / 数据线**，不是只充电的线）。
3. 手机上会弹「允许 USB 调试吗？」→ 勾 **一律允许使用这台计算机** → 确定。
4. 如果电脑没反应，下拉手机通知栏，把 USB 用途从「仅充电」改成 **文件传输 (MTP)**。

### 3.3 国产 ROM 常见坑（小米 / OPPO / vivo 等）

| 品牌 | 提醒 |
|---|---|
| **小米 / 红米 (MIUI / HyperOS)** | 开发者选项里还要打开 **「USB 安装」** 与 **「USB 调试（安全设置）」**；后者要求登录小米账号 + 插入 SIM 卡，且需在 WiFi 下打开。首次安装 App 会要求逐次授权。 |
| **OPPO / 一加 (ColorOS)** | 关闭 **「禁止权限监控」** 或按提示允许；部分机型需在「关于手机」里多点几次版本号外，还要在开发者选项开 **「允许 USB 调试」** 后等待 10 秒防误触确认。 |
| **vivo / iQOO (OriginOS)** | 若连不上，检查通知栏 USB 模式为 **MTP（文件传输）**，并确认开发者选项里 **「USB 调试」** 已开；个别系统需要先在「设置 → 系统管理 → 开发者选项」里同意协议。 |
| **华为 / 荣耀** | 需要额外装 **华为手机助手 / HiSuite** 的 USB 驱动；开启 USB 调试后弹窗选择 **允许** 即可。 |

> 通用口诀：**开了 USB 调试 + 线是数据线 + 通知栏切 MTP + 弹窗点「允许」**，四步都做到基本就通了。

### 3.4 无线调试（Android 11+，免数据线）

适合「真机摆桌上、不想一直插线」的场景：

1. 手机与电脑连**同一个 WiFi**。
2. 开发者选项里打开 **「无线调试」**。
3. 点进「无线调试」→ **「使用配对码配对设备」**，屏幕显示 6 位配对码 + `IP:端口`。
4. 电脑 PowerShell 里执行：
   ```powershell
   adb pair <手机显示的IP:端口>
   # 输入手机上的 6 位配对码，回车
   ```
5. 配对成功后连接：
   ```powershell
   adb connect <无线调试主页面显示的 IP:端口>
   ```
6. 看到 `connected to <IP:端口>` 即成功；之后 `adb devices` 就能看到设备。

> 部分机型支持扫码配对：电脑端 Android Studio 的 **Device Manager → Pair Devices Using Wi-Fi** 会显示二维码，手机「无线调试 → 扫码配对」扫一下即可，更省事。

---

## 四、PowerShell 验收自检（照做，逐条对照）

全部装好后，**新开一个 PowerShell**（让 PATH 生效），依次执行：

```powershell
java -version
adb version
adb devices -l
```

### 4.1 预期正常输出

**`java -version`** —— 出现这三行即正常（版本号与你本机一致）：
```
openjdk version "21.0.6" 2025-01-21
OpenJDK Runtime Environment JBR-21.0.6+9-631.42-jcef ...
OpenJDK 64-Bit Server VM ... (build 21.0.6+9-b631.42, mixed mode, sharing)
```

**`adb version`** —— 出现版本信息即正常：
```
Android Debug Bridge version 1.0.41
Version 35.0.x-xxxxxxxx
...
```

**`adb devices -l`** —— 出现下面这行即 USB 真机已授权就绪：
```
List of devices attached
<序列号>   device  product:<机型> model:<机型> device:<代号> transport_id:1
```
- 状态为 **`device`** = 已授权、可调试，可以开始跑 App 了。

### 4.2 异常状态排错

| 输出状态 | 含义 | 处理 |
|---|---|---|
| `unauthorized` | 手机已连但**未授权** | 看手机弹窗点「允许」；没弹窗就 `adb kill-server` 后重插线。 |
| `offline` | 连接建立但**设备离线** | 换数据线 / 换 USB 口 / 通知栏切 MTP；`adb kill-server` 再 `adb devices`。 |
| 列表为空（无设备） | 电脑没识别到手机 | 检查 USB 调试是否开、是否数据线、是否装了 Google USB Driver；国产 ROM 对照第三节品牌表。 |
| `adb` 不是内部或外部命令 | PATH 没生效 | 检查 `ANDROID_HOME`，并把 `%ANDROID_HOME%\platform-tools` 加入 PATH，**重开终端**。 |
| `java` 不是内部或外部命令 | `JAVA_HOME` 丢了 | 重设 `JAVA_HOME=D:\APP\tools\jdk-21` 并把 `%JAVA_HOME%\bin` 加入 PATH。 |

### 4.3 快速修复组合拳

```powershell
adb kill-server          # 关掉旧服务
adb start-server         # 重开
adb devices -l           # 再看一眼
```

---

## 五、第一次跑起来（最短路径）

1. 打开 Android Studio → **New Project → Empty Views Activity**（先别选复杂的模板）。
2. 顶部工具栏设备下拉里，应能看到你的真机型号；选它。
3. 点绿色 **Run ▶**。首次会在手机安装 App 并自动启动。
4. 若运行的是 WebView 壳 / 知枢原生壳：改代码 → 再点 Run 即热替换，日志在底部 **Logcat** 窗口看。

> 提示：真机调试不需要装模拟器，也不用开 Windows 的 Hyper-V / 虚拟化；本指南只走**真机**路线，省资源、最贴近线上表现。

---

## 六、常见问题速查

- **`INSTALL_FAILED_USER_RESTRICTED`**：小米/OPPO 没开「USB 安装」，回 3.3 节打开后重试。
- **`INSTALL_FAILED_INSUFFICIENT_STORAGE`**：手机存储不足，清理后重装。
- **App 装上了但闪退**：看 Logcat 过滤 `AndroidRuntime` 红字，找第一条 `Caused by:` 即根因。
- **无线调试掉线**：WiFi 切了网段或手机息屏省电导致，重新 `adb connect` 即可。
- **Studio 提示 Gradle 下载慢**：属网络问题，保持默认镜像或配置国内镜像，不影响本指南的环境验收。
