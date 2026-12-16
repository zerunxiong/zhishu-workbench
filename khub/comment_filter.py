# -*- coding: utf-8 -*-
"""「少、准、全」评论过滤器：先踢水，再保留高密主评与楼中楼。

只使用标准库且不发起网络请求。点赞数只用于同分级排序，永远不能救回垃圾热评。
"""
from __future__ import annotations

import math
import re
from typing import Any

_INFO_MARKERS = (
    "实测", "踩坑", "注意", "不对", "其实", "补充", "但是", "缺点", "替代",
    "版本", "成本", "步骤", "纠正", "纠错", "反例", "不建议", "失败", "报错",
    "亲测", "验证", "前提", "限制", "风险", "原因", "区别", "对比",
)
_REBUTTAL_MARKERS = (
    "实测", "亲测", "踩坑", "不对", "其实", "补充", "但是", "缺点", "替代",
    "纠正", "纠错", "反例", "失败", "报错",
)
_TOOL_MARKERS = (
    "github", "docker", "python", "api", "mcp", "windows", "mac", "ios",
    "android", "chrome", "edge", "cursor", "claude", "vscode", "notion",
    "obsidian", "ffmpeg", "whisper", "git", "linux", "工具", "插件", "软件",
)
_SPAM_EXACT = {
    "哈哈", "哈哈哈", "哈哈哈哈", "666", "6666", "66666", "求bgm", "第一",
    "已三连", "蹲", "蹲蹲", "绝了", "破防了", "沙发", "前排", "来了", "打卡",
    "笑死", "好家伙", "牛逼", "牛批", "awsl", "yyds", "绷不住了", "马克",
    "mark", "收藏了", "先马后看", "支持", "顶", "同感", "确实", "有道理",
}
_STRUCTURE_RE = re.compile(r"(?:^|\n)\s*(?:[-*•]|\d+[.、)]|第[一二三四五六七八九十]+步|步骤\s*\d+)", re.M)
_TIMECODE_RE = re.compile(r"(?<!\d)(?:\d{1,2}:)?\d{1,2}:\d{2}(?!\d)")
_WORD_RE = re.compile(r"[\w\u4e00-\u9fff]", re.UNICODE)
_MENTION_RE = re.compile(r"@[\w\u4e00-\u9fff_.-]+", re.UNICODE)


def _text(comment: dict) -> str:
    content = comment.get("content")
    if isinstance(content, dict):
        content = content.get("message") or content.get("text") or ""
    return str(
        comment.get("text") or comment.get("message") or content
        or comment.get("desc") or ""
    ).strip()


def _bool(comment: dict, *names: str) -> bool:
    return any(comment.get(name) is True or comment.get(name) == 1 for name in names)


def _compact(text: str) -> str:
    return re.sub(r"[^\w\u4e00-\u9fff]+", "", _MENTION_RE.sub("", text), flags=re.UNICODE).lower()


def _is_spam(text: str) -> str:
    """返回踢水原因；空字符串表示不是可直接判定的垃圾评论。"""
    stripped = text.strip()
    if not stripped:
        return "空评论"
    if not _WORD_RE.search(stripped):
        return "纯表情或标点"
    without_mentions = _MENTION_RE.sub("", stripped).strip()
    if not without_mentions:
        return "纯 @好友"
    compact = _compact(stripped)
    if not compact:
        return "纯表情或标点"
    if compact in _SPAM_EXACT:
        return "纯玩梗或情绪短评"
    if re.fullmatch(r"(?:哈+|6+|蹲+|绝了|破防了|求bgm|第一|已三连|笑死|awsl|yyds)", compact):
        return "纯玩梗或情绪短评"
    has_signal = bool(
        re.search(r"\d", text) or _TIMECODE_RE.search(text)
        or any(k in text for k in _INFO_MARKERS)
        or any(k in text.lower() for k in _TOOL_MARKERS)
        or _STRUCTURE_RE.search(text)
    )
    if len(compact) < 10 and not has_signal:
        return "过短且无有效信息"
    return ""


