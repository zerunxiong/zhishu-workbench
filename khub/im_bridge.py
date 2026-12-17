# -*- coding: utf-8 -*-
"""V2.2 Stream 2：微信/QQ 本地只读群待办与公众号名片桥接（严格只读解耦，零逆向取钥）。

合规与安全原则：
1. 绝不内嵌任何微信/QQ 内存扫描、DLL 注入、数据库解密取钥或客户端逆向代码；
2. 仅消费用户主动导出的本地 JSON/文本、WeFlow / weflow-cli 本地只读输出或 OneBot 只读载荷；
3. 复用 `khub.notice.parse_notice` 提取带 `evidence_quote` 的多类型时间，并复用 `khub.store.Store` 写入 GTD 待办。
"""
from __future__ import annotations

import hashlib
import html
import json
import re
import sqlite3
import time
from dataclasses import asdict, dataclass, field
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from . import notice

VALID_SOURCES = ("wechat_weflow", "wechat_export", "qq_export", "onebot_readonly")
VALID_CHAT_TYPES = ("self", "alt", "group", "dm")
VALID_CHAT_RULES = ("auto", "manual", "ignore")

_URL_RE = re.compile(r"https?://[^\s<>\"'`\u3000-\u303f\uff00-\uffef]+", re.I)
_GH_ID_RE = re.compile(r"\b(gh_[A-Za-z0-9_-]{4,64})\b", re.I)
_XML_MSG_TAG_RE = re.compile(r"<msg\b([^>]*?)/?>", re.I | re.S)
_XML_ATTR_RE = re.compile(r"""([A-Za-z0-9_:-]+)\s*=\s*(?:"([^"]*)"|'([^']*)')""")
_APPMSG_BLOCK_RE = re.compile(r"<appmsg\b[^>]*>(.*?)</appmsg>", re.I | re.S)
_XML_FIELD_RE_CACHE: dict[str, re.Pattern[str]] = {}

_MP_CARD_LINE_RE = re.compile(
    r"(?:[\[【]\s*(?P<tag>公众号名片|公众号|名片)\s*[\]】]|(?P<prefix>公众号名片)\s*[:：])\s*(?P<body>[^\r\n]+)"
)
_DESC_LABEL_RE = re.compile(r"(?:简介|描述|介绍|说明|desc|description)\s*[:：]\s*(.+)$", re.I)

# 常见微信/QQ 导出与合并转发头部格式
_DATE_DIVIDER_RE = re.compile(
    r"^[\s\-=—_*#]{2,}\s*(?P<date>\d{4}[-/.年]\d{1,2}[-/.月]\d{1,2}[日号]?)\s*[\s\-=—_*#]{2,}$"
)
_PURE_DECORATION_RE = re.compile(r"^[\s\-=—_*#]{4,}(?:聊天记录|消息记录|合并转发)?[\s\-=—_*#]{0,}$")
_QQ_PREAMBLE_RE = re.compile(
    r"^(?:消息记录（此消息记录为文本格式.*|消息分组\s*[:：].*|消息对象\s*[:：]\s*(?P<obj>.*))$"
)
_HEADER_TS_FIRST_RE = re.compile(
    r"^(?P<ts>\d{4}[-/.]\d{1,2}[-/.]\d{1,2}\s+\d{1,2}:\d{2}(?::\d{2})?)\s+"
    r"(?P<sender>[^\r\n:：]{1,64}?)(?:\s*[:：]\s*(?P<inline>.*))?$"
)
_HEADER_BRACKET_TS_RE = re.compile(
    r"^\[(?P<ts>\d{4}[-/.]\d{1,2}[-/.]\d{1,2}\s+\d{1,2}:\d{2}(?::\d{2})?)\]\s*"
    r"(?P<sender>[^\r\n:：]{1,64}?)\s*[:：]\s*(?P<inline>.*)$"
)
_HEADER_SENDER_TS_RE = re.compile(
    r"^(?P<sender>[^\r\n:：]{1,64}?)\s+"
    r"(?P<ts>\d{4}[-/.]\d{1,2}[-/.]\d{1,2}\s+\d{1,2}:\d{2}(?::\d{2})?)"
    r"(?:\s*[:：]\s*(?P<inline>.*))?$"
)
_HEADER_SENDER_TIME_RE = re.compile(
    r"^(?P<sender>[^\r\n:：]{1,48}?)\s+(?P<time>\d{1,2}:\d{2}(?::\d{2})?)"
    r"(?:\s*[:：]\s*(?P<inline>.*))?$"
)
_HEADER_TIME_SENDER_RE = re.compile(
    r"^(?P<time>\d{1,2}:\d{2}(?::\d{2})?)\s+(?P<sender>[^\r\n:：]{1,48}?)"
    r"(?:\s*[:：]\s*(?P<inline>.*))?$"
)
_HEADER_SENDER_ONLY_RE = re.compile(
    r"^(?P<sender>[^\s:：\[\]【】<>（）()]{1,24})\s*[:：]\s*(?P<inline>.*)$"
)

_NON_SENDER_LABELS = frozenset({
    "简介", "描述", "介绍", "说明", "地点", "地址", "时间", "链接", "网址", "标题",
    "来源", "备注", "通知", "公告", "公众号名片", "公众号", "名片", "微信号", "http", "https",
    "原文", "原文依据", "截止", "活动", "提醒", "开售", "群公告", "消息分组", "消息对象",
    "注意事项", "温馨提示", "要求", "内容", "主题", "附件", "联系人", "电话", "会议号",
    "密码", "参与方式", "报名方式", "提交方式",
})

_STRONG_NOTICE_KEYWORDS = (
    "截止", "提交", "报送", "交表", "交作业", "上交", "报名截止", "前完成", "前发", "逾期", "截至",
    "ddl", "deadline", "开售", "开抢", "抢票", "放票", "开放预约", "预售", "发售",
    "提醒我", "别忘了", "记得", "通知", "公告", "群主", "全体", "请于", "报名", "参会", "准时",
    "举行", "召开", "开讲", "讲座", "沙龙", "会议", "组会", "例会", "答辩", "考试", "面试", "演出",
    "开演", "活动时间", "集合", "汇报", "报销", "开会", "日程", "安排",
)

_SELF_CHAT_HINTS = ("filehelper", "文件传输助手", "file transfer", "自己", "我的收藏")
_ALT_CHAT_HINTS = ("小号", "备用号", "副号", "分身", "alt")


