# -*- coding: utf-8 -*-
"""落地工作台核心执行引擎（Workbench Action & Discussion Engine）：
解决「只和 AI 聊天」与「让 AI 真正做事落地」的本质区别。

能力矩阵（根据视频/文章体裁动态匹配，也可自由交办）：
- verify     （事实核查与正反思辨）：联网检索公开资料 + 馆藏比对，核实论断真伪、补充边界条件与反方观点
- decompose  （拆解可执行 SOP 行动单）：将教程/方法论拆解为分步行动清单，并自动写入数据库可打勾步骤表
- evaluate   （工具/项目横向评估）：联网检索口碑与同类方案，输出对比表 + 15 分钟最小试跑路径
- deepen     （底层原理与延伸深挖）：用第一性原理讲透核心概念、补充前置知识图谱与进一步探索方向
- synthesize （跨内容合成深度专题）：将知识库内多条同主题收藏交叉印证，合成为体系化专题报告
"""
import html as _html
import re
import urllib.parse
import urllib.request

from . import config
from .schema import CONTENT_TYPES, Record
from .store import Store
from .vendor import llm as _llm

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36")


def search_web_evidence(query: str, max_results: int = 5) -> list[dict]:
    """轻量免 Key 实时网页检索（优先 Bing 国内直连，回退 DuckDuckGo），为核查/评估提供真实外部证据。"""
    q = (query or "").strip()
    if not q:
        return []
    results = []
    # 1) Bing CN HTML 检索
    try:
        url = "https://cn.bing.com/search?q=" + urllib.parse.quote(q)
        req = urllib.request.Request(url, headers={
            "User-Agent": UA,
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
        })
        with urllib.request.urlopen(req, timeout=12) as r:
            ht = r.read(600_000).decode("utf-8", "ignore")
        blocks = re.findall(r'<li class="b_algo"[^>]*>(.*?)</li>', ht, re.S)
        for blk in blocks[: max_results * 2]:
            hm = re.search(r'<h2[^>]*>\s*<a[^>]+href=["\']([^"\']+)["\'][^>]*>(.*?)</a>', blk, re.S)
            if not hm:
                continue
            link = _html.unescape(hm.group(1))
            title = re.sub(r"<[^>]+>", "", _html.unescape(hm.group(2))).strip()
            pm = re.search(r'<p[^>]*>(.*?)</p>', blk, re.S)
            snippet = re.sub(r"<[^>]+>", "", _html.unescape(pm.group(1))).strip() if pm else ""
            if title and link.startswith("http"):
                results.append({"title": title[:100], "url": link, "snippet": snippet[:240]})
            if len(results) >= max_results:
                return results
    except Exception:
        pass

    # 2) DuckDuckGo HTML 兜底
    if not results:
        try:
            url = "https://html.duckduckgo.com/html/?q=" + urllib.parse.quote(q)
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=12) as r:
                ht = r.read(500_000).decode("utf-8", "ignore")
            for m in re.finditer(
                r'class="result__a"[^>]+href="([^"]+)"[^>]*>(.*?)</a>.*?class="result__snippet"[^>]*>(.*?)</a',
                ht, re.S
            ):
                title = re.sub(r"<[^>]+>", "", _html.unescape(m.group(2))).strip()
                snippet = re.sub(r"<[^>]+>", "", _html.unescape(m.group(3))).strip()
                results.append({"title": title[:100], "url": _html.unescape(m.group(1)), "snippet": snippet[:240]})
                if len(results) >= max_results:
                    break
        except Exception:
            pass
    return results


