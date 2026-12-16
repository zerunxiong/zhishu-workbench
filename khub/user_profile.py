# -*- coding: utf-8 -*-
"""知枢多维用户画像引擎（V2.1 Block E）与 V2.2 算法反向驯化飞轮底座。

从馆藏内容、平台信噪比、高频信任博主、分享附言意图（user_intent）、
工作台实际行动完成率、以及手动剔除拉黑的低质内容（ignored_records）六个侧面，
纯本地零成本生成客观、坦诚的多维画像与结构化算法转向信号包（algo_steering_profile）。
"""
from __future__ import annotations

import inspect
import json
import re
import urllib.request
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from typing import Any, Callable

from . import config
from .schema import CONTENT_TYPES, now_iso
from .store import Store, _lock
from .vendor import llm as _llm

PROFILE_SCHEMA_V = 1
PROFILE_META_KEY = "v21_user_profile"
STEERING_CONTRACT_VERSION = "v2.2-steering-1"

_VOCAB_CATEGORY = "语言与词汇积累"
_NOISE_CATEGORIES = {"无干货/纯画面", "娱乐与休闲预览"}
_PLACEHOLDER_AUTHORS = {"", "未知", "匿名", "佚名", "unknown", "none", "null", "n/a", "无"}

_PLATFORM_LABELS = {
    "bilibili": "B站",
    "douyin": "抖音",
    "wechat": "微信公众号",
    "zhihu": "知乎",
    "xiaohongshu": "小红书",
    "youtube": "YouTube",
    "x": "X (Twitter)",
    "twitter": "X (Twitter)",
    "facebook": "Facebook",
    "web": "网页文章",
    "local": "本地文档",
    "rss": "RSS 订阅",
    "unknown": "其他来源",
}

# 高信号中文意图词表（优先精准命中，避免无意义碎片切词）
_INTENT_LEXICON = (
    "周末实操", "周末落地", "照着做", "照着搭", "动手搭", "动手试", "试跑一下", "最小试跑",
    "选型对比", "横向对比", "工具选型", "框架选型", "工具试用", "效率工具", "开源项目",
    "源码阅读", "架构拆解", "部署搭建", "本地部署", "自动化", "工作流", "提示词",
    "写论文", "论文参考", "科研参考", "文献调研", "实验设计", "复现代码", "方法论",
    "事实核查", "核查真伪", "查证核实", "验证一下", "反方视角", "深度研读",
    "学习笔记", "知识体系", "复盘总结", "面试准备", "技术分享", "写作素材",
    "投资参考", "理财规划", "宏观分析", "商业模式", "产品设计", "副业变现",
    "比价购买", "选购参考", "避坑指南", "健身训练", "睡眠改善", "饮食管理",
    "模板复用", "灵感收集", "跨界启发", "稍后看", "先存着", "备用资料",
)

# 意图主题归类规则
_INTENT_THEME_RULES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("实操落地与搭建", ("实操", "照着", "动手", "部署", "搭建", "试跑", "落地", "复现", "脚本", "自动化", "工作流")),
    ("工具选型与评测", ("选型", "对比", "评测", "替代", "工具", "开源", "插件", "框架", "试用", "神器")),
    ("研究与深度研读", ("论文", "科研", "源码", "原理", "架构", "研读", "方法论", "文献", "实验", "模型")),
    ("事实核查与避坑", ("核查", "查证", "真伪", "靠谱", "验证", "避坑", "反例", "局限", "比价")),
    ("备查与灵感囤积", ("以后", "稍后", "先存", "备用", "参考", "素材", "灵感", "收藏", "留着")),
)

# 噪音模式识别规则
_NOISE_PATTERN_RULES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("纯音乐/无实质对白", ("纯音乐", "无对白", "卡点", "bgm", "纯画面", "无实质", "asmr", "空镜", "no_content")),
    ("营销带货与软广", ("带货", "广告", "软广", "推广", "营销", "种草", "卖课", "割韭菜", "直播间", "恰饭", "引流")),
    ("标题党与情绪宣泄", ("标题党", "震惊", "焦虑", "情绪", "水文", "车轱辘", "废话", "凑时长", "引战", "夸大", "胡扯")),
    ("碎片娱乐与消遣", ("搞笑", "段子", "娱乐", "八卦", "吃瓜", "短剧", "萌宠", "生日碎片", "闲聊", "吐槽")),
    ("抓取失败/登录墙", ("登录墙", "付费墙", "403", "404", "报错", "验证", "captcha", "空白页", "超时", "失败")),
)

_STOPWORDS = {
    "的", "了", "在", "是", "我", "你", "他", "她", "它", "有", "和", "就", "不", "也",
    "都", "很", "太", "真", "挺", "把", "给", "被", "让", "用", "做", "去", "来", "看",
    "找", "学", "搞", "想", "要", "会", "能", "可", "以", "及", "与", "或", "但", "而",
    "这", "那", "一个", "一下", "这个", "那个", "一些", "这种", "可以", "用来", "准备",
    "想要", "打算", "看看", "感觉", "比较", "非常", "或者", "以及", "顺便", "直接",
    "还是", "需要", "应该", "可能", "其实", "就是", "还是", "时候", "东西", "内容",
    "视频", "文章", "帖子", "记录", "关于", "相关", "一下", "有点", "不错", "适合",
    "如何", "怎么", "为什么", "什么", "哪些", "真的", "没有", "不要", "不能", "不是",
    "the", "and", "for", "with", "this", "that", "from", "into", "about", "video",
}

_NOISE_LEXICON = (
    "标题党", "带货", "软广", "广告", "营销", "卖课", "割韭菜", "恰饭", "种草",
    "纯音乐", "纯卡点", "无对白", "无干货", "水文", "废话", "凑时长", "车轱辘",
    "情绪宣泄", "制造焦虑", "焦虑", "引战", "震惊", "搞笑", "段子", "娱乐",
    "八卦", "短剧", "登录墙", "付费墙", "抓取失败", "空白页", "asmr", "bgm",
)

_FILLER_PHRASES_RE = re.compile(
    r"(?:以后有空再?|有空再|以后|稍后|顺便|准备|想要|打算|用来|不知道|的人|再做|一下|一个|比较|非常|各种|所有|全网最火|学会|彻底)"
)


def _safe_json_loads(raw: Any, default: Any) -> Any:
    if raw is None or raw == "":
        return default
    if isinstance(raw, type(default)):
        return raw
    try:
        parsed = json.loads(raw)
        return parsed if isinstance(parsed, type(default)) else default
    except Exception:
        return default


def _parse_dt(raw: str | None) -> datetime | None:
    s = (raw or "").strip()
    if not s:
        return None
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(s)
        if dt.tzinfo is not None:
            dt = dt.astimezone().replace(tzinfo=None)
        return dt
    except Exception:
        pass
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d"):
        try:
            return datetime.strptime(s[:19], fmt)
        except Exception:
            continue
    return None


def _platform_label(platform: str) -> str:
    p = (platform or "unknown").strip().lower() or "unknown"
    return _PLATFORM_LABELS.get(p, p)


def _norm_category(cat: str | None) -> str:
    c = (cat or "").strip()
    return c if c else "未分类"


def _extract_user_intent(extra: dict) -> str:
    if not isinstance(extra, dict):
        return ""
    for key in ("user_intent", "intent", "share_note", "user_note"):
        val = extra.get(key)
        if isinstance(val, str) and val.strip():
            return val.strip()
        if isinstance(val, list):
            joined = " ".join(str(x).strip() for x in val if str(x).strip())
            if joined:
                return joined
        if isinstance(val, dict):
            txt = str(val.get("text") or val.get("note") or val.get("reason") or "").strip()
            if txt:
                return txt
    return ""


