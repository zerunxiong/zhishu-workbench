# -*- coding: utf-8 -*-
"""无情信息脱水器（Dehydrator）：
1) 信息密度打分（0-100）与三级分流：high(精读进工作台) / medium(15秒速读卡) / low(水文噪音自动折叠)
2) 视频/文章体裁识别（观点科普 / 教程方法 / 工具项目 / 跨界视野）
3) 结合体裁与具体内容，动态生成 2-3 个专属「让 AI 做事」行动建议（核实 / 拆解 / 评估 / 延伸）
4) 同时保护「纵向深度」与「横向宽度」（跨界高密好内容自动归入 breadth 视野池，绝不误杀）
"""
import json
import re
from urllib.parse import urlsplit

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
   同时输出细粒度 `content_genre`：`tool`（软件工具）、`tutorial`（教程实操）、`opinion`（观点科普）、
   `news`（资讯热点）、`experience`（经验实测）、`cinema`（影视剪辑/故事审美）、`opensource`（GitHub/开源项目）。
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
5. 【5:5 思辨与多模态证据】：
   - 若提供用户分享目的，结论和行动步骤必须优先回应这个目的。
   - 若提供画面分镜理解，将其与转写稿交叉补全；绝不能只因转写为空或过短就把纯图/PPT/操作教程判为噪音。
   - 若标记 transcript_is_bgm_lyrics，歌词已被隔离且不属于正文；必须依据画面文字、平台原文案和置顶热评提炼，不得复述或虚构歌词知识。
   - 热评与楼中楼只作为真实反方线索、适用边界和避坑补充，高赞不代表事实；没有反方证据时严禁捏造。

