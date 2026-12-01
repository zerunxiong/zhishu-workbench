# -*- coding: utf-8 -*-
"""无情信息脱水器（Dehydrator）：
1) 信息密度打分（0-100）与三级分流：high(精读进工作台) / medium(15秒速读卡) / low(水文噪音自动折叠)
2) 视频/文章体裁识别（观点科普 / 教程方法 / 工具项目 / 跨界视野）
3) 结合体裁与具体内容，动态生成 2-3 个专属「让 AI 做事」行动建议（核实 / 拆解 / 评估 / 延伸）
4) 同时保护「纵向深度」与「横向宽度」（跨界高密好内容自动归入 breadth 视野池，绝不误杀）
"""
from . import config
from .schema import CONTENT_TYPES, Record
from .store import heuristic_classify
from .vendor import llm as _llm

DEHYDRATE_SYSTEM = """你是一位极其严苛的「个人认知策展人与信息脱水专家」。
用户的时间非常宝贵，在业余时间拓展认知的深度与宽度。你会收到一条视频转写稿或文章正文（可能含同音错别字，请按上下文自动纠正专有名词）。

用户的长期深耕方向：{focus_topics}
是否开启跨界宽度视野保护：{breadth_mode}

你的任务是：
1. 【榨干水分，评估信息密度（0-100分）】：
   - 0~34分（low，水文/噪音）：纯带货广告、情绪宣泄、车轱辘话凑时长、毫无论据的标题党、纯背景音乐/搞笑段子、或抓取失败的登录墙/报错页。直接标 low 并给出犀利的 `noise_reason`。
   - 35~69分（medium，15秒速读）：有一定实用技巧、单一资讯或常识梳理，但不需要花时间深度研读，看 3 条要点即可吸收完毕。
   - 70~100分（high，高密精选）：逻辑严密、有增量洞见、可落地的硬核方法论/好工具，或令人耳目一新的跨学科高质量科普。
2. 【识别内容体裁 `content_type`】（严格四选一）：
   - `claim_opinion`：观点论述、科普解释、行业判断、人物/现象分析
   - `tutorial_method`：实操教程、学习/工作方法论、训练步骤、技能指南
   - `tool_project`：软件工具、AI 产品、开源项目、网站资源评测推荐
   - `insight_cross`：跨学科新知（历史/心理/科学/审美/商业案例）、宏观趋势启发
3. 【区分深度与宽度 `horizon_dim`】（二选一）：
   - `depth`：贴合用户长期深耕方向的内容
   - `breadth`：虽然不在用户主业方向内，但视角独特、拓展认知边界的跨领域优质内容
4. 【按内容体裁量身定制 2~3 个「让 AI 落地做事」建议 `suggested_actions`】：
   - `kind` 只能从 `["verify", "decompose", "evaluate", "deepen", "synthesize"]` 中选：
     * 观点/科普类优先给 `verify`（核查关键论据/数据真伪与反方视角）和 `deepen`（深挖底层原理或背景）
     * 教程/方法类优先给 `decompose`（拆解为可打勾执行的 SOP 清单）和 `verify`（核实适用前提与避坑点）
     * 工具/项目类优先给 `evaluate`（横向对比同类方案与上手门槛评估）和 `decompose`（15分钟最小试跑步骤）
     * 跨界视野类优先给 `deepen`（跨学科知识关联延伸）和 `synthesize`（联动馆藏合成专题）
   - `label`：14字以内的具体动作按钮名（如“核查该间歇断食说法的医学依据”、“拆成周末可跑通的配置清单”）
   - `prompt`：交给执行 AI 的明确任务指令（一句话说清核查什么、拆解什么或补充什么）

请严格只输出一个 JSON 对象，格式如下：
{{
  "density_score": 78,
  "density_tier": "high",
  "noise_reason": "",
  "content_type": "tutorial_method",
  "horizon_dim": "depth",
  "clean_title": "去除标题党后的清晰标题（22字以内）",
  "one_liner": "一句话榨干核心结论（35字以内，让人10秒看懂核心价值）",
  "category": "简短主题分类（如 AI编程 / 认知心理 / 英语词汇 / 效率工具 / 商业洞察 / 健康训练）",
  "tags": ["核心标签1", "核心标签2", "核心标签3"],
  "summary": "100~180字的高密度脱水摘要（只留干货论据与结论，删掉一切客套废话）",
  "key_points": [
    "增量要点1（具体、有信息量，不要空话）",
    "增量要点2",
    "增量要点3"
  ],
  "steps": ["若含实操方法，提取关键行动步骤；否则给空数组 []"],
  "tools": [{{"name": "提及的工具/书名/项目名", "use": "一句话说明用途"}}],
  "concepts": [{{"term": "核心概念/术语", "explain": "通俗精准解释"}}],
  "suggested_actions": [
    {{"kind": "decompose", "label": "拆解为可勾选实操步骤", "prompt": "将该视频的方法拆解为前置准备、具体执行步骤与验收标准"}},
    {{"kind": "verify", "label": "核查该方法的局限与反例", "prompt": "核实该方法在实际使用中的前提条件、常见误区与反面案例"}}
  ]
}}"""

