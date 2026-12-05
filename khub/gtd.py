# -*- coding: utf-8 -*-
"""Mindwtr 风格 GTD 信息处理核心逻辑：
- 自然语言快速录入解析（支持 @情境、#标签、!优先级、due:今天/明天/YYYY-MM-DD）
- GTD 收集箱逐条厘清（Clarify）状态流转（inbox → next / waiting / someday / reference / done / trash）
- 今日聚焦（Focus）计算：严格遵循 Sequential（串行项目仅露出第一步）与 Parallel（并行项目全部露出）规则
- 引导式每周回顾（Weekly Review）5步盘点
"""
import re
from datetime import date, timedelta

DEFAULT_CONTEXTS = ["@电脑", "@手机", "@周末", "@阅读", "@AI代办", "@外出"]

DEFAULT_AREAS = [
    {"name": "AI 与技术工程", "color": "#2c5b6d"},
    {"name": "方法论与效率", "color": "#27684f"},
    {"name": "跨界视野拓展", "color": "#65457a"},
    {"name": "金融理财与健康", "color": "#a85e19"},
]

GTD_STATUSES = ("inbox", "next", "waiting", "someday", "reference", "done", "archived", "trash")


def parse_quick_add(raw: str) -> dict:
    """解析 Mindwtr 风格自然语言快录，例如：
    '核查间歇断食医学依据 @电脑 #健康 !高 ~低精力 15m due:明天'
    """
    text = (raw or "").strip()
    contexts = re.findall(r"(@[\w\u4e00-\u9fff\-]+)", text)
    tags = [t.lstrip("#") for t in re.findall(r"(#[\w\u4e00-\u9fff\-]+)", text)]

    priority = "medium"
    if re.search(r"!(紧急|urgent|p0)", text, re.I):
        priority = "urgent"
    elif re.search(r"!(高|high|p1|重要)", text, re.I):
        priority = "high"
    elif re.search(r"!(低|low|p3)", text, re.I):
        priority = "low"

    energy_level = "medium"
    if re.search(r"~(高精力|high|深度)", text, re.I):
        energy_level = "high"
    elif re.search(r"~(低精力|low|轻松)", text, re.I):
        energy_level = "low"

    est_minutes = 15
    m_est = re.search(r"\b(\d{1,3})\s*(?:m|min|分钟)\b", text, re.I)
    if m_est:
        est_minutes = max(5, min(240, int(m_est.group(1))))

    due_date = ""
    m_due = re.search(r"(?:due:|截止[:：]?)([^\s]+)", text, re.I)
    if m_due:
        token = m_due.group(1).strip().lower()
        today = date.today()
        if token in ("今天", "today", "td"):
            due_date = today.isoformat()
        elif token in ("明天", "tomorrow", "tmr"):
            due_date = (today + timedelta(days=1)).isoformat()
        elif token in ("后天",):
            due_date = (today + timedelta(days=2)).isoformat()
        elif token in ("周末", "weekend"):
            days_until_sat = (5 - today.weekday()) % 7 or 7
            due_date = (today + timedelta(days=days_until_sat)).isoformat()
        elif re.fullmatch(r"\d{4}-\d{2}-\d{2}", token):
            due_date = token

    clean = re.sub(r"@[\w\u4e00-\u9fff\-]+", "", text)
    clean = re.sub(r"#[\w\u4e00-\u9fff\-]+", "", clean)
    clean = re.sub(r"!(?:紧急|高|中|低|urgent|high|medium|low|p0|p1|p2|p3|重要)", "", clean, flags=re.I)
    clean = re.sub(r"~(?:高精力|中精力|低精力|high|medium|low|深度|轻松)", "", clean, flags=re.I)
    clean = re.sub(r"(?:due:|截止[:：]?)[^\s]+", "", clean, flags=re.I)
    clean = re.sub(r"\b\d{1,3}\s*(?:m|min|分钟)\b", "", clean, flags=re.I)
    clean = re.sub(r"\s+", " ", clean).strip()

    return {
        "title": clean or text,
        "contexts": list(dict.fromkeys(contexts)),
        "tags": list(dict.fromkeys(tags)),
        "priority": priority,
        "energy_level": energy_level,
        "est_minutes": est_minutes,
        "due_date": due_date,
    }


def compute_focus_tasks(tasks: list[dict], projects_by_id: dict[int, dict],
                        context_filter: str = "", area_id: int | None = None,
                        energy_filter: str = "") -> list[dict]:
    """计算 Mindwtr 今日聚焦列表（Engage）：
    1) 仅包含 status == 'next' 的活跃行动项；
    2) 若属于 Sequential（串行）项目，每个项目仅露出 sort_order/id 最靠前的那 1 个未完成步骤；
    3) 若属于 Parallel（并行）项目或独立行动项，全部露出；
    4) 支持按 @情境、精力等级(low/medium/high) 与 专注领域 过滤。
    """
    next_tasks = [t for t in tasks if t.get("status") == "next"]
    seq_seen: set[int] = set()
    visible = []

    ordered = sorted(next_tasks, key=lambda t: (int(t.get("sort_order") or 0), int(t.get("id") or 0)))
    for t in ordered:
        pid = t.get("project_id")
        proj = projects_by_id.get(pid) if pid else None
        if proj:
            if proj.get("status") != "active":
                continue
            if proj.get("mode") == "sequential":
                if pid in seq_seen:
                    continue
                seq_seen.add(pid)

        if area_id is not None:
            eff_area = t.get("area_id") or (proj.get("area_id") if proj else None)
            if eff_area != area_id:
                continue

        if context_filter and context_filter != "all":
            ctxs = t.get("contexts") or []
            if context_filter not in ctxs:
                continue

        if energy_filter and energy_filter != "all":
            if (t.get("energy_level") or "medium") != energy_filter:
                continue

        item = dict(t)
        if proj:
            item["project_title"] = proj.get("title", "")
            item["project_mode"] = proj.get("mode", "sequential")
        visible.append(item)

    prio_rank = {"urgent": 0, "high": 1, "medium": 2, "normal": 2, "low": 3}
    visible.sort(key=lambda t: (
        0 if t.get("is_focused") else 1,
        prio_rank.get(t.get("priority") or "medium", 2),
        0 if t.get("due_date") else 1,
        t.get("due_date") or "9999-99-99",
        int(t.get("id") or 0),
    ))
    return visible
