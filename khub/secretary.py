# -*- coding: utf-8 -*-
"""Safe group/email secretary: IMAP UIDs, Feishu Open API, WeChat merged text, read-only OneBot, schedule synthesis & RFC-5545 .ics."""
from __future__ import annotations

import email
import imaplib
import json
import re
import urllib.parse
import urllib.request
import uuid
from datetime import date, datetime, timedelta, timezone
from email.header import decode_header

_WEEKDAY_MAP = {"一": 0, "二": 1, "三": 2, "四": 3, "五": 4, "六": 5, "日": 6, "天": 6}
_CHINESE_HOUR_MAP = {
    "零": 0, "一": 1, "二": 2, "两": 2, "三": 3, "四": 4, "五": 5,
    "六": 6, "七": 7, "八": 8, "九": 9, "十": 10, "十一": 11, "十二": 12,
}


def _decode_mime_header(raw: str | None) -> str:
    if not raw:
        return ""
    try:
        return str(email.header.make_header(decode_header(raw)))
    except Exception:
        return str(raw)


class EmailImapFetcher:
    def __init__(self, host: str, user: str, password: str, port: int = 993):
        self.host = host
        self.user = user
        self.password = password
        self.port = int(port)

    def _conn(self) -> imaplib.IMAP4_SSL:
        c = imaplib.IMAP4_SSL(self.host, self.port)
        c.login(self.user, self.password)
        return c

    @staticmethod
    def _safe_logout(conn):
        if conn is not None:
            try:
                conn.logout()
            except Exception:
                pass

    def list_recent_threads(self, folder: str = "INBOX", limit: int = 25) -> list[dict]:
        c = None
        try:
            c = self._conn()
            status, _ = c.select(folder, readonly=True)
            if status != "OK":
                raise RuntimeError(f"Unable to select folder: {folder}")
            _, d = c.uid("search", None, "ALL")
            uids = (d[0] or b"").split()
            out = []
            for uid in uids[-max(1, int(limit)):][::-1]:
                _, z = c.uid("fetch", uid, b"(BODY.PEEK[HEADER.FIELDS (SUBJECT FROM DATE)])")
                raw_hdr = b""
                if z and isinstance(z[0], tuple) and len(z[0]) > 1:
                    raw_hdr = z[0][1] or b""
                h = email.message_from_bytes(raw_hdr)
                out.append(
                    {
                        "uid": uid.decode("ascii", "ignore"),
                        "subject": _decode_mime_header(h.get("Subject", "")),
                        "from": _decode_mime_header(h.get("From", "")),
                        "date": (h.get("Date") or "").strip(),
                    }
                )
            return out
        finally:
            self._safe_logout(c)

    def fetch_thread_context(self, uids: list[str | int], folder: str = "INBOX") -> list[dict]:
        c = None
        try:
            c = self._conn()
            status, _ = c.select(folder, readonly=True)
            if status != "OK":
                raise RuntimeError(f"Unable to select folder: {folder}")
            out = []
            for uid in uids:
                _, z = c.uid("fetch", str(uid).encode("ascii"), b"(RFC822)")
                raw_msg = b""
                if z and isinstance(z[0], tuple) and len(z[0]) > 1:
                    raw_msg = z[0][1] or b""
                m = email.message_from_bytes(raw_msg)
                body_parts: list[str] = []
                atts: list[str] = []
                for p in m.walk() if m.is_multipart() else [m]:
                    fname = p.get_filename()
                    if fname:
                        atts.append(_decode_mime_header(fname))
                        continue
                    if p.get_content_type() == "text/plain":
                        payload = p.get_payload(decode=True)
                        if isinstance(payload, (bytes, bytearray)):
                            body_parts.append(payload.decode(p.get_content_charset() or "utf-8", "replace"))
                out.append(
                    {
                        "uid": str(uid),
                        "from": _decode_mime_header(m.get("From", "")),
                        "to": _decode_mime_header(m.get("To", "")),
                        "date": (m.get("Date") or "").strip(),
                        "subject": _decode_mime_header(m.get("Subject", "")),
                        "text": "\n".join(body_parts).strip(),
                        "attachments": atts,
                    }
                )
            return out
        finally:
            self._safe_logout(c)


def _to_unix_ts_str(value) -> str:
    if isinstance(value, (int, float)):
        return str(int(value))
    s = str(value or "").strip()
    if s.isdigit():
        return s
    dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone(timedelta(hours=8)))
    return str(int(dt.timestamp()))


