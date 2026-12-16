# 独立安装包、GitHub Releases 与静默更新

## 1. 装配精简便携 Python

发布机不需要预装 Python。脚本只从 python.org 下载官方 Windows x64 Embeddable 包，从 PyPI 下载固定版本且经 SHA-256 校验的 pip wheel 来安装 `requirements-bundle.txt` 中的核心依赖；pip 本身不会留在发布运行时中。

```powershell
# Windows PowerShell 5.1 或 PowerShell 7 均可，在仓库根目录执行
powershell -ExecutionPolicy Bypass -File .\scripts\bundle-portable-python.ps1 `
  -PythonVersion "3.12.10"

# 只验证现有装配；不下载、不改文件
powershell -ExecutionPolicy Bypass -File .\scripts\bundle-portable-python.ps1 -VerifyOnly

# 开发调试时可跳过第三方依赖（不作为完整商业安装包发布）
powershell -ExecutionPolicy Bypass -File .\scripts\bundle-portable-python.ps1 -SkipDependencies
```

默认输出到 `desktop-tauri/src-tauri/resources/python/` 和 `resources/app/`。下载缓存位于系统临时目录；两个输出目录均被 `.gitignore` 排除。浏览器自动化、OCR、faster-whisper 和模型权重不在精简包内，需要相应功能时另行按需安装。

## 2. 生成独立安装包

```powershell
# 一步完成便携运行时装配和 NSIS/MSI 打包
powershell -ExecutionPolicy Bypass -File .\scripts\rust-desktop.ps1 `
  -Action bundle -WithPortablePython

# 已装配时也可直接打包
powershell -ExecutionPolicy Bypass -File .\scripts\rust-desktop.ps1 -Action bundle
```

产物位于 `desktop-tauri/src-tauri/target/release/bundle/`。`tauri.conf.json` 已启用 `createUpdaterArtifacts`，Windows 更新使用 `passive` 安装模式。

## 3. 配置签名密钥（只做一次）

本机密钥路径为 `%USERPROFILE%\.tauri\zhishu-workbench.key`，对应公钥为同目录的 `.key.pub`。私钥必须离线备份，不能提交到 Git、上传到 Release 或发送到聊天中；丢失私钥后，旧客户端将无法信任后续更新。

1. 打开 GitHub 仓库 `zerunxiong/zhishu-workbench` 的 **Settings → Secrets and variables → Actions**。
2. 新建仓库 Secret `TAURI_SIGNING_PRIVATE_KEY`，值为本机 `.key` 文件的**完整多行内容**，不是文件路径，也不是 `.pub` 公钥。
3. 当前 `--ci` 生成的密钥没有密码，`TAURI_SIGNING_PRIVATE_KEY_PASSWORD` 留空。如果以后改为有密码的密钥，再添加同名密码 Secret。
4. 公钥只配置在客户端 `desktop-tauri/src-tauri/tauri.conf.json` 的 `plugins.updater.pubkey`，无需作为 Secret。

## 4. 用标签发布 Release

发布新版本前先同步 `desktop-tauri/src-tauri/Cargo.toml` 与 `tauri.conf.json` 的版本号，运行 `cargo check` 更新锁文件并提交。以 `v2.0.0` 为例：

```powershell
git tag v2.0.0
git push origin v2.0.0
```

标签触发 `.github/workflows/tauri-release.yml`：GitHub Actions 在 Windows 上装配便携 Python、编译 NSIS 安装包、使用 Secret 签名更新包，并发布 Release 与 `latest.json`。Release 不能保持 Draft；等待工作流成功后，确认其中包含安装包、NSIS 更新压缩包、对应 `.sig` 和 `latest.json`。

客户端固定读取：

```text
https://github.com/zerunxiong/zhishu-workbench/releases/latest/download/latest.json
```

因此只需推送更高的版本标签，不必修改客户端更新地址。不要删除或覆盖已发布版本的更新资产。

## 5. 客户端行为与手动检查

- 首屏启动约 8 秒后才在后台检查并安装更新，不占用首屏或后端启动路径。
- 无网络、GitHub 尚无 Release、已是最新版或更新校验失败时，后台任务静默结束，不弹错误窗口。
- 前端可调用 `window.__TAURI__.core.invoke("check_app_update")` 主动检查。无更新时返回 `null`；有更新时自动下载、验签并启动 `passive` 安装器，Windows 客户端随后退出并由安装器重启。主动调用的网络/签名校验错误以 Promise rejection 返回，由界面自行决定是否提示。

发布前至少在一台未安装 Python 的干净 Windows 用户环境中验证：安装、首次启动、知识库读写、从上一版本升级，以及升级后数据仍保留。
