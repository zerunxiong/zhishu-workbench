# -*- coding: utf-8 -*-
"""统一数据模型定义：内容卡片、时间轴片段、落地步骤、AI 交付成果与专题。"""
from dataclasses import asdict, dataclass, field
from datetime import datetime


def now_iso() -> str:
    return datetime.now().strftime("%Y-%m-%dT%H:%M:%S")


def fmt_ts(sec: float | None) -> str:
    if sec is None:
        return "00:00"
    total = max(0, int(sec))
    h, rem = divmod(total, 3600)
    m, s = divmod(rem, 60)
    return f"{h:02d}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"


# 四大内容体裁（决定工作台推荐哪些 AI 执行动作）
CONTENT_TYPES = {
    "claim_opinion": {
        "label": "观点 · 科普 · 认知",
        "icon": "⚖️",
        "default_actions": [
            {"kind": "verify", "label": "事实核查与正反思辨", "desc": "联网查证核心论断真伪，补充反方视角与边界条件"},
            {"kind": "deepen", "label": "底层概念与背景深挖", "desc": "拆解背后的第一性原理、学科脉络与延伸阅读"},
        ],
    },
    "tutorial_method": {
        "label": "教程 · 方法论 · 实操",
        "icon": "🛠️",
        "default_actions": [
            {"kind": "decompose", "label": "拆解可执行 SOP 行动单", "desc": "转化为带前置条件、分步动作与避坑提示的可打勾清单"},
            {"kind": "verify", "label": "核查适用前提与常见坑", "desc": "验证该方法在真实场景下的局限性与易错环节"},
        ],
    },
    "tool_project": {
        "label": "工具 · 软件 · 开源项目",
        "icon": "🚀",
        "default_actions": [
            {"kind": "evaluate", "label": "同类对比与上手可行性评估", "desc": "横向对比替代方案、成本隐私与 15 分钟最小试用路径"},
            {"kind": "decompose", "label": "生成最小试跑步骤", "desc": "提炼从零安装配置到跑通第一个效果的实操清单"},
        ],
    },
    "insight_cross": {
        "label": "跨界视野 · 案例 · 趋势",
        "icon": "🔭",
        "default_actions": [
            {"kind": "deepen", "label": "跨学科延伸与知识连接", "desc": "连接历史/商业/科学底层模型，拓展知识宽度"},
            {"kind": "synthesize", "label": "联动馆藏合成深度专题", "desc": "自动检索知识库内相近记录，合并提炼为体系化综述"},
        ],
    },
}


@dataclass
class Segment:
    start: float = 0.0
    end: float = 0.0
    text: str = ""

    def to_dict(self) -> dict:
        return {"start": self.start, "end": self.end, "text": self.text}


@dataclass
class Record:
    record_id: str
    platform: str
    platform_id: str = ""
    source_url: str = ""
    title: str = ""
    author: str = ""
    duration_sec: float | None = None
    media_type: str = "video"              # video | audio | note | article
    status: str = "new"                    # new | text | transcribed | no_content | failed
    text_source: str = ""                  # subtitle | asr | ocr | html
    # --- 脱水层（核心新增） ---
    density_score: int = 50                # 0-100 信息密度评分
    density_tier: str = "unrated"          # high(≥70) | medium(35-69) | low(<35) | unrated
    noise_reason: str = ""                 # 低密度/折叠原因说明
    content_type: str = "claim_opinion"    # claim_opinion | tutorial_method | tool_project | insight_cross
    horizon_dim: str = "depth"             # depth(纵向主业深耕) | breadth(横向跨界视野)
    one_liner: str = ""                    # 一句话脱水核心结论（15秒速读顶栏）
    category: str = ""
    tags: list[str] = field(default_factory=list)
    summary: str = ""
    key_points: list[str] = field(default_factory=list)
    suggested_actions: list[dict] = field(default_factory=list)  # [{kind, label, prompt}]
    # --- 工作台状态 ---
    workbench_state: str = "none"          # none | inbox | active | archived
    starred: bool = False
    # --- 原文与媒体 ---
    transcript: str = ""
    segments: list[Segment] = field(default_factory=list)
    images: list[str] = field(default_factory=list)
    media_path: str = ""
    md_path: str = ""
    engine: str = ""
    source: str = ""                       # 入库通道
    extra: dict = field(default_factory=dict)
    created_at: str = field(default_factory=now_iso)
    updated_at: str = field(default_factory=now_iso)

    def to_dict(self, include_transcript: bool = True) -> dict:
        d = asdict(self)
        extra = self.extra if isinstance(self.extra, dict) else {}
        d["short_title"] = str(extra.get("short_title") or self.title or "").strip()
        d["raw_caption"] = str(extra.get("raw_caption") or extra.get("raw_title") or self.title or "").strip()
        d["tldr_one_liner"] = str(extra.get("tldr_one_liner") or self.one_liner or self.summary or "").strip()
        d["content_genre"] = str(extra.get("content_genre") or "").strip()
        d["secretary_suggestions"] = list(extra.get("secretary_suggestions") or [])
        if not include_transcript:
            d["transcript_preview"] = (self.transcript or "")[:240]
            d["transcript_chars"] = len(self.transcript or "")
            d.pop("transcript", None)
            d.pop("segments", None)
        else:
            d["transcript_chars"] = len(self.transcript or "")
        type_meta = CONTENT_TYPES.get(self.content_type) or CONTENT_TYPES["claim_opinion"]
        d["content_type_label"] = type_meta["label"]
        d["content_type_icon"] = type_meta["icon"]
        return d