def find_related_kb_records(store: Store, rec: Record, limit: int = 4) -> list[dict]:
    """在本地知识库中自动检索与当前内容相关的历史收藏，建立前后知识连接。"""
    queries = []
    if rec.tags:
        queries.extend(rec.tags[:3])
    if rec.category and rec.category not in ("未分类", "无干货/纯画面"):
        queries.append(rec.category)
    if not queries and rec.title:
        # 取标题中最长的中文词块
        chunks = re.findall(r"[\u4e00-\u9fffA-Za-z0-9]{3,8}", rec.title)
        queries.extend(chunks[:2])

    seen = {rec.record_id}
    related = []
    for q in queries:
        for hit in store.search(q, limit=6):
            rid = hit["record_id"]
            if rid in seen:
                continue
            seen.add(rid)
            other = store.get(rid, with_segments=False)
            if other and other.density_tier != "low":
                related.append({
                    "record_id": other.record_id,
                    "title": other.title,
                    "platform": other.platform,
                    "one_liner": other.one_liner or (other.summary or "")[:80],
                    "snippet": hit.get("snippet") or "",
                })
                if len(related) >= limit:
                    return related
    return related


def _rec_value(rec: Record | dict, key: str, default=""):
    return rec.get(key, default) if isinstance(rec, dict) else getattr(rec, key, default)


def build_secretary_suggestions(rec: Record, profile: dict | None = None) -> list[dict]:
    """按细粒度体裁生成真正可点击执行的秘书胶囊，而非泛化聊天提示。"""
    from .dehydrator import detect_content_genre

    genre = detect_content_genre(rec)
    title = str(_rec_value(rec, "title", "这条内容") or "这条内容")
    specs = {
        "cinema": [
            ("cinema_humanity", "讲透了哪个人性道理？", "结合剧情与人物选择，拆解这条影视内容讲透了哪个人性道理，并指出适用边界。", False),
            ("cinema_aesthetics", "有哪些惊艳画面/构图与好听 BGM？", "找出值得回看的惊艳画面、构图与 BGM，按时间或镜头说明审美价值。", False),
            ("cinema_rhythm", "拆解金句与剪辑节奏", "拆解这条内容的金句、情绪曲线与剪辑节奏，给出可复用的表达结构。", False),
        ],
        "opensource": [
            ("opensource_fit", "结合我的画像适不适合我？", f"结合我的用户画像、长期方向和既有馆藏，评估开源项目《{title}》是否适合我，并给出明确理由。", False),
            ("opensource_windows", "我这台 Windows 电脑怎么试跑？", f"查证《{title}》官网或 GitHub 仓库的最新安装说明，给出 Windows 上的最小试跑步骤与验收方法。", True),
            ("opensource_risks", "有哪些部署坑或隐私/硬件风险？", f"联网核查《{title}》的版本要求、部署坑、隐私数据流向与硬件门槛，区分已证实风险与待验证项。", True),
        ],
        "tutorial": [
            ("tutorial_minimum", "给我今天 10 分钟可执行最小清单", "把这份教程压缩成今天 10 分钟内能完成的最小行动清单，每步都有产出和验收标准。", False),
            ("tutorial_stack", "软硬件工具怎么搭配？", "结合教程目标与我现有设备，给出软硬件工具搭配、免费替代和最小成本组合。", True),
            ("tutorial_pitfalls", "最容易踩的 3 个坑", "提炼实操中最容易踩的 3 个坑，说明触发条件、预防方法和出错后的恢复动作。", True),
        ],
    }
    generic = [
        ("generic_value", "这对我有什么实际帮助？", "结合我的画像和现实场景，说明这条内容能解决什么问题，以及今天可以怎样小成本验证。", False),
        ("generic_counterexamples", "有哪些真实反例与避坑？", "核查这条内容的真实反例、失败条件和常见误区，不编造材料中不存在的案例。", True),
        ("generic_kb_synthesis", "结合我的馆藏能拼出什么方案？", "检索我的相关馆藏，把这条内容与已有知识拼成一套可执行方案，并标明各结论来源。", False),
    ]
    rows = [dict(id=i, label=label, prompt=prompt, auto_web=auto) for i, label, prompt, auto in specs.get(genre, generic)]
    if profile:
        focus = str(profile.get("focus_topics") or "").strip()
        if not focus:
            categories = ((profile.get("topic_spectrum") or {}).get("categories") or [])[:2]
            focus = "、".join(str(c.get("category") or "") for c in categories if c.get("category"))
        if focus:
            for row in rows:
                row["prompt"] += f"\n我的长期关注方向：{focus[:180]}。"
    return rows