DEHYDRATE_USER = """来源平台：{platform}
原标题：{title}
作者：{author}
正文/转写稿（共 {chars} 字）：
{body}"""


def dehydrate_record(rec: Record, *, log=print) -> Record:
    """对单条记录执行信息脱水与体裁分析；若未配置或调不通大模型，优雅回退启发式分类。"""
    s = config.load_settings()
    txt = (rec.transcript or "").strip()

    if rec.status == "no_content" or len(txt) < 12:
        rec.density_score = 8
        rec.density_tier = "low"
        rec.noise_reason = rec.extra.get("error") or "纯音乐、无对白或正文过短，无实质信息"
        rec.one_liner = rec.noise_reason
        return rec

    cfg = config.llm_runtime_cfg(s)
    if not cfg.get("api_key") or not cfg.get("base_url") or not cfg.get("model"):
        log("[khub] 未配置大模型 API Key，使用本地启发式初筛")
        return _apply_heuristic(rec)

    clipped = txt[:8500]
    sys_msg = DEHYDRATE_SYSTEM.format(
        focus_topics=s.get("focus_topics") or config.DEFAULT_SETTINGS["focus_topics"],
        breadth_mode="开启（跨领域高密内容请给高分并标为 breadth）" if s.get("breadth_mode", True) else "仅聚焦主方向",
    )
    usr_msg = DEHYDRATE_USER.format(
        platform=rec.platform,
        title=rec.title or "",
        author=rec.author or "",
        chars=len(txt),
        body=clipped,
    )

    try:
        raw_resp, used_tokens = _llm.chat(
            cfg,
            [{"role": "system", "content": sys_msg}, {"role": "user", "content": usr_msg}],
            json_mode=True,
            temperature=0.25,
            max_tokens=2200,
            timeout=110,
        )
        data = _llm.parse_json(raw_resp)
    except Exception as e:
        log(f"[khub] AI 脱水调用异常（回退启发式初筛）：{e}")
        rec.extra["dehydrate_error"] = str(e)
        return _apply_heuristic(rec)

    score = max(0, min(100, int(data.get("density_score") or 50)))
    tier = str(data.get("density_tier") or "").lower()
    if tier not in ("high", "medium", "low"):
        tier = "high" if score >= 70 else ("medium" if score >= 35 else "low")

    ctype = str(data.get("content_type") or "claim_opinion")
    if ctype not in CONTENT_TYPES:
        ctype = "claim_opinion"

    hdim = str(data.get("horizon_dim") or "depth")
    if hdim not in ("depth", "breadth"):
        hdim = "depth"

    rec.density_score = score
    rec.density_tier = tier
    rec.noise_reason = str(data.get("noise_reason") or "").strip()
    rec.content_type = ctype
    rec.horizon_dim = hdim
    if data.get("clean_title") and (not rec.title or len(rec.title) > 45 or "#" in rec.title):
        rec.extra["raw_title"] = rec.title
        rec.title = str(data["clean_title"]).strip()
    rec.one_liner = str(data.get("one_liner") or "").strip()
    rec.category = str(data.get("category") or rec.category or "未分类").strip()
    rec.tags = [str(t).strip() for t in (data.get("tags") or []) if str(t).strip()][:6]
    rec.summary = str(data.get("summary") or "").strip()
    rec.key_points = [str(p).strip() for p in (data.get("key_points") or []) if str(p).strip()][:8]

    acts = []
    for a in data.get("suggested_actions") or []:
        if isinstance(a, dict) and a.get("label"):
            k = a.get("kind") if a.get("kind") in ("verify", "decompose", "evaluate", "deepen", "synthesize") else "verify"
            acts.append({
                "kind": k,
                "label": str(a["label"])[:24],
                "prompt": str(a.get("prompt") or a["label"])[:200],
            })
    if not acts:
        acts = [
            {"kind": a["kind"], "label": a["label"], "prompt": a["desc"]}
            for a in CONTENT_TYPES[ctype]["default_actions"]
        ]
    rec.suggested_actions = acts

    rec.extra["note"] = {
        "steps": [str(x) for x in (data.get("steps") or []) if str(x).strip()],
        "tools": data.get("tools") or [],
        "concepts": data.get("concepts") or [],
        "tokens": used_tokens,
    }
    rec.extra.pop("dehydrate_error", None)
    return rec


def _apply_heuristic(rec: Record) -> Record:
    h = heuristic_classify(rec.title, rec.transcript, rec.status, rec.source)
    rec.density_score = h["density_score"]
    rec.density_tier = h["density_tier"]
    rec.noise_reason = h["noise_reason"]
    rec.content_type = h["content_type"]
    rec.horizon_dim = h["horizon_dim"]
    if not rec.category and h["category"]:
        rec.category = h["category"]
    if not rec.suggested_actions:
        rec.suggested_actions = [
            {"kind": a["kind"], "label": a["label"], "prompt": a["desc"]}
            for a in CONTENT_TYPES[rec.content_type]["default_actions"]
        ]
    return rec
