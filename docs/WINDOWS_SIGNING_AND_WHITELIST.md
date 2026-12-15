# Windows 签名、白名单与发布材料

项目仓库为 `zerunxiong/zhishu-workbench`。开源项目可向 [SignPath Foundation](https://signpath.org/) 申请免费签名，准备仓库链接、MIT License、可复现构建说明、维护者身份和发布流程，获批后在 SignPath 建立项目与证书策略。

商业发行可使用 OV/EV `.pfx`，将密码放入 GitHub Secret，证书文件不提交仓库。也可配置 Azure Trusted Signing，使用工作负载身份、证书配置文件和最小权限。签名时使用 SHA-256 与 RFC3161 时间戳，发布前执行 `signtool verify /pa`。

## GitHub Actions 配置
创建 Secret `TAURI_SIGNING_PRIVATE_KEY`、`TAURI_SIGNING_PRIVATE_KEY_PASSWORD`、可选 `SIGNPATH_API_TOKEN`，Variable `SIGNPATH_ORGANIZATION_ID`。保护环境审批和 tag 发布权限，轮换令牌。

## 国内安全软件提审材料
向微软 SmartScreen、火绒、360、腾讯电脑管家提交时提供产品名称、官网与仓库、版本号、SHA-256、下载地址、签名证书链、时间戳验证截图、VirusTotal 结果、隐私政策 `PRIVACY.md`、MIT `LICENSE`、误报说明、联系邮箱和可复现构建日志。首次提交可附安装器行为说明、网络域名清单、卸载方式及源码链接。收到误报后保留工单号并在新版本复测。

本地签名命令示例 `./scripts/sign-windows.ps1 -Path .\知枢工作台.exe -CertificatePath .\release.pfx -Password $env:PFX_PASSWORD`。