def _extract_keywords(
    texts: list[str],
    *,
    lexicon: tuple[str, ...],
    max_items: int = 12,
    min_len: int = 2,
) -> list[dict]:
    """纯标准库中英文关键词抽取器（词表优先 + 英文术语 + 中文词块/高频二三元组）。"""
    counts: Counter = Counter()
    samples: dict[str, list[str]] = defaultdict(list)

    def _record_hit(term: str, raw_text: str):
        counts[term] += 1
        if len(samples[term]) < 3 and raw_text not in samples[term]:
            samples[term].append(raw_text[:80])

    # 1) 每条文本独立去重计数（统计“出现在多少条文本中”）
    clause_pool: list[tuple[str, str]] = []  # (clause, raw_text)
    for raw in texts:
        text = (raw or "").strip()
        if not text:
            continue
        low = text.casefold()
        hit_in_doc: set[str] = set()

        # 优先命中领域词表
        for term in lexicon:
            t_low = term.casefold()
            if t_low in low and term not in hit_in_doc:
                hit_in_doc.add(term)
                _record_hit(term, text)

        # 英文/技术缩写术语（RAG, Agent, MCP, Python, LLM, SOP 等）
        for m in re.finditer(r"[A-Za-z][A-Za-z0-9_+#.-]{1,22}", text):
            tok = m.group(0).strip("._-")
            if len(tok) < 2 or tok.casefold() in _STOPWORDS:
                continue
            norm_tok = tok.upper() if len(tok) <= 4 and tok.isalpha() else tok
            if norm_tok.casefold() not in {x.casefold() for x in hit_in_doc}:
                hit_in_doc.add(norm_tok)
                _record_hit(norm_tok, text)

        # 拆中文短语块（先清洗高频口语填充短语，再按虚词切分）
        cleaned = re.sub(r"[A-Za-z0-9_+#.-]+", " ", text)
        cleaned = _FILLER_PHRASES_RE.sub(" ", cleaned)
        for seg in re.split(r"[\s,，。！？!?;；:：、/\\()（）\[\]【】\"'“”‘’\-—·|~`%％]+", cleaned):
            seg = seg.strip()
            if len(seg) < min_len:
                continue
            parts = re.split(r"[的了在是我你他把给被让用做去来看找学想会能可以及与或但而这那再]+", seg)
            for p in parts:
                p = p.strip()
                if len(p) < min_len or p in _STOPWORDS:
                    continue
                if 2 <= len(p) <= 4:
                    if p not in hit_in_doc and not any(
                        (p in h or h in p) for h in hit_in_doc if len(h) >= 2
                    ):
                        hit_in_doc.add(p)
                        _record_hit(p, text)
                elif len(p) > 4:
                    clause_pool.append((p, text))

    # 2) 对较长未命中词表的中文片段，提取跨文本复现的 2-3 字词块
    if clause_pool:
        ngram_docs: dict[str, set[int]] = defaultdict(set)
        ngram_sample: dict[str, str] = {}
        for idx, (clause, raw_text) in enumerate(clause_pool):
            for n in (3, 2):
                for i in range(0, len(clause) - n + 1):
                    g = clause[i : i + n]
                    if g in _STOPWORDS:
                        continue
                    ngram_docs[g].add(idx)
                    ngram_sample.setdefault(g, raw_text[:80])
        for g, doc_ids in sorted(ngram_docs.items(), key=lambda kv: (len(kv[1]), len(kv[0])), reverse=True):
            if len(doc_ids) < 2:
                continue
            if any(g in existing for existing in counts if len(existing) >= len(g)):
                continue
            counts[g] += len(doc_ids)
            if ngram_sample[g] not in samples[g]:
                samples[g].append(ngram_sample[g])

    # 3) 过滤被更长同频词完全包含的子串，保持榜单清爽
    ranked = sorted(counts.items(), key=lambda kv: (-kv[1], -len(kv[0]), kv[0]))
    selected: list[tuple[str, int]] = []
    for term, cnt in ranked:
        if any(term != k and term.casefold() in k.casefold() and c >= cnt for k, c in selected):
            continue
        selected.append((term, cnt))
        if len(selected) >= max_items:
            break

    return [
        {"keyword": term, "count": int(cnt), "samples": samples.get(term, [])}
        for term, cnt in selected
    ]


def _load_records(store: Store) -> list[dict]:
    with _lock:
        rows = store.con.execute(
            "SELECT record_id, platform, title, author, status, density_score, density_tier, "
            "noise_reason, content_type, horizon_dim, one_liner, category, tags_json, "
            "workbench_state, starred, source, extra_json, created_at, updated_at "
            "FROM records ORDER BY created_at DESC, updated_at DESC"
        ).fetchall()
    out: list[dict] = []
    for r in rows:
        d = dict(r)
        extra = _safe_json_loads(d.get("extra_json"), {})
        tags = [str(t).strip() for t in _safe_json_loads(d.get("tags_json"), []) if str(t).strip()]
        platform = str(d.get("platform") or "unknown").strip().lower() or "unknown"
        out.append({
            "record_id": str(d.get("record_id") or ""),
            "platform": platform,
            "title": str(d.get("title") or "").strip(),
            "author": str(d.get("author") or "").strip(),
            "status": str(d.get("status") or "").strip(),
            "density_score": int(d.get("density_score") or 0),
            "density_tier": str(d.get("density_tier") or "unrated").strip().lower() or "unrated",
            "noise_reason": str(d.get("noise_reason") or "").strip(),
            "content_type": str(d.get("content_type") or "claim_opinion").strip(),
            "horizon_dim": str(d.get("horizon_dim") or "depth").strip().lower() or "depth",
            "one_liner": str(d.get("one_liner") or "").strip(),
            "category": _norm_category(d.get("category")),
            "raw_category": str(d.get("category") or "").strip(),
            "tags": tags,
            "workbench_state": str(d.get("workbench_state") or "none").strip().lower() or "none",
            "starred": bool(d.get("starred")),
            "source": str(d.get("source") or "").strip(),
            "extra": extra,
            "user_intent": _extract_user_intent(extra),
            "created_at": str(d.get("created_at") or "").strip(),
            "updated_at": str(d.get("updated_at") or "").strip(),
            "dt": _parse_dt(d.get("created_at")) or _parse_dt(d.get("updated_at")),
        })
    return out


def _load_steps_and_deliverables(store: Store) -> tuple[list[dict], list[dict]]:
    with _lock:
        step_rows = store.con.execute(
            "SELECT id, record_id, title, status, created_at, done_at FROM action_steps"
        ).fetchall()
        deliv_rows = store.con.execute(
            "SELECT id, record_id, action_kind, title, created_at FROM deliverables"
        ).fetchall()
    return [dict(r) for r in step_rows], [dict(r) for r in deliv_rows]


def _load_ignored_records(store: Store) -> tuple[list[dict], bool]:
    """优雅读取 ignored_records（表不存在时返回空列表，绝不报错）。"""
    out: list[dict] = []
    seen_keys: set[str] = set()
    table_exists = False

    with _lock:
        tbl = store.con.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='ignored_records'"
        ).fetchone()
        if tbl:
            table_exists = True
            try:
                rows = store.con.execute("SELECT * FROM ignored_records").fetchall()
            except Exception:
                rows = []
            for r in rows:
                d = dict(r)
                tags_raw = d.get("tags_json") if "tags_json" in d else d.get("tags")
                tags = [str(t).strip() for t in _safe_json_loads(tags_raw, []) if str(t).strip()]
                rid = str(d.get("record_id") or d.get("item_key") or d.get("id") or "").strip()
                title = str(d.get("title") or "").strip()
                key = rid or f"{d.get('platform', '')}:{title}"
                if key in seen_keys:
                    continue
                seen_keys.add(key)
                out.append({
                    "record_id": rid,
                    "platform": str(d.get("platform") or "unknown").strip().lower() or "unknown",
                    "source": str(d.get("source") or d.get("channel") or "").strip(),
                    "title": title,
                    "author": str(d.get("author") or "").strip(),
                    "category": str(d.get("category") or "").strip(),
                    "reason": str(
                        d.get("reason")
                        or d.get("ignore_reason")
                        or d.get("noise_reason")
                        or d.get("note")
                        or ""
                    ).strip(),
                    "tags": tags,
                    "created_at": str(
                        d.get("ignored_at") or d.get("created_at") or d.get("updated_at") or ""
                    ).strip(),
                })

        # 顺带兼容同库内的 triage_items(status='ignored')
        triage_tbl = store.con.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='triage_items'"
        ).fetchone()
        if triage_tbl:
            try:
                trows = store.con.execute(
                    "SELECT * FROM triage_items WHERE status='ignored'"
                ).fetchall()
            except Exception:
                trows = []
            for r in trows:
                d = dict(r)
                key = str(d.get("record_id") or d.get("item_key") or d.get("title") or "").strip()
                if key and key in seen_keys:
                    continue
                if key:
                    seen_keys.add(key)
                meta = _safe_json_loads(d.get("raw_meta_json"), {})
                out.append({
                    "record_id": str(d.get("record_id") or d.get("item_key") or "").strip(),
                    "platform": str(d.get("platform") or "unknown").strip().lower() or "unknown",
                    "source": str(meta.get("source") or d.get("container_id") or "").strip(),
                    "title": str(d.get("title") or "").strip(),
                    "author": str(d.get("author") or "").strip(),
                    "category": str(meta.get("category") or "").strip(),
                    "reason": str(meta.get("ignore_reason") or meta.get("reason") or "手动忽略").strip(),
                    "tags": [],
                    "created_at": str(d.get("updated_at") or d.get("created_at") or "").strip(),
                })

    return out, table_exists