class FeishuGroupClient:
    def __init__(
        self,
        tenant_access_token: str = "",
        base_url: str = "https://open.feishu.cn/open-apis",
        *,
        app_id: str = "",
        app_secret: str = "",
    ):
        self.token = (tenant_access_token or "").strip()
        self.base = (base_url or "https://open.feishu.cn/open-apis").rstrip("/")
        self.app_id = (app_id or "").strip()
        self.app_secret = (app_secret or "").strip()

    def _api(self, path: str, method: str = "GET", payload: dict | None = None, *, auth: bool = True) -> dict:
        headers = {"Content-Type": "application/json; charset=utf-8", "User-Agent": "khub-secretary/2.0"}
        if auth:
            tok = self.token or self.fetch_tenant_access_token()
            headers["Authorization"] = f"Bearer {tok}"
        req = urllib.request.Request(self.base + path, method=method, headers=headers)
        req.data = json.dumps(payload, ensure_ascii=False).encode("utf-8") if payload is not None else None
        with urllib.request.urlopen(req, timeout=20) as r:
            return json.loads(r.read().decode("utf-8"))

    def fetch_tenant_access_token(self) -> str:
        if not self.app_id or not self.app_secret:
            raise RuntimeError("Feishu app_id and app_secret or tenant_access_token required")
        resp = self._api(
            "/auth/v3/tenant_access_token/internal",
            method="POST",
            payload={"app_id": self.app_id, "app_secret": self.app_secret},
            auth=False,
        )
        tok = (resp.get("tenant_access_token") or "").strip()
        if not tok:
            raise RuntimeError(f"Feishu token failed: {resp.get('msg') or resp}")
        self.token = tok
        return tok

    def list_chats(self, page_size: int = 50, page_token: str = "") -> list[dict]:
        q = {"page_size": str(max(1, min(100, int(page_size))))}
        if page_token:
            q["page_token"] = page_token
        resp = self._api("/im/v1/chats?" + urllib.parse.urlencode(q))
        items = (resp.get("data") or {}).get("items") or []
        return [
            {
                "chat_id": x.get("chat_id", ""),
                "name": x.get("name", ""),
                "description": x.get("description", ""),
                "chat_mode": x.get("chat_mode", ""),
            }
            for x in items
        ]

    def list_messages(
        self,
        chat_id: str,
        *,
        start_time: str = "",
        end_time: str = "",
        page_size: int = 50,
    ) -> list[dict]:
        q = {
            "container_id_type": "chat",
            "container_id": chat_id,
            "page_size": str(max(1, min(50, int(page_size)))),
        }
        if start_time:
            q["start_time"] = _to_unix_ts_str(start_time)
        if end_time:
            q["end_time"] = _to_unix_ts_str(end_time)
        resp = self._api("/im/v1/messages?" + urllib.parse.urlencode(q))
        items = (resp.get("data") or {}).get("items") or []
        turns = []
        for x in items:
            raw_content = ((x.get("body") or {}).get("content") or "").strip()
            text = raw_content
            try:
                parsed = json.loads(raw_content)
                if isinstance(parsed, dict) and "text" in parsed:
                    text = parsed["text"]
            except Exception:
                pass
            sender = x.get("sender") or {}
            turns.append(
                {
                    "message_id": x.get("message_id", ""),
                    "speaker": sender.get("id") or sender.get("sender_type") or "群成员",
                    "timestamp": str(x.get("create_time") or ""),
                    "text": str(text),
                }
            )
        return turns

    def build_feishu_calendar_event(self, ev: dict) -> dict:
        start_ts = _to_unix_ts_str(ev["start_at"])
        end_ts = _to_unix_ts_str(ev.get("end_at")) if ev.get("end_at") else str(int(start_ts) + 3600)
        return {
            "summary": ev.get("title", ""),
            "start_time": {"timestamp": start_ts},
            "end_time": {"timestamp": end_ts},
            "location": {"name": ev.get("location", "")},
            "description": ev.get("evidence_quote", ""),
        }