@dataclass
class MessageEnvelope:
    """标准只读 IM 消息信封。"""

    source: str
    chat_id: str
    chat_name: str
    chat_type: str
    sender: str
    ts: str | float | int
    text: str
    urls: list[str] = field(default_factory=list)
    mp_cards: list[dict[str, str]] = field(default_factory=list)
    msg_hash: str = ""

    def __post_init__(self) -> None:
        self.source = _normalize_source(self.source)
        self.chat_type = _normalize_chat_type(self.chat_type, self.chat_id, self.chat_name)
        self.chat_name = str(self.chat_name or "").strip()
        self.chat_id = str(self.chat_id or "").strip() or make_chat_id(
            self.source, self.chat_name or "unknown", self.chat_type
        )
        self.sender = str(self.sender or "").strip() or "unknown"
        self.text = str(self.text or "").strip()
        self.urls = _dedupe_urls(self.urls or [])
        self.mp_cards = _dedupe_mp_cards(self.mp_cards or [])
        if not self.msg_hash:
            self.msg_hash = compute_msg_hash(
                source=self.source,
                chat_id=self.chat_id,
                sender=self.sender,
                ts=self.ts,
                text=self.text,
                urls=self.urls,
                mp_cards=self.mp_cards,
            )

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "MessageEnvelope":
        if isinstance(data, cls):
            return data
        text = str(data.get("text") or "")
        urls = list(data.get("urls") or [])
        if not urls and text:
            urls = extract_urls(text)
        mp_cards = list(data.get("mp_cards") or [])
        if not mp_cards and text:
            mp_cards = extract_mp_cards(text)
        return cls(
            source=str(data.get("source") or "wechat_export"),
            chat_id=str(data.get("chat_id") or ""),
            chat_name=str(data.get("chat_name") or ""),
            chat_type=str(data.get("chat_type") or ""),
            sender=str(data.get("sender") or ""),
            ts=data.get("ts") if data.get("ts") is not None else "",
            text=text,
            urls=urls,
            mp_cards=mp_cards,
            msg_hash=str(data.get("msg_hash") or ""),
        )


def _normalize_source(source: str | None) -> str:
    s = str(source or "").strip().lower()
    if s in VALID_SOURCES:
        return s
    if "weflow" in s:
        return "wechat_weflow"
    if "onebot" in s or "napcat" in s or "llonebot" in s:
        return "onebot_readonly"
    if "qq" in s:
        return "qq_export"
    return "wechat_export"


def _normalize_chat_type(chat_type: str | None, chat_id: str = "", chat_name: str = "") -> str:
    ct = str(chat_type or "").strip().lower()
    if ct in VALID_CHAT_TYPES:
        return ct
    cid = str(chat_id or "").strip().lower()
    cname = str(chat_name or "").strip().lower()
    if any(h in cid or h in cname for h in _SELF_CHAT_HINTS):
        return "self"
    if any(h in cid or h in cname for h in _ALT_CHAT_HINTS):
        return "alt"
    if cid.endswith("@chatroom") or ct in ("chatroom", "room", "group_chat"):
        return "group"
    if ct in ("private", "friend", "direct", "single"):
        return "dm"
    return "group" if "群" in cname else "dm"


def make_chat_id(source: str, chat_name: str, chat_type: str = "group") -> str:
    """为缺乏显式 chat_id 的文本导出生成稳定可复现的会话 ID。"""
    src = _normalize_source(source)
    ctype = _normalize_chat_type(chat_type, "", chat_name)
    key = f"{src}|{ctype}|{(chat_name or '').strip()}"
    digest = hashlib.sha1(key.encode("utf-8")).hexdigest()[:12]
    return f"{src}:{ctype}:{digest}"


def _canonical_ts(ts: Any) -> str:
    if ts is None or ts == "":
        return ""
    if isinstance(ts, bool):
        return ""
    if isinstance(ts, (int, float)):
        val = float(ts)
        if val > 1e11:
            val = val / 1000.0
        if val.is_integer():
            return str(int(val))
        return f"{val:.3f}"
    return str(ts).strip()


def _normalize_ts_value(ts: Any) -> str | float | int:
    if ts is None or ts == "":
        return ""
    if isinstance(ts, bool):
        return ""
    if isinstance(ts, (int, float)):
        val = float(ts)
        if val > 1e11:
            val = val / 1000.0
        return int(val) if val.is_integer() else round(val, 3)
    s = str(ts).strip()
    if re.fullmatch(r"\d{10,13}(?:\.\d+)?", s):
        val = float(s)
        if val > 1e11:
            val = val / 1000.0
        return int(val) if val.is_integer() else round(val, 3)
    # 统一将 YYYY/MM/DD HH:MM(:SS) 规整为 ISO 格式
    m = re.fullmatch(
        r"(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})[T\s]+(\d{1,2}):(\d{2})(?::(\d{2}))?(.*)",
        s,
    )
    if m:
        y, mo, d, hh, mm, ss, tail = m.groups()
        sec = ss or "00"
        return f"{int(y):04d}-{int(mo):02d}-{int(d):02d}T{int(hh):02d}:{int(mm):02d}:{int(sec):02d}{tail.strip()}"
    return s


def _ts_to_date(ts: Any) -> date | None:
    if ts is None or ts == "" or isinstance(ts, bool):
        return None
    if isinstance(ts, (int, float)):
        val = float(ts)
        if val > 1e11:
            val = val / 1000.0
        try:
            return datetime.fromtimestamp(val).date()
        except (OSError, OverflowError, ValueError):
            return None
    s = str(ts).strip()
    if not s:
        return None
    if re.fullmatch(r"\d{10,13}(?:\.\d+)?", s):
        return _ts_to_date(float(s))
    m = re.match(r"(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})", s)
    if m:
        try:
            return date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        except ValueError:
            return None
    try:
        dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
        if dt.tzinfo is not None:
            dt = dt.astimezone(timezone.utc)
        return dt.date()
    except ValueError:
        return None