def _build_topic_spectrum(records: list[dict], recent_days: int, now_dt: datetime) -> dict:
    cutoff = now_dt - timedelta(days=max(1, int(recent_days)))
    total = len(records)
    recent_records = [r for r in records if r["dt"] is not None and r["dt"] >= cutoff]
    recent_total = len(recent_records)

    by_cat: dict[str, list[dict]] = defaultdict(list)
    recent_by_cat: Counter = Counter()
    for r in records:
        by_cat[r["category"]].append(r)
        if r["dt"] is not None and r["dt"] >= cutoff:
            recent_by_cat[r["category"]] += 1

    categories: list[dict] = []
    rising_topics: list[str] = []
    cooling_topics: list[str] = []

    for cat, items in sorted(by_cat.items(), key=lambda kv: (-len(kv[1]), kv[0])):
        cnt = len(items)
        rcnt = int(recent_by_cat.get(cat, 0))
        all_share = round(cnt / total, 4) if total else 0.0
        rec_share = round(rcnt / recent_total, 4) if recent_total else 0.0
        delta = round(rec_share - all_share, 4) if recent_total else 0.0
        if recent_total == 0:
            trend = "stable"
        elif delta >= 0.05:
            trend = "rising"
            if cat not in _NOISE_CATEGORIES and cat != "未分类":
                rising_topics.append(cat)
        elif delta <= -0.05:
            trend = "falling"
            if cat not in _NOISE_CATEGORIES and cat != "未分类":
                cooling_topics.append(cat)
        else:
            trend = "stable"

        avg_density = round(sum(x["density_score"] for x in items) / cnt, 1) if cnt else 0.0
        high_cnt = sum(1 for x in items if x["density_tier"] == "high" or x["density_score"] >= 70)
        breadth_cnt = sum(1 for x in items if x["horizon_dim"] == "breadth")
        depth_cnt = cnt - breadth_cnt
        tag_freq = Counter(t for x in items for t in x["tags"])

        categories.append({
            "category": cat,
            "count": cnt,
            "recent_count": rcnt,
            "all_time_share": all_share,
            "recent_30d_share": rec_share,
            "share_delta": delta,
            "trend": trend,
            "avg_density": avg_density,
            "high_density_count": high_cnt,
            "depth_ratio": round(depth_cnt / cnt, 4) if cnt else 0.0,
            "breadth_ratio": round(breadth_cnt / cnt, 4) if cnt else 0.0,
            "top_tags": [t for t, _ in tag_freq.most_common(5)],
        })

    depth_all = sum(1 for r in records if r["horizon_dim"] != "breadth")
    breadth_all = total - depth_all
    ctype_counts = Counter(r["content_type"] for r in records)
    ctype_mix = {}
    for ck in CONTENT_TYPES:
        c = int(ctype_counts.get(ck, 0))
        ctype_mix[ck] = {
            "label": CONTENT_TYPES[ck]["label"],
            "count": c,
            "share": round(c / total, 4) if total else 0.0,
        }

    return {
        "recent_days": int(recent_days),
        "total_records": total,
        "recent_records": recent_total,
        "categories": categories,
        "rising_topics": rising_topics,
        "cooling_topics": cooling_topics,
        "horizon_balance": {
            "depth_count": depth_all,
            "breadth_count": breadth_all,
            "depth_share": round(depth_all / total, 4) if total else 0.0,
            "breadth_share": round(breadth_all / total, 4) if total else 0.0,
        },
        "content_type_mix": ctype_mix,
    }


def _build_trusted_authors(
    records: list[dict],
    steps_by_rec: dict[str, dict],
    ignored_records: list[dict],
) -> list[dict]:
    ignored_authors: Counter = Counter()
    for ig in ignored_records:
        a = (ig.get("author") or "").strip()
        if a and a.casefold() not in _PLACEHOLDER_AUTHORS:
            ignored_authors[(a, ig.get("platform") or "unknown")] += 1

    grouped: dict[tuple[str, str, str], list[dict]] = defaultdict(list)
    for r in records:
        author = r["author"].strip()
        if not author or author.casefold() in _PLACEHOLDER_AUTHORS:
            continue
        if r["density_tier"] == "low" or r["density_score"] < 35:
            continue
        if r["category"] in _NOISE_CATEGORIES:
            continue
        grouped[(author, r["platform"], r["category"])].append(r)

    candidates: list[dict] = []
    for (author, platform, category), items in grouped.items():
        cnt = len(items)
        ig_cnt = ignored_authors.get((author, platform), 0)
        if ig_cnt >= cnt and ig_cnt > 0:
            continue
        avg_density = round(sum(x["density_score"] for x in items) / cnt, 1)
        high_cnt = sum(1 for x in items if x["density_tier"] == "high" or x["density_score"] >= 70)
        starred_cnt = sum(1 for x in items if x["starred"])
        done_steps = sum(steps_by_rec.get(x["record_id"], {}).get("done", 0) for x in items)

        # 高频高密优先；单篇仅保留极高密度（>=75）或星标/已落地博主
        if cnt < 2 and avg_density < 75 and starred_cnt == 0 and done_steps == 0:
            continue
        if avg_density < 55:
            continue

        trust_score = round(
            avg_density * 0.65
            + min(30.0, cnt * 8.0)
            + min(10.0, starred_cnt * 4.0 + done_steps * 2.5)
            - ig_cnt * 12.0,
            1,
        )
        candidates.append({
            "author": author,
            "platform": platform,
            "category": category,
            "count": cnt,
            "avg_density": avg_density,
            "high_count": high_cnt,
            "starred_count": starred_cnt,
            "completed_steps": done_steps,
            "trust_score": max(0.0, min(100.0, trust_score)),
        })

    candidates.sort(key=lambda x: (-x["count"], -x["avg_density"], -x["trust_score"], x["author"]))
    return candidates[:15]


def _build_intent_and_action(
    records: list[dict],
    steps: list[dict],
    deliverables: list[dict],
) -> tuple[dict, dict[str, dict]]:
    rec_map = {r["record_id"]: r for r in records}
    steps_by_rec: dict[str, dict] = defaultdict(lambda: {"total": 0, "done": 0, "open": 0})
    for st in steps:
        rid = str(st.get("record_id") or "")
        if rid not in rec_map:
            continue
        steps_by_rec[rid]["total"] += 1
        if str(st.get("status") or "").lower() == "done":
            steps_by_rec[rid]["done"] += 1
        else:
            steps_by_rec[rid]["open"] += 1

    deliv_by_rec: Counter = Counter()
    for dv in deliverables:
        rid = str(dv.get("record_id") or "")
        if rid in rec_map:
            deliv_by_rec[rid] += 1

    # 1) user_intent 关键词与主题
    intent_texts = [r["user_intent"] for r in records if r["user_intent"]]
    intent_keywords = _extract_keywords(intent_texts, lexicon=_INTENT_LEXICON, max_items=12)

    theme_counter: Counter = Counter()
    for txt in intent_texts:
        low = txt.casefold()
        for theme_name, cues in _INTENT_THEME_RULES:
            if any(c in low for c in cues):
                theme_counter[theme_name] += 1
    intent_themes = [
        {"theme": k, "count": int(v)}
        for k, v in theme_counter.most_common(5)
    ]

    # 2) 全局与分板块行动落地率
    total_steps = sum(v["total"] for v in steps_by_rec.values())
    done_steps = sum(v["done"] for v in steps_by_rec.values())
    open_steps = total_steps - done_steps
    completion_rate = round(done_steps / total_steps, 4) if total_steps else 0.0
    total_delivs = len(deliverables)

    wb_counts = Counter(r["workbench_state"] for r in records)
    by_cat: dict[str, list[dict]] = defaultdict(list)
    for r in records:
        if r["category"] in _NOISE_CATEGORIES or r["density_tier"] == "low":
            continue
        by_cat[r["category"]].append(r)

    category_execution: list[dict] = []
    real_action_domains: list[dict] = []
    hoarding_domains: list[dict] = []

    for cat, items in sorted(by_cat.items(), key=lambda kv: (-len(kv[1]), kv[0])):
        c_recs = len(items)
        c_wb = sum(1 for x in items if x["workbench_state"] in ("inbox", "active", "archived"))
        c_steps_total = sum(steps_by_rec[x["record_id"]]["total"] for x in items)
        c_steps_done = sum(steps_by_rec[x["record_id"]]["done"] for x in items)
        c_steps_open = c_steps_total - c_steps_done
        c_delivs = sum(deliv_by_rec.get(x["record_id"], 0) for x in items)
        c_rate = round(c_steps_done / c_steps_total, 4) if c_steps_total else 0.0
        c_avg_density = round(sum(x["density_score"] for x in items) / c_recs, 1) if c_recs else 0.0

        # 区分「真落地领域」与「纯囤积领域」
        is_real_action = (
            (c_steps_done >= 1 and (c_rate >= 0.5 or c_steps_done >= 2))
            or (c_delivs >= 1 and c_steps_done >= 1)
            or (c_delivs >= 2)
        )
        is_hoarding = (not is_real_action) and (
            (c_steps_total >= 2 and c_rate < 0.25)
            or (c_recs >= 2 and c_steps_done == 0 and c_delivs == 0 and (c_wb >= 1 or c_steps_open >= 1 or c_recs >= 3))
        )

        if is_real_action:
            status_tag = "real_action"
        elif is_hoarding:
            status_tag = "hoarding"
        elif c_steps_done > 0 or c_delivs > 0:
            status_tag = "in_progress"
        else:
            status_tag = "light_browse"

        entry = {
            "category": cat,
            "records_count": c_recs,
            "workbench_records": c_wb,
            "avg_density": c_avg_density,
            "steps_total": c_steps_total,
            "steps_done": c_steps_done,
            "steps_open": c_steps_open,
            "deliverables": c_delivs,
            "completion_rate": c_rate,
            "status": status_tag,
        }
        category_execution.append(entry)
        if is_real_action:
            real_action_domains.append(entry)
        elif is_hoarding:
            hoarding_domains.append(entry)

    real_action_domains.sort(key=lambda x: (-(x["steps_done"] + x["deliverables"] * 2), -x["completion_rate"], -x["records_count"]))
    hoarding_domains.sort(key=lambda x: (-(x["records_count"] + x["steps_open"]), x["completion_rate"], x["category"]))

    intent_and_action = {
        "intent_records_count": len(intent_texts),
        "intent_keywords": intent_keywords,
        "intent_themes": intent_themes,
        "sample_intents": intent_texts[:8],
        "steps_total": total_steps,
        "steps_done": done_steps,
        "steps_open": open_steps,
        "completion_rate": completion_rate,
        "deliverables_count": total_delivs,
        "workbench_counts": {
            "none": int(wb_counts.get("none", 0)),
            "inbox": int(wb_counts.get("inbox", 0)),
            "active": int(wb_counts.get("active", 0)),
            "archived": int(wb_counts.get("archived", 0)),
        },
        "real_action_domains": real_action_domains,
        "hoarding_domains": hoarding_domains,
        "category_execution": category_execution,
    }
    return intent_and_action, steps_by_rec


