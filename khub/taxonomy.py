# -*- coding: utf-8 -*-
"""Controlled categories, offline routing, backfill, and source attribution."""
from __future__ import annotations

import json
import re
from copy import deepcopy

from . import config
from .store import _lock

ISOLATED_VOCAB_CATEGORY = "语言与词汇积累"
ENTERTAINMENT_CATEGORY = "娱乐与休闲预览"
ENTERTAINMENT_KEYWORDS = ["asmr", "纯卡点", "生日碎片", "搞笑"]

DEFAULT_TAXONOMY: list[dict] = []
for _order, (_key, _name, _icon, _color, _groups) in enumerate([
    ("ai", "AI 与工程", "🤖", "#4267aa", {"模型与智能体": "AI 大模型 LLM Agent Prompt RAG", "软件工程": "编程 架构 Python API 算法"}),
    ("research", "科研与论文", "🔬", "#467556", {"学术写作": "论文 审稿 学术方法", "实验与仿真": "实验 仿真 CFD"}),
    ("tools", "效率与工具", "🛠", "#996b38", {"软件与开源": "开源 GitHub 软件测评 工具", "效率工作流": "自动化 工作流 快捷指令"}),
    ("biz", "商业与财经", "📊", "#92619b", {"投资理财": "投资 理财 宏观 基金", "商业运营": "商业模式 产品运营 商业"}),
    ("life", "生活与健康", "🌱", "#468073", {"健康习惯": "健身 睡眠 饮食 健康", "家居消费": "家居 数码消费"}),
    ("horizon", "视野与人文", "📚", "#76604f", {"历史与思想": "历史 心理 哲学", "社会观察": "跨界思维 社会观察 社会学"}),
]):
    DEFAULT_TAXONOMY.append(
        dict(
            id=_key,
            name=_name,
            icon=_icon,
            color=_color,
            keywords=" ".join(_groups.values()).split(),
            sort_order=_order,
            pinned=False,
            subcategories=[dict(name=n, keywords=w.split()) for n, w in _groups.items()],
        )
    )


def _context(settings: dict | None) -> dict:
    return config.load_settings() if settings is None else settings


def list_categories(settings: dict | None = None) -> list[dict]:
    state = _context(settings)
    cats = state.get("taxonomy", {}).get("categories", DEFAULT_TAXONOMY)
    return deepcopy(sorted(cats, key=lambda c: c.get("sort_order", 0)))


def _save(categories: list[dict], settings: dict, persistent: bool) -> list[dict]:
    from .settings_schema import validate_settings_patch

    _, errors = validate_settings_patch({"taxonomy": {"categories": categories}})
    if errors:
        raise ValueError(", ".join(errors))
    section = dict(settings.get("taxonomy", {}), categories=deepcopy(categories))
    if persistent:
        config.save_settings({"taxonomy": section})
    else:
        settings["taxonomy"] = section
    return deepcopy(categories)


def upsert_category(cat_payload: dict, settings: dict | None = None) -> list[dict]:
    state = _context(settings)
    cats = list_categories(state)
    cat = next((c for c in cats if c["id"] == cat_payload["id"]), None)
    if cat is None:
        cat = dict(
            icon="",
            color="",
            pinned=False,
            keywords=[],
            subcategories=[],
            sort_order=max((c.get("sort_order", 0) for c in cats), default=-1) + 1,
        )
        cats.append(cat)
    cat.update(deepcopy(cat_payload))
    return _save(cats, state, settings is None)


def delete_category(cat_id: str, settings: dict | None = None) -> list[dict]:
    state = _context(settings)
    cats = [c for c in list_categories(state) if c["id"] != cat_id]
    return _save(cats, state, settings is None)


def reorder_categories(ordered_ids: list[str], settings: dict | None = None) -> list[dict]:
    state = _context(settings)
    cats = {c["id"]: c for c in list_categories(state)}
    if set(ordered_ids) != cats.keys() or len(ordered_ids) != len(cats):
        raise ValueError("Expected each category ID once")
    reordered = [dict(cats[k], sort_order=i) for i, k in enumerate(ordered_ids)]
    return _save(reordered, state, settings is None)


def _hit(word: str, text: str) -> bool:
    if not word:
        return False
    if word.isascii():
        return bool(re.search(r"(?<![a-z0-9])" + re.escape(word.casefold()) + r"(?![a-z0-9])", text))
    return word.casefold() in text