_AUTO_WEB_CUES = (
    "最新", "价格", "多少钱", "官网", "github", "版本", "怎么装", "如何安装", "评测",
    "查一下", "核实", "查证", "搜一下", "真的吗", "对比", "口碑", "兼容性", "发布",
)


def should_use_web(user_message: str, with_web: bool = False) -> bool:
    """联网由问题语义自动触发；旧客户端的 with_web 仍作为显式联网请求兼容。"""
    message = str(user_message or "").casefold()
    return bool(with_web) or any(cue in message for cue in _AUTO_WEB_CUES)


def build_user_profile_summary(store: Store) -> str:
    """提取讨论所需的关键画像，避免把整份画像和敏感原始记录全部塞给模型。"""
    from . import user_profile

    try:
        profile = user_profile.load_cached_user_profile(store)
        if profile is None:
            profile = user_profile.build_user_profile(store, use_llm=False)
            user_profile.save_user_profile(store, profile)
    except Exception:
        return "画像暂不可用；请仅依据当前内容与用户明确问题回答。"

    lines = []
    facets = (profile.get("identity_facets") or [])[:3]
    if facets:
        lines.append("用户特征：" + "；".join(
            f"{f.get('label', '')}（{str(f.get('summary') or '')[:90]}）" for f in facets
        ))
    categories = ((profile.get("topic_spectrum") or {}).get("categories") or [])[:3]
    if categories:
        lines.append("长期关注：" + "、".join(str(c.get("category") or "") for c in categories if c.get("category")))
    themes = ((profile.get("intent_and_action") or {}).get("intent_themes") or [])[:3]
    if themes:
        lines.append("常见目的：" + "、".join(str(t.get("theme") or "") for t in themes if t.get("theme")))
    action = profile.get("intent_and_action") or {}
    if action.get("steps_total"):
        lines.append(
            f"执行情况：共 {action.get('steps_total', 0)} 步，已完成 {action.get('steps_done', 0)} 步；"
            "建议优先给低摩擦、可验收的小行动。"
        )
    return "\n".join(lines)[:1600] or "馆藏画像尚在冷启动；先依据当前问题给出可执行建议。"


ACTION_PROMPTS = {
    "verify": {
        "title_prefix": "核查与思辨",
        "need_web": True,
        "system": """你是严谨的「事实核查员与批判性思维顾问」。
请结合【原内容正文】、【实时外部检索线索】与【用户馆藏关联记录】，执行深度核实与正反思辨。
请输出一个 JSON 对象：
{
  "deliverable_title": "精炼报告标题（如：《XX观点事实核查与边界分析》）",
  "search_query_used": "核心核查主题",
  "markdown": "结构清晰的 Markdown 报告，必须包含：\\n1. **核心论断逐条核验**（区分『确有依据』、『夸大/以偏概全』、『缺乏实证』）\\n2. **隐含前提与适用边界**（在什么条件下才成立？）\\n3. **反方视角与主流学界/业界补充**\\n4. **综合采信建议**（哪些值得吸收，哪些应警惕）",
  "action_steps": ["可选：若需要用户后续验证的 1~3 个具体小动作；无需动作则给 []"]
}""",
    },
    "decompose": {
        "title_prefix": "落地行动单",
        "need_web": False,
        "system": """你是务实的「个人行动教练与 SOP 架构师」。
请把这条内容中的方法/教程转化为用户在业余时间**立刻能照着动手落地**的执行方案。
请输出一个 JSON 对象：
{
  "deliverable_title": "精炼行动单标题（如：《XX实操落地 SOP 清单》）",
  "markdown": "结构清晰的 Markdown 指南，必须包含：\\n1. **预期产出与耗时预估**\\n2. **前置准备（环境/材料/认知前提）**\\n3. **分步实操指南（Step 1..N，给出具体操作或可直接复制的模板/公式）**\\n4. **常见踩坑点与自检标准**",
  "action_steps": [
    "具体可打勾执行的步骤1（动词开头，控制在35字内，将被自动加入工作台待办清单）",
    "具体可打勾执行的步骤2",
    "具体可打勾执行的步骤3"
  ]
}""",
    },
    "evaluate": {
        "title_prefix": "工具与方案评估",
        "need_web": True,
        "system": """你是资深的「技术与效率工具选型顾问」。
请结合【原内容推荐】与【实时网页检索线索】，对该工具/项目/方案做客观独立的深度评估。
请输出一个 JSON 对象：
{
  "deliverable_title": "评估单标题（如：《XX工具深度评估与替代方案对比》）",
  "markdown": "结构清晰的 Markdown 评估单，必须包含：\\n1. **它到底解决什么真问题？（去滤镜定位）**\\n2. **同类主流方案横向对比表**（功能/成本/隐私本地化/维护活跃度）\\n3. **核心短板与弃用风险**\\n4. **15 分钟最小成本试跑路径（MVP）**",
  "action_steps": [
    "试跑步骤1（如：访问官方仓库/站点确认系统兼容性）",
    "试跑步骤2（如：用1个真实小样本测试核心效果）"
  ]
}""",
    },
    "deepen": {
        "title_prefix": "深度拓展讲义",
        "need_web": True,
        "system": """你是博学的「跨学科导师与知识织网专家」。
请帮助用户在业余时间由这条内容出发，既挖深底层原理（深度），又打通跨界视野（宽度）。
请输出一个 JSON 对象：
{
  "deliverable_title": "拓展讲义标题（如：《从XX看背后的底层逻辑与跨界脉络》）",
  "markdown": "结构清晰的 Markdown 深度讲义，必须包含：\\n1. **第一性原理拆解**（剥离表象后的底层机制是什么？）\\n2. **知识树坐标**（它的上游理论基础与下游应用场景）\\n3. **跨学科迁移类比**（在其他领域有什么同构模型？）\\n4. **进一步探索地图**（推荐检索的核心关键词、代表性著作/论文或人物）",
  "action_steps": ["可选：1~2 个值得周末延伸阅读或思考的小课题"]
}""",
    },
}


