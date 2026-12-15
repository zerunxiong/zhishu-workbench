# -*- coding: utf-8 -*-
"""首次零配置开箱体验：3 条高质量预置中文示范卡及配套 5:5 思辨与落地步骤。"""
from __future__ import annotations

from datetime import datetime, timedelta

from .schema import Record, Segment

DEMO_META_KEY = "demo_cleared"


def _ts_offset(minutes_ago: int) -> str:
    return (datetime.now() - timedelta(minutes=minutes_ago)).strftime("%Y-%m-%dT%H:%M:%S")


DEMO_STEPS: dict[str, list[dict[str, str]]] = {
    "demo-methodology": [
        {
            "title": "用一句话写下准备验证的核心假设（拒绝模糊摘抄）",
            "detail": "必须包含明确的前置条件与可观测结果",
        },
        {
            "title": "在 5:5 工作台列出至少 1 条反方失效场景",
            "detail": "检查样本偏差、隐性成本或环境差异",
        },
        {
            "title": "执行一次 15 分钟最小试跑并勾选归档",
            "detail": "在真实任务里跑通闭环，把有效经验沉淀回本地库",
        },
    ],
    "demo-business": [
        {
            "title": "核对目标用户的真实高频痛点与替代方案成本",
            "detail": "区分『看着酷的功能』与『愿意立刻迁移的刚需』",
        },
        {
            "title": "测算单用户推理、存储与支持成本的单位经济模型",
            "detail": "确保免费体验零门槛、重度场景可持续",
        },
        {
            "title": "把新用户首次体验路径压缩到 30 秒内看见真实价值",
            "detail": "先给可交互成品与结论，再按需引导配置密钥或登录",
        },
    ],
    "demo-cross-platform": [
        {
            "title": "将同主题的 B 站长视频、抖音灵感与 X 讨论归入同一分类",
            "detail": "在左侧分类树或工作台关联馆藏中一键聚合",
        },
        {
            "title": "交叉比对不同平台作者的共识主干与翻车反例",
            "detail": "剔除单一平台算法回音室带来的幸存者偏差",
        },
        {
            "title": "一键将最终确认的步骤推送至 GTD 今日聚焦",
            "detail": "完成从碎片收藏到行动落地的最后一公里",
        },
    ],
}


DEMO_DELIVERABLES: dict[str, dict] = {
    "demo-methodology": {
        "action_kind": "verify",
        "title": "5:5 思辨报告：结构化脱水方法论的正反边界分析",
        "markdown": (
            "## 核心核查结论\n"
            "将长视频压缩为「结论 + 证据 + 步骤」能显著提升检索与执行率，但**前提是保留适用边界与反例**，否则容易把局部经验误当普适规律。\n\n"
            "## 正反方 5:5 深度对照\n"
            "| 维度 | 正方视角（效率复利） | 反方视角（失真风险） | 折中落地策略 |\n"
            "| --- | --- | --- | --- |\n"
            "| 认知负载 | 15 秒抓住主干结论，消灭重复铺垫 | 过度浓缩会丢失关键前提与语境 | 保留一句话结论的同时附带时间戳原稿 |\n"
            "| 行动转化 | 直接拆成可打勾 SOP，降低启动阻力 | 若原观点本身有误，更快执行会放大偏差 | 先过一遍反方检验，再用 15 分钟小步试跑 |\n"
            "| 长期检索 | 统一分类与标签便于跨期联动合成 | 静态摘要可能随时间过期 | 执行后记录真实反馈，持续迭代卡片 |\n\n"
            "## 建议执行边界\n"
            "- [x] 实操教程与工具测评：优先拆解 SOP 并验证最小闭环\n"
            "- [ ] 宏大趋势与单一案例：先补充反方证据，不急于下定论"
        ),
        "sources": [
            {"title": "示范卡：把 30 分钟长视频脱水为可执行的决策与行动单", "record_id": "demo-methodology"},
            {"title": "示范卡：B 站长教程 + 抖音灵感 + X 讨论串的跨平台交叉印证", "record_id": "demo-cross-platform"},
        ],
    },
    "demo-business": {
        "action_kind": "evaluate",
        "title": "可行性评估：工具产品 30 秒首屏闭环与商业化体检表",
        "markdown": (
            "## 评估总览\n"
            "优秀的本地优先知识工具必须同时跨过**首屏信任关**与**单位经济关**：首屏零配置即见真实价值，重度 AI 能力支持自携密钥（BYOK）或按需接入。\n\n"
            "## 四项关键指标自查\n"
            "1. **首日顿悟时刻（≤ 30 秒）**：打开即有高质量示范卡与可打勾步骤，绝不用登录弹窗阻断视线。\n"
            "2. **问题强度与留存**：解决「收藏几百条却从不复盘落地」的真实痛点，而非堆砌花哨图表。\n"
            "3. **成本与隐私架构**：SQLite + 本地 Markdown Vault 零云端存储成本，用户数据完全自主可控。\n"
            "4. **失败回滚与可控性**：任何自动归类、低密折叠与示范数据都支持一键撤销或清空。"
        ),
        "sources": [
            {"title": "示范卡：独立开发与 AI 工具产品的商业化四项体检清单", "record_id": "demo-business"},
        ],
    },
    "demo-cross-platform": {
        "action_kind": "synthesize",
        "title": "跨平台合成综述：如何把三端碎片拼成完整认知拼图",
        "markdown": (
            "## 全景核心结论\n"
            "不同内容平台天然承担不同的信息角色：**抖音/小红书负责高频触发问题意识，B 站/长文负责提供完整推导过程，X/知乎评论区负责暴露真实反例与边界**。\n\n"
            "## 多源交叉印证工作流\n"
            "- **第一步（无感汇聚）**：通过分享口令、剪贴板桥接或分拣台，将多端收藏统一收进本地收件箱。\n"
            "- **第二步（降噪隔离）**：娱乐碎片自动进入隔离区，高密干货提取一句话结论与核心要点。\n"
            "- **第三步（5:5 思辨合成）**：在工作台把多源观点并排比对，筛掉营销噪音，只把经得起反驳的动作推入 GTD。"
        ),
        "sources": [
            {"title": "示范卡：B 站长教程 + 抖音灵感 + X 讨论串的跨平台交叉印证", "record_id": "demo-cross-platform"},
            {"title": "示范卡：把 30 分钟长视频脱水为可执行的决策与行动单", "record_id": "demo-methodology"},
        ],
    },
}


