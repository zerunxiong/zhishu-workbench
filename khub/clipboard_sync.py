# -*- coding: utf-8 -*-
"""Zero-cost cross-device clipboard bridge (TieZ, Sogou Cloud Sync, Windows Clipboard) & intent classifier."""
from __future__ import annotations

import hashlib
import ipaddress
import json
import os
import re
import sqlite3
import sys
import time
from pathlib import Path
from typing import Callable
from urllib.parse import urlsplit

from .triage import TriageStore

URL_RE = re.compile(r"https?://[^\s<>\"'`\u3000-\u303f\uff00-\uffef]+", re.I)
BV_RE = re.compile(r"\bBV1[0-9A-Za-z]{9}\b")
CN_ID_RE = re.compile(r"(?<!\d)[1-9]\d{5}(?:19|20)\d{2}(?:0[1-9]|1[0-2])(?:0[1-9]|[12]\d|3[01])\d{3}[\dXx](?!\d)")
BANK_CARD_RE = re.compile(r"(?<!\d)(?:62|4\d|5[1-5])\d{14,17}(?!\d)")

_SENSITIVE_RULES: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("private_key", re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----")),
    (
        "api_key",
        re.compile(
            r"\b(?:sk-(?:proj-|live-|test-)?[A-Za-z0-9_-]{16,}|ghp_[A-Za-z0-9]{20,}|gho_[A-Za-z0-9]{20,}"
            r"|github_pat_[A-Za-z0-9_]{20,}|AIza[0-9A-Za-z_-]{20,}|xox[baprs]-[0-9A-Za-z-]{16,})\b"
        ),
    ),
    ("bearer_token", re.compile(r"\bBearer\s+[A-Za-z0-9._-]{16,}")),
    ("jwt_token", re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\b")),
    ("password_pair", re.compile(r"(?i)(?:password|passwd|pwd|登录密码|密码)\s*[:=：]\s*\S{4,64}")),
    ("pure_code", re.compile(r"^\d{4,8}$")),
    (
        "otp_code",
        re.compile(r"(?i)(?:验证码|校验码|动态码|提取码|安全码|verification\s*code|passcode|otp)\s*[:：是为]?\s*[A-Za-z0-9]{4,8}\b"),
    ),
    ("otp_context", re.compile(r"(?i)(?=.*(?:验证码|校验码|动态口令|one[- ]time\s+password|otp))(?=.*\b\d{4,8}\b)", re.S)),
    ("cn_id_number", CN_ID_RE),
    ("bank_card", BANK_CARD_RE),
)

KNOWLEDGE_DOMAIN_TO_PLATFORM: dict[str, str] = {
    "douyin.com": "douyin",
    "iesdouyin.com": "douyin",
    "bilibili.com": "bilibili",
    "b23.tv": "bilibili",
    "xiaohongshu.com": "xiaohongshu",
    "xhslink.com": "xiaohongshu",
    "mp.weixin.qq.com": "wechat",
    "zhihu.com": "zhihu",
    "youtube.com": "youtube",
    "youtu.be": "youtube",
    "x.com": "x",
    "twitter.com": "x",
    "facebook.com": "facebook",
    "fb.watch": "facebook",
    "github.com": "github",
    "arxiv.org": "web",
    "substack.com": "web",
    "medium.com": "web",
    "juejin.cn": "web",
    "cnblogs.com": "web",
    "sspai.com": "web",
    "notion.site": "web",
}

_LOCAL_PATH_RE = re.compile(r"^(?:[A-Za-z]:\\|\\\\|/(?:Users|home|sdcard|etc|var|opt|mnt)/)")
_SHELL_CMD_RE = re.compile(r"^(?:git|npm|npx|pip|python|py|adb|cd|ls|dir|curl|wget|docker|kubectl|gradle|gradlew)\s+\S", re.I)
_EPHEMERAL_URL_RE = re.compile(r"(?i)/(?:login|signin|oauth|auth|authorize|sso|callback|checkout|pay|payment)\b")
_STATIC_EXT_RE = re.compile(r"(?i)\.(?:png|jpe?g|webp|gif|svg|ico|css|js|map|exe|msi|zip|7z|rar|apk)$")

_DATE_TIME_RE = re.compile(r"(?:今天|明天|后天|大后天|本周|下周|周[一二三四五六日天]|星期[一二三四五六日天]|\d{1,2}\s*[:点]\s*\d{0,2}|\d{1,2}月\d{1,2}[日号])")
_MEETING_CUE_RE = re.compile(r"(?:开会|组会|例会|截止|提交|汇报|答辩|面试|讲座|活动|地点|会议室|腾讯会议|飞书会议)")


def is_sensitive_clipboard_text(text: str) -> str | None:
    """Return a non-empty privacy category if text appears sensitive; never logs content."""
    raw = str(text or "").strip()
    if not raw:
        return None
    for reason, pat in _SENSITIVE_RULES:
        if pat.search(raw):
            return reason
    return None


def _clean_url(raw_url: str) -> str:
    return raw_url.rstrip(",.;:!?)]}>'\"。，；：！？】）")


def _extract_first_url(text: str) -> str:
    m = URL_RE.search(text or "")
    return _clean_url(m.group(0)) if m else ""


def _host_matches(host: str, domain: str) -> bool:
    h = (host or "").strip().lower()
    d = (domain or "").strip().lower().lstrip(".")
    return bool(h and d and (h == d or h.endswith("." + d)))


def _is_private_or_local_host(host: str) -> bool:
    h = (host or "").strip().lower()
    if not h or h == "localhost" or h.endswith((".local", ".internal", ".lan")):
        return True
    try:
        ip_obj = ipaddress.ip_address(h)
        return bool(ip_obj.is_private or ip_obj.is_loopback or ip_obj.is_link_local or ip_obj.is_reserved)
    except ValueError:
        return False


def _match_platform_for_domain(host: str, extra_knowledge_domains: list[str] | None = None) -> str:
    for dom, plat in KNOWLEDGE_DOMAIN_TO_PLATFORM.items():
        if _host_matches(host, dom):
            return plat
    for dom in extra_knowledge_domains or ():
        if _host_matches(host, dom):
            return "web"
    return ""


def _derive_title(text: str, decision: str, extracted_url: str) -> str:
    if decision == "blocked_sensitive":
        return "敏感信息（已本地拦截）"
    lines = [ln.strip() for ln in str(text or "").splitlines() if ln.strip()]
    first = lines[0] if lines else str(text or "").strip()
    first = re.sub(r"\s+", " ", first)
    if extracted_url and len(first) > 80:
        first = extracted_url
    if len(first) > 78:
        first = first[:75].rstrip() + "..."
    return first or "剪贴板条目"


def classify_clipboard_item(
    text: str,
    *,
    content_type: str = "text",
    source_app: str = "",
    ignored_domains: list[str] | None = None,
    extra_knowledge_domains: list[str] | None = None,
) -> dict:
    """Classify a clipboard string into knowledge link, schedule notice, note, ephemeral copy, or sensitive block."""
    raw = str(text or "").strip()
    is_sogou_sync = (source_app or "").strip().lower() == "sogoucloud.exe"
    if not raw:
        return {
            "decision": "ephemeral_copy",
            "triage_status": "ignored",
            "platform": "web",
            "url": "",
            "title": "空白剪贴板",
            "reason": "内容为空",
            "is_sogou_sync": is_sogou_sync,
        }

    sens = is_sensitive_clipboard_text(raw)
    if sens:
        return {
            "decision": "blocked_sensitive",
            "triage_status": None,
            "platform": "blocked",
            "url": "",
            "title": "敏感信息（已本地拦截）",
            "reason": f"隐私盾拦截（{sens}），绝不落库",
            "is_sogou_sync": is_sogou_sync,
        }

    ctype = (content_type or "text").strip().lower()
    url = _extract_first_url(raw)

    if ctype == "code":
        return {
            "decision": "ephemeral_copy",
            "triage_status": "ignored",
            "platform": "web",
            "url": url,
            "title": _derive_title(raw, "ephemeral_copy", url),
            "reason": "代码片段复制，判定为日常跨端剪贴",
            "is_sogou_sync": is_sogou_sync,
        }

    if _LOCAL_PATH_RE.match(raw) or _SHELL_CMD_RE.match(raw):
        return {
            "decision": "ephemeral_copy",
            "triage_status": "ignored",
            "platform": "web",
            "url": "",
            "title": _derive_title(raw, "ephemeral_copy", ""),
            "reason": "本地路径或终端命令，自动归为日常跨端复制",
            "is_sogou_sync": is_sogou_sync,
        }

    if url:
        parts = urlsplit(url)
        host = (parts.hostname or "").lower()
        if _is_private_or_local_host(host):
            return {
                "decision": "ephemeral_copy",
                "triage_status": "ignored",
                "platform": "web",
                "url": url,
                "title": _derive_title(raw, "ephemeral_copy", url),
                "reason": "本机/局域网地址，判定为临时调试复制",
                "is_sogou_sync": is_sogou_sync,
            }
        if any(_host_matches(host, d) for d in (ignored_domains or ())):
            return {
                "decision": "ephemeral_copy",
                "triage_status": "ignored",
                "platform": "web",
                "url": url,
                "title": _derive_title(raw, "ephemeral_copy", url),
                "reason": "命中用户忽略域名规则",
                "is_sogou_sync": is_sogou_sync,
            }
        plat = _match_platform_for_domain(host, extra_knowledge_domains=extra_knowledge_domains)
        if plat:
            return {
                "decision": "knowledge_link",
                "triage_status": "pending",
                "platform": plat,
                "url": url,
                "title": _derive_title(raw, "knowledge_link", url),
                "reason": f"识别到知识平台链接（{plat}）",
                "is_sogou_sync": is_sogou_sync,
            }
        if _EPHEMERAL_URL_RE.search(parts.path or "") or _STATIC_EXT_RE.search(parts.path or ""):
            return {
                "decision": "ephemeral_copy",
                "triage_status": "ignored",
                "platform": "web",
                "url": url,
                "title": _derive_title(raw, "ephemeral_copy", url),
                "reason": "登录鉴权或静态资源链接，归为临时复制",
                "is_sogou_sync": is_sogou_sync,
            }
        if (parts.path or "").strip("/") or parts.query:
            return {
                "decision": "knowledge_link",
                "triage_status": "pending",
                "platform": "web",
                "url": url,
                "title": _derive_title(raw, "knowledge_link", url),
                "reason": "公网文章/资料链接，进入待分拣",
                "is_sogou_sync": is_sogou_sync,
            }
        return {
            "decision": "ephemeral_copy",
            "triage_status": "ignored",
            "platform": "web",
            "url": url,
            "title": _derive_title(raw, "ephemeral_copy", url),
            "reason": "站点首页短链，未见文章正文路径",
            "is_sogou_sync": is_sogou_sync,
        }

    # Share-text patterns without standard URL
    if "复制打开抖音" in raw or "打开抖音" in raw:
        return {
            "decision": "knowledge_link",
            "triage_status": "pending",
            "platform": "douyin",
            "url": "",
            "title": _derive_title(raw, "knowledge_link", ""),
            "reason": "识别到抖音分享口令",
            "is_sogou_sync": is_sogou_sync,
        }
    if "复制此条消息" in raw and ("小红书" in raw or "xhs" in raw.lower()):
        return {
            "decision": "knowledge_link",
            "triage_status": "pending",
            "platform": "xiaohongshu",
            "url": "",
            "title": _derive_title(raw, "knowledge_link", ""),
            "reason": "识别到小红书分享口令",
            "is_sogou_sync": is_sogou_sync,
        }
    if BV_RE.search(raw):
        bv = BV_RE.search(raw).group(0)
        return {
            "decision": "knowledge_link",
            "triage_status": "pending",
            "platform": "bilibili",
            "url": f"https://www.bilibili.com/video/{bv}",
            "title": _derive_title(raw, "knowledge_link", ""),
            "reason": f"识别到 B 站 BV 号（{bv}）",
            "is_sogou_sync": is_sogou_sync,
        }

    # Schedule / group notice pattern
    if _DATE_TIME_RE.search(raw) and _MEETING_CUE_RE.search(raw):
        return {
            "decision": "schedule_notice",
            "triage_status": "pending",
            "platform": "wechat",
            "url": "",
            "title": _derive_title(raw, "schedule_notice", ""),
            "reason": "识别到群日程/截止通知",
            "is_sogou_sync": is_sogou_sync,
        }

    # Long structured prose note vs JSON/stacktrace noise
    looks_like_json = (raw.startswith("{") and raw.endswith("}")) or (raw.startswith("[") and raw.endswith("]"))
    looks_like_trace = "Traceback (most recent call last)" in raw or "\n  File \"" in raw
    sep_count = sum(raw.count(ch) for ch in ("。", "！", "？", "\n", ". ", "; "))
    if len(raw) >= 120 and not looks_like_json and not looks_like_trace and sep_count >= 2:
        return {
            "decision": "knowledge_note",
            "triage_status": "pending",
            "platform": "web",
            "url": "",
            "title": _derive_title(raw, "knowledge_note", ""),
            "reason": "长段笔记正文，进入待分拣",
            "is_sogou_sync": is_sogou_sync,
        }

    return {
        "decision": "ephemeral_copy",
        "triage_status": "ignored",
        "platform": "web",
        "url": "",
        "title": _derive_title(raw, "ephemeral_copy", ""),
        "reason": "普通短文本/日常跨设备复制，自动忽略降噪",
        "is_sogou_sync": is_sogou_sync,
    }


def default_tiez_db_path() -> Path:
    appdata = os.environ.get("APPDATA") or str(Path.home() / "AppData" / "Roaming")
    return Path(appdata) / "com.tiez.app" / "clipboard.db"


class TieZClipboardAdapter:
    """Read-only SQLite reader for TieZ (`com.tiez.app/clipboard.db`) including Sogou synced entries."""

    def __init__(self, db_path: Path | str | None = None):
        self.db_path = Path(db_path) if db_path else default_tiez_db_path()

    def exists(self) -> bool:
        return self.db_path.is_file()

    def _connect_ro(self) -> sqlite3.Connection:
        uri = self.db_path.resolve().as_uri() + "?mode=ro"
        return sqlite3.connect(uri, uri=True, timeout=2.0)

    def get_stats(self) -> dict:
        if not self.exists():
            return {"exists": False, "path": str(self.db_path), "total_count": 0, "sogou_count": 0, "latest_ts_ms": 0}
        con = self._connect_ro()
        try:
            total, latest = con.execute(
                "SELECT COUNT(*), COALESCE(MAX(timestamp), 0) FROM clipboard_history"
            ).fetchone()
            sogou_cnt = con.execute(
                "SELECT COUNT(*) FROM clipboard_history WHERE LOWER(source_app) = 'sogoucloud.exe'"
            ).fetchone()[0]
            return {
                "exists": True,
                "path": str(self.db_path),
                "total_count": int(total or 0),
                "sogou_count": int(sogou_cnt or 0),
                "latest_ts_ms": int(latest or 0),
            }
        except sqlite3.Error as exc:
            return {"exists": True, "path": str(self.db_path), "error": str(exc), "total_count": 0, "sogou_count": 0, "latest_ts_ms": 0}
        finally:
            con.close()

    def read_recent(self, *, since_ms: int = 0, limit: int = 80, sogou_only: bool = False) -> list[dict]:
        if not self.exists():
            return []
        con = self._connect_ro()
        try:
            where = ["timestamp > ?", "content_type IN ('url', 'text', 'rich_text', 'code')"]
            params: list = [int(since_ms)]
            if sogou_only:
                where.append("LOWER(source_app) = 'sogoucloud.exe'")
            sql = (
                "SELECT id, content_type, content, source_app, timestamp "
                f"FROM clipboard_history WHERE {' AND '.join(where)} "
                "ORDER BY timestamp ASC LIMIT ?"
            )
            params.append(max(1, int(limit)))
            rows = []
            for row_id, ctype, content, src_app, ts_ms in con.execute(sql, params):
                rows.append(
                    {
                        "adapter": "tiez",
                        "row_id": row_id,
                        "content_type": str(ctype or "text"),
                        "content": str(content or ""),
                        "source_app": str(src_app or ""),
                        "timestamp_ms": int(ts_ms or 0),
                    }
                )
            return rows
        finally:
            con.close()


def probe_sogou_clipboard() -> dict:
    """Inspect local Sogou Input Method clipboard storage safely without attempting decryption."""
    locallow = Path.home() / "AppData" / "LocalLow" / "SogouPY.users"
    if not locallow.is_dir():
        return {"present": False, "mode": "missing", "paths": []}
    found: list[str] = []
    encrypted = False
    for db_file in sorted(locallow.glob("*/Clipboard/clipboard.db")):
        found.append(str(db_file))
        try:
            hdr = db_file.read_bytes()[:16]
            if hdr and not hdr.startswith(b"SQLite format 3"):
                encrypted = True
        except OSError:
            pass
    if not found:
        return {"present": False, "mode": "missing", "paths": []}
    return {
        "present": True,
        "mode": "encrypted_via_tiez_or_system" if encrypted else "plain_sqlite",
        "paths": found,
        "note": "搜狗本地库为私有加密格式，通过 SogouCloud.exe 写入的系统/TieZ 剪贴板零侵入直接读取。",
    }


class WindowsSystemClipboardAdapter:
    """Optional zero-dependency Win32 CF_UNICODETEXT + clipboard owner process detector."""

    def current_sequence(self) -> int:
        if sys.platform != "win32":
            return 0
        try:
            import ctypes

            user32 = ctypes.WinDLL("user32", use_last_error=True)
            return int(user32.GetClipboardSequenceNumber() or 0)
        except Exception:
            return 0

    def read_current(self) -> dict | None:
        if sys.platform != "win32":
            return None
        try:
            import ctypes
            from ctypes import wintypes

            user32 = ctypes.WinDLL("user32", use_last_error=True)
            kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

            CF_UNICODETEXT = 13
            if not user32.IsClipboardFormatAvailable(CF_UNICODETEXT):
                return None

            owner_hwnd = user32.GetClipboardOwner()
            source_app = self._resolve_owner_process(owner_hwnd, user32, kernel32)
            seq = int(user32.GetClipboardSequenceNumber())

            if not user32.OpenClipboard(None):
                return None
            try:
                user32.GetClipboardData.restype = wintypes.HANDLE
                handle = user32.GetClipboardData(CF_UNICODETEXT)
                if not handle:
                    return None
                kernel32.GlobalLock.argtypes = [wintypes.HANDLE]
                kernel32.GlobalLock.restype = ctypes.c_void_p
                kernel32.GlobalUnlock.argtypes = [wintypes.HANDLE]
                ptr = kernel32.GlobalLock(handle)
                if not ptr:
                    return None
                try:
                    text = ctypes.wstring_at(ptr)
                finally:
                    kernel32.GlobalUnlock(handle)
            finally:
                user32.CloseClipboard()

            if not text or not str(text).strip():
                return None
            return {
                "adapter": "windows_clipboard",
                "seq": seq,
                "content_type": "text",
                "content": str(text),
                "source_app": source_app,
                "timestamp_ms": int(time.time() * 1000),
            }
        except Exception:
            return None

    @staticmethod
    def _resolve_owner_process(hwnd, user32, kernel32) -> str:
        if not hwnd:
            return ""
        try:
            import ctypes
            from ctypes import wintypes

            pid = wintypes.DWORD(0)
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            if not pid.value:
                return ""
            PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
            hproc = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid.value)
            if not hproc:
                return ""
            try:
                buf_len = wintypes.DWORD(512)
                buf = ctypes.create_unicode_buffer(512)
                if kernel32.QueryFullProcessImageNameW(hproc, 0, buf, ctypes.byref(buf_len)):
                    return Path(buf.value).name
            finally:
                kernel32.CloseHandle(hproc)
        except Exception:
            pass
        return ""


