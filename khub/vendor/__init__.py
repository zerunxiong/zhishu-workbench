# -*- coding: utf-8 -*-
"""旧版收藏应用五个模块的本地快照（2026-11-17 vendor）。

目的：切断对任何本机安装路径的运行时依赖。数据默认在当前应用的 data/：
- data/models      按需下载的 faster-whisper 模型
- data/browser     抖音浏览器登录态
- data/settings.json  LLM provider/key（llm.py 读取）
可用 MKB_DOUYIN_APP 显式指定旧版数据目录以继承模型或登录态。
升级方式：重跑 vendor 复制 + 保留 dyconfig ROOT 补丁。
"""