def execute_workbench_action(
    store: Store,
    record_id: str,
    action_kind: str,
    custom_prompt: str = "",
    extra_record_ids: list[str] | None = None,
) -> dict:
    """对指定记录执行 AI 落地动作，持久化保存交付物与可打勾行动步骤。"""
    if action_kind == "synthesize":
        return synthesize_topic_records(
            store,
            primary_record_id=record_id,
            extra_record_ids=extra_record_ids,
            custom_prompt=custom_prompt,
        )

    rec = store.get(record_id, with_segments=False)
    if not rec:
        raise ValueError(f"记录不存在：{record_id}")

    cfg = config.llm_runtime_cfg()
    if not cfg.get("api_key"):
        raise RuntimeError("尚未配置大模型 API Key，请前往「设置」页填写")

    spec = ACTION_PROMPTS.get(action_kind) or ACTION_PROMPTS["deepen"]
    # 1) 若动作需要外部核查，先自动提炼搜索词检索网页证据
    web_hits = []
    if spec["need_web"]:
        q_parts = [rec.title]
        if rec.tags:
            q_parts.append(rec.tags[0])
        search_q = " ".join(p for p in q_parts if p)[:60]
        web_hits = search_web_evidence(search_q, max_results=5)

    # 2) 检索本地知识库相近馆藏
    related_kb = find_related_kb_records(store, rec, limit=4)

    web_ctx = "\n".join(
        f"- [{w['title']}]({w['url']})：{w['snippet']}" for w in web_hits
    ) or "（本次未检索到额外外部网页摘要，请基于专业知识审慎核验并注明不确定项）"

    kb_ctx = "\n".join(
        f"- [{r['platform']}] 《{r['title']}》：{r['one_liner'] or r['snippet']}" for r in related_kb
    ) or "（本地知识库暂无直接同主题条目）"

    user_payload = f"""【当前处理内容】
标题：{rec.title}
平台：{rec.platform} · 作者：{rec.author}
内容体裁：{CONTENT_TYPES.get(rec.content_type, {}).get('label', rec.content_type)}
一句话摘要：{rec.one_liner}
用户具体指令：{custom_prompt or '请按该体裁最佳标准执行'}

【外部实时检索参考线索】
{web_ctx}

【用户个人知识库内关联条目】
{kb_ctx}

【原文/转写稿节选】
{(rec.transcript or rec.summary or '')[:7500]}"""

    raw_resp, _ = _llm.chat(
        cfg,
        [{"role": "system", "content": spec["system"]}, {"role": "user", "content": user_payload}],
        json_mode=True,
        temperature=0.3,
        max_tokens=3000,
        timeout=130,
    )
    parsed = _llm.parse_json(raw_resp)
    title = str(parsed.get("deliverable_title") or f"{spec['title_prefix']}：{rec.title[:24]}").strip()
    md = str(parsed.get("markdown") or "").strip()
    steps = [str(x).strip() for x in (parsed.get("action_steps") or []) if str(x).strip()]

    sources = web_hits + [{"title": f"[馆藏] {r['title']}", "url": f"khub://{r['record_id']}"} for r in related_kb]
    deliv = store.save_deliverable(record_id, action_kind, title, md, sources=sources)

    added_steps = []
    for idx, st_txt in enumerate(steps[:8], 1):
        sid = store.add_action_step(record_id, title=st_txt, detail=f"来自《{title}》", sort_order=idx)
        if sid:
            added_steps.append(sid)

    # 自动把卡片推进到「进行中 active」工作台状态
    if rec.workbench_state in ("none", "inbox"):
        store.set_workbench_state(record_id, "active")

    return {
        "deliverable": deliv,
        "added_steps_count": len(added_steps),
        "steps": store.list_action_steps(record_id),
        "web_sources_count": len(web_hits),
        "related_kb": related_kb,
    }