请严格只输出一个 JSON 对象，格式如下：
{{
  "density_score": 78,
  "density_tier": "high",
  "noise_reason": "",
  "content_type": "tutorial_method",
  "horizon_dim": "depth",
  "clean_title": "去除标题党后的清晰标题（22字以内）",
  "one_liner": "一句话榨干核心结论（35字以内，让人10秒看懂核心价值）",
  "tldr_one_liner": "1~2句人话导读：这是什么内容、讲了什么事、对用户有什么用",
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
{body}

{context_sections}"""


_MARKETING_TAIL_RE = re.compile(
    r"(?:\s+|\s*[-—–_|丨~～:：,，。！!]\s*)"
    r"(?:记得|快来|赶紧|千万|一定)?(?:要|去|来)?"
    r"(?:点赞关注|关注点赞|点赞收藏|点关注|点个关注|关注我|点赞|收藏|评论|转发|"
    r"不要错过|不看后悔|必看|主页有惊喜|橱窗有同款|链接在评论区).*$",
    re.I,
)


def clean_editorial_title(raw_title: str, one_liner: str = "", max_len: int = 26) -> str:
    """剥离平台话题、提及与营销尾巴，保留可直接展示的短标题。"""
    limit = max(1, int(max_len or 26))

    def clean(value: str) -> str:
        text = re.sub(r"https?://\S+", " ", str(value or ""), flags=re.I)
        text = _DOUYIN_SEO_RE.sub(" ", text)
        text = re.sub(r"#[^#\s]+#?", " ", text)
        text = re.sub(r"@[\w\u4e00-\u9fff.-]+", " ", text)
        text = re.sub(r"\s+", " ", text).strip()
        if re.fullmatch(
            r"(?:记得|快来|赶紧|千万|一定)?(?:要|去|来)?"
            r"(?:点赞关注|关注点赞|点赞收藏|点关注|点个关注|关注我|点赞|收藏|评论|转发|不要错过|不看后悔|必看)",
            text, re.I,
        ):
            return ""
        previous = None
        while text and text != previous:
            previous = text
            text = _MARKETING_TAIL_RE.sub("", text).strip(" \t-—–_|丨~～:：,，。！!")
        return text

    title = clean(raw_title)
    summary_title = clean(one_liner)
    if not title or (len(title) > limit and summary_title):
        title = summary_title
    if not title:
        return ""
    if len(title) <= limit:
        return title
    # 优先在天然语义边界截断，避免硬切出一个营销式半句。
    pieces = [p.strip() for p in re.split(r"[，。；！？!?;：:｜|]", title) if p.strip()]
    for piece in pieces:
        if 4 <= len(piece) <= limit:
            return piece
    return title[:limit].rstrip(" \t-—–_|丨~～:：,，。！!")


def detect_content_genre(rec: Record) -> str:
    """在既有四类主分类之上，识别秘书建议真正需要的七种细粒度体裁。"""
    value = lambda key, default="": rec.get(key, default) if isinstance(rec, dict) else getattr(rec, key, default)
    extra = value("extra", {}) or {}
    declared = str(extra.get("content_genre") or "").strip().lower()
    if declared in {"tool", "tutorial", "opinion", "news", "experience", "cinema", "opensource"}:
        return declared
    text = " ".join([
        str(value("title") or ""),
        str(value("summary") or ""),
        str(value("source_url") or ""),
        str(value("transcript") or "")[:2500],
    ]).casefold()
    if re.search(r"github|开源|open[\s_-]?source|代码仓库|源码|仓库地址|repo\b|star\s*榜", text, re.I):
        return "opensource"
    if re.search(r"影视|电影|影片|混剪|剪辑|剧情|人性|镜头|构图|配乐|bgm|故事审美|短剧|导演", text, re.I):
        return "cinema"
    if value("content_type") == "tutorial_method" or re.search(
        r"教程|实操|手把手|步骤|怎么装|怎么搭|如何|入门|训练|方法|sop|清单", text, re.I
    ):
        return "tutorial"
    if re.search(r"新闻|资讯|热点|快讯|发布|宣布|最新进展|行业动态", text, re.I):
        return "news"
    if re.search(r"实测|体验|经验|踩坑|避坑|复盘|亲测|我用|我的经历", text, re.I):
        return "experience"
    if value("content_type") == "tool_project" or re.search(
        r"软件|工具|插件|app|网站|产品|效率神器", text, re.I
    ):
        return "tool"
    return "opinion"


def _finalize_editorial_metadata(rec: Record, *, clean_title: str = "", tldr: str = "") -> Record:
    """AI 与离线路径共用同一落盘契约，且永不丢失平台原始文案。"""
    extra = rec.extra if isinstance(rec.extra, dict) else {}
    rec.extra = extra
    original = str(extra.get("raw_caption") or extra.get("raw_title") or rec.title or "").strip()
    if original:
        extra["raw_caption"] = original
        extra["raw_title"] = original
    short_title = clean_editorial_title(clean_title or rec.title, rec.one_liner)
    if short_title:
        rec.title = short_title
        extra["short_title"] = short_title

    basis = str(tldr or rec.one_liner or rec.summary or "").strip()
    if not basis:
        basis = str((rec.transcript or "").strip())[:180]
    if is_placeholder_summary(basis):
        basis = ""
    sentences = [p.strip() for p in re.split(r"(?<=[。！？!?])", basis) if p.strip()]
    basis = "".join(sentences[:2]).strip()
    if basis and basis[-1:] not in "。！？!?":
        basis += "。"
    extra["tldr_one_liner"] = basis[:240]

    # 延迟导入避免脱水器与执行引擎形成模块级依赖环。
    from .workbench import build_secretary_suggestions

    extra["content_genre"] = detect_content_genre(rec)
    extra["secretary_suggestions"] = build_secretary_suggestions(rec)
    return rec


def _vision_summary(rec: Record) -> str:
    board = (rec.extra or {}).get("storyboard") or {}
    return str(board.get("vision_summary") or "").strip()


def _has_visual_evidence(rec: Record) -> bool:
    extra = rec.extra or {}
    board = extra.get("storyboard") or {}
    return bool(
        board.get("path") or _vision_summary(rec)
        or extra.get("visual_screen_text") or extra.get("keyframes") or extra.get("vault_images")
    )


def _original_caption(rec: Record) -> str:
    extra = rec.extra or {}
    caption = str(
        extra.get("raw_caption") or extra.get("raw_title") or extra.get("caption")
        or extra.get("description") or rec.title or ""
    ).strip()
    if caption and caption == str(extra.get("bgm_lyrics_raw") or "").strip():
        return ""
    return caption


def _comment_threads(rec: Record) -> list:
    """兼容置顶评论字段，并让真正的置顶热评优先进入提示词。"""
    extra = rec.extra or {}
    threads = []
    for key in (
        "pinned_comments", "top_comments", "comments_threads", "comment_threads",
        "hot_comments", "comments",
    ):
        value = extra.get(key) or []
        if isinstance(value, list):
            threads.extend(item for item in value if isinstance(item, dict))
    threads.sort(key=lambda item: not bool(
        item.get("is_author_pinned") or item.get("is_pinned") or item.get("pinned")
        or item.get("is_top") or item.get("up_top")
    ))
    unique = []
    seen = set()
    for item in threads:
        marker = json.dumps(item, ensure_ascii=False, sort_keys=True)
        if marker not in seen:
            seen.add(marker)
            unique.append(item)
    return unique[:8]


def _has_bgm_semantic_evidence(rec: Record) -> bool:
    extra = rec.extra or {}
    return bool(
        extra.get("transcript_is_bgm_lyrics")
        and (extra.get("visual_screen_text") or _original_caption(rec) or _comment_threads(rec))
    )


def build_dehydrate_context(rec: Record) -> str:
    """构建彼此独立的附言、画面和热评证据段，便于审计提示词输入。"""
    extra = rec.extra or {}
    sections = []
    intent_data = extra.get("user_intent") or {}
    intent = intent_data.get("latest") if isinstance(intent_data, dict) else intent_data
    if str(intent or "").strip():
        sections.append(
            "【用户的分享目的】\n" + str(intent).strip()
            + "\n要求：核心结论、摘要与行动步骤必须紧扣此目的，不泛泛复述。"
        )
    visual = _vision_summary(rec)
    if visual:
        sections.append(
            "【画面分镜理解】\n" + visual
            + "\n要求：补充纯图、PPT、图表与软件操作画面信息，与正文相互印证。"
        )
    screen_text = str(extra.get("visual_screen_text") or "").strip()
    if screen_text:
        sections.append(
            "【视觉读屏 / OCR 画面文字】\n" + screen_text
            + "\n要求：这是正文不足时的核心证据，教程导读和步骤必须优先依据这些可见文字。"
        )
    caption = _original_caption(rec)
    if caption:
        sections.append(
            "【平台原文案】\n" + caption
            + "\n要求：原文案用于补充主题与背景，不能用 BGM 歌词代替实操证据。"
        )
    threads = _comment_threads(rec)
    if threads:
        sections.append(
            "【精选高赞热评与楼中楼】\n"
            + json.dumps(threads, ensure_ascii=False, indent=2)
            + "\n要求：把其中真实存在的质疑、失败经历与避坑补充融入 5:5 思辨；"
              "高赞不等于事实，不得捏造材料中不存在的反方。"
        )
    return "\n\n".join(sections)


def dehydrate_record(rec: Record, *, log=print) -> Record:
    """对单条记录执行信息脱水与体裁分析；若未配置或调不通大模型，优雅回退启发式分类。"""
    s = config.load_settings()
    txt = (rec.transcript or "").strip()

    if (
        (rec.status == "no_content" or len(txt) < 12)
        and not _has_visual_evidence(rec) and not _has_bgm_semantic_evidence(rec)
    ):
        rec.density_score = 8
        rec.density_tier = "low"
        rec.noise_reason = rec.extra.get("error") or "纯音乐、无对白或正文过短，无实质信息"
        rec.one_liner = rec.noise_reason
        return _finalize_editorial_metadata(rec)

    cfg = config.llm_runtime_cfg(s)
    if not cfg.get("api_key") and cfg.get("base_url") and cfg.get("model"):
        try:
            host = (urlsplit(cfg["base_url"]).hostname or "").lower()
        except ValueError:
            host = ""
        if host == "localhost" or host == "::1" or host.startswith("127."):
            # vendor.llm 对远程服务强制检查 Key；回环网关允许匿名时使用本地占位值。
            cfg["api_key"] = "local-loopback"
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
        context_sections=build_dehydrate_context(rec),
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
    if _has_visual_evidence(rec) and not _vision_summary(rec) and len(txt) < 40:
        # 文本模型看不到图片，不能在视觉缺失时替它断言“无干货”。
        score = max(score, 45)
        tier = "unrated"
        data["noise_reason"] = ""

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
    genre = str(data.get("content_genre") or "").strip().lower()
    if genre in {"tool", "tutorial", "opinion", "news", "experience", "cinema", "opensource"}:
        rec.extra["content_genre"] = genre
    clean_title = str(data.get("clean_title") or "").strip()
    if clean_title and clean_title != rec.title:
        rec.extra["raw_title"] = rec.title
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
    return _finalize_editorial_metadata(
        rec, clean_title=clean_title, tldr=str(data.get("tldr_one_liner") or "").strip(),
    )


def _apply_heuristic(rec: Record) -> Record:
    visual = _vision_summary(rec)
    has_visual = _has_visual_evidence(rec)
    bgm_context = _has_bgm_semantic_evidence(rec)
    classification_text = (rec.transcript or "") + "\n" + build_dehydrate_context(rec)
    h = heuristic_classify(
        rec.title,
        classification_text,
        "text" if has_visual or bgm_context else rec.status,
        rec.source,
    )
    if has_visual and h["density_tier"] == "low":
        # 有画面但未获得任何文字时只能标“理解不完整”，不能断言没有干货。
        h.update({
            "density_score": 45,
            "density_tier": "unrated",
            "noise_reason": "",
            "category": rec.category or "待补充视觉理解",
        })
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
    if rec.media_type == "note":
        cleaned_body = strip_fluff_caption(rec.transcript or str((rec.extra or {}).get("body_text") or ""))
        rec.transcript = cleaned_body
        if isinstance(rec.extra, dict):
            rec.extra["body_text"] = cleaned_body
            rec.extra.setdefault("layout_mode", "gallery_cards")
    if visual:
        if not rec.summary:
            rec.summary = visual
        if not rec.one_liner:
            rec.one_liner = visual.splitlines()[0][:60]
    elif has_visual and not rec.one_liner:
        clean_cap = strip_fluff_caption(_original_caption(rec))
        rec.one_liner = clean_cap[:60] if clean_cap else ""
        if isinstance(rec.extra, dict):
            rec.extra["pending_dsh_hy4"] = True
    elif bgm_context and not rec.one_liner:
        rec.one_liner = strip_fluff_caption(_original_caption(rec))[:60]
    if bgm_context and not rec.summary:
        rec.summary = str((rec.extra or {}).get("visual_screen_text") or _original_caption(rec))[:500]
    if has_visual:
        rec.noise_reason = ""
    board = (rec.extra or {}).get("storyboard") or {}
    visual_steps = [str(x).strip() for x in ((board.get("vision") or {}).get("steps") or []) if str(x).strip()]
    if visual_steps:
        note = dict((rec.extra or {}).get("note") or {})
        if not note.get("steps"):
            note["steps"] = visual_steps[:8]
        rec.extra["note"] = note
    return _finalize_editorial_metadata(rec)


_PLACEHOLDER_MARKERS = ("已保留画面分镜", "视觉理解暂不可用", "内容待补充", "等待补充可读导读")

_DOUYIN_SEO_RE = re.compile(
    r"(?:\s*[-—–]\s*[^\n]{1,40}于\d{6,8}发布在抖音[^。\n]*[。!]?"
    r"|，?已经收获了[\d.万千百]+个喜欢"
    r"|，?来抖音[，,]?记录美好生活[。!]?)",
    re.IGNORECASE,
)

_FLUFF_PATTERNS = re.compile(
    r"(图文无关|点赞收藏|记得点赞|关注我|双击屏幕|每天更新|主页有更多|纯分享|分享日常|记录生活|今日份开心|随手拍|ootd|plog)",
    re.IGNORECASE,
)


def strip_fluff_caption(text: str) -> str:
    """剔除图文配文里的平台 SEO 尾巴、#话题、@提及、[表情] 与无营养口水词；若剩余无实质内容则直接丢弃为空。"""
    s = str(text or "").strip()
    if not s:
        return ""
    s = _DOUYIN_SEO_RE.sub(" ", s)
    s = re.sub(r"[#＃][^\s#＃@＠,，。！？!?\n]+", " ", s)
    s = re.sub(r"[@＠][^\s#＃@＠,，。！？!?\n]+", " ", s)
    s = re.sub(r"\[[^\[\]]{1,8}\]", " ", s)
    s = _FLUFF_PATTERNS.sub(" ", s)
    s = re.sub(r"\s+", " ", s).strip(" ，,。.!！?？~～-—|/")
    core = re.sub(r"[^\u4e00-\u9fffA-Za-z0-9]", "", s)
    if len(core) < 8:
        return ""
    return s


def is_placeholder_summary(text: str) -> bool:
    s = str(text or "").strip()
    return not s or any(m in s for m in _PLACEHOLDER_MARKERS)


def ai_inspect_and_route(rec: Record, *, settings: dict | None = None) -> dict:
    """入库前先让 AI 审看内容，再决定处理方式（留原片/抽步骤/图文画廊）与排版模式。"""
    s = settings if isinstance(settings, dict) else config.load_settings()
    extra = rec.extra if isinstance(rec.extra, dict) else {}
    base_url = str(s.get("llm_base_url") or "").strip()
    api_key = str(s.get("llm_api_key") or "").strip()
    model = str((s.get("ai_routing") or {}).get("fast_model") or s.get("llm_model") or "").strip()
    is_local = base_url.startswith("http://127.0.0.1") or base_url.startswith("http://localhost")
    if not base_url or not model or (not api_key and not is_local):
        return {"ok": False, "mode": "offline_fallback"}

    caption = _original_caption(rec)
    visual = str(extra.get("visual_screen_text") or ((extra.get("storyboard") or {}).get("vision") or {}).get("summary") or "")
    dm_note = str(extra.get("dm_note") or "")
    transcript = "" if extra.get("transcript_is_bgm_lyrics") else str(rec.transcript or "")[:1200]
    prompt = (
        "你是知枢工作台的内容前置审片与排版路由器。请根据以下视频/图文线索，先判断内容类型，再决定处理策略与排版模式。\n"
        "严格输出 JSON 对象，字段如下：\n"
        '{"content_type":"tutorial|knowledge_ppt|aesthetic_edit|photo_essay|opinion_news|low_value",'
        '"keep_original_video":false,'
        '"layout_mode":"steps_sop|gallery_cards|cinema_player|editorial_digest",'
        '"clean_title":"不超过24字的干净中文标题",'
        '"tldr_one_liner":"1-2句说人话的内容概要",'
        '"reason":"一句路由判断理由"}\n'
        "规则：纯炫技剪辑/高美学无口播画面 keep_original_video 设为 true 且 layout_mode 为 cinema_player；"
        "实操教程/软件硬件步骤 layout_mode 为 steps_sop；穿搭/图文清单 layout_mode 为 gallery_cards；"
        "其余资讯观点 layout_mode 为 editorial_digest。\n\n"
        f"原标题：{rec.title}\n"
        f"原平台文案：{caption[:600]}\n"
        f"用户附言：{dm_note[:300]}\n"
        f"画面读屏：{visual[:800]}\n"
        f"口播字幕：{transcript[:900]}\n"
    )
    try:
        from urllib import request as urlreq

        url = base_url.rstrip("/") + "/chat/completions"
        payload = json.dumps({
            "model": model,
            "temperature": 0.1,
            "max_tokens": 360,
            "messages": [{"role": "user", "content": prompt}],
        }, ensure_ascii=False).encode("utf-8")
        headers = {"Content-Type": "application/json"}
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"
        req = urlreq.Request(url, data=payload, headers=headers, method="POST")
        with urlreq.urlopen(req, timeout=25) as resp:
            data = json.loads(resp.read().decode("utf-8", "ignore"))
        raw_txt = (((data.get("choices") or [{}])[0].get("message") or {}).get("content") or "").strip()
        m = re.search(r"\{[\s\S]*\}", raw_txt)
        parsed = json.loads(m.group(0) if m else raw_txt)
        if not isinstance(parsed, dict):
            return {"ok": False, "mode": "parse_error"}
        route = {
            "ok": True,
            "mode": "ai",
            "content_type": str(parsed.get("content_type") or "opinion_news"),
            "keep_original_video": bool(parsed.get("keep_original_video")),
            "layout_mode": str(parsed.get("layout_mode") or "editorial_digest"),
            "clean_title": str(parsed.get("clean_title") or "").strip()[:32],
            "tldr_one_liner": str(parsed.get("tldr_one_liner") or "").strip()[:160],
            "reason": str(parsed.get("reason") or "").strip()[:120],
        }
        rec.extra = dict(extra)
        rec.extra["ai_route"] = route
        rec.extra["layout_mode"] = route["layout_mode"]
        if route["keep_original_video"]:
            rec.extra["keep_original_video"] = True
        if route["clean_title"] and not is_placeholder_summary(route["clean_title"]):
            rec.extra["short_title"] = route["clean_title"]
            if not rec.title or is_placeholder_summary(rec.title):
                rec.title = route["clean_title"]
        if route["tldr_one_liner"] and not is_placeholder_summary(route["tldr_one_liner"]):
            rec.extra["tldr_one_liner"] = route["tldr_one_liner"]
            rec.one_liner = route["tldr_one_liner"]
        return route
    except Exception as exc:
        return {"ok": False, "mode": "error", "error": str(exc)[:160]}
