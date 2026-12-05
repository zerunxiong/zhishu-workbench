# -*- coding: utf-8 -*-
"""群通知 / DDL 多类型时间提取器（借鉴 DueFlow 并修复单时间槽位误判 Bug）。

核心原则：
1) 严格区分四种时间类型，绝不把先出现的「演出/活动时间」误判为「提交/报名截止」：
   - deadline  ：截止 / 提交 / 报名截止 / 交材料 / 逾期
   - sale_open ：开售 / 开抢 / 放票 / 开放预约
   - event     ：活动 / 演出 / 会议 / 讲座 / 比赛 / 考试 / 举行 / 开始
   - remind    ：提醒 / 提前通知
2) 每条提取出的时间与待办草稿必须附带 `evidence_quote`（原文依据句），可溯源防幻觉。
3) 规则引擎离线毫秒级兜底（不依赖 LLM 余额），若已配置可用大模型可进一步润色。
"""
import re
from datetime import date, datetime, timedelta

WEEKDAY_MAP = {"一": 0, "二": 1, "三": 2, "四": 3, "五": 4, "六": 5, "日": 6, "天": 6}

TIME_KIND_META = {
    "deadline": {"label": "截止/提交", "priority": 0},
    "sale_open": {"label": "开售/预约", "priority": 1},
    "remind": {"label": "提醒时间", "priority": 2},
    "event": {"label": "活动/演出", "priority": 3},
}

_KIND_KEYWORDS = {
    "deadline": ("截止", "提交", "报送", "交表", "交作业", "上交", "报名截止", "前完成", "前发", "逾期", "截至", "ddl", "deadline"),
    "sale_open": ("开售", "开抢", "抢票", "放票", "开放预约", "预售", "上架", "发售"),
    "remind": ("提醒我", "提醒", "别忘了", "记得"),
    "event": ("演出", "举行", "召开", "开讲", "讲座", "沙龙", "会议", "答辩", "考试", "面试", "开演", "活动时间", "上课", "集合"),
}

# 支持识别：2026年12月9日、12月9日、12.9、12/9、本周五、下周三、明天、后天 + 可选时刻 18:00 / 晚8点
_DATE_EXPR_RE = re.compile(
    r"(?:"
    r"(?P<ymd>(?:20\d{2}[年\-/.])?\d{1,2}[月\-/.]\d{1,2}[日号]?)"
    r"|(?P<rel>今天|明天|后天|大后天|本?周[一二三四五六日天]|下周[一二三四五六日天]|星期[一二三四五六日天])"
    r")"
    r"(?:[\s（(]*周[一二三四五六日天][）)]*)?"
    r"(?:\s*(?P<tod>上午|早上|中午|下午|晚上|晚|早)?\s*(?P<hm>\d{1,2}[:：]\d{2}|\d{1,2}点(?:半|\d{1,2}分?)?))?"
)


def _resolve_date_str(m: re.Match, ref_date: date) -> tuple[str, str]:
    """将匹配到的中文日期/相对日期解析为 (YYYY-MM-DD, HH:MM 或 '')。"""
    ymd = m.group("ymd")
    rel = m.group("rel")
    tod = m.group("tod") or ""
    hm = m.group("hm") or ""

    resolved = ref_date
    if ymd:
        nums = [int(x) for x in re.findall(r"\d+", ymd)]
        if len(nums) == 3:
            y, mo, d = nums
        else:
            y, mo, d = ref_date.year, nums[0], nums[1]
            # 跨年处理（例如 12 月收到 1 月的通知）
            if mo < ref_date.month - 6:
                y += 1
        try:
            resolved = date(y, mo, d)
        except ValueError:
            resolved = ref_date
    elif rel:
        if rel == "今天":
            resolved = ref_date
        elif rel == "明天":
            resolved = ref_date + timedelta(days=1)
        elif rel == "后天":
            resolved = ref_date + timedelta(days=2)
        elif rel == "大后天":
            resolved = ref_date + timedelta(days=3)
        else:
            wd_char = rel[-1]
            target_wd = WEEKDAY_MAP.get(wd_char, ref_date.weekday())
            delta = (target_wd - ref_date.weekday()) % 7
            if rel.startswith("下周"):
                delta = (7 - ref_date.weekday()) + target_wd
            elif delta == 0 and "本周" not in rel:
                delta = 7
            resolved = ref_date + timedelta(days=delta)

    time_str = ""
    if hm:
        if ":" in hm or "：" in hm:
            parts = re.split(r"[:：]", hm)
            h, mi = int(parts[0]), int(parts[1])
        else:
            h_m = re.match(r"(\d{1,2})点(?:(半)|(\d{1,2})分?)?", hm)
            h = int(h_m.group(1)) if h_m else 0
            mi = 30 if (h_m and h_m.group(2)) else (int(h_m.group(3)) if (h_m and h_m.group(3)) else 0)
        if tod in ("下午", "晚上", "晚") and h < 12:
            h += 12
        time_str = f"{h:02d}:{mi:02d}"

    return resolved.isoformat(), time_str


def _classify_clause_kind(clause: str, after_text: str) -> str:
    """结合所在分句与紧邻后续动词，精准区分 deadline / sale_open / event / remind。"""
    # 紧跟在日期后面的短语权重最高（如 “12月9日18:00前提交” vs “12月12日举行演出”）
    near = (after_text[:20] + " " + clause).lower()
    # 先查日期紧邻后缀（最精准）
    suffix = after_text[:18].lower()
    for kind in ("deadline", "sale_open", "remind", "event"):
        if any(k in suffix for k in _KIND_KEYWORDS[kind]):
            return kind
    # 再查整个分句
    scores = {k: 0 for k in _KIND_KEYWORDS}
    for kind, kws in _KIND_KEYWORDS.items():
        for kw in kws:
            if kw in near:
                scores[kind] += 2 if kw in ("截止", "报名截止", "提交", "开售", "抢票", "演出", "举行") else 1
    best_kind = max(scores, key=lambda k: (scores[k], -TIME_KIND_META[k]["priority"]))
    return best_kind if scores[best_kind] > 0 else "event"