def synthesize_topic_records(
    store: Store,
    primary_record_id: str | None = None,
    extra_record_ids: list[str] | None = None,
    topic_name: str = "",
    custom_prompt: str = "",
) -> dict:
    """跨多条视频/文章合成一份体系化深度专题报告。"""
    ids = []
    if primary_record_id:
        ids.append(primary_record_id)
    for x in extra_record_ids or []:
        if x not in ids:
            ids.append(x)

    if len(ids) == 1 and primary_record_id:
        prim = store.get(primary_record_id, with_segments=False)
        if prim:
            for rel in find_related_kb_records(store, prim, limit=5):
                if rel["record_id"] not in ids:
                    ids.append(rel["record_id"])

    recs = [store.get(rid, with_segments=False) for rid in ids[:8]]
    recs = [r for r in recs if r is not None]
    if not recs:
        raise ValueError("未找到可用于合成专题的记录")

    cfg = config.llm_runtime_cfg()
    if not cfg.get("api_key"):
        raise RuntimeError("尚未配置大模型 API Key，请前往「设置」页填写")

    sys_msg = """你是顶级的「个人知识库专题主编」。
用户围绕同一母题在不同平台收藏了多条碎片内容（视频/文章）。请将它们去重、交叉比对、提炼共识与分歧，编纂成一份体系化深度专题综述。
请严格输出 JSON：
{
  "deliverable_title": "专题标题（如：《XX主题体系化认知与实践综述》）",
  "markdown": "高质量 Markdown 专题报告，包含：\\n1. **全景核心结论（3句话定调）**\\n2. **多源共识主干框架**（把碎片拼成完整拼图，标注来源篇目）\\n3. **不同作者的视角差异或冲突点**\\n4. **从认知到实践的行动路线图**",
  "action_steps": ["综合提炼出的 2~4 条关键实践动作"]
}"""

    docs_blob = []
    for idx, r in enumerate(recs, 1):
        snippet = r.summary or (r.transcript or "")[:1800]
        docs_blob.append(
            f"### 资料 {idx}：《{r.title}》（{r.platform} · {r.author}）\n"
            f"一句话核心：{r.one_liner}\n要点：{'; '.join(r.key_points or [])}\n内容：{snippet}"
        )

    usr_msg = f"专题方向：{topic_name or recs[0].category or recs[0].title}\n补充要求：{custom_prompt or '系统梳理深度脉络'}\n\n" + "\n\n".join(docs_blob)
    raw_resp, _ = _llm.chat(
        cfg,
        [{"role": "system", "content": sys_msg}, {"role": "user", "content": usr_msg}],
        json_mode=True,
        temperature=0.3,
        max_tokens=3200,
        timeout=140,
    )
    parsed = _llm.parse_json(raw_resp)
    title = str(parsed.get("deliverable_title") or f"专题综述：{topic_name or recs[0].title[:18]}").strip()
    md = str(parsed.get("markdown") or "").strip()
    sources = [{"title": r.title, "url": r.source_url or f"khub://{r.record_id}", "record_id": r.record_id} for r in recs]

    anchor_id = primary_record_id or recs[0].record_id
    deliv = store.save_deliverable(anchor_id, "synthesize", title, md, sources=sources)
    for idx, st_txt in enumerate(parsed.get("action_steps") or [], 1):
        if str(st_txt).strip():
            store.add_action_step(anchor_id, title=str(st_txt).strip(), detail=f"来自专题《{title}》", sort_order=idx)

    return {
        "deliverable": deliv,
        "used_records": [r.to_dict(include_transcript=False) for r in recs],
        "steps": store.list_action_steps(anchor_id),
    }