def _build_noise_aversion(
    records: list[dict],
    ignored_records: list[dict],
    ignored_table_available: bool,
) -> dict:
    low_records = [
        r for r in records
        if r["density_tier"] == "low"
        or r["density_score"] < 35
        or r["category"] in _NOISE_CATEGORIES
        or bool(r["noise_reason"])
    ]

    plat_total: Counter = Counter(r["platform"] for r in records)
    plat_low: Counter = Counter(r["platform"] for r in low_records)
    plat_ig: Counter = Counter(ig["platform"] for ig in ignored_records)
    for p, c in plat_ig.items():
        plat_total[p] += c

    noisy_platforms: list[dict] = []
    for p in sorted(set(plat_low.keys()) | set(plat_ig.keys())):
        tot = int(plat_total.get(p, 0))
        ig_c = int(plat_ig.get(p, 0))
        lo_c = int(plat_low.get(p, 0))
        noise_c = ig_c + lo_c
        noisy_platforms.append({
            "platform": p,
            "ignored_count": ig_c,
            "low_density_count": lo_c,
            "total_samples": tot,
            "noise_rate": round(noise_c / tot, 4) if tot else 0.0,
        })
    noisy_platforms.sort(key=lambda x: (-x["noise_rate"], -(x["ignored_count"] + x["low_density_count"]), x["platform"]))

    # 噪音通道统计
    chan_counter: Counter = Counter()
    chan_plats: dict[str, set[str]] = defaultdict(set)
    for r in low_records:
        if r["source"]:
            chan_counter[r["source"]] += 1
            chan_plats[r["source"]].add(r["platform"])
    for ig in ignored_records:
        if ig["source"]:
            chan_counter[ig["source"]] += 1
            chan_plats[ig["source"]].add(ig["platform"])
    noisy_channels = [
        {"source": src, "count": int(cnt), "platforms": sorted(chan_plats[src])}
        for src, cnt in chan_counter.most_common(8)
    ]

    # 拉黑/高频噪音博主
    rej_author_cnt: Counter = Counter()
    rej_author_reasons: dict[tuple[str, str], list[str]] = defaultdict(list)
    for ig in ignored_records:
        a = (ig.get("author") or "").strip()
        if a and a.casefold() not in _PLACEHOLDER_AUTHORS:
            key = (a, ig["platform"])
            rej_author_cnt[key] += 1
            if ig["reason"] and ig["reason"] not in rej_author_reasons[key]:
                rej_author_reasons[key].append(ig["reason"][:50])
    for r in low_records:
        a = r["author"].strip()
        if a and a.casefold() not in _PLACEHOLDER_AUTHORS:
            key = (a, r["platform"])
            rej_author_cnt[key] += 1
            if r["noise_reason"] and r["noise_reason"] not in rej_author_reasons[key]:
                rej_author_reasons[key].append(r["noise_reason"][:50])
    rejected_authors = [
        {
            "author": a,
            "platform": p,
            "count": int(cnt),
            "reasons": rej_author_reasons[(a, p)][:3],
        }
        for (a, p), cnt in rej_author_cnt.most_common(10)
    ]

    # 噪音关键词与模式
    noise_texts: list[str] = []
    pattern_counts: Counter = Counter()
    pattern_examples: dict[str, list[str]] = defaultdict(list)

    def _scan_noise_item(title: str, reason: str, extra_tags: list[str]):
        blob = " ".join(x for x in [reason, title, " ".join(extra_tags)] if x).strip()
        if not blob:
            return
        noise_texts.append(blob)
        low_blob = blob.casefold()
        matched = False
        for pname, cues in _NOISE_PATTERN_RULES:
            if any(c in low_blob for c in cues):
                pattern_counts[pname] += 1
                ex = title or reason
                if ex and len(pattern_examples[pname]) < 3 and ex not in pattern_examples[pname]:
                    pattern_examples[pname].append(ex[:48])
                matched = True
        if not matched and reason:
            custom_pat = reason[:24]
            pattern_counts[custom_pat] += 1
            if title and len(pattern_examples[custom_pat]) < 3:
                pattern_examples[custom_pat].append(title[:48])

    for ig in ignored_records:
        _scan_noise_item(ig["title"], ig["reason"], ig["tags"])
    for r in low_records:
        _scan_noise_item(r["title"], r["noise_reason"], r["tags"])

    rejected_keywords = _extract_keywords(noise_texts, lexicon=_NOISE_LEXICON, max_items=12)
    noise_patterns = [
        {
            "pattern": pat,
            "count": int(cnt),
            "examples": pattern_examples.get(pat, []),
        }
        for pat, cnt in pattern_counts.most_common(8)
    ]

    return {
        "ignored_count": len(ignored_records),
        "low_density_count": len(low_records),
        "total_noise_signals": len(ignored_records) + len(low_records),
        "ignored_table_available": ignored_table_available,
        "noisy_platforms": noisy_platforms,
        "noisy_channels": noisy_channels,
        "rejected_keywords": rejected_keywords,
        "rejected_authors": rejected_authors,
        "noise_patterns": noise_patterns,
    }


def _platform_grade(avg_density: float, noise_rate: float) -> str:
    if avg_density >= 80 and noise_rate <= 0.15:
        return "S"
    if avg_density >= 70 and noise_rate <= 0.25:
        return "A"
    if avg_density >= 55 and noise_rate <= 0.40:
        return "B"
    if avg_density >= 40:
        return "C"
    return "D"


