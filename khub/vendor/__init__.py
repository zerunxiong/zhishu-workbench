# -*- coding: utf-8 -*-
"""mkb.vendor：DouyinFavStudy app/ 五个模块的本地快照（2026-11-17 vendor）。

目的：切断对 D:\\APP\\DouyinFavStudy\\app 代码的运行时依赖——他们的 App 自更新只覆盖
他们自己的 app/*.py，不会连坐 mkb。数据层仍共享（有意为之）：
- data/models      faster-whisper 模型（1.5GB，不重复占盘）
- data/browser     抖音 Edge 登录态（扫一次码两边都能用；勿与他们的 App 同时跑）
- data/settings.json  LLM provider/key（llm.py 读取）
路径可用环境变量 MKB_DOUYIN_APP 覆盖（exe 分发时改指自己的数据目录）。
升级方式：重跑 vendor 复制 + 保留 dyconfig ROOT 补丁。
"""