class WeChatMergedTextParser:
    def parse(self, text: str) -> list[dict]:
        out: list[dict] = []
        speaker = ""
        ts = ""
        for raw_line in (text or "").splitlines():
            line = raw_line.strip()
            if not line or set(line) <= set("-— "):
                continue
            if "的聊天记录" in line and line.startswith("—"):
                continue
            m = re.match(
                r"^(?:—+\s*)?([^\s:：]+)\s+((?:\d{4}[-/]\d{1,2}[-/]\d{1,2}\s+)?\d{1,2}:\d{2}(?::\d{2})?)\s*[:：]?\s*(.*)$",
                line,
            )
            if m:
                speaker, ts, body = m.groups()
                if body:
                    out.append({"speaker": speaker, "timestamp": ts, "text": body})
            elif speaker:
                out.append({"speaker": speaker, "timestamp": ts, "text": line})
        return out


class OneBotReadonlyBridge:
    ALLOWED_READ_ACTIONS = frozenset(
        {"get_group_msg_history", "get_group_list", "get_group_info", "get_msg", "get_login_info"}
    )

    def __init__(self):
        self._readonly = True

    @property
    def readonly(self) -> bool:
        return self._readonly

    def guard_action(self, action: str):
        act = (action or "").strip()
        if act not in self.ALLOWED_READ_ACTIONS:
            raise PermissionError(f"OneBot readonly guard blocked non-read action: {act}")

    @staticmethod
    def _extract_msg_text(item: dict) -> str:
        raw = item.get("raw_message")
        if isinstance(raw, str) and raw.strip():
            return raw
        msg = item.get("message")
        if isinstance(msg, str):
            return msg
        if isinstance(msg, list):
            parts = []
            for seg in msg:
                if isinstance(seg, dict) and seg.get("type") == "text":
                    parts.append(str((seg.get("data") or {}).get("text") or ""))
            return "".join(parts)
        return str(msg or "")

    def parse(self, items: list[dict]) -> list[dict]:
        out = []
        for x in items:
            t_val = x.get("time")
            ts = (
                datetime.fromtimestamp(t_val, tz=timezone(timedelta(hours=8))).isoformat()
                if isinstance(t_val, (int, float))
                else str(t_val or "")
            )
            sender = x.get("sender") or {}
            out.append(
                {
                    "speaker": sender.get("card") or sender.get("nickname") or str(x.get("user_id", "")),
                    "timestamp": ts,
                    "text": self._extract_msg_text(x),
                }
            )
        return out


def _parse_hour_token(tok: str) -> int | None:
    if tok.isdigit():
        return int(tok)
    return _CHINESE_HOUR_MAP.get(tok)


def _resolve_date_expr(expr: str, ref_date: date) -> date:
    if expr == "今天":
        return ref_date
    if expr == "明天":
        return ref_date + timedelta(days=1)
    if expr == "后天":
        return ref_date + timedelta(days=2)
    m_md = re.fullmatch(r"(\d{1,2})月(\d{1,2})[日号]?", expr)
    if m_md:
        month, day = int(m_md.group(1)), int(m_md.group(2))
        year = ref_date.year
        cand = date(year, month, day)
        if cand < ref_date - timedelta(days=30):
            cand = date(year + 1, month, day)
        return cand
    if expr.startswith("下周"):
        wd = _WEEKDAY_MAP[expr[-1]]
        week_monday = ref_date - timedelta(days=ref_date.weekday())
        return week_monday + timedelta(days=7 + wd)
    if expr.startswith("本周") or expr.startswith("周"):
        wd = _WEEKDAY_MAP[expr[-1]]
        return ref_date + timedelta(days=(wd - ref_date.weekday()) % 7)
    return ref_date


_DATE_TIME_RE = re.compile(
    r"(下周[一二三四五六日天]|本周[一二三四五六日天]|周[一二三四五六日天]|今天|明天|后天|\d{1,2}月\d{1,2}[日号]?)"
    r"\s*(上午|早上|中午|下午|晚上|晚)?"
    r"\s*(?:(\d{1,2})[:：](\d{2})|(\d{1,2}|[零一二两三四五六七八九十]+)\s*点(?:(半)|(\d{1,2})\s*分?)?)?"
    r"\s*(前)?"
)