def compute_msg_hash(
    *,
    source: str,
    chat_id: str,
    sender: str,
    ts: Any,
    text: str,
    urls: list[str] | None = None,
    mp_cards: list[dict[str, str]] | None = None,
) -> str:
    """计算稳定的 SHA-256 消息去重键。"""
    norm_cards = sorted(
        (
            str(c.get("gh_id") or "").strip().lower(),
            str(c.get("name") or "").strip(),
            str(c.get("desc") or "").strip(),
        )
        for c in (mp_cards or [])
        if isinstance(c, dict)
    )
    payload = json.dumps(
        {
            "source": _normalize_source(source),
            "chat_id": str(chat_id or "").strip(),
            "sender": str(sender or "").strip(),
            "ts": _canonical_ts(ts),
            "text": re.sub(r"\s+", " ", str(text or "").strip()),
            "urls": sorted(_dedupe_urls(urls or [])),
            "mp_cards": norm_cards,
        },
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _clean_url(raw_url: str) -> str:
    u = html.unescape(str(raw_url or "").strip())
    return u.rstrip(",.;:!?)]}>'\"。，；：！？】）」》")


def _dedupe_urls(urls: list[str]) -> list[str]:
    out: list[str] = []
    seen: set[str] = set()
    for raw in urls:
        u = _clean_url(raw)
        if not u or not u.lower().startswith(("http://", "https://")):
            continue
        if u not in seen:
            seen.add(u)
            out.append(u)
    return out


def extract_urls(text: str) -> list[str]:
    """从文本或 XML/HTML 片段中抽取去重后的全部 HTTP(S) 链接。"""
    if not text:
        return []
    unescaped = html.unescape(text)
    found = [_clean_url(m.group(0)) for m in _URL_RE.finditer(unescaped)]
    return _dedupe_urls(found)


def is_mp_article_url(url: str) -> bool:
    """判断链接是否为微信公众号文章链接（mp.weixin.qq.com）。"""
    try:
        host = (urlsplit(url).hostname or "").lower()
    except Exception:
        return False
    return host == "mp.weixin.qq.com" or host.endswith(".mp.weixin.qq.com")


def _xml_tag_value(xml_str: str, tag: str) -> str:
    pat = _XML_FIELD_RE_CACHE.get(tag)
    if pat is None:
        pat = re.compile(rf"<{tag}\b[^>]*>(?:<!\[CDATA\[(.*?)\]\]>|(.*?))</{tag}>", re.I | re.S)
        _XML_FIELD_RE_CACHE[tag] = pat
    m = pat.search(xml_str)
    if not m:
        return ""
    val = m.group(1) if m.group(1) is not None else (m.group(2) or "")
    return html.unescape(val).strip()


def _dedupe_mp_cards(cards: list[dict[str, Any]]) -> list[dict[str, str]]:
    merged: dict[str, dict[str, str]] = {}
    order: list[str] = []
    for c in cards:
        if not isinstance(c, dict):
            continue
        name = str(c.get("name") or c.get("nickname") or "").strip()
        gh_id = str(c.get("gh_id") or c.get("username") or "").strip()
        desc = str(c.get("desc") or c.get("sign") or c.get("description") or "").strip()
        if not name and not gh_id:
            continue
        key = gh_id.lower() if gh_id else f"name:{name.lower()}"
        if key not in merged:
            merged[key] = {"name": name or gh_id, "gh_id": gh_id, "desc": desc}
            order.append(key)
        else:
            existing = merged[key]
            if not existing["name"] and name:
                existing["name"] = name
            if not existing["gh_id"] and gh_id:
                existing["gh_id"] = gh_id
            if not existing["desc"] and desc:
                existing["desc"] = desc
    return [merged[k] for k in order]


def _parse_text_card_body(body: str) -> dict[str, str]:
    raw = body.strip()
    gh_id = ""
    desc = ""

    if "|" in raw or "｜" in raw:
        segments = [p.strip() for p in re.split(r"[|｜]", raw) if p.strip()]
        kept: list[str] = []
        for seg in segments:
            gm = _GH_ID_RE.search(seg)
            if gm and not gh_id:
                gh_id = gm.group(1)
                cleaned_seg = re.sub(
                    rf"[\s（(\[]*{re.escape(gh_id)}[\s）)\]]*",
                    " ",
                    seg,
                    count=1,
                ).strip(" -—–:：")
                if cleaned_seg:
                    kept.append(cleaned_seg)
            else:
                dm = _DESC_LABEL_RE.match(seg)
                if dm and not desc:
                    desc = dm.group(1).strip()
                else:
                    kept.append(seg)
        name = kept[0] if kept else ""
        if not desc and len(kept) > 1:
            desc = " ".join(kept[1:]).strip()
    else:
        gm = _GH_ID_RE.search(raw)
        if gm:
            gh_id = gm.group(1)
            raw = re.sub(
                rf"[\s（(\[]*{re.escape(gh_id)}[\s）)\]]*",
                " ",
                raw,
                count=1,
            ).strip()

        dm = _DESC_LABEL_RE.search(raw)
        if dm:
            desc = dm.group(1).strip()
            raw = raw[: dm.start()].strip()

        name = raw
        if not desc:
            m_sep = re.split(r"\s+[-—–]\s+|(?<=[^\s])[-—–]\s+", raw, maxsplit=1)
            if len(m_sep) == 2 and m_sep[0].strip() and m_sep[1].strip():
                name, desc = m_sep[0].strip(), m_sep[1].strip()

    name = name.strip(" -—–|｜:：()（）[]【】")
    desc = desc.strip(" -—–|｜:：")
    return {"name": name or gh_id, "gh_id": gh_id, "desc": desc}


def extract_mp_cards(text: str) -> list[dict[str, str]]:
    """从文本或微信 XML 名片中提取公众号名片列表 `[{name, gh_id, desc}]`。"""
    if not text:
        return []
    unescaped = html.unescape(text)
    cards: list[dict[str, str]] = []

    # 1) 微信 XML 名片：<msg username="gh_..." nickname="..." desc="..." sign="..." />
    for m in _XML_MSG_TAG_RE.finditer(unescaped):
        attr_blob = m.group(1) or ""
        if not attr_blob.strip():
            continue
        attrs = {
            k.lower(): html.unescape(v1 if v1 is not None else (v2 or "")).strip()
            for k, v1, v2 in _XML_ATTR_RE.findall(attr_blob)
        }
        username = attrs.get("username", "")
        certflag = attrs.get("certflag", "")
        is_mp = (
            username.lower().startswith("gh_")
            or bool(attrs.get("brandiconurl"))
            or (certflag.isdigit() and int(certflag) > 0)
        )
        if not is_mp:
            continue
        name = attrs.get("nickname") or attrs.get("name") or attrs.get("alias") or username
        desc = (
            attrs.get("desc")
            or attrs.get("sign")
            or attrs.get("certinfo")
            or attrs.get("branddesc")
            or ""
        )
        cards.append({"name": name, "gh_id": username, "desc": desc})

    # 2) 文本导出格式：[公众号名片] xxx / 【公众号名片】xxx / [名片] xxx (gh_...)
    lines = unescaped.splitlines()
    idx = 0
    while idx < len(lines):
        line = lines[idx].strip()
        m = _MP_CARD_LINE_RE.search(line)
        if m:
            tag = (m.group("tag") or m.group("prefix") or "").strip()
            body = (m.group("body") or "").strip()
            if tag == "名片" and not _GH_ID_RE.search(body) and "公众号" not in body:
                idx += 1
                continue
            card = _parse_text_card_body(body)
            # 吸收紧随其后的多行 gh_id / 简介 行
            lookahead = idx + 1
            while lookahead < len(lines):
                nxt = lines[lookahead].strip()
                if not nxt:
                    break
                if not card["gh_id"]:
                    m_gh = re.fullmatch(r"(?:微信号\s*[:：]\s*)?(gh_[A-Za-z0-9_-]{4,64})", nxt, re.I)
                    if m_gh:
                        card["gh_id"] = m_gh.group(1)
                        lookahead += 1
                        continue
                if not card["desc"]:
                    m_desc = _DESC_LABEL_RE.match(nxt)
                    if m_desc:
                        card["desc"] = m_desc.group(1).strip()
                        lookahead += 1
                        continue
                break
            idx = lookahead
            if card["name"] or card["gh_id"]:
                cards.append(card)
            continue
        idx += 1

    return _dedupe_mp_cards(cards)


def _extract_appmsg_details(text: str) -> tuple[str, list[str]]:
    """解析微信 <appmsg> 分享卡片 XML，返回 (可读文本, 链接列表)。"""
    unescaped = html.unescape(text or "")
    m = _APPMSG_BLOCK_RE.search(unescaped)
    if not m:
        return "", []
    block = m.group(1)
    title = _xml_tag_value(block, "title")
    des = _xml_tag_value(block, "des")
    url = _clean_url(_xml_tag_value(block, "url"))
    source_name = _xml_tag_value(block, "sourcedisplayname")
    parts = [p for p in (title, des) if p]
    if source_name and source_name not in " ".join(parts):
        parts.append(f"来源：{source_name}")
    readable = " — ".join(parts)
    urls = [url] if url else []
    return readable, urls


def _extract_card_from_obj(obj: Any) -> list[dict[str, str]]:
    if not obj:
        return []
    items = obj if isinstance(obj, list) else [obj]
    out: list[dict[str, str]] = []
    for item in items:
        if isinstance(item, dict):
            name = str(item.get("name") or item.get("nickname") or item.get("title") or "").strip()
            gh_id = str(item.get("gh_id") or item.get("username") or item.get("id") or "").strip()
            desc = str(item.get("desc") or item.get("sign") or item.get("description") or "").strip()
            if name or gh_id:
                out.append({"name": name or gh_id, "gh_id": gh_id, "desc": desc})
        elif isinstance(item, str):
            out.extend(extract_mp_cards(item))
    return _dedupe_mp_cards(out)


def _load_json_input(data_or_path: Any) -> Any:
    if isinstance(data_or_path, (dict, list)):
        return data_or_path
    if isinstance(data_or_path, Path):
        return json.loads(data_or_path.read_text(encoding="utf-8-sig"))
    if isinstance(data_or_path, str):
        s = data_or_path.strip()
        if not s:
            return []
        if s.startswith(("{", "[")):
            return json.loads(s)
        if len(s) < 512:
            p = Path(s)
            if p.is_file():
                return json.loads(p.read_text(encoding="utf-8-sig"))
        return json.loads(s)
    raise TypeError(f"不支持的 WeFlow 输入类型：{type(data_or_path).__name__}")


def _weflow_msg_to_envelope(
    msg: dict[str, Any],
    *,
    default_chat_id: str = "",
    default_chat_name: str = "",
    default_chat_type: str = "",
    default_source: str = "wechat_weflow",
) -> dict[str, Any]:
    chat_id = str(
        msg.get("chat_id")
        or msg.get("talkerId")
        or msg.get("talker")
        or msg.get("roomId")
        or msg.get("sessionId")
        or default_chat_id
        or ""
    ).strip()
    chat_name = str(
        msg.get("chat_name")
        or msg.get("talkerName")
        or msg.get("sessionName")
        or msg.get("roomName")
        or default_chat_name
        or chat_id
    ).strip()
    raw_chat_type = str(msg.get("chat_type") or msg.get("sessionType") or default_chat_type or "")
    if not raw_chat_type and msg.get("isGroup") is True:
        raw_chat_type = "group"
    chat_type = _normalize_chat_type(raw_chat_type, chat_id, chat_name)

    sender = str(
        msg.get("senderName")
        or msg.get("sender_name")
        or msg.get("sender")
        or msg.get("nickName")
        or msg.get("from")
        or ""
    ).strip()
    if not sender:
        if msg.get("isSend") in (1, True) or msg.get("isSelf") in (1, True):
            sender = "我"
        else:
            sender = chat_name or "unknown"

    ts_raw = (
        msg.get("ts")
        if msg.get("ts") not in (None, "")
        else msg.get("timestamp")
        if msg.get("timestamp") not in (None, "")
        else msg.get("createTime")
        if msg.get("createTime") not in (None, "")
        else msg.get("create_time")
        if msg.get("create_time") not in (None, "")
        else msg.get("formattedTime")
        if msg.get("formattedTime") not in (None, "")
        else msg.get("time")
        if msg.get("time") not in (None, "")
        else ""
    )
    ts = _normalize_ts_value(ts_raw)

    raw_content = str(
        msg.get("text")
        if msg.get("text") is not None
        else msg.get("content")
        if msg.get("content") is not None
        else msg.get("strContent")
        if msg.get("strContent") is not None
        else msg.get("message")
        if msg.get("message") is not None
        else ""
    ).strip()

    urls: list[str] = []
    if isinstance(msg.get("urls"), list):
        urls.extend(str(u) for u in msg["urls"])
    for key in ("url", "link", "href"):
        if msg.get(key):
            urls.append(str(msg[key]))

    mp_cards: list[dict[str, str]] = []
    for key in ("mp_cards", "mp_card", "card", "contactCard"):
        if msg.get(key):
            mp_cards.extend(_extract_card_from_obj(msg[key]))

    extra = msg.get("extra")
    if isinstance(extra, dict):
        for key in ("url", "link"):
            if extra.get(key):
                urls.append(str(extra[key]))
        for key in ("mp_cards", "mp_card", "card"):
            if extra.get(key):
                mp_cards.extend(_extract_card_from_obj(extra[key]))

    # 识别 WeFlow 导出的 XML 卡片（type 42 名片 / type 49 链接分享）
    app_readable, app_urls = _extract_appmsg_details(raw_content)
    urls.extend(app_urls)
    urls.extend(extract_urls(raw_content))
    mp_cards.extend(extract_mp_cards(raw_content))

    title = str(msg.get("title") or "").strip()
    desc = str(msg.get("description") or msg.get("desc") or "").strip()
    if app_readable and raw_content.lstrip().startswith("<"):
        text = app_readable
    elif raw_content.lstrip().startswith("<msg") and mp_cards:
        text = "；".join(
            f"[公众号名片] {c['name']}" + (f" ({c['gh_id']})" if c.get("gh_id") else "")
            for c in _dedupe_mp_cards(mp_cards)
        )
    else:
        if title and title not in raw_content:
            text = f"{title}\n{raw_content}".strip() if raw_content else title
        else:
            text = raw_content or title
        if desc and desc not in text and not mp_cards:
            text = f"{text}\n{desc}".strip() if text else desc

    source = _normalize_source(msg.get("source") or default_source)
    env = MessageEnvelope(
        source=source,
        chat_id=chat_id,
        chat_name=chat_name,
        chat_type=chat_type,
        sender=sender,
        ts=ts,
        text=text,
        urls=urls,
        mp_cards=mp_cards,
        msg_hash=str(msg.get("msg_hash") or ""),
    )
    return env.to_dict()


def parse_weflow_export(data_or_path: str | Path | dict[str, Any] | list[Any]) -> list[dict[str, Any]]:
    """解析 WeFlow / weflow-cli 导出的 JSON 文件、JSON 字符串或本地 HTTP JSON 响应。"""
    payload = _load_json_input(data_or_path)
    if not payload:
        return []

    # 解包常见 HTTP API 外层：{"code": 0, "data": {...}}
    if isinstance(payload, dict) and "data" in payload and not any(
        k in payload for k in ("messages", "sessions", "chats", "conversations", "items", "records")
    ):
        inner = payload["data"]
        if isinstance(inner, (dict, list)):
            payload = inner

    envelopes: list[dict[str, Any]] = []

    if isinstance(payload, list):
        for item in payload:
            if isinstance(item, dict):
                envelopes.append(_weflow_msg_to_envelope(item))
        return envelopes

    if not isinstance(payload, dict):
        return []

    # 多会话导出结构：{"sessions": [{"chat_id": ..., "messages": [...]}]}
    for multi_key in ("sessions", "chats", "conversations"):
        sessions = payload.get(multi_key)
        if isinstance(sessions, list):
            for sess in sessions:
                if not isinstance(sess, dict):
                    continue
                s_id = str(
                    sess.get("chat_id") or sess.get("talkerId") or sess.get("wxid") or sess.get("id") or ""
                ).strip()
                s_name = str(
                    sess.get("chat_name")
                    or sess.get("talkerName")
                    or sess.get("displayName")
                    or sess.get("remark")
                    or sess.get("nickName")
                    or sess.get("name")
                    or s_id
                ).strip()
                s_type = str(sess.get("chat_type") or sess.get("type") or "")
                s_src = str(sess.get("source") or payload.get("source") or "wechat_weflow")
                msgs = sess.get("messages") or sess.get("items") or sess.get("records") or sess.get("list") or []
                for msg in msgs:
                    if isinstance(msg, dict):
                        envelopes.append(
                            _weflow_msg_to_envelope(
                                msg,
                                default_chat_id=s_id,
                                default_chat_name=s_name,
                                default_chat_type=s_type,
                                default_source=s_src,
                            )
                        )
            return envelopes

    # 单会话结构：{"session": {...}, "messages": [...]} 或顶层平铺会话字段
    sess_meta = (
        payload.get("session")
        or payload.get("chat")
        or payload.get("talker")
        or payload.get("conversation")
        or {}
    )
    if not isinstance(sess_meta, dict):
        sess_meta = {}
    default_chat_id = str(
        sess_meta.get("chat_id")
        or sess_meta.get("talkerId")
        or sess_meta.get("wxid")
        or sess_meta.get("username")
        or sess_meta.get("id")
        or payload.get("chat_id")
        or payload.get("talkerId")
        or payload.get("wxid")
        or ""
    ).strip()
    default_chat_name = str(
        sess_meta.get("chat_name")
        or sess_meta.get("talkerName")
        or sess_meta.get("displayName")
        or sess_meta.get("remark")
        or sess_meta.get("nickName")
        or sess_meta.get("name")
        or payload.get("chat_name")
        or payload.get("talkerName")
        or payload.get("displayName")
        or default_chat_id
    ).strip()
    default_chat_type = str(
        sess_meta.get("chat_type")
        or sess_meta.get("type")
        or payload.get("chat_type")
        or payload.get("sessionType")
        or ""
    )
    default_source = str(payload.get("source") or sess_meta.get("source") or "wechat_weflow")

    msgs = (
        payload.get("messages")
        or payload.get("items")
        or payload.get("records")
        or payload.get("list")
    )
    if isinstance(msgs, list):
        for msg in msgs:
            if isinstance(msg, dict):
                envelopes.append(
                    _weflow_msg_to_envelope(
                        msg,
                        default_chat_id=default_chat_id,
                        default_chat_name=default_chat_name,
                        default_chat_type=default_chat_type,
                        default_source=default_source,
                    )
                )
        return envelopes

    # 单条消息字典兜底
    if any(k in payload for k in ("text", "content", "strContent", "mp_card", "card")):
        envelopes.append(
            _weflow_msg_to_envelope(
                payload,
                default_chat_id=default_chat_id,
                default_chat_name=default_chat_name,
                default_chat_type=default_chat_type,
                default_source=default_source,
            )
        )
    return envelopes


def parse_onebot_readonly(data_or_path: str | Path | dict[str, Any] | list[Any]) -> list[dict[str, Any]]:
    """解析 OneBot v11/v12 只读事件或历史消息 JSON（严禁任何写操作/主动发消息）。"""
    payload = _load_json_input(data_or_path)
    if isinstance(payload, dict) and isinstance(payload.get("data"), (list, dict)):
        inner = payload["data"]
        if isinstance(inner, dict) and isinstance(inner.get("messages"), list):
            items = inner["messages"]
        elif isinstance(inner, list):
            items = inner
        else:
            items = [inner]
    elif isinstance(payload, list):
        items = payload
    elif isinstance(payload, dict):
        items = [payload]
    else:
        return []

    out: list[dict[str, Any]] = []
    for ev in items:
        if not isinstance(ev, dict):
            continue
        msg_type = str(ev.get("message_type") or "").lower()
        is_group = msg_type == "group" or ev.get("group_id") is not None
        chat_id = str(ev.get("group_id") if is_group else (ev.get("user_id") or ev.get("chat_id") or "")).strip()
        chat_name = str(ev.get("group_name") or ev.get("chat_name") or chat_id).strip()
        chat_type = "group" if is_group else _normalize_chat_type(ev.get("chat_type"), chat_id, chat_name)
        sender_obj = ev.get("sender")
        if isinstance(sender_obj, dict):
            sender = str(sender_obj.get("card") or sender_obj.get("nickname") or sender_obj.get("user_id") or "unknown")
        else:
            sender = str(sender_obj or ev.get("user_id") or "unknown")
        raw_msg = ev.get("raw_message")
        if raw_msg is None:
            seg = ev.get("message")
            if isinstance(seg, list):
                parts = []
                for s in seg:
                    if isinstance(s, dict):
                        if s.get("type") == "text":
                            parts.append(str((s.get("data") or {}).get("text") or ""))
                        elif s.get("type") in ("share", "json"):
                            d = s.get("data") or {}
                            parts.append(str(d.get("url") or d.get("data") or ""))
                raw_msg = "".join(parts)
            else:
                raw_msg = str(seg or "")
        text = str(raw_msg or "").strip()
        ts = _normalize_ts_value(ev.get("time") or ev.get("ts") or "")
        env = MessageEnvelope(
            source="onebot_readonly",
            chat_id=f"onebot:{chat_type}:{chat_id}" if chat_id else "",
            chat_name=chat_name,
            chat_type=chat_type,
            sender=sender,
            ts=ts,
            text=text,
            urls=extract_urls(text),
            mp_cards=extract_mp_cards(text),
        )
        out.append(env.to_dict())
    return out


def _clean_sender_name(sender: str, source: str) -> str:
    s = sender.strip()
    if source == "qq_export":
        # 去除 QQ 导出附带的 (12345678) 或 <12345678@qq.com>
        s = re.sub(r"\s*(?:\(\d{5,13}\)|<[^<>]+@[^<>]+>)\s*$", "", s).strip()
    return s or "unknown"


def _normalize_date_divider(raw_date: str) -> str:
    nums = [int(x) for x in re.findall(r"\d+", raw_date)]
    if len(nums) >= 3:
        return f"{nums[0]:04d}-{nums[1]:02d}-{nums[2]:02d}"
    return ""


def _looks_like_sender_header(sender: str) -> bool:
    s = sender.strip()
    if not s or len(s) > 24:
        return False
    if s.lower() in _NON_SENDER_LABELS or s in _NON_SENDER_LABELS:
        return False
    if s.startswith(("http", "www.", "<", "[", "【", "-", "*", "•")):
        return False
    return True


def parse_wechat_or_qq_text_export(
    raw_text: str,
    *,
    chat_name: str,
    chat_type: str = "group",
    source: str = "wechat_export",
    chat_id: str = "",
) -> list[dict[str, Any]]:
    """解析常见微信/QQ 导出文本与合并转发记录，抽取消息信封、公众号文章 URL 与公众号名片。"""
    text = (raw_text or "").replace("\r\n", "\n").replace("\r", "\n").strip()
    if not text:
        return []

    norm_source = _normalize_source(source)
    resolved_chat_name = str(chat_name or "").strip()
    resolved_chat_type = _normalize_chat_type(chat_type, chat_id, resolved_chat_name)
    current_date = ""

    raw_records: list[dict[str, Any]] = []
    current: dict[str, Any] | None = None

    def flush_current() -> None:
        nonlocal current
        if current is None:
            return
        body = "\n".join(current["lines"]).strip()
        if body:
            raw_records.append(
                {
                    "sender": current["sender"],
                    "ts": current["ts"],
                    "body": body,
                }
            )
        current = None

    for line in text.split("\n"):
        stripped = line.strip()
        if not stripped:
            if current is not None and current["lines"]:
                current["lines"].append("")
            continue

        # 跳过 QQ 导出头部元数据与纯装饰分隔线
        m_qq_pre = _QQ_PREAMBLE_RE.match(stripped)
        if m_qq_pre:
            if not resolved_chat_name and m_qq_pre.group("obj"):
                resolved_chat_name = m_qq_pre.group("obj").strip()
            continue

        m_div = _DATE_DIVIDER_RE.match(stripped)
        if m_div:
            flush_current()
            current_date = _normalize_date_divider(m_div.group("date"))
            continue

        if _PURE_DECORATION_RE.match(stripped):
            flush_current()
            continue

        matched_header = False

        # 1) [2026-12-10 09:30:15] 张三: 内容
        m = _HEADER_BRACKET_TS_RE.match(stripped)
        if m:
            flush_current()
            current = {
                "sender": _clean_sender_name(m.group("sender"), norm_source),
                "ts": _normalize_ts_value(m.group("ts")),
                "lines": [m.group("inline").strip()] if (m.group("inline") or "").strip() else [],
            }
            matched_header = True

        # 2) 2026-12-10 09:30:15 张三(123456)  或  2026-12-10 09:30:15 张三: 内容
        if not matched_header:
            m = _HEADER_TS_FIRST_RE.match(stripped)
            if m and not m.group("sender").lstrip().startswith(("http://", "https://", "<")):
                flush_current()
                current = {
                    "sender": _clean_sender_name(m.group("sender"), norm_source),
                    "ts": _normalize_ts_value(m.group("ts")),
                    "lines": [m.group("inline").strip()] if (m.group("inline") or "").strip() else [],
                }
                matched_header = True

        # 3) 张三 2026-12-10 09:30:15  或  张三 2026/12/10 09:30:15: 内容
        if not matched_header:
            m = _HEADER_SENDER_TS_RE.match(stripped)
            if m and not m.group("sender").lstrip().startswith(("http://", "https://", "<", "[", "【")):
                flush_current()
                current = {
                    "sender": _clean_sender_name(m.group("sender"), norm_source),
                    "ts": _normalize_ts_value(m.group("ts")),
                    "lines": [m.group("inline").strip()] if (m.group("inline") or "").strip() else [],
                }
                matched_header = True

        # 4) 在日期分隔线之后出现的仅含时间格式：张三 09:30 / 09:30 张三
        if not matched_header and current_date:
            m = _HEADER_TIME_SENDER_RE.match(stripped)
            if m and not m.group("sender").lstrip().startswith(("http://", "https://", "<")):
                flush_current()
                current = {
                    "sender": _clean_sender_name(m.group("sender"), norm_source),
                    "ts": _normalize_ts_value(f"{current_date} {m.group('time')}"),
                    "lines": [m.group("inline").strip()] if (m.group("inline") or "").strip() else [],
                }
                matched_header = True
            else:
                m = _HEADER_SENDER_TIME_RE.match(stripped)
                if m and _looks_like_sender_header(m.group("sender")):
                    flush_current()
                    current = {
                        "sender": _clean_sender_name(m.group("sender"), norm_source),
                        "ts": _normalize_ts_value(f"{current_date} {m.group('time')}"),
                        "lines": [m.group("inline").strip()] if (m.group("inline") or "").strip() else [],
                    }
                    matched_header = True

        # 5) 合并转发简洁格式：张三:  或  张三: 消息内容
        if not matched_header:
            m = _HEADER_SENDER_ONLY_RE.match(stripped)
            if m and _looks_like_sender_header(m.group("sender")):
                inline = (m.group("inline") or "").strip()
                in_block_msg = current is not None and (bool(current["ts"]) or current.get("style") == "block")
                if not inline or not in_block_msg:
                    flush_current()
                    current = {
                        "sender": _clean_sender_name(m.group("sender"), norm_source),
                        "ts": current_date or "",
                        "lines": [inline] if inline else [],
                        "style": "block" if not inline else "inline",
                    }
                    matched_header = True

        if not matched_header:
            if current is None:
                current = {
                    "sender": resolved_chat_name or "unknown",
                    "ts": current_date or "",
                    "lines": [stripped],
                }
            else:
                current["lines"].append(stripped)

    flush_current()

    resolved_chat_id = str(chat_id or "").strip() or make_chat_id(
        norm_source, resolved_chat_name or "unknown", resolved_chat_type
    )

    envelopes: list[dict[str, Any]] = []
    for rec in raw_records:
        body = rec["body"]
        app_readable, app_urls = _extract_appmsg_details(body)
        urls = _dedupe_urls(app_urls + extract_urls(body))
        mp_cards = extract_mp_cards(body)
        clean_text = app_readable if (app_readable and body.lstrip().startswith("<")) else body
        env = MessageEnvelope(
            source=norm_source,
            chat_id=resolved_chat_id,
            chat_name=resolved_chat_name or resolved_chat_id,
            chat_type=resolved_chat_type,
            sender=rec["sender"],
            ts=rec["ts"],
            text=clean_text,
            urls=urls,
            mp_cards=mp_cards,
        )
        envelopes.append(env.to_dict())
    return envelopes


def _get_con(store: Any) -> sqlite3.Connection:
    if hasattr(store, "con") and isinstance(store.con, sqlite3.Connection):
        return store.con
    if isinstance(store, sqlite3.Connection):
        return store
    raise TypeError("store 必须提供 SQLite 连接（Store 实例或 sqlite3.Connection）")


def ensure_im_tables(store: Any) -> sqlite3.Connection:
    """在 `store.con` 上幂等创建 IM 桥接去重表与会话规则表。"""
    con = _get_con(store)
    con.executescript(
        """
        CREATE TABLE IF NOT EXISTS im_ingested_hashes (
            msg_hash TEXT PRIMARY KEY,
            chat_id TEXT,
            created_at REAL
        );
        CREATE INDEX IF NOT EXISTS idx_im_ingested_chat
            ON im_ingested_hashes(chat_id, created_at DESC);

        CREATE TABLE IF NOT EXISTS im_chat_rules (
            chat_id TEXT PRIMARY KEY,
            chat_name TEXT,
            chat_type TEXT,
            rule TEXT,
            updated_at REAL
        );
        """
    )
    con.commit()
    return con


def set_chat_rule(
    store: Any,
    chat_id: str,
    rule: str,
    *,
    chat_name: str = "",
    chat_type: str = "group",
) -> dict[str, Any]:
    """设置会话白名单/处理规则（`auto` | `manual` | `ignore`）。"""
    cid = str(chat_id or "").strip()
    if not cid:
        raise ValueError("chat_id 不能为空")
    norm_rule = str(rule or "").strip().lower()
    if norm_rule not in VALID_CHAT_RULES:
        raise ValueError(f"不支持的会话规则：{rule}，仅支持 {', '.join(VALID_CHAT_RULES)}")
    norm_type = _normalize_chat_type(chat_type, cid, chat_name)
    now = time.time()
    con = ensure_im_tables(store)
    con.execute(
        "INSERT OR REPLACE INTO im_chat_rules (chat_id, chat_name, chat_type, rule, updated_at) "
        "VALUES (?, ?, ?, ?, ?)",
        (cid, str(chat_name or "").strip(), norm_type, norm_rule, now),
    )
    con.commit()
    return {
        "chat_id": cid,
        "chat_name": str(chat_name or "").strip(),
        "chat_type": norm_type,
        "rule": norm_rule,
        "updated_at": now,
    }


def get_chat_rule(store: Any, chat_id: str) -> dict[str, Any] | None:
    """查询单个会话的规则配置。"""
    con = ensure_im_tables(store)
    row = con.execute(
        "SELECT chat_id, chat_name, chat_type, rule, updated_at FROM im_chat_rules WHERE chat_id = ?",
        (str(chat_id or "").strip(),),
    ).fetchone()
    if not row:
        return None
    return {
        "chat_id": row[0],
        "chat_name": row[1],
        "chat_type": row[2],
        "rule": row[3],
        "updated_at": row[4],
    }


def list_chat_rules(store: Any, *, rule: str | None = None) -> list[dict[str, Any]]:
    """列出全部或指定规则类型的会话配置。"""
    con = ensure_im_tables(store)
    if rule:
        rows = con.execute(
            "SELECT chat_id, chat_name, chat_type, rule, updated_at "
            "FROM im_chat_rules WHERE rule = ? ORDER BY updated_at DESC",
            (rule.strip().lower(),),
        ).fetchall()
    else:
        rows = con.execute(
            "SELECT chat_id, chat_name, chat_type, rule, updated_at "
            "FROM im_chat_rules ORDER BY updated_at DESC"
        ).fetchall()
    return [
        {
            "chat_id": r[0],
            "chat_name": r[1],
            "chat_type": r[2],
            "rule": r[3],
            "updated_at": r[4],
        }
        for r in rows
    ]


def _strip_cards_and_urls(text: str) -> str:
    cleaned = _XML_MSG_TAG_RE.sub(" ", html.unescape(text or ""))
    cleaned = _MP_CARD_LINE_RE.sub(" ", cleaned)
    cleaned = _URL_RE.sub(" ", cleaned)
    cleaned = re.sub(r"\[(?:链接|文章|卡片|分享|图片|表情)\]", " ", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned


def _extract_article_title(text: str, url: str) -> str:
    if not text:
        return ""
    for line in text.splitlines():
        s = line.strip()
        if not s or url in s or s.startswith(("http://", "https://")):
            continue
        s = re.sub(r"^[\[【](?:链接|文章|分享|转发)[\]】]\s*", "", s).strip()
        if s and not _MP_CARD_LINE_RE.search(s):
            return s[:120]
    return ""


def _should_parse_as_notice(env: MessageEnvelope) -> tuple[bool, str]:
    """判断一条 IM 消息是否命中群通知 / DDL / 日程待办特征，返回 (命中标志, 用于解析的净文本)。"""
    prose = _strip_cards_and_urls(env.text)
    if len(prose) < 8:
        return False, ""
    if not notice.looks_like_notice(prose):
        return False, ""

    lower_prose = prose.lower()
    has_strong_kw = any(kw in lower_prose for kw in _STRONG_NOTICE_KEYWORDS)

    # 发给自己/小号的纯公众号文章转发，除非明确附带截止/提醒/通知等指令词，否则不当作群通知
    has_mp_url = any(is_mp_article_url(u) for u in env.urls)
    if has_mp_url and env.chat_type in ("self", "alt") and not has_strong_kw:
        return False, ""

    if has_strong_kw:
        return True, prose

    # 若无明显通知动词，仅对“包含明确月日日期 + 足够信息量”的消息放行，避免把“今天天气不错”误判成待办
    has_explicit_calendar_date = bool(re.search(r"\d{1,2}[月\-/.]\d{1,2}[日号]?", prose))
    if has_explicit_calendar_date and len(prose) >= 12:
        return True, prose
    return False, ""


def ingest_envelopes(
    store: Any,
    envelopes: list[dict[str, Any] | MessageEnvelope],
    *,
    auto_create_gtd: bool = False,
    ref_date: date | None = None,
    whitelist_only: bool = False,
) -> dict[str, Any]:
    """按会话规则与 SHA-256 去重键批量入库 IM 消息信封，并提取公众号文章、公众号名片与待办草稿。

    - 跳过 `im_chat_rules.rule == "ignore"` 的会话（若 `whitelist_only=True`，未在白名单中的会话同样跳过）；
    - 跳过已在 `im_ingested_hashes` 中存在的 `msg_hash`（批次内同样幂等去重）；
    - 对命中群通知/日程特征的消息调用 `khub.notice.parse_notice(...)`，产出带
      `evidence_quote`、`primary_due_date`、`source_chat` 的候选待办；
      当 `auto_create_gtd=True` 且该会话规则不为 `"manual"` 时直接写入 `store.create_gtd_task(...)`，
      否则进入 `pending_todos` 待人工确认。
    """
    con = ensure_im_tables(store)

    rule_rows = con.execute("SELECT chat_id, rule FROM im_chat_rules").fetchall()
    rules_by_chat: dict[str, str] = {str(r[0]): str(r[1]).lower() for r in rule_rows}

    mp_articles: list[dict[str, Any]] = []
    seen_mp_urls: set[str] = set()
    other_urls: list[dict[str, Any]] = []
    seen_other_urls: set[str] = set()
    mp_cards: list[dict[str, Any]] = []
    seen_card_keys: set[str] = set()
    pending_todos: list[dict[str, Any]] = []
    created_todos: list[dict[str, Any]] = []

    processed = 0
    skipped_dupes = 0
    skipped_ignored = 0
    batch_hashes: set[str] = set()
    now_ts = time.time()

    for raw_env in envelopes or []:
        env = raw_env if isinstance(raw_env, MessageEnvelope) else MessageEnvelope.from_dict(raw_env)

        chat_rule = rules_by_chat.get(env.chat_id)
        if chat_rule == "ignore" or (whitelist_only and chat_rule not in ("auto", "manual")):
            skipped_ignored += 1
            continue

        if env.msg_hash in batch_hashes:
            skipped_dupes += 1
            continue
        exists = con.execute(
            "SELECT 1 FROM im_ingested_hashes WHERE msg_hash = ? LIMIT 1",
            (env.msg_hash,),
        ).fetchone()
        if exists:
            skipped_dupes += 1
            continue

        batch_hashes.add(env.msg_hash)
        con.execute(
            "INSERT INTO im_ingested_hashes (msg_hash, chat_id, created_at) VALUES (?, ?, ?)",
            (env.msg_hash, env.chat_id, now_ts),
        )
        processed += 1

        source_chat = env.chat_name or env.chat_id

        # 1) 汇总公众号文章链接与普通链接
        for url in env.urls:
            if is_mp_article_url(url):
                if url not in seen_mp_urls:
                    seen_mp_urls.add(url)
                    mp_articles.append(
                        {
                            "url": url,
                            "title": _extract_article_title(env.text, url),
                            "source_chat": source_chat,
                            "chat_id": env.chat_id,
                            "chat_type": env.chat_type,
                            "sender": env.sender,
                            "ts": env.ts,
                            "msg_hash": env.msg_hash,
                        }
                    )
            else:
                if url not in seen_other_urls:
                    seen_other_urls.add(url)
                    other_urls.append(
                        {
                            "url": url,
                            "source_chat": source_chat,
                            "chat_id": env.chat_id,
                            "chat_type": env.chat_type,
                            "sender": env.sender,
                            "ts": env.ts,
                            "msg_hash": env.msg_hash,
                        }
                    )

        # 2) 汇总公众号名片（发给自己/小号或任意会话中的名片）
        for card in env.mp_cards:
            gh_id = str(card.get("gh_id") or "").strip()
            name = str(card.get("name") or "").strip()
            desc = str(card.get("desc") or "").strip()
            ckey = gh_id.lower() if gh_id else f"name:{name.lower()}"
            if ckey in seen_card_keys:
                continue
            seen_card_keys.add(ckey)
            mp_cards.append(
                {
                    "name": name,
                    "gh_id": gh_id,
                    "desc": desc,
                    "source_chat": source_chat,
                    "chat_id": env.chat_id,
                    "chat_type": env.chat_type,
                    "sender": env.sender,
                    "ts": env.ts,
                    "msg_hash": env.msg_hash,
                }
            )

        # 3) 群通知 / 日程特征命中 -> 调用 notice.parse_notice 产出带原文依据与截止日的待办
        is_notice, prose = _should_parse_as_notice(env)
        if is_notice:
            effective_ref = ref_date or _ts_to_date(env.ts)
            parsed = notice.parse_notice(prose, ref_date=effective_ref)
            evidence_quote = parsed.get("primary_evidence") or prose[:100]
            todo_item: dict[str, Any] = {
                "title": parsed["title"],
                "one_liner": parsed["one_liner"],
                "primary_due_date": parsed["primary_due_date"],
                "deadline_date": parsed["deadline_date"],
                "sale_open_date": parsed["sale_open_date"],
                "event_date": parsed["event_date"],
                "location": parsed["location"],
                "evidence_quote": evidence_quote,
                "typed_dates": parsed["typed_dates"],
                "source_chat": source_chat,
                "chat_id": env.chat_id,
                "chat_type": env.chat_type,
                "sender": env.sender,
                "ts": env.ts,
                "msg_hash": env.msg_hash,
                "raw_text": env.text,
                "gtd_task_id": None,
            }

            should_auto = bool(auto_create_gtd) and chat_rule != "manual" and hasattr(store, "create_gtd_task")
            if should_auto:
                notes_lines = [
                    f"来源会话：{source_chat}（发送人：{env.sender}）",
                    f"原文依据：{evidence_quote}",
                ]
                for td in parsed["typed_dates"]:
                    t_part = f" {td['time']}" if td.get("time") else ""
                    notes_lines.append(f"- [{td['kind_label']}] {td['date']}{t_part}（{td['raw_expr']}）")
                if parsed.get("location"):
                    notes_lines.append(f"- 地点：{parsed['location']}")
                gtd_task = store.create_gtd_task(
                    title=parsed["title"],
                    notes="\n".join(notes_lines),
                    status="inbox",
                    contexts=["@群通知"],
                    tags=["IM桥接", source_chat] if source_chat else ["IM桥接"],
                    priority="high" if parsed.get("deadline_date") else "medium",
                    due_date=parsed["primary_due_date"] or "",
                )
                todo_item["gtd_task_id"] = gtd_task["id"]
                todo_item["gtd_task"] = gtd_task
                created_todos.append(todo_item)
            else:
                pending_todos.append(todo_item)

    con.commit()
    return {
        "processed": processed,
        "skipped_dupes": skipped_dupes,
        "skipped_ignored": skipped_ignored,
        "mp_articles": mp_articles,
        "other_urls": other_urls,
        "mp_cards": mp_cards,
        "pending_todos": pending_todos,
        "created_todos": created_todos,
    }