def _build_algo_steering_profile(
    records: list[dict],
    ignored_records: list[dict],
    topic_spectrum: dict,
    trusted_authors: list[dict],
    intent_and_action: dict,
    noise_aversion: dict,
) -> dict:
    # 1) boost_topics: 高密度且有行动的正向强化主题（兼顾高密上升趋势主题）
    exec_by_cat = {x["category"]: x for x in intent_and_action.get("category_execution") or []}
    boost_topics: list[dict] = []
    for c in topic_spectrum.get("categories") or []:
        cat = c["category"]
        if cat in _NOISE_CATEGORIES or cat == "未分类":
            continue
        ex = exec_by_cat.get(cat, {})
        steps_done = int(ex.get("steps_done", 0))
        delivs = int(ex.get("deliverables", 0))
        comp_rate = float(ex.get("completion_rate", 0.0))
        ex_status = str(ex.get("status") or "")
        action_backed = steps_done > 0 or delivs > 0
        avg_d = float(c["avg_density"])

        # 纯囤积且零落地的积灰板块不主动推荐给算法继续加推
        if ex_status == "hoarding" and not action_backed:
            continue
        if not action_backed and avg_d < 70:
            continue
        if avg_d < 55:
            continue

        cnt = int(c["count"])
        share_delta = float(c.get("share_delta") or 0.0)
        raw_w = (
            (avg_d / 100.0) * 0.42
            + min(0.18, (cnt / 6.0) * 0.18)
            + (0.16 if action_backed else 0.0)
            + min(0.10, (steps_done + delivs * 2) * 0.025)
            + min(0.08, comp_rate * 0.08)
            + min(0.06, max(0.0, share_delta) * 0.30)
        )
        weight = round(max(0.1, min(1.0, raw_w)), 3)
        reasons = [f"均分 {avg_d}"]
        if action_backed:
            reasons.append(f"已落地 {steps_done} 步" + (f"/{delivs} 份交付" if delivs else ""))
        if c["trend"] == "rising":
            reasons.append("近30天关注上升")
        boost_topics.append({
            "topic": cat,
            "weight": weight,
            "avg_density": avg_d,
            "count": int(c["count"]),
            "action_backed": action_backed,
            "completion_rate": comp_rate,
            "trend": c["trend"],
            "keywords": list(c.get("top_tags") or [])[:5],
            "reason": "，".join(reasons),
        })
    boost_topics.sort(key=lambda x: (-int(x["action_backed"]), -x["weight"], -x["avg_density"]))
    boost_topics = boost_topics[:8]

    # 2) boost_authors: 高信任博主白名单
    boost_authors = [
        {
            "author": a["author"],
            "platform": a["platform"],
            "category": a["category"],
            "count": a["count"],
            "avg_density": a["avg_density"],
            "weight": round(max(0.2, min(1.0, a["trust_score"] / 100.0)), 3),
        }
        for a in trusted_authors[:10]
    ]

    # 3) platform_distribution: 各平台信息密度对比
    by_plat: dict[str, list[dict]] = defaultdict(list)
    for r in records:
        by_plat[r["platform"]].append(r)
    ig_by_plat: Counter = Counter(ig["platform"] for ig in ignored_records)
    all_plats = sorted(set(by_plat.keys()) | set(ig_by_plat.keys()))
    total_recs = len(records)

    platform_distribution: list[dict] = []
    for p in all_plats:
        items = by_plat.get(p, [])
        cnt = len(items)
        ig_cnt = int(ig_by_plat.get(p, 0))
        avg_d = round(sum(x["density_score"] for x in items) / cnt, 1) if cnt else 0.0
        high_c = sum(1 for x in items if x["density_tier"] == "high" or x["density_score"] >= 70)
        low_c = sum(1 for x in items if x["density_tier"] == "low" or x["density_score"] < 35)
        denom = cnt + ig_cnt
        noise_rate = round((low_c + ig_cnt) / denom, 4) if denom else 0.0
        grade = _platform_grade(avg_d, noise_rate)
        if cnt == 0 and ig_cnt > 0:
            verdict = f"仅出现手动剔除记录（{ig_cnt} 条），建议降低刷取或关闭自动拉取"
        elif grade in ("S", "A"):
            verdict = f"高密干货主矿场（均分 {avg_d}，高密占比 {round(high_c / cnt * 100)}%）"
        elif grade == "B":
            verdict = f"中密补充来源（均分 {avg_d}，适合配合初筛保留精华）"
        else:
            verdict = f"水分与噪音偏高（均分 {avg_d}，低密/剔除占比 {round(noise_rate * 100)}%）"

        platform_distribution.append({
            "platform": p,
            "platform_label": _platform_label(p),
            "count": cnt,
            "share": round(cnt / total_recs, 4) if total_recs else 0.0,
            "avg_density": avg_d,
            "high_density_count": high_c,
            "high_density_rate": round(high_c / cnt, 4) if cnt else 0.0,
            "low_density_count": low_c,
            "low_density_rate": round(low_c / cnt, 4) if cnt else 0.0,
            "ignored_count": ig_cnt,
            "noise_rate": noise_rate,
            "signal_to_noise_grade": grade,
            "verdict": verdict,
        })
    platform_distribution.sort(key=lambda x: (-x["avg_density"], x["noise_rate"], -x["count"]))

    # 4) suppress_signals: 负向屏蔽信号
    suppress_platforms = [
        p["platform"]
        for p in platform_distribution
        if p["noise_rate"] >= 0.40 or (p["count"] >= 2 and p["avg_density"] < 40) or (p["count"] == 0 and p["ignored_count"] > 0)
    ]
    suppress_channels = [c["source"] for c in (noise_aversion.get("noisy_channels") or [])[:6]]
    boost_author_keys = {(a["author"], a["platform"]) for a in boost_authors}
    suppress_authors = [
        {"author": a["author"], "platform": a["platform"], "count": a["count"]}
        for a in (noise_aversion.get("rejected_authors") or [])
        if (a["author"], a["platform"]) not in boost_author_keys
    ][:8]
    suppress_keywords = [k["keyword"] for k in (noise_aversion.get("rejected_keywords") or [])[:10]]
    suppress_patterns = [p["pattern"] for p in (noise_aversion.get("noise_patterns") or [])[:6]]
    suppress_categories = sorted(
        {
            r["category"]
            for r in records
            if r["category"] in _NOISE_CATEGORIES
        }
        | {
            ig["category"]
            for ig in ignored_records
            if ig.get("category")
        }
    )

    best_plat = next((p["platform"] for p in platform_distribution if p["count"] > 0), "")
    noisiest_plat = ""
    if platform_distribution:
        worst = max(platform_distribution, key=lambda x: (x["noise_rate"], -x["avg_density"]))
        if worst["noise_rate"] > 0 or worst["avg_density"] < 50:
            noisiest_plat = worst["platform"]

    return {
        "contract_version": STEERING_CONTRACT_VERSION,
        "boost_topics": boost_topics,
        "boost_authors": boost_authors,
        "suppress_signals": {
            "platforms": suppress_platforms,
            "channels": suppress_channels,
            "authors": suppress_authors,
            "keywords": suppress_keywords,
            "patterns": suppress_patterns,
            "categories": suppress_categories,
        },
        "platform_distribution": platform_distribution,
        "steering_summary": {
            "best_platform": best_plat,
            "noisiest_platform": noisiest_plat,
            "top_boost_topics": [t["topic"] for t in boost_topics[:5]],
            "top_suppress_keywords": suppress_keywords[:6],
        },
    }


