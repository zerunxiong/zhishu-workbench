# -*- coding: utf-8 -*-
"""Plus 有限自主巡航与零额外模型调用的本地观看日报。

本模块没有点赞、评论、私信、验证码处理或网络写入能力。所有内容消费都必须经过
CruiseSession 的显式开关、只读、白名单与双硬预算检查。
"""
from __future__ import annotations

import time
from collections import defaultdict
from datetime import date, datetime
from typing import Callable


def _item_source(item: dict) -> str:
    return str(item.get("source_channel") or item.get("source") or item.get("platform") or "")


def _search_text(item: dict) -> str:
    values = [item.get("title"), item.get("summary"), item.get("one_liner")]
    for key in ("storyboard_summary", "shot_summary", "storyboard", "interest_profile"):
        value = item.get(key)
        if isinstance(value, list):
            values.extend(str(v) for v in value)
        elif isinstance(value, dict):
            values.extend(str(v) for v in value.values())
        else:
            values.append(value)
    extra = item.get("extra")
    if isinstance(extra, dict):
        values.extend(extra.get(k) for k in ("storyboard_summary", "shot_summary", "interest_profile"))
    return "\n".join(str(v) for v in values if v).casefold()


def decide_watch_action(item: dict, focus_topics: list[str], high_value_keywords: list[str]) -> dict:
    """仅依据本地标题/分镜摘要/兴趣画像决定划走或停读，不调用模型。"""
    text = _search_text(item)
    topics = [str(t).strip() for t in (focus_topics or []) if str(t).strip()]
    keywords = [str(k).strip() for k in (high_value_keywords or []) if str(k).strip()]
    matched_topics = [t for t in topics if t.casefold() in text]
    matched_keywords = [k for k in keywords if k.casefold() in text]
    ingest = bool(matched_keywords or matched_topics)
    if matched_keywords:
        reason = "命中高价值关键词：" + "、".join(matched_keywords[:4])
    elif matched_topics:
        reason = "命中关注主题：" + "、".join(matched_topics[:4])
    else:
        reason = "未命中关注主题或高价值关键词，直接划走"
    action = "ingest_with_comments" if ingest else "skip"
    return {
        "action": action,
        "reason": reason,
        "matched_topics": matched_topics,
        "matched_keywords": matched_keywords,
        # V2.2 可把这些无敏感正文样本用于调整本地兴趣画像。
        "observation_sample": {
            "item_id": str(item.get("id") or item.get("platform_id") or item.get("aweme_id") or ""),
            "source": _item_source(item),
            "title": str(item.get("title") or "")[:200],
            "action": action,
        },
    }


class CruiseSession:
    """一次严格只读、默认关闭且带硬预算的巡航会话。"""

    def __init__(self, cruise_policy: dict | None = None, *, clock: Callable[[], float] = time.monotonic):
        policy = cruise_policy or {}
        if policy.get("enabled") is not True:
            raise ValueError("Plus 巡航默认关闭：必须显式设置 cruise_policy.enabled=True")
        if policy.get("read_only") is not True:
            raise ValueError("Plus 巡航必须显式设置 cruise_policy.read_only=True")
        self.policy = dict(policy)
        self.whitelist_sources = frozenset(str(s) for s in (policy.get("whitelist_sources") or []) if str(s))
        try:
            self.daily_minutes = max(0.0, float(policy.get("daily_minutes", 15)))
        except (TypeError, ValueError):
            self.daily_minutes = 15.0
        try:
            self.daily_max_items = max(0, int(policy.get("daily_max_items", 10)))
        except (TypeError, ValueError):
            self.daily_max_items = 10
        self._clock = clock
        self._started = clock()
        self.items_seen = 0
        self.observations: list[dict] = []
        self.stop_reason = ""

    @property
    def elapsed_seconds(self) -> float:
        return max(0.0, self._clock() - self._started)

    def _budget_open(self) -> bool:
        if self.items_seen >= self.daily_max_items:
            self.stop_reason = "daily_max_items"
            return False
        if self.elapsed_seconds >= self.daily_minutes * 60:
            self.stop_reason = "daily_minutes"
            return False
        return True

    def observe(self, item: dict, focus_topics: list[str], high_value_keywords: list[str]) -> dict | None:
        """消费一个白名单条目；非白名单条目在计预算之前直接忽略。"""
        if _item_source(item) not in self.whitelist_sources:
            return None
        if not self._budget_open():
            return None
        self.items_seen += 1
        decision = decide_watch_action(item, focus_topics, high_value_keywords)
        observation = dict(decision["observation_sample"])
        observation.update({
            "reason": decision["reason"],
            "matched_topics": decision["matched_topics"],
            "matched_keywords": decision["matched_keywords"],
            "observed_at": datetime.now().isoformat(timespec="seconds"),
        })
        self.observations.append(observation)
        return decision

    def run(
        self, items: list[dict], *, focus_topics: list[str], high_value_keywords: list[str],
        comments_fetcher: Callable[[dict], list[dict]] | None = None,
        ingest_callback: Callable[[dict, list[dict]], None] | None = None,
    ) -> dict:
        """顺序巡航；命中时最多读取一次评论并交给本地入库回调。"""
        ingested = []
        for item in items or []:
            if not self._budget_open():
                break
            decision = self.observe(item, focus_topics, high_value_keywords)
            if decision is None:
                continue
            if decision["action"] != "ingest_with_comments":
                continue
            threads = comments_fetcher(item) if comments_fetcher else []
            if ingest_callback:
                ingest_callback(item, threads)
            ingested.append({"item": item, "comment_threads": threads})
        if not self.stop_reason and self._budget_open():
            self.stop_reason = "items_exhausted"
        return {
            "state": "stopped" if self.stop_reason in ("daily_minutes", "daily_max_items") else "completed",
            "stop_reason": self.stop_reason,
            "items_seen": self.items_seen,
            "observations": list(self.observations),
            "ingested": ingested,
        }


