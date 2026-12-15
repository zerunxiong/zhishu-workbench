# 隐私政策

知枢工作台（仓库 [zerunxiong/zhishu-workbench](https://github.com/zerunxiong/zhishu-workbench)）坚持本地优先。笔记、历史记录、模型缓存和密钥默认保存在本机，软件不会强制上传云端，也不出售个人信息。

## 网络与模型
- BYOK 模式下，用户主动配置的 API Key 与请求直接发送至所选模型服务商，知枢不经手、不保存到开发者服务器。
- 启用 GitHub 更新检查时仅请求版本元数据。下载、视频和模型请求由用户设备发起。
- 可选脱敏遥测默认关闭。开启后仅发送版本、系统类型、匿名错误计数等去标识化信息，不发送笔记、剪贴板、密钥、URL 参数或媒体内容。可随时关闭并删除本地遥测记录。

## 数据控制
用户可通过删除程序目录下 data、日志和缓存清除本地数据。第三方服务适用其自身隐私政策。发现安全问题请在 GitHub 仓库提交 Issue。

## 开源许可
代码以 MIT License 发布，详见根目录 `LICENSE`。Copyright (c) 2026 zerunxiong / Knowledge Studio。