def _extract_time_mentions(text: str, ref_date: date) -> list[dict]:
    hits = []
    for m in _DATE_TIME_RE.finditer(text or ""):
        date_expr, period, hh_col, mm_col, hh_cn, half, mm_cn, is_before = m.groups()
        if not any((hh_col, hh_cn, period)):
            continue
        d = _resolve_date_expr(date_expr, ref_date)
        if hh_col is not None:
            hour, minute = int(hh_col), int(mm_col)
        elif hh_cn is not None:
            hour = _parse_hour_token(hh_cn)
            if hour is None:
                continue
            minute = 30 if half else (int(mm_cn) if mm_cn else 0)
        else:
            hour = {"上午": 9, "早上": 9, "中午": 12, "下午": 14, "晚上": 19, "晚": 19}[period]
            minute = 0

        if period in ("下午", "晚上", "晚") and hour < 12:
            hour += 12
        elif period == "中午" and hour < 11:
            hour += 12

        if not (0 <= hour <= 23 and 0 <= minute <= 59):
            continue
        iso_dt = f"{d.isoformat()}T{hour:02d}:{minute:02d}:00"
        hits.append(
            {
                "start": m.start(),
                "end": m.end(),
                "expr": m.group(0).strip(),
                "iso": iso_dt,
                "is_before": bool(is_before),
            }
        )
    return hits


def _extract_location(text: str) -> str:
    m = re.search(r"(?:地点|会议室|房间|在)\s*[:：]?\s*([A-Za-z0-9\u4e00-\u9fff\-教室楼室室厅]{2,20})", text or "")
    if m:
        val = m.group(1)
        if not re.match(r"^(?:周|今天|明天|后天|\d{1,2}[:：点])", val):
            return val
    return ""


_EVENT_KEYWORDS = ("答辩", "组会", "评审", "开题", "面试", "汇报", "会议", "讲座", "考试", "报名")


def _extract_event_title(text: str) -> str:
    for kw in _EVENT_KEYWORDS:
        if kw in (text or ""):
            return kw
    cleaned = _DATE_TIME_RE.sub("", text or "")
    cleaned = re.sub(
        r"(?:上午|早上|中午|下午|晚上|晚|改期|改到|调整为|调整到|推迟到|提前到|改为|通知|请大家|说|并且|要求)",
        "",
        cleaned,
    ).strip(" ，,。；;：:")
    return cleaned[:24] or "正式日程"


def synthesize_context_schedule(
    turns: list[dict],
    *,
    ref_date: date | None = None,
    llm_cfg: dict | None = None,
) -> dict:
    ref = ref_date or date.today()
    events: list[dict] = []
    tasks: list[dict] = []
    superseded: list[dict] = []

    for t in turns:
        text = (t.get("text") or "").strip()
        if not text:
            continue
        speaker = t.get("speaker") or ""
        mentions = _extract_time_mentions(text, ref)

        # Separate clauses by comma/semicolon so prep deadlines and main event times don't collide.
        prep_spans: list[tuple[int, int]] = []
        for q in re.finditer(r"([^，,;；。]*?(?:上传|打印|提交|准备|填报|发到|交)[^，,;；。]*)", text):
            clause = q.group(1).strip()
            has_before_kw = ("前" in clause) or ("先" in clause)
            if not has_before_kw:
                continue
            prep_spans.append((q.start(), q.end()))
            clause_mentions = [h for h in mentions if q.start() <= h["start"] < q.end()]
            due_iso = clause_mentions[-1]["iso"] if clause_mentions else (events[-1]["start_at"] if events else "")
            action_title = _DATE_TIME_RE.sub("", clause)
            action_title = re.sub(r"(?:并且|要求|请|在|前|把|先)\s*", "", action_title).strip(" ，,。；;")
            tasks.append(
                {
                    "title": action_title or clause[:32],
                    "kind": "prep_task",
                    "due_at": due_iso,
                    "start_at": due_iso,
                    "evidence_quote": clause,
                    "source_label": speaker,
                }
            )

        main_mentions = [
            h
            for h in mentions
            if not h["is_before"] and not any(s <= h["start"] < e for s, e in prep_spans)
        ]
        if main_mentions:
            chosen = main_mentions[-1]
            # Remove prep clauses before inferring main event title.
            chunks = []
            cursor = 0
            for s_idx, e_idx in sorted(prep_spans):
                if s_idx > cursor:
                    chunks.append(text[cursor:s_idx])
                cursor = max(cursor, e_idx)
            if cursor < len(text):
                chunks.append(text[cursor:])
            main_text = " ".join(chunks).strip() or text

            title = _extract_event_title(main_text)
            loc = _extract_location(main_text) or _extract_location(text)
            ev = {
                "start_at": chosen["iso"],
                "title": title,
                "location": loc,
                "evidence_quote": text,
                "source_label": speaker,
            }
            if re.search(r"改期|改到|调整为|调整到|推迟|提前|改为", text) and events:
                superseded.append(events[-1].copy())
                if (ev["title"] == "正式日程" or not any(kw in main_text for kw in _EVENT_KEYWORDS)) and events[-1].get("title"):
                    ev["title"] = events[-1]["title"]
                if not ev["location"] and events[-1].get("location"):
                    ev["location"] = events[-1]["location"]
                events[-1] = ev
            else:
                events.append(ev)

    if llm_cfg and llm_cfg.get("api_key") and llm_cfg.get("base_url") and not (events or tasks):
        # Optional online refinement fallback only when configured and deterministic pass found nothing.
        try:
            body = json.dumps(
                {
                    "model": llm_cfg.get("model") or "gpt-4o-mini",
                    "messages": [
                        {
                            "role": "system",
                            "content": f"Reference date {ref.isoformat()}. Return JSON with events and prep_tasks.",
                        },
                        {"role": "user", "content": json.dumps(turns, ensure_ascii=False)},
                    ],
                }
            ).encode("utf-8")
            req = urllib.request.Request(
                llm_cfg["base_url"].rstrip("/") + "/chat/completions",
                data=body,
                headers={"Authorization": f"Bearer {llm_cfg['api_key']}", "Content-Type": "application/json"},
            )
            with urllib.request.urlopen(req, timeout=20) as r:
                raw = json.loads(r.read().decode("utf-8"))
                content = raw["choices"][0]["message"]["content"]
                parsed = json.loads(content)
                if isinstance(parsed, dict):
                    events.extend(parsed.get("events") or [])
                    tasks.extend(parsed.get("prep_tasks") or [])
        except Exception:
            pass

    return {"events": events, "prep_tasks": tasks, "superseded_times": superseded}