def _get(record, key: str, default=None):
    return record.get(key, default) if isinstance(record, dict) else getattr(record, key, default)


def _one_line(value, limit: int = 240) -> str:
    return " ".join(str(value or "").split())[:limit]


def _record_date(record) -> str:
    extra = _get(record, "extra", {}) or {}
    value = (
        _get(record, "collected_at", "") or extra.get("collected_at")
        or _get(record, "created_at", "") or _get(record, "updated_at", "")
    )
    return str(value or "")[:10]


def generate_daily_briefing_markdown(records: list[dict], *, date_str: str = "") -> str:
    """从本机已入库记录直接拼装日报；没有也不允许隐藏的大模型调用。"""
    day = date_str or date.today().isoformat()
    selected = [r for r in (records or []) if not _record_date(r) or _record_date(r) == day]

    def density(record) -> int:
        try:
            return int(_get(record, "density_score", 0) or 0)
        except (TypeError, ValueError):
            return 0

    ordered = sorted(selected, key=lambda r: (density(r), bool(_get(r, "starred", False))), reverse=True)
    lines = [
        "# 今日高维信息秘书简报",
        "",
        f"> 日期：{day} ｜ 本地记录：{len(ordered)} 条 ｜ 零额外大模型调用",
        "",
        "## 头号重点",
        "",
    ]
    if ordered:
        top = ordered[0]
        title = _one_line(_get(top, "title", "") or _get(top, "record_id", "未命名记录"), 120)
        gist = _one_line(
            _get(top, "one_liner", "") or _get(top, "summary", "")
            or _get(top, "transcript", "") or "已收录，待补充摘要。"
        )
        lines.extend([f"**{title}**", "", gist, ""])
    else:
        lines.extend(["今日没有符合日期条件的新入库记录。", ""])

    groups = defaultdict(list)
    for rec in ordered:
        groups[str(_get(rec, "platform", "unknown") or "unknown")].append(rec)
    lines.extend(["## 按平台分组摘要", ""])
    if not groups:
        lines.extend(["- 暂无记录", ""])
    for platform in sorted(groups):
        lines.append(f"### {platform}（{len(groups[platform])} 条）")
        lines.append("")
        for rec in groups[platform][:8]:
            title = _one_line(_get(rec, "title", "") or _get(rec, "record_id", "未命名"), 100)
            summary = _one_line(_get(rec, "one_liner", "") or _get(rec, "summary", "") or _get(rec, "transcript", ""), 180)
            lines.append(f"- **{title}**：{summary or '已入库，待精读。'}")
        lines.append("")

    lines.extend(["## 精选热评反例", ""])
    comment_count = 0
    for rec in ordered:
        extra = _get(rec, "extra", {}) or {}
        threads = _get(rec, "comment_threads", None)
        if threads is None:
            threads = extra.get("comment_threads") or extra.get("comments") or _get(rec, "comments", []) or []
        for thread in threads:
            candidates = [thread] + list(thread.get("replies") or [])
            for comment in candidates:
                text = _one_line(comment.get("text", ""))
                if not text or not any(k in text for k in ("实测", "亲测", "踩坑", "不对", "其实", "但是", "缺点", "替代", "注意", "补充")):
                    continue
                author = _one_line(comment.get("author", "") or "网友", 40)
                lines.append(f"- **{author}**：{text}")
                comment_count += 1
                if comment_count >= 8:
                    break
            if comment_count >= 8:
                break
        if comment_count >= 8:
            break
    if comment_count == 0:
        lines.append("- 今日精选线程中暂无可展示的反驳或实测补充。")
    lines.append("")

    lines.extend(["## 待执行动作", ""])
    actions = []
    for rec in ordered:
        title = _one_line(_get(rec, "title", "") or _get(rec, "record_id", "未命名"), 70)
        extra = _get(rec, "extra", {}) or {}
        note = extra.get("note") or {}
        candidates = list(_get(rec, "suggested_actions", []) or [])
        candidates.extend(_get(rec, "actions", []) or [])
        candidates.extend(_get(rec, "steps", []) or [])
        candidates.extend(note.get("steps") or [])
        candidates.extend(extra.get("action_steps") or [])
        for action in candidates:
            if isinstance(action, dict):
                label = action.get("label") or action.get("title") or action.get("desc") or action.get("prompt")
            else:
                label = action
            label = _one_line(label, 180)
            if label:
                entry = f"- [ ] {label}（来源：{title}）"
                if entry not in actions:
                    actions.append(entry)
    lines.extend(actions[:12] or ["- [ ] 复核今日头号重点，并决定是否加入工作台。"])
    lines.append("")
    return "\n".join(lines)