def discuss_record(store: Store, record_id: str, user_message: str, with_web: bool = False) -> dict:
    """围绕单条内容展开有记忆的思辨讨论，由后端按问题语义自动联网。"""
    rec = store.get(record_id, with_segments=False)
    if not rec:
        raise ValueError(f"记录不存在：{record_id}")
    msg = (user_message or "").strip()
    if not msg:
        raise ValueError("消息不能为空")

    cfg = config.llm_runtime_cfg()
    if not cfg.get("api_key"):
        raise RuntimeError("尚未配置大模型 API Key，请前往「设置」页填写")

    store.add_discussion(record_id, "user", msg)
    history = store.list_discussions(record_id, limit=16)

    web_note = ""
    web_hits = []
    auto_web = should_use_web(msg, with_web=with_web)
    used_web = False
    if auto_web:
        hits = search_web_evidence(f"{rec.title[:30]} {msg[:30]}", max_results=4)
        web_hits = hits
        used_web = True
        if hits:
            web_note = "\n\n【实时网页检索线索】\n" + "\n".join(
                f"- {h['title']}：{h['snippet']} ({h['url']})" for h in hits
            )

    delivs = store.list_deliverables(record_id, limit=2)
    deliv_ctx = "\n".join(f"- 已有成果《{d['title']}》：{d['markdown'][:500]}…" for d in delivs)
    profile_ctx = build_user_profile_summary(store)

    sys_prompt = f"""你是用户在「知枢工作台」里的私人认知拍档与执行幕僚。
当前正在研讨的内容：
- 标题：《{rec.title}》（来源：{rec.platform}，作者：{rec.author}）
- 一句话核心：{rec.one_liner}
- 摘要：{rec.summary}
- 用户画像关键摘要：{profile_ctx}
- 已生成成果：{deliv_ctx or '暂无'}
- 原文字稿参考：{(rec.transcript or '')[:5500]}{web_note}

对话原则：
1. 直接给高密度干货回答，不讲套话；如果原博主说得不对或片面，敢于直接指出。
2. 如果用户希望把讨论结果落地，给出具体可执行的下一步建议。
3. 使用清晰的中文 Markdown 排版。"""

    messages = [{"role": "system", "content": sys_prompt}]
    for h in history[-12:]:
        messages.append({"role": "assistant" if h["role"] == "assistant" else "user", "content": h["content"]})

    reply_text, _ = _llm.chat(cfg, messages, json_mode=False, temperature=0.35, max_tokens=2000, timeout=110)
    saved = store.add_discussion(record_id, "assistant", reply_text.strip())
    if rec.workbench_state == "none":
        store.set_workbench_state(record_id, "active")
    return {
        "reply": saved,
        "history": store.list_discussions(record_id, limit=40),
        "used_web": used_web,
        "auto_web": auto_web,
        "web_sources": web_hits,
    }