def _ics_escape(val: str) -> str:
    s = str(val or "")
    s = s.replace("\\", "\\\\").replace("\r\n", "\n").replace("\r", "\n")
    s = s.replace("\n", "\\n").replace(";", "\\;").replace(",", "\\,")
    return s


def _ics_fold(line: str) -> str:
    raw = line.encode("utf-8")
    if len(raw) <= 75:
        return line
    chunks = []
    cur = ""
    cur_bytes = 0
    limit = 75
    for ch in line:
        b = len(ch.encode("utf-8"))
        if cur_bytes + b > limit:
            chunks.append(cur)
            cur = " " + ch
            cur_bytes = 1 + b
        else:
            cur += ch
            cur_bytes += b
    if cur:
        chunks.append(cur)
    return "\r\n".join(chunks)


def _ics_dt(iso_str: str) -> str:
    dt = datetime.fromisoformat(str(iso_str).replace("Z", ""))
    return dt.strftime("%Y%m%dT%H%M%S")


def export_ics(events: list[dict]) -> str:
    dtstamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    raw_lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//KHub//Secretary//CN",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
    ]
    for e in events:
        if not e.get("start_at"):
            continue
        start_dt = datetime.fromisoformat(str(e["start_at"]).replace("Z", ""))
        if e.get("end_at"):
            end_dt = datetime.fromisoformat(str(e["end_at"]).replace("Z", ""))
        else:
            end_dt = start_dt + timedelta(hours=1)
        raw_lines.extend(
            [
                "BEGIN:VEVENT",
                f"UID:{e.get('uid') or uuid.uuid4()}@khub.local",
                f"DTSTAMP:{dtstamp}",
                f"DTSTART:{start_dt.strftime('%Y%m%dT%H%M%S')}",
                f"DTEND:{end_dt.strftime('%Y%m%dT%H%M%S')}",
                f"SUMMARY:{_ics_escape(e.get('title') or '正式日程')}",
            ]
        )
        if e.get("location"):
            raw_lines.append(f"LOCATION:{_ics_escape(e['location'])}")
        if e.get("evidence_quote"):
            raw_lines.append(f"DESCRIPTION:{_ics_escape(e['evidence_quote'])}")
        raw_lines.append("END:VEVENT")
    raw_lines.append("END:VCALENDAR")
    folded = [_ics_fold(ln) for ln in raw_lines]
    return "\r\n".join(folded) + "\r\n"