def _build_local_identity_facets(
    records: list[dict],
    vocab_count: int,
    topic_spectrum: dict,
    trusted_authors: list[dict],
    intent_and_action: dict,
    noise_aversion: dict,
    algo_steering: dict,
) -> list[dict]:
    total = len(records)
    if total == 0:
        note = (
            f"当前主知识库尚未收录综合内容（仅检测到 {vocab_count} 条独立词汇卡），"
            if vocab_count
            else "当前馆藏为空，"
        )
        return [
            {
                "id": "cold_start",
                "label": "馆藏冷启动中",
                "tone": "trait",
                "summary": "还没有足够的行为与收藏样本来为你画像，先收藏几条真正想看或想做的内容再回来照镜子。",
                "evidence_count": 0,
                "evidence_note": note + "建议先通过分享口令、收藏夹同步或附言记录 5 条以上真实内容。",
            }
        ]

    facets: list[dict] = []
    cats = [c for c in topic_spectrum["categories"] if c["category"] not in _NOISE_CATEGORIES]
    ctype_mix = topic_spectrum["content_type_mix"]
    horizon = topic_spectrum["horizon_balance"]

    # 侧面 1：主轴深耕画像
    if cats:
        top1 = cats[0]
        top_names = "、".join(c["category"] for c in cats[:2])
        trend_txt = (
            f"，且近 {topic_spectrum['recent_days']} 天占比进一步升至 {round(top1['recent_30d_share'] * 100)}%"
            if top1["trend"] == "rising"
            else ""
        )
        facets.append({
            "id": "core_focus",
            "label": f"{top1['category']}主力深耕者",
            "tone": "strength",
            "summary": f"你最持续投入注意力的主航道是「{top_names}」，不是漫无目的乱刷，而是围绕核心主业在系统攒料。",
            "evidence_count": int(top1["count"]),
            "evidence_note": (
                f"「{top1['category']}」共 {top1['count']} 篇（占全库 {round(top1['all_time_share'] * 100)}%，"
                f"平均密度 {top1['avg_density']} 分）{trend_txt}。"
            ),
        })

    # 侧面 2：吸收体裁与工具/实操偏好
    tool_cnt = ctype_mix["tool_project"]["count"]
    tut_cnt = ctype_mix["tutorial_method"]["count"]
    cross_cnt = ctype_mix["insight_cross"]["count"]
    practical_cnt = tool_cnt + tut_cnt
    if practical_cnt >= max(2, int(total * 0.4)):
        if tool_cnt >= tut_cnt and tool_cnt >= 2:
            label = "对效率工具高敏感的实用派"
            summary = "看到好用的开源项目、工具链或提效工作流你会第一时间收入囊中，偏好能直接省时间、提杠杆的硬工具。"
        else:
            label = "高频实操与方法论派"
            summary = "比起空泛情绪观点，你明显更偏爱带步骤、能照着跑通的教程与可复用方法论。"
        facets.append({
            "id": "practical_style",
            "label": label,
            "tone": "strength",
            "summary": summary,
            "evidence_count": int(practical_cnt),
            "evidence_note": (
                f"实操教程 {tut_cnt} 篇 + 工具/项目 {tool_cnt} 篇，合计占总馆藏 "
                f"{round(practical_cnt / total * 100)}%。"
            ),
        })
    elif horizon["breadth_count"] >= 2 or cross_cnt >= 2:
        ev = max(horizon["breadth_count"], cross_cnt)
        facets.append({
            "id": "cross_hunter",
            "label": "跨界方法论捕手",
            "tone": "strength",
            "summary": "你在深耕主业之外依然有意识打破信息茧房，主动收藏跨学科视角与高密度通识案例。",
            "evidence_count": int(ev),
            "evidence_note": (
                f"横向视野（breadth）内容共 {horizon['breadth_count']} 篇（占比 "
                f"{round(horizon['breadth_share'] * 100)}%），跨界案例体裁 {cross_cnt} 篇。"
            ),
        })
    else:
        claim_cnt = ctype_mix["claim_opinion"]["count"]
        facets.append({
            "id": "opinion_thinker",
            "label": "观点思辨与认知校准派",
            "tone": "trait",
            "summary": "你偏爱科普论述与行业判断类内容，擅长通过不同观点校准自己的认知框架。",
            "evidence_count": int(claim_cnt),
            "evidence_note": f"观点/科普类占 {claim_cnt}/{total}（{round(claim_cnt / total * 100)}%）。",
        })

    # 侧面 3：诚实照出「行动落地 vs 只存不做积灰盲区」
    hoarding = intent_and_action["hoarding_domains"]
    real_act = intent_and_action["real_action_domains"]
    steps_total = intent_and_action["steps_total"]
    steps_done = intent_and_action["steps_done"]
    comp_rate = intent_and_action["completion_rate"]

    if hoarding:
        top_h = hoarding[0]
        h_names = "、".join(x["category"] for x in hoarding[:2])
        facets.append({
            "id": "hoarding_blindspot",
            "label": f"坦诚盲区：「{top_h['category']}」正在积灰",
            "tone": "blindspot",
            "summary": f"「{h_names}」属于典型的「收藏时很安心、之后基本没动手」积灰区——要么本周挑一条最小落地，要么大方移出工作台别制造心理负债。",
            "evidence_count": int(top_h["records_count"] + top_h["steps_open"]),
            "evidence_note": (
                f"「{top_h['category']}」已囤 {top_h['records_count']} 篇，"
                f"工作台未完成步骤 {top_h['steps_open']} 项，步骤完成率 {round(top_h['completion_rate'] * 100)}%，交付物 {top_h['deliverables']} 份。"
            ),
        })
    elif steps_total > 0 and comp_rate < 0.35:
        facets.append({
            "id": "execution_gap",
            "label": "收藏热情明显跑赢消化速度",
            "tone": "blindspot",
            "summary": "你拆出了不少行动步骤，但真正打勾闭环的比例偏低，容易陷入「存了等于学会了」的错觉。",
            "evidence_count": int(intent_and_action["steps_open"]),
            "evidence_note": (
                f"工作台共 {steps_total} 项步骤，已完成 {steps_done} 项（完成率 {round(comp_rate * 100)}%），"
                f"尚有 {intent_and_action['steps_open']} 项待落地。"
            ),
        })

    if real_act:
        top_r = real_act[0]
        r_names = "、".join(x["category"] for x in real_act[:2])
        facets.append({
            "id": "real_executor",
            "label": f"在「{top_r['category']}」是真干活的行动派",
            "tone": "strength",
            "summary": f"你在「{r_names}」不是口头收藏，而是真的把内容拆成了步骤并跑出了结果，这是你知识转化率最高的阵地。",
            "evidence_count": int(top_r["steps_done"] + top_r["deliverables"]),
            "evidence_note": (
                f"「{top_r['category']}」已完成 {top_r['steps_done']}/{top_r['steps_total']} 步"
                f"（完成率 {round(top_r['completion_rate'] * 100)}%），沉淀交付成果 {top_r['deliverables']} 份。"
            ),
        })

    # 侧面 4：信息洁癖与排斥边界（若有负向信号）
    total_noise = noise_aversion["total_noise_signals"]
    if total_noise > 0:
        top_pats = "、".join(p["pattern"] for p in noise_aversion["noise_patterns"][:2]) or "低质水文"
        worst_p = algo_steering["steering_summary"].get("noisiest_platform")
        plat_note = f"（尤其是{_platform_label(worst_p)}通道）" if worst_p else ""
        facets.append({
            "id": "noise_aversion",
            "label": "对低质水文有明确信息洁癖",
            "tone": "trait",
            "summary": f"你非常反感「{top_pats}」这类浪费注意力的信息{plat_note}，已经用实际删选画出了清晰的负向边界。",
            "evidence_count": int(total_noise),
            "evidence_note": (
                f"累计识别 {noise_aversion['ignored_count']} 条手动剔除 + "
                f"{noise_aversion['low_density_count']} 条低密度折叠信号。"
            ),
        })

    # 侧面 5：若不足 3 条或仍有空位，补充意图特征 / 跨界视野 / 平台嗅觉
    if len(facets) < 5 and intent_and_action["intent_records_count"] > 0 and intent_and_action["intent_keywords"]:
        top_kw = "、".join(k["keyword"] for k in intent_and_action["intent_keywords"][:3])
        facets.append({
            "id": "intent_driven",
            "label": "带着明确问题去收藏",
            "tone": "trait",
            "summary": f"你习惯在分享收藏时写明目的，高频动机集中在「{top_kw}」，目标感清晰。",
            "evidence_count": int(intent_and_action["intent_records_count"]),
            "evidence_note": f"共 {intent_and_action['intent_records_count']} 条记录带有明确附言意图。",
        })

    if len(facets) < 3 and trusted_authors:
        top_a = trusted_authors[0]
        facets.append({
            "id": "author_trust",
            "label": "认准少数高密信源",
            "tone": "strength",
            "summary": f"你已经沉淀出高信任创作者名单，例如{_platform_label(top_a['platform'])}的「{top_a['author']}」，宁缺毋滥。",
            "evidence_count": int(len(trusted_authors)),
            "evidence_note": f"已识别 {len(trusted_authors)} 位高密度保留博主，最高均分 {top_a['avg_density']} 分。",
        })

    if len(facets) < 3:
        best_p = algo_steering["steering_summary"].get("best_platform") or "unknown"
        p_info = next((p for p in algo_steering["platform_distribution"] if p["platform"] == best_p), None)
        if p_info:
            facets.append({
                "id": "platform_signal",
                "label": f"在{_platform_label(best_p)}挖干货效率最高",
                "tone": "trait",
                "summary": f"从多平台信噪比来看，{_platform_label(best_p)}目前是你最稳定的高质量知识来源。",
                "evidence_count": int(p_info["count"]),
                "evidence_note": f"{_platform_label(best_p)}共 {p_info['count']} 篇，平均密度 {p_info['avg_density']} 分（评级 {p_info['signal_to_noise_grade']}）。",
            })

    return facets[:5]