def _clip_item_key(content: str) -> str:
    norm = re.sub(r"\s+", " ", str(content or "").strip())
    return "clip_" + hashlib.sha256(norm.encode("utf-8")).hexdigest()[:16]


def sync_clipboard_to_triage(
    triage_store: TriageStore,
    settings: dict | None = None,
    *,
    limit: int = 80,
    dry_run: bool = False,
    sogou_only: bool | None = None,
    lookback_hours: int | None = None,
    include_windows: bool | None = None,
    since_ms_override: int | None = None,
    tiez_adapter: TieZClipboardAdapter | None = None,
    win_adapter: WindowsSystemClipboardAdapter | None = None,
    on_knowledge_link: Callable[[str, str], None] | None = None,
) -> dict:
    """Read TieZ / Sogou / Windows clipboard entries, filter secrets, classify intent, and stage into Triage."""
    cfg = settings or {}
    cm = cfg.get("cloud_mobile") if isinstance(cfg.get("cloud_mobile"), dict) else {}
    clip_cfg = cm.get("clipboard_sync") if isinstance(cm.get("clipboard_sync"), dict) else {}

    read_tiez = bool(clip_cfg.get("read_tiez", True))
    use_win = bool(clip_cfg.get("read_windows_clipboard", True)) if include_windows is None else bool(include_windows)
    only_sogou = bool(clip_cfg.get("sogou_only", False)) if sogou_only is None else bool(sogou_only)
    record_ignored = bool(clip_cfg.get("record_ephemeral_as_ignored", True))
    ignored_domains = list(clip_cfg.get("ignored_domains") or [])

    if since_ms_override is not None:
        since_ms = int(since_ms_override)
    elif lookback_hours is not None and int(lookback_hours) > 0:
        since_ms = int((time.time() - int(lookback_hours) * 3600) * 1000)
    else:
        since_ms = int(cfg.get("clipboard_last_tiez_ts_ms") or 0)

    raw_items: list[dict] = []
    windows_seq: int | None = None
    if read_tiez:
        tz = tiez_adapter or TieZClipboardAdapter(clip_cfg.get("tiez_db_path") or None)
        raw_items.extend(tz.read_recent(since_ms=since_ms, limit=limit, sogou_only=only_sogou))

    if use_win:
        wa = win_adapter or WindowsSystemClipboardAdapter()
        cur = wa.read_current()
        if cur:
            if cur.get("seq") is not None:
                try:
                    windows_seq = int(cur["seq"])
                except (TypeError, ValueError):
                    windows_seq = None
            is_sg = cur.get("source_app", "").lower() == "sogoucloud.exe"
            if not only_sogou or is_sg:
                raw_items.append(cur)

    stats = {
        "scanned": 0,
        "sogou_synced": 0,
        "knowledge_links": 0,
        "schedule_notices": 0,
        "knowledge_notes": 0,
        "ephemeral_ignored": 0,
        "blocked_sensitive": 0,
        "inserted_pending": 0,
        "inserted_ignored": 0,
        "skipped_duplicate": 0,
        "latest_ts_ms": since_ms,
        "windows_seq": windows_seq,
        "dry_run": bool(dry_run),
    }

    existing_keys: set[str] = set()
    candidates: list[tuple[str, str, dict, dict]] = []
    seen_batch_keys: set[str] = set()

    for raw in raw_items:
        stats["scanned"] += 1
        ts_ms = int(raw.get("timestamp_ms") or 0)
        if raw.get("adapter") == "tiez" and ts_ms > stats["latest_ts_ms"]:
            stats["latest_ts_ms"] = ts_ms

        cls = classify_clipboard_item(
            raw.get("content", ""),
            content_type=raw.get("content_type", "text"),
            source_app=raw.get("source_app", ""),
            ignored_domains=ignored_domains,
        )
        if cls["is_sogou_sync"]:
            stats["sogou_synced"] += 1

        dec = cls["decision"]
        if dec == "blocked_sensitive":
            stats["blocked_sensitive"] += 1
            continue
        if dec == "knowledge_link":
            stats["knowledge_links"] += 1
        elif dec == "schedule_notice":
            stats["schedule_notices"] += 1
        elif dec == "knowledge_note":
            stats["knowledge_notes"] += 1
        else:
            stats["ephemeral_ignored"] += 1

        if dec == "ephemeral_copy" and not record_ignored:
            continue

        key = _clip_item_key(raw.get("content", ""))
        if key in seen_batch_keys:
            stats["skipped_duplicate"] += 1
            continue
        seen_batch_keys.add(key)

        if cls["is_sogou_sync"]:
            cid = "clipboard:sogou"
        elif raw.get("adapter") == "windows_clipboard":
            cid = "clipboard:system"
        else:
            cid = "clipboard:tiez"
        candidates.append((cid, key, raw, cls))

    if candidates and not dry_run:
        keys = [c[1] for c in candidates]
        for i in range(0, len(keys), 200):
            chunk = keys[i : i + 200]
            placeholders = ",".join("?" for _ in chunk)
            for r in triage_store.conn.execute(f"SELECT item_key FROM triage_items WHERE item_key IN ({placeholders})", chunk):
                existing_keys.add(r[0])

        container_meta = {
            "clipboard:sogou": ("wechat", "clipboard", "搜狗跨设备云剪贴板", "来自手机 / 平板 / 其他电脑 SogouCloud.exe"),
            "clipboard:tiez": ("web", "clipboard", "TieZ 本机剪贴板流水", "自动剔除密码验证码与日常短拷贝"),
            "clipboard:system": ("web", "clipboard", "Windows 系统默认剪贴板", "无 TieZ 环境下原生剪贴板兜底"),
        }
        grouped: dict[str, list[tuple[dict, dict, str]]] = {}
        for cid, key, raw, cls in candidates:
            if key in existing_keys:
                stats["skipped_duplicate"] += 1
                continue
            grouped.setdefault(cid, []).append((raw, cls, key))

        for cid, entries in grouped.items():
            cplat, ckind, ctitle, csub = container_meta[cid]
            triage_store.upsert_container(cid, cplat, ckind, ctitle, csub, item_count=len(entries))
            payloads = []
            ignore_keys = []
            for raw, cls, key in entries:
                content_str = str(raw.get("content") or "").strip()
                preview = content_str[:400]
                src_url = cls["url"] or (content_str if cls["decision"] == "knowledge_link" else "")
                payloads.append(
                    {
                        "item_key": key,
                        "title": cls["title"],
                        "author": raw.get("source_app") or raw.get("adapter") or "clipboard",
                        "preview_text": f"[{cls['reason']}] {preview}",
                        "source_url": src_url,
                        "media_type": "article" if cls["decision"] in ("knowledge_note", "schedule_notice") else "link",
                        "raw_meta": {
                            "adapter": raw.get("adapter"),
                            "source_app": raw.get("source_app", ""),
                            "decision": cls["decision"],
                            "platform_inferred": cls["platform"],
                            "reason": cls["reason"],
                            "payload_text": content_str,
                            "timestamp_ms": raw.get("timestamp_ms", 0),
                        },
                    }
                )
                if cls["triage_status"] == "ignored":
                    ignore_keys.append(key)
                    stats["inserted_ignored"] += 1
                else:
                    stats["inserted_pending"] += 1

            triage_store.upsert_items(cid, payloads)
            if ignore_keys:
                triage_store.mark_items_status(ignore_keys, "ignored")
            if on_knowledge_link is not None:
                for raw, cls, _key in entries:
                    if cls["decision"] == "knowledge_link":
                        on_knowledge_link(str(raw.get("content") or ""), cid)

    return stats