def _extract_location(text: str) -> str:
    m = re.search(r"(?:地点|地址|在)\s*[:：]?\s*([\u4e00-\u9fffA-Za-z0-9\-楼室厅馆区路号]{3,24})", text)
    if m:
        loc = m.group(1).strip()
        if not any(w in loc for w in ("之前", "以前", "进行", "开展", "举行")):
            return loc
    return ""


def parse_notice(raw_text: str, *, ref_date: date | None = None) -> dict:
    """将一条群通知/日程公告解析为结构化草稿：
    返回：title, action_summary, typed_dates[], primary_due_date, event_date, sale_date, location, evidence_quotes[]
    """
    text = (raw_text or "").strip()
    today = ref_date or date.today()

    # 按中文句号/分号/逗号/换行拆成语义分句，防止不同事件的关键词串台！
    clauses = [c.strip() for c in re.split(r"[。；;！!\n]+", text) if c.strip()]
    sub_clauses = []
    for c in clauses:
        parts = [p.strip() for p in re.split(r"[，,]", c) if p.strip()]
        sub_clauses.extend(parts)

    typed_dates = []
    seen_keys = set()
    for sc in sub_clauses:
        for m in _DATE_EXPR_RE.finditer(sc):
            iso_d, iso_t = _resolve_date_str(m, today)
            after = sc[m.end():]
            kind = _classify_clause_kind(sc, after)
            key = (kind, iso_d, iso_t)
            if key in seen_keys:
                continue
            seen_keys.add(key)
            typed_dates.append({
                "kind": kind,
                "kind_label": TIME_KIND_META[kind]["label"],
                "date": iso_d,
                "time": iso_t,
                "raw_expr": m.group(0).strip(),
                "evidence_quote": sc[:100],
            })

    # 按语义优先级选主截止日：只把 deadline / sale_open / remind 作为行动 due_date，绝不用 event 顶替 deadline！
    deadlines = [x for x in typed_dates if x["kind"] == "deadline"]
    sales = [x for x in typed_dates if x["kind"] == "sale_open"]
    reminds = [x for x in typed_dates if x["kind"] == "remind"]
    events = [x for x in typed_dates if x["kind"] == "event"]

    primary_due = ""
    primary_evidence = ""
    if deadlines:
        primary_due = deadlines[0]["date"]
        primary_evidence = deadlines[0]["evidence_quote"]
    elif sales:
        primary_due = sales[0]["date"]
        primary_evidence = sales[0]["evidence_quote"]
    elif reminds:
        primary_due = reminds[0]["date"]
        primary_evidence = reminds[0]["evidence_quote"]
    elif events:
        primary_due = events[0]["date"]
        primary_evidence = events[0]["evidence_quote"]

    # 提取通知标题（优先【xxx】方括号标题或首句）
    mt = re.search(r"[【\[]([^】\]]{2,32})[】\]]", text)
    if mt:
        base_title = mt.group(1).strip()
        rest = re.sub(r"^[【\[][^】\]]+[】\]]\s*", "", text).splitlines()[0][:24]
        title = f"{base_title}：{rest}" if rest and rest not in base_title else base_title
    else:
        title = (clauses[0] if clauses else text)[:34]

    # 生成直观的一句话行动建议（例如：“12月9日(截止)前提交报名表”）
    action_bits = []
    if deadlines:
        d0 = deadlines[0]
        action_bits.append(f"截止 {d0['date']}{' ' + d0['time'] if d0['time'] else ''}（{d0['evidence_quote'][:36]}）")
    if sales:
        s0 = sales[0]
        action_bits.append(f"开售 {s0['date']}{' ' + s0['time'] if s0['time'] else ''}")
    if events:
        e0 = events[0]
        action_bits.append(f"活动 {e0['date']}{' ' + e0['time'] if e0['time'] else ''}")
    if reminds:
        r0 = reminds[0]
        action_bits.append(f"提醒 {r0['date']}{' ' + r0['time'] if r0['time'] else ''}")

    loc = _extract_location(text)
    if loc:
        action_bits.append(f"地点：{loc}")

    return {
        "title": title,
        "one_liner": " · ".join(action_bits) if action_bits else f"群通知待办：{title}",
        "typed_dates": typed_dates,
        "primary_due_date": primary_due,
        "primary_evidence": primary_evidence or (clauses[0][:100] if clauses else text[:100]),
        "deadline_date": deadlines[0]["date"] if deadlines else "",
        "sale_open_date": sales[0]["date"] if sales else "",
        "event_date": events[0]["date"] if events else "",
        "location": loc,
        "raw_text": text,
    }


def looks_like_notice(raw_text: str) -> bool:
    """判断一段纯文本是否像群通知/DDL/活动提醒（无 URL 且含时间词或通知/提交/开售/报名关键词）。"""
    t = (raw_text or "").strip()
    if len(t) < 8 or t.startswith(("http://", "https://")):
        return False
    has_date = bool(_DATE_EXPR_RE.search(t))
    has_kw = any(
        kw in t.lower()
        for kws in _KIND_KEYWORDS.values()
        for kw in kws
    ) or any(w in t for w in ("通知", "公告", "群主", "全体", "请于", "报名", "参会", "准时"))
    return has_date or has_kw