def _default_http_post(url: str, headers: dict, payload: dict, timeout: int = 30) -> dict:
    req = urllib.request.Request(
        url,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        method="POST",
        headers={"Content-Type": "application/json", **headers},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _invoke_http_post(fn: Callable, url: str, headers: dict, payload: dict, timeout: int = 30) -> Any:
    try:
        sig = inspect.signature(fn)
        params = list(sig.parameters.values())
        has_varargs = any(p.kind in (inspect.Parameter.VAR_POSITIONAL, inspect.Parameter.VAR_KEYWORD) for p in params)
        if has_varargs or "timeout" in sig.parameters or len(params) >= 4:
            return fn(url, headers, payload, timeout)
        return fn(url, headers, payload)
    except (ValueError, TypeError):
        return fn(url, headers, payload, timeout)


def _polish_facets_with_llm(
    local_facets: list[dict],
    profile_snapshot: dict,
    settings: dict,
    http_post: Callable | None = None,
) -> tuple[list[dict], bool, str]:
    api_key = (settings.get("llm_api_key") or "").strip()
    if not api_key:
        return local_facets, False, "missing_api_key"

    provider = (settings.get("llm_provider") or "openai_compat").strip().lower()
    base_url = (settings.get("llm_base_url") or "").strip().rstrip("/")
    model = (settings.get("llm_model") or "").strip()

    if http_post is None and (not base_url or not model):
        return local_facets, False, "incomplete_llm_config"

    if not base_url:
        base_url = "https://api.anthropic.com" if provider == "anthropic" else "https://api.openai.com/v1"
    if not model:
        model = "claude-3-5-sonnet-latest" if provider == "anthropic" else "gpt-4o-mini"

    sys_prompt = (
        "你是知枢工作台的「坦诚认知镜像分析师」。你会收到一份基于用户真实收藏、行动步骤完成率、"
        "分享意图与拉黑噪音计算出的本地用户画像草稿。\n"
        "请只对 `identity_facets`（3~5 条）的 `label` 和 `summary` 做更犀利、自然、说人话的润色，"
        "必须严格忠实于给定数据，绝不编造不存在的数字，必须保留诚实的盲区/积灰提醒。\n"
        "严格输出一个 JSON 对象：{\"identity_facets\": [{\"id\": \"...\", \"label\": \"...\", "
        "\"tone\": \"strength|trait|blindspot\", \"summary\": \"...\", \"evidence_count\": 10, "
        "\"evidence_note\": \"...\"}]}"
    )
    user_payload = {
        "sample_size": profile_snapshot["sample_size"],
        "local_facets": local_facets,
        "top_topics": profile_snapshot["topic_spectrum"]["categories"][:5],
        "real_action_domains": [x["category"] for x in profile_snapshot["intent_and_action"]["real_action_domains"][:3]],
        "hoarding_domains": [x["category"] for x in profile_snapshot["intent_and_action"]["hoarding_domains"][:3]],
        "intent_keywords": [x["keyword"] for x in profile_snapshot["intent_and_action"]["intent_keywords"][:6]],
        "noise_patterns": [x["pattern"] for x in profile_snapshot["noise_aversion"]["noise_patterns"][:4]],
    }
    messages = [
        {"role": "system", "content": sys_prompt},
        {"role": "user", "content": json.dumps(user_payload, ensure_ascii=False)},
    ]

    if provider == "anthropic":
        b = base_url[:-3] if base_url.endswith("/v1") else base_url
        url = b + "/v1/messages"
        headers = {"x-api-key": api_key, "anthropic-version": "2023-06-01"}
        body = {
            "model": model,
            "max_tokens": 1200,
            "temperature": 0.4,
            "system": sys_prompt,
            "messages": [{"role": "user", "content": messages[1]["content"]}],
        }
    else:
        url = base_url + "/chat/completions"
        headers = {"Authorization": f"Bearer {api_key}"}
        body = {
            "model": model,
            "messages": messages,
            "temperature": 0.4,
            "max_tokens": 1200,
            "response_format": {"type": "json_object"},
        }

    poster = http_post or _default_http_post
    try:
        raw_resp = _invoke_http_post(poster, url, headers, body, timeout=30)
        if isinstance(raw_resp, (bytes, bytearray)):
            raw_resp = raw_resp.decode("utf-8")
        if isinstance(raw_resp, str):
            parsed = _llm.parse_json(raw_resp)
        elif isinstance(raw_resp, dict):
            if "identity_facets" in raw_resp:
                parsed = raw_resp
            elif "choices" in raw_resp:
                content = raw_resp["choices"][0]["message"]["content"]
                parsed = _llm.parse_json(content) if isinstance(content, str) else content
            elif "content" in raw_resp and isinstance(raw_resp["content"], list):
                text = "".join(b.get("text", "") for b in raw_resp["content"] if isinstance(b, dict) and b.get("type") == "text")
                parsed = _llm.parse_json(text)
            else:
                raise ValueError("unexpected LLM response shape")
        else:
            raise ValueError("unsupported LLM response type")

        polished_raw = parsed.get("identity_facets") if isinstance(parsed, dict) else None
        if not isinstance(polished_raw, list) or not polished_raw:
            raise ValueError("empty identity_facets from LLM")

        local_by_id = {f["id"]: f for f in local_facets}
        merged: list[dict] = []
        for idx, item in enumerate(polished_raw[:5]):
            if not isinstance(item, dict):
                continue
            label = str(item.get("label") or "").strip()
            summary = str(item.get("summary") or "").strip()
            if not label or not summary:
                continue
            fid = str(item.get("id") or "").strip()
            base = local_by_id.get(fid) or (local_facets[idx] if idx < len(local_facets) else {})
            tone = str(item.get("tone") or base.get("tone") or "trait").strip().lower()
            if tone not in ("strength", "trait", "blindspot"):
                tone = base.get("tone") or "trait"
            # 严格以本地核验计数为准，防止模型幻觉篡改数据
            ev_count = base.get("evidence_count") if "evidence_count" in base else item.get("evidence_count", 0)
            ev_note = str(item.get("evidence_note") or base.get("evidence_note") or "").strip()
            merged.append({
                "id": fid or base.get("id") or f"llm_facet_{idx + 1}",
                "label": label[:32],
                "summary": summary[:220],
                "tone": tone,
                "evidence_count": int(ev_count or 0),
                "evidence_note": ev_note[:200],
            })
        if not merged:
            raise ValueError("no valid facet entries in LLM response")
        return merged, True, ""
    except Exception as exc:
        return local_facets, False, f"{type(exc).__name__}: {exc}"[:160]


def _render_markdown_portrait(profile: dict) -> str:
    sample_size = profile["sample_size"]
    sb = profile["sample_breakdown"]
    ts = profile["topic_spectrum"]
    ia = profile["intent_and_action"]
    na = profile["noise_aversion"]
    st = profile["algo_steering_profile"]
    facets = profile["identity_facets"]
    authors = profile["trusted_authors"]

    lines: list[str] = [
        "# 知枢用户多维画像",
        "",
        f"> 生成时间：`{profile['generated_at']}` ｜ 样本量：**{sample_size}** 篇主馆藏"
        f"（近 {ts['recent_days']} 天新增 **{ts['recent_records']}** 篇"
        f"，手动剔除/噪音信号 **{na['total_noise_signals']}** 条"
        f"，步骤完成率 **{round(ia['completion_rate'] * 100)}%**）",
        "",
    ]

    if sample_size == 0:
        lines += [
            "## 一、冷启动提示",
            "",
            "当前知识库还没有足够的主馆藏样本来照出你的信息画像。",
            "当你开始通过分享口令、收藏夹同步、附言记录目的（`user_intent`）并在工作台勾选落地步骤后，这里会自动呈现：",
            "- 你真实在意的核心主轴与盲区积灰点；",
            "- 各平台干货密度对比与高信任博主白名单；",
            "- 可直接喂给 V2.2 反向驯化飞轮的正负向算法信号包。",
            "",
        ]
        return "\n".join(lines)

    # 1. 多侧面人话镜像
    tone_icon = {"strength": "✅", "blindspot": "⚠️", "trait": "🧭"}
    lines += ["## 一、多侧面人话镜像", ""]
    for f in facets:
        ic = tone_icon.get(f.get("tone"), "🧭")
        lines.append(f"- {ic} **{f['label']}**：{f['summary']}")
        lines.append(f"  - 数据佐证（`{f['evidence_count']}`）：{f['evidence_note']}")
    lines.append("")

    # 2. 关注光谱与近期迁徙
    trend_badge = {"rising": "📈 上升", "falling": "📉 降温", "stable": "➖ 平稳"}
    lines += [
        f"## 二、关注光谱与近 {ts['recent_days']} 天迁徙",
        "",
        f"- 视野配比：纵向深耕（depth）**{round(ts['horizon_balance']['depth_share'] * 100)}%** "
        f"vs 横向跨界（breadth）**{round(ts['horizon_balance']['breadth_share'] * 100)}%**",
    ]
    if ts["rising_topics"]:
        lines.append(f"- 近期升温方向：**{'、'.join(ts['rising_topics'][:4])}**")
    if ts["cooling_topics"]:
        lines.append(f"- 近期降温方向：{'、'.join(ts['cooling_topics'][:4])}")
    lines += [
        "",
        "| 板块 | 篇数 | 全量占比 | 近30天占比 | 趋势 | 平均密度 |",
        "| --- | ---: | ---: | ---: | --- | ---: |",
    ]
    for c in ts["categories"][:10]:
        lines.append(
            f"| {c['category']} | {c['count']} | {round(c['all_time_share'] * 100, 1)}% | "
            f"{round(c['recent_30d_share'] * 100, 1)}% | {trend_badge.get(c['trend'], '➖ 平稳')} | "
            f"{c['avg_density']} |"
        )
    lines.append("")

    # 3. 信任博主矩阵
    lines += ["## 三、高信任博主矩阵", ""]
    if authors:
        lines += [
            "| 博主 | 平台 | 板块 | 保留篇数 | 平均密度 |",
            "| --- | --- | --- | ---: | ---: |",
        ]
        for a in authors[:10]:
            lines.append(
                f"| {a['author']} | {_platform_label(a['platform'])} | {a['category']} | "
                f"{a['count']} | {a['avg_density']} |"
            )
    else:
        lines.append("- 暂未沉淀出高频高密博主，持续收藏并完成脱水后将自动浮出你的信任信源。")
    lines.append("")

    # 4. 分享目的与行动力侧写
    lines += ["## 四、分享目的与行动力侧写", ""]
    if ia["intent_keywords"]:
        kws = "、".join(f"`{k['keyword']}`({k['count']})" for k in ia["intent_keywords"][:8])
        lines.append(f"- 高频收藏意图词（共 {ia['intent_records_count']} 条附言）：{kws}")
    else:
        lines.append("- 暂未检测到带附言意图（`user_intent`）的收藏，建议分享时顺手写一句「存它干嘛」。")
    lines.append(
        f"- 工作台行动力：已完成 **{ia['steps_done']}/{ia['steps_total']}** 项步骤"
        f"（完成率 **{round(ia['completion_rate'] * 100)}%**），沉淀交付成果 **{ia['deliverables_count']}** 份。"
    )
    if ia["real_action_domains"]:
        ra = "、".join(
            f"{x['category']}({x['steps_done']}/{x['steps_total']}步)"
            for x in ia["real_action_domains"][:4]
        )
        lines.append(f"- 真落地领域：**{ra}**")
    if ia["hoarding_domains"]:
        hd = "、".join(
            f"{x['category']}(囤{x['records_count']}篇/完{round(x['completion_rate'] * 100)}%)"
            for x in ia["hoarding_domains"][:4]
        )
        lines.append(f"- 纯囤积/积灰区：**{hd}**")
    lines.append("")

    # 5. 信息洁癖与排斥雷达
    lines += ["## 五、信息洁癖与排斥雷达", ""]
    if na["total_noise_signals"] > 0:
        lines.append(
            f"- 共捕捉 **{na['total_noise_signals']}** 条负向信号"
            f"（手动剔除 {na['ignored_count']} 条 + 低密折叠 {na['low_density_count']} 条）。"
        )
        if na["noise_patterns"]:
            pats = "、".join(f"{p['pattern']}({p['count']})" for p in na["noise_patterns"][:5])
            lines.append(f"- 高频排斥噪音模式：{pats}")
        if na["rejected_keywords"]:
            rk = "、".join(f"`{k['keyword']}`" for k in na["rejected_keywords"][:8])
            lines.append(f"- 负向屏蔽关键词：{rk}")
        if na["noisy_channels"]:
            ch = "、".join(f"`{c['source']}`({c['count']})" for c in na["noisy_channels"][:4])
            lines.append(f"- 高噪入库通道：{ch}")
    else:
        lines.append("- 当前暂无手动剔除或低密度噪音样本，保持高信噪比的同时记得随手剔除水文以训练排斥雷达。")
    lines.append("")

    # 6. 平台信噪比与 V2.2 反向飞轮底座
    lines += [
        "## 六、平台信噪比与 V2.2 算法反向驯化建议",
        "",
        "| 平台 | 馆藏篇数 | 平均密度 | 高密占比 | 低密/剔除率 | 信噪评级 | 诊断结论 |",
        "| --- | ---: | ---: | ---: | ---: | :---: | --- |",
    ]
    for p in st["platform_distribution"]:
        lines.append(
            f"| {p['platform_label']} | {p['count']} | {p['avg_density']} | "
            f"{round(p['high_density_rate'] * 100)}% | {round(p['noise_rate'] * 100)}% | "
            f"**{p['signal_to_noise_grade']}** | {p['verdict']} |"
        )
    lines.append("")
    if st["boost_topics"]:
        bt = "、".join(f"**{t['topic']}**({t['weight']})" for t in st["boost_topics"][:5])
        lines.append(f"- 正向强化主题（Boost）：{bt}")
    if st["boost_authors"]:
        ba = "、".join(f"{a['author']}({_platform_label(a['platform'])})" for a in st["boost_authors"][:5])
        lines.append(f"- 信任博主白名单：{ba}")
    sup = st["suppress_signals"]
    sup_bits = []
    if sup["platforms"]:
        sup_bits.append("降权平台：" + "、".join(_platform_label(x) for x in sup["platforms"]))
    if sup["keywords"]:
        sup_bits.append("屏蔽词：" + "、".join(sup["keywords"][:6]))
    if sup["authors"]:
        sup_bits.append("拉黑源：" + "、".join(x["author"] for x in sup["authors"][:4]))
    if sup_bits:
        lines.append("- 负向屏蔽信号（Suppress）：" + "；".join(sup_bits))
    if sb.get("vocab_records", 0) > 0:
        lines.append(f"- 附注：独立英语词汇库另含 {sb['vocab_records']} 条词汇卡（已自动与主认知画像隔离）。")
    lines.append("")
    return "\n".join(lines)


def build_user_profile(
    store: Store,
    *,
    settings: dict | None = None,
    recent_days: int = 30,
    use_llm: bool = False,
    http_post: Callable | None = None,
) -> dict:
    """构建版本化多维用户画像与 V2.2 算法反向飞轮信号包。"""
    now_dt = datetime.now()
    generated_at = now_iso()

    all_records = _load_records(store)
    vocab_records = [
        r for r in all_records
        if r["source"] == "codex-vocab" or r["raw_category"] == _VOCAB_CATEGORY
    ]
    main_records = [
        r for r in all_records
        if not (r["source"] == "codex-vocab" or r["raw_category"] == _VOCAB_CATEGORY)
    ]

    steps, deliverables = _load_steps_and_deliverables(store)
    ignored_records, ignored_table_available = _load_ignored_records(store)

    topic_spectrum = _build_topic_spectrum(main_records, recent_days=recent_days, now_dt=now_dt)
    intent_and_action, steps_by_rec = _build_intent_and_action(main_records, steps, deliverables)
    trusted_authors = _build_trusted_authors(main_records, steps_by_rec, ignored_records)
    noise_aversion = _build_noise_aversion(main_records, ignored_records, ignored_table_available)
    algo_steering = _build_algo_steering_profile(
        main_records,
        ignored_records,
        topic_spectrum,
        trusted_authors,
        intent_and_action,
        noise_aversion,
    )
    identity_facets = _build_local_identity_facets(
        main_records,
        len(vocab_records),
        topic_spectrum,
        trusted_authors,
        intent_and_action,
        noise_aversion,
        algo_steering,
    )

    profile: dict[str, Any] = {
        "schema_v": PROFILE_SCHEMA_V,
        "generated_at": generated_at,
        "recent_days": int(recent_days),
        "sample_size": len(main_records),
        "sample_breakdown": {
            "total_records": len(all_records),
            "main_records": len(main_records),
            "vocab_records": len(vocab_records),
            "recent_records": topic_spectrum["recent_records"],
            "low_density_records": noise_aversion["low_density_count"],
            "ignored_records": noise_aversion["ignored_count"],
            "steps_total": intent_and_action["steps_total"],
            "steps_done": intent_and_action["steps_done"],
            "deliverables_total": intent_and_action["deliverables_count"],
            "with_user_intent": intent_and_action["intent_records_count"],
        },
        "llm_polished": False,
        "llm_fallback_reason": "",
        "identity_facets": identity_facets,
        "topic_spectrum": topic_spectrum,
        "trusted_authors": trusted_authors,
        "intent_and_action": intent_and_action,
        "noise_aversion": noise_aversion,
        "algo_steering_profile": algo_steering,
        "markdown_portrait": "",
    }

    if use_llm and len(main_records) > 0:
        eff_settings = settings if settings is not None else config.load_settings()
        polished, ok, reason = _polish_facets_with_llm(
            identity_facets,
            profile,
            eff_settings or {},
            http_post=http_post,
        )
        profile["identity_facets"] = polished
        profile["llm_polished"] = ok
        profile["llm_fallback_reason"] = reason

    profile["markdown_portrait"] = _render_markdown_portrait(profile)
    return profile


def save_user_profile(store: Store, profile: dict) -> None:
    """将画像缓存持久化到 store 的 meta 表（key = 'v21_user_profile'），零 schema 破坏。"""
    payload = json.dumps(profile, ensure_ascii=False)
    with _lock:
        store.con.execute(
            "INSERT OR REPLACE INTO meta(k, v) VALUES(?, ?)",
            (PROFILE_META_KEY, payload),
        )
        store.con.commit()


def load_cached_user_profile(store: Store) -> dict | None:
    """从 store.meta 读取最近一次持久化的用户画像；无缓存或损坏时安全返回 None。"""
    with _lock:
        row = store.con.execute(
            "SELECT v FROM meta WHERE k=?",
            (PROFILE_META_KEY,),
        ).fetchone()
    if not row:
        return None
    raw = row["v"] if isinstance(row, dict) or hasattr(row, "keys") else row[0]
    if not raw:
        return None
    try:
        parsed = json.loads(raw)
        return parsed if isinstance(parsed, dict) else None
    except Exception:
        return None