def classify_record_taxonomy(
    title: str,
    summary: str = "",
    transcript: str = "",
    platform: str = "",
    source: str = "",
    *,
    rules: dict | None = None,
) -> dict:
    ctx = _context(rules)
    tax = ctx.get("taxonomy", ctx)
    cats = tax.get("categories", DEFAULT_TAXONOMY)
    text = "\n".join(x or "" for x in (title, summary, transcript)).casefold()

    def result(key: str, name: str, sub: str, rule: str, confidence: float) -> dict:
        return dict(
            category_id=key,
            category=name,
            subcategory=sub,
            matched_rule=rule,
            confidence=confidence,
            is_entertainment=(key == "entertainment"),
        )

    if source == "codex-vocab":
        return result("vocab", ISOLATED_VOCAB_CATEGORY, "", source, 1.0)
    if not tax.get("auto_classify", True):
        return result("", "", "", "disabled", 0.0)

    for word in tax.get("entertainment_keywords", ENTERTAINMENT_KEYWORDS):
        if _hit(word, text):
            return result("entertainment", ENTERTAINMENT_CATEGORY, "", word, 1.0)

    for rule in tax.get("keyword_rules", []):
        cat = next((c for c in cats if c["id"] == rule.get("category_id")), None)
        if cat and any(_hit(w, text) for w in rule.get("keywords", [])):
            return result(cat["id"], cat["name"], rule.get("subcategory", ""), "keyword_rule", 1.0)

    matches = []
    for cat in cats:
        sub = next((s for s in cat.get("subcategories", []) if any(_hit(w, text) for w in s.get("keywords", []))), {})
        hits = [w for w in cat.get("keywords", []) if _hit(w, text)]
        if hits or sub:
            matches.append((cat, sub, hits))

    if source == "douyin_like" and tax.get("preview_unmatched_likes", True):
        keep_ids = {"ai", "research", "tools"}
        if not any((c.get("id") in keep_ids or c.get("pinned")) for c, _, _ in matches):
            return result("entertainment", ENTERTAINMENT_CATEGORY, "", source, 0.65)

    if matches:
        c, sub, hits = max(matches, key=lambda m: (len(m[2]), 1 if m[1] else 0))
        return result(c["id"], c["name"], sub.get("name", ""), next(iter(hits), sub.get("name", "")), 0.85)

    fallback = next((c for c in cats if c.get("id") == "horizon"), cats[0] if cats else {})
    return result(fallback.get("id", ""), fallback.get("name", ""), "", "fallback", 0.2)


def backfill_empty_categories(store, *, rules: dict | None = None, dry_run: bool = False) -> dict:
    """Backfill empty categories on non-vocab records without overwriting existing values."""
    ctx = _context(rules)
    stats = dict(scanned=0, updated=0, entertainment_marked=0, by_category={})
    where = (
        "trim(coalesce(category,''))='' "
        "AND coalesce(source,'') <> 'codex-vocab' "
        "AND coalesce(category,'') <> '语言与词汇积累'"
    )
    with _lock, store.con:
        rows = store.con.execute(
            "SELECT record_id,title,summary,transcript,platform,source FROM records WHERE " + where
        ).fetchall()
        for row in rows:
            stats["scanned"] += 1
            match = classify_record_taxonomy(
                row["title"], row["summary"], row["transcript"], row["platform"], row["source"], rules=ctx
            )
            name = match["category"]
            if not name:
                continue
            if not dry_run:
                changed = store.con.execute(
                    "UPDATE records SET category=? WHERE record_id=? AND " + where,
                    (name, row["record_id"]),
                ).rowcount
                if not changed:
                    continue
                stats["updated"] += changed
            stats["entertainment_marked"] += int(bool(match["is_entertainment"]))
            stats["by_category"][name] = stats["by_category"].get(name, 0) + 1
    return stats


def update_record_category(
    store,
    record_id: str,
    category: str,
    subcategory: str = "",
    *,
    allow_vocab: bool = False,
) -> bool:
    """Safely update a single record's category while protecting isolated vocab records."""
    cat = (category or "").strip()
    if not cat:
        raise ValueError("Category name cannot be empty")
    with _lock, store.con:
        row = store.con.execute(
            "SELECT source, category, extra_json FROM records WHERE record_id=?",
            (record_id,),
        ).fetchone()
        if not row:
            return False
        if not allow_vocab and (row["source"] == "codex-vocab" or row["category"] == ISOLATED_VOCAB_CATEGORY):
            return False
        try:
            extra = json.loads(row["extra_json"] or "{}")
            if not isinstance(extra, dict):
                extra = {}
        except Exception:
            extra = {}
        extra["subcategory"] = (subcategory or "").strip()
        cur = store.con.execute(
            "UPDATE records SET category=?, extra_json=? WHERE record_id=?",
            (cat, json.dumps(extra, ensure_ascii=False), record_id),
        )
        return cur.rowcount > 0


PLATFORMS = dict(
    douyin="抖音",
    bilibili="哔哩哔哩",
    xiaohongshu="小红书",
    zhihu="知乎",
    wechat="微信",
    youtube="YouTube",
    x="X",
    facebook="Facebook",
    notice="通知",
    xianyu="闲鱼",
)
CHANNELS = dict(
    dm="私信",
    favorites="收藏夹",
    fav="收藏夹",
    collection="收藏",
    like="喜欢",
    bookmarks="书签",
    rss="RSS",
    toview="稍后再看",
    watchlater="稍后再看",
    wl="稍后再看",
    saved="收藏",
    mp="公众号",
    article="文章",
    web="网页",
    feed="动态",
)


def format_source_breadcrumb(platform: str, source: str = "", extra: dict | None = None) -> dict:
    extra = extra or {}
    code, _, container = (source or "").partition(":")
    prefix, sep, channel = code.partition("_")
    if sep and prefix in PLATFORMS:
        platform = prefix
    elif not sep:
        if code in PLATFORMS:
            platform = code
            channel = ""
        elif code:
            channel = code
    else:
        channel = code

    if channel == platform:
        channel = ""

    label = PLATFORMS.get(platform, platform)
    sub_channel = CHANNELS.get(channel, channel) if channel else ""
    if sub_channel == label:
        sub_channel = ""

    container = (container or extra.get("container_name", "") or "").strip()
    author = (extra.get("author", "") or "").strip()

    parts: list[str] = []
    for part in (label, sub_channel, container, author):
        if part and (not parts or parts[-1] != part):
            parts.append(part)

    return dict(
        platform=platform,
        platform_label=label,
        sub_channel=sub_channel,
        container_name=container,
        author=author,
        breadcrumb=" › ".join(parts),
    )