DEMO_DISCUSSIONS: dict[str, list[tuple[str, str]]] = {
    "demo-methodology": [
        (
            "user",
            "如果原视频作者本身带有幸存者偏差，直接按脱水步骤执行会不会踩坑？",
        ),
        (
            "assistant",
            "这正是 **5:5 思辨工作台** 存在的核心原因。建议在动手前用三步做快速排雷：\n\n"
            "1. **查前提**：看作者的资源禀赋、时间窗口是否与你一致；\n"
            "2. **找反例**：点击上方「事实核查与反方」，检索失败案例或替代方案；\n"
            "3. **控成本**：把第一步行动限制在 **15–30 分钟可验证的最小试跑**，有效再扩大投入。\n\n"
            "你可以直接在左侧勾选第一条落地步骤体验进度跟踪，或随时把步骤一键转为 GTD 串行项目。",
        ),
    ],
    "demo-business": [
        (
            "user",
            "为什么新用户第一次打开软件时，不应该立刻弹窗要求配置 API Key 或扫码？",
        ),
        (
            "assistant",
            "因为在用户尚未感知到产品核心价值前，**任何前置索取（注册、扫码、填密钥）都是最高流失漏斗**：\n\n"
            "- **正方（零门槛体验）**：先用真实可交互的示范卡让用户在 30 秒内走完「阅读脱水结论 → 查看 5:5 思辨 → 勾选落地步骤」，价值无需解释自明。\n"
            "- **反方（功能受限顾虑）**：不配 Key 无法实时调用大模型？解决方案是把离线能力（本地收录、检索、步骤管理、日程提取）全部默认开放，把 AI Key 作为**按需增强项**温和提示。",
        ),
    ],
    "demo-cross-platform": [
        (
            "user",
            "多平台收藏经常出现同一话题说法完全相反的情况，知枢怎么处理？",
        ),
        (
            "assistant",
            "观点冲突恰恰是最有价值的认知信号：\n\n"
            "- 在工作台点击 **「联动馆藏合成专题」**，系统会自动检索同分类/同标签下的历史收藏；\n"
            "- 将各方论据按 **「共识主干 / 分歧焦点 / 适用条件」** 并列呈现，帮你从被动刷信息变成主动做判断。",
        ),
    ],
}