def score_comment(comment: dict) -> tuple[int, list[str]]:
    """给单条评论打分并解释原因；可直接判水的评论始终为 0 分。

    评分刻意不采用「高赞即高密」规则，点赞仅在非垃圾评论上提供最多 6 分。
    """
    if not isinstance(comment, dict):
        return 0, ["评论格式无效"]
    text = _text(comment)
    spam_reason = _is_spam(text)
    if spam_reason:
        return 0, [spam_reason]

    score = 20
    reasons: list[str] = []
    compact_len = len(_compact(text))
    if 25 <= compact_len <= 400:
        score += 24
        reasons.append("合理长评")
    elif 10 <= compact_len < 25:
        score += 10
        reasons.append("包含完整表述")
    elif compact_len > 400:
        score += 8
        reasons.append("长文补充")

    markers = [k for k in _INFO_MARKERS if k in text]
    if markers:
        bonus = min(30, len(markers) * 10)
        score += bonus
        reasons.append("反例/纠错/实测：" + "、".join(markers[:4]))
    if _TIMECODE_RE.search(text):
        score += 10
        reasons.append("带时间点")
    if _STRUCTURE_RE.search(text) or ("；" in text and compact_len >= 25):
        score += 10
        reasons.append("结构化要点")
    if re.search(r"\d", text):
        score += 4
        reasons.append("含数字或版本信息")
    tools = [k for k in _TOOL_MARKERS if k in text.lower()]
    if tools:
        score += 6
        reasons.append("含工具名")
    if _bool(comment, "is_author", "author_is_up", "is_up", "up_reply", "is_owner"):
        score += 25
        reasons.append("作者本人回复")
    if _bool(comment, "is_author_pinned", "is_pinned", "pinned", "is_top", "up_top"):
        score += 25
        reasons.append("作者置顶")

    try:
        likes = max(0, int(comment.get("likes") or comment.get("digg_count") or comment.get("like_count") or 0))
    except (TypeError, ValueError):
        likes = 0
    if likes:
        score += min(6, int(math.log10(likes + 1) * 2))
        reasons.append("非垃圾内容的点赞辅助信号")
    return min(100, score), reasons


def _author(comment: dict) -> str:
    value = comment.get("author") or comment.get("nickname") or comment.get("uname") or ""
    if isinstance(value, dict):
        value = value.get("nickname") or value.get("uname") or value.get("name") or ""
    if not value and isinstance(comment.get("member"), dict):
        value = comment["member"].get("uname") or comment["member"].get("name") or ""
    if not value and isinstance(comment.get("user"), dict):
        value = comment["user"].get("nickname") or comment["user"].get("name") or ""
    return str(value or "")


def _likes(comment: dict) -> int:
    try:
        return max(0, int(
            comment.get("likes") or comment.get("digg_count") or comment.get("like_count")
            or comment.get("like") or 0
        ))
    except (TypeError, ValueError):
        return 0


def _replies(comment: dict) -> list[dict]:
    for key in ("replies", "reply_list", "reply_comment", "reply_comment_list", "reply_comments", "comments"):
        value = comment.get(key)
        if isinstance(value, list):
            return [r for r in value if isinstance(r, dict)]
    reply = comment.get("reply")
    return [r for r in reply if isinstance(r, dict)] if isinstance(reply, list) else []


def _normalize(comment: dict, *, replies: list[dict] | None = None) -> dict:
    score, reasons = score_comment(comment)
    return {
        "id": str(comment.get("id") or comment.get("cid") or comment.get("rpid") or comment.get("comment_id") or ""),
        "author": _author(comment),
        "is_author": _bool(comment, "is_author", "author_is_up", "is_up", "up_reply", "is_owner"),
        "is_author_pinned": _bool(comment, "is_author_pinned", "is_pinned", "pinned", "is_top", "up_top"),
        "likes": _likes(comment),
        "text": _text(comment),
        "score": score,
        "reasons": reasons,
        "replies": replies if replies is not None else [],
    }


def _reply_priority(reply: dict) -> tuple:
    text = reply["text"]
    valuable_followup = any(k in text for k in _REBUTTAL_MARKERS)
    return (
        1 if reply["is_author"] else 0,
        1 if valuable_followup else 0,
        reply["score"],
        reply["likes"],
    )


def select_comment_threads(
    raw_comments: list[dict], *, max_threads: int = 5, max_replies: int = 3,
    min_score: int = 40,
) -> list[dict]:
    """筛出少量高密主评，并为每条主评保留高价值楼中楼。

    作者追评、反驳和实测补充在子评论排序中优先于点赞数；所有层级都执行同一踢水规则。
    """
    if not isinstance(raw_comments, list):
        return []
    thread_budget = max(0, int(max_threads))
    reply_budget = max(0, int(max_replies))
    if thread_budget == 0:
        return []

    threads = []
    for raw in raw_comments:
        if not isinstance(raw, dict):
            continue
        main = _normalize(raw)
        if main["score"] < int(min_score):
            continue
        candidates = []
        for raw_reply in _replies(raw):
            reply = _normalize(raw_reply)
            if reply["score"] >= int(min_score):
                candidates.append(reply)
        candidates.sort(key=_reply_priority, reverse=True)
        main["replies"] = candidates[:reply_budget]
        threads.append(main)

    threads.sort(
        key=lambda c: (
            1 if c["is_author_pinned"] else 0,
            1 if c["is_author"] else 0,
            c["score"], c["likes"],
        ),
        reverse=True,
    )
    return threads[:thread_budget]