def demo_records() -> list[Record]:
    t1 = _ts_offset(3)
    t2 = _ts_offset(8)
    t3 = _ts_offset(15)
    return [
        Record(
            record_id="demo-methodology",
            platform="bilibili",
            platform_id="DEMO_METHOD_01",
            duration_sec=845.0,
            media_type="video",
            status="text",
            text_source="subtitle",
            title="示范卡｜把 30 分钟长视频脱水为可执行的决策与行动单",
            author="知枢示范 · 认知方法",
            one_liner="脱水的终点不是缩成摘要，而是提炼出可证伪的前提、反方边界与今天就能打勾的第一步。",
            summary=(
                "完整核心结论：绝大多数收藏夹吃灰，是因为原视频把 20% 的有效方法埋在 80% 的情绪铺垫与个案故事里。"
                "知枢通过「高密脱水 → 5:5 正反思辨 → 可勾选行动步骤」三步闭环，把被动刷到的内容沉淀为随时可调用的决策资产。"
            ),
            key_points=[
                "先剥离情绪渲染与重复铺垫，单独列出事实依据、核心判断与隐含假设。",
                "任何单一方法论都必须经过反方视角检验，明确「在什么条件下会失效」。",
                "把抽象启发改写为带前置条件、验收标准与 15 分钟启动动作的具体步骤。",
                "每次在工作台打勾完成后记录真实反馈，让知识卡随实践持续进化。",
            ],
            suggested_actions=[
                {"kind": "verify", "label": "事实核查与正反思辨", "prompt": "检验该方法论的适用前提与反方边界"},
                {"kind": "decompose", "label": "拆解可执行 SOP 行动单", "prompt": "提炼 15 分钟内可启动的最小验证步骤"},
            ],
            transcript=(
                "【核心论断】知识只有进入真实决策与行动，才会产生复利；停留在收藏夹里的链接只是未处理的认知负债。\n\n"
                "【5:5 思辨工作台视角】\n"
                "• 正方（结构化提效）：把 30 分钟长视频浓缩为一句话结论与 4 条要点，可在 15 秒内完成复盘并快速启动行动。\n"
                "• 反方（过度压缩风险）：脱离原始语境的摘要可能掩盖样本偏差，盲目照搬他人 SOP 容易在错误方向上加速。\n"
                "• 折中闭环：保留带时间戳的原文供随时溯源，在右侧工作台补齐反方边界后，先做小步可回滚验证。"
            ),
            segments=[
                Segment(18.0, 95.0, "为什么收藏了上千条干货视频依然焦虑？因为缺少从摘要到最小行动的转化层。"),
                Segment(220.0, 360.0, "脱水第一步：把事实数据、作者主观判断与未言明的前提假设彻底分开。"),
                Segment(495.0, 640.0, "5:5 思辨：主动寻找最强反方论点与失效边界，避免把幸存者偏差当成普遍规律。"),
                Segment(725.0, 845.0, "落地闭环：拆出 15 分钟内能打勾的第一步，必要时一键转入 GTD 串行项目持续跟进。"),
            ],
            category="效率与工具",
            tags=["脱水方法论", "5:5思辨", "行动闭环", "示范卡"],
            content_type="tutorial_method",
            density_score=92,
            density_tier="high",
            horizon_dim="depth",
            workbench_state="active",
            source="demo",
            extra={
                "is_demo": True,
                "demo_version": 1,
                "subcategory": "效率工作流",
                "source_breadcrumb": {"breadcrumb": "知枢内置示范 › 30 秒体验卡", "platform_label": "B站"},
                "note": {
                    "tools": [
                        {"name": "5:5 思辨画布", "use": "左读脱水原稿与步骤，右做正反核查与深挖"},
                        {"name": "Mindwtr GTD 联动", "use": "把卡片步骤一键转为串行推进项目"},
                    ]
                },
            },
            created_at=t1,
            updated_at=t1,
        ),
        Record(
            record_id="demo-business",
            platform="web",
            platform_id="DEMO_BIZ_02",
            media_type="article",
            status="text",
            text_source="html",
            title="示范卡｜独立开发与 AI 工具产品的商业化四项体检清单",
            author="知枢示范 · 产品洞察",
            one_liner="先验证高频刚需与首日顿悟时刻（Aha Moment），再谈模型护城河与自动化规模。",
            summary=(
                "完整核心结论：技术优势只有在获客、交付成本、首屏留存与数据信任都可控时，才会转化为商业优势。"
                "真正优秀的效率软件应当让用户在零配置下 30 秒内体验到核心产出，再顺滑衔接高阶能力。"
            ),
            key_points=[
                "痛点强度决定留存与付费意愿，功能堆砌数量不等于用户感知到的真实价值。",
                "首屏体验严禁被强制注册或复杂配置弹窗打断，先交付可交互成果再引导进阶设置。",
                "单位经济模型必须同时覆盖推理调用、存储带宽、人工支持与渠道获客四项成本。",
                "本地优先存储与随时可导出的 Markdown 资产，是建立早期专业用户信任的最佳基石。",
            ],
            suggested_actions=[
                {"kind": "evaluate", "label": "完成商业化四项体检", "prompt": "逐项评估痛点强度、首屏体验与单位经济"},
            ],
            transcript=(
                "【结构化洞察】许多 AI 工具死于『首屏高门槛』：用户刚打开就被要求填密钥、绑账号，还没看见任何产出就已经关掉窗口。\n\n"
                "【5:5 思辨对比】\n"
                "• 正方：前沿大模型能力能带来惊艳的自动化上限，显著拉开与传统笔记软件的代差。\n"
                "• 反方：底层模型同质化极快，若缺乏工作流沉淀、分类资产与顺滑交互，护城河极易被开源替代品抹平。\n"
                "• 体检四问：用户痛点是否高频？首个价值是否在 30 秒内发生？单位经济是否为正？无网或无 Key 时核心资产是否依然可用？"
            ),
            category="商业与财经",
            tags=["产品商业化", "检查清单", "单位经济", "示范卡"],
            content_type="tool_project",
            density_score=89,
            density_tier="high",
            horizon_dim="breadth",
            workbench_state="inbox",
            source="demo",
            extra={
                "is_demo": True,
                "demo_version": 1,
                "subcategory": "商业运营",
                "source_breadcrumb": {"breadcrumb": "知枢内置示范 › 深度长文脱水", "platform_label": "网页"},
            },
            created_at=t2,
            updated_at=t2,
        ),
        Record(
            record_id="demo-cross-platform",
            platform="douyin",
            platform_id="DEMO_CROSS_03",
            media_type="note",
            status="text",
            text_source="ocr",
            title="示范卡｜B 站长教程 + 抖音灵感 + X 讨论串的跨平台交叉印证",
            author="知枢示范 · 跨端聚合",
            one_liner="把多平台碎片汇入同一主题交叉核验，用反例剔除幸存者偏差，沉淀为长期复用的本地资产。",
            summary=(
                "完整核心结论：B 站擅长保存完整上下文与推导，抖音擅长捕捉敏锐灵感触发，X 与知乎讨论串擅长补充一线反例。"
                "三端收藏统一汇入知枢后，既能自动隔离纯娱乐噪音，又能围绕同一母题交叉印证成体系化专题。"
            ),
            key_points=[
                "B 站收藏保留时间轴片段与关键画面，作为深度复盘的原始证据链。",
                "抖音收藏与私信分享快速提取一句话触发点，终结『点赞即遗忘』的碎片囤积。",
                "X 书签与社区长帖补充不同立场的实测反馈，戳破单一博主的夸大宣传。",
                "通过分拣台与分类目录树统一归档，攒够 2–3 篇即可合成结构化专题综述。",
            ],
            suggested_actions=[
                {"kind": "synthesize", "label": "联动馆藏合成深度专题", "prompt": "合并多平台同主题记录并提炼共识与分歧"},
            ],
            transcript=(
                "【跨端工作流示范】手机刷到好内容复制链接或分享给自己 → 桌面端剪贴板桥接 / 收藏夹分拣台自动汇入 → "
                "娱乐生活类自动隔离降噪，干货进入主知识流 → 在 5:5 工作台交叉核验并输出行动步骤。\n\n"
                "【5:5 思辨视角】\n"
                "• 正方：跨平台信息源互补能打破单一算法信息茧房，视野更完整。\n"
                "• 反方：多渠道同步容易带来重复搬运与相互矛盾的噪音，必须先经分拣台筛选并标注证据可靠度。"
            ),
            category="AI 与工程",
            tags=["跨平台沉淀", "B站", "抖音", "X", "示范卡"],
            content_type="insight_cross",
            density_score=86,
            density_tier="high",
            horizon_dim="breadth",
            workbench_state="inbox",
            source="demo",
            extra={
                "is_demo": True,
                "demo_version": 1,
                "subcategory": "模型与智能体",
                "source_breadcrumb": {"breadcrumb": "知枢内置示范 › 跨端沉淀示例", "platform_label": "抖音"},
            },
            created_at=t3,
            updated_at=t3,
        ),
    ]
