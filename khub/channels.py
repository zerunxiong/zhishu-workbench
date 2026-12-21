# -*- coding: utf-8 -*-
"""主动收藏夹同步与渠道健康管家：
涵盖抖音（收藏/喜欢/私信）、B站（稍后再看/收藏夹）、公众号 RSS（wewe-rss 或任意 RSS）、YouTube WatchLater、本地收件箱目录。
"""
import hashlib
import json
import re
import shutil
import threading
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path

from . import adapters, config, pipeline
from .adapters import bilibili as bili_ad
from .adapters import douyin as dy_ad
from .store import Store
from .vendor import bili as vbili
from .vendor import douyin as vdy

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36")

CHANNEL_META = [
    {"key": "douyin_collection", "title": "抖音 · 收藏夹", "group": "douyin", "setting_key": "douyin_collection",
     "desc": "手机刷抖音点星标收藏，后台静默读取并脱水"},
    {"key": "douyin_like", "title": "抖音 · 喜欢", "group": "douyin", "setting_key": "douyin_like",
     "desc": "同步点赞过的抖音视频与图文"},
    {"key": "douyin_watch_later", "title": "抖音 · 稍后再看", "group": "douyin", "setting_key": "douyin_watch_later",
     "desc": "同步抖音稍后再看 / 观看历史列表"},
    {"key": "douyin_dm", "title": "抖音 · 分享给自己（私信）", "group": "douyin", "setting_key": "douyin_dm",
     "desc": "在抖音内转发给自己的置顶会话即自动收录"},
    {"key": "bilibili_toview", "title": "B站 · 稍后再看", "group": "bilibili", "setting_key": "bilibili_toview",
     "desc": "B站点击稍后再看，优先秒提 CC 字幕脱水"},
    {"key": "bilibili_favorites", "title": "B站 · 收藏夹全集", "group": "bilibili", "setting_key": "bilibili_favorites",
     "desc": "自动遍历默认收藏夹与自建学习收藏夹"},
    {"key": "rss", "title": "公众号订阅 · RSS 源", "group": "rss", "setting_key": "rss_enabled",
     "desc": "衔接本地 wewe-rss（:4000）或任意博客/播客 RSS"},
    {"key": "youtube_watchlater", "title": "YouTube · Watch Later", "group": "youtube", "setting_key": "youtube_watchlater",
     "desc": "通过 cookies.txt + 自动系统代理同步稍后观看"},
    {"key": "folder_watch", "title": "本地投递箱 · data/inbox", "group": "local", "setting_key": "folder_watch",
     "desc": "放入视频、音频、截图或含链接的 txt 即自动消化"},
]


_DM_CACHE_LOCK = threading.Lock()
_DM_CONVERSATION_CACHE = {"items": [], "loaded_at": 0.0}

_SYNC_PROG_LOCK = threading.Lock()
_CONTINUOUS_STOP_EVENT = threading.Event()
_SYNC_PROGRESS: dict = {
    "active": False,
    "lane": "",
    "platform": "",
    "phase": "",
    "current": 0,
    "total": 0,
    "new_ok": 0,
    "skipped": 0,
    "failed": 0,
    "pulled_total": 0,
    "candidates_total": 0,
    "batch_round": 0,
    "item_title": "",
    "last_summary": "",
    "updated_at": 0.0,
}


def request_stop_continuous_sync() -> None:
    _CONTINUOUS_STOP_EVENT.set()


def clear_stop_continuous_sync() -> None:
    _CONTINUOUS_STOP_EVENT.clear()


def is_continuous_sync_stopped() -> bool:
    return _CONTINUOUS_STOP_EVENT.is_set()


def update_sync_progress(**kw) -> None:
    with _SYNC_PROG_LOCK:
        _SYNC_PROGRESS.update(kw)
        _SYNC_PROGRESS["updated_at"] = time.time()


def clear_sync_progress(summary: str = "") -> None:
    with _SYNC_PROG_LOCK:
        if summary:
            _SYNC_PROGRESS["last_summary"] = summary
        _SYNC_PROGRESS["active"] = False
        _SYNC_PROGRESS["phase"] = ""
        _SYNC_PROGRESS["item_title"] = ""
        _SYNC_PROGRESS["updated_at"] = time.time()


def get_sync_progress() -> dict:
    with _SYNC_PROG_LOCK:
        return dict(_SYNC_PROGRESS)
_DM_RULES = {"auto", "manual", "ignore"}
_DM_RULE_LABELS = {"auto": "长期自动拉取", "manual": "仅手动", "ignore": "永久忽略"}


def _douyin_dm_settings(settings: dict | None = None) -> tuple[dict, dict, list[str]]:
    s = settings if settings is not None else config.load_settings()
    douyin = ((s.get("platform_rules") or {}).get("douyin") or {})
    rules = {
        str(title).strip(): str(rule)
        for title, rule in (douyin.get("dm_rules") or {}).items()
        if str(title).strip() and str(rule) in _DM_RULES
    }
    whitelist = [str(x).strip() for x in (douyin.get("dm_whitelist") or []) if str(x).strip()]
    return s, rules, whitelist


def get_douyin_dm_conversations(*, refresh: bool = False, settings: dict | None = None, log=print) -> dict:
    """读取/刷新私信会话缓存；浏览器失败时仍返回用户已经配置的联系人。"""
    s, rules, whitelist = _douyin_dm_settings(settings)
    configured_title = str((s.get("channels") or {}).get("douyin_dm_title") or "").strip()
    cached = False
    degraded = False
    error = ""
    with _DM_CACHE_LOCK:
        has_cache = bool(_DM_CONVERSATION_CACHE["loaded_at"])
        conversations = [dict(x) for x in _DM_CONVERSATION_CACHE["items"]]
    if refresh or not has_cache:
        try:
            from .adapters import social_login

            conversations = list(social_login.list_douyin_dm_conversations(headless=True, log=log) or [])
            with _DM_CACHE_LOCK:
                _DM_CONVERSATION_CACHE.update(items=[dict(x) for x in conversations], loaded_at=time.time())
        except Exception as exc:
            degraded = True
            error = f"{type(exc).__name__}: {exc}"[:240]
            log(f"[khub] 私信会话读取降级：{error}")
    else:
        cached = True

    by_title = {}
    for idx, item in enumerate(conversations):
        if not isinstance(item, dict):
            continue
        title = str(item.get("title") or item.get("name") or "").strip()
        if not title:
            continue
        by_title[title] = {**item, "title": title, "index": item.get("index", item.get("i", idx))}
    for title in [*rules, *whitelist, configured_title]:
        if title and title not in by_title:
            by_title[title] = {"title": title, "index": None, "configured_only": True}

    items = []
    for title, item in by_title.items():
        rule = rules.get(title) or ("auto" if title in whitelist else "manual")
        items.append({
            **item,
            "rule": rule,
            "rule_label": _DM_RULE_LABELS[rule],
            "auto": rule == "auto",
        })
    return {
        "ok": True,
        "items": items,
        "conversations": items,
        "rules": rules,
        "cached": cached,
        "degraded": degraded,
        "error": error,
    }


def save_douyin_dm_rules(raw_rules: dict) -> dict:
    """保存三态规则，并同步旧版自动白名单；微信会话规则键为 V2.2 预留。"""
    if not isinstance(raw_rules, dict):
        raise ValueError("rules 必须是 {会话标题: auto|manual|ignore} 对象")
    clean = {}
    for raw_title, raw_rule in raw_rules.items():
        title = str(raw_title).strip()
        rule = str(raw_rule).strip().lower()
        if not title:
            raise ValueError("会话标题不能为空")
        if rule not in _DM_RULES:
            raise ValueError(f"无效私信规则：{rule}")
        clean[title[:200]] = rule
    whitelist = [title for title, rule in clean.items() if rule == "auto"]
    saved = config.save_settings({
        "platform_rules": {"douyin": {"dm_rules": clean, "dm_whitelist": whitelist}},
    })
    douyin = saved["platform_rules"]["douyin"]
    return {
        "ok": True,
        "rules": douyin["dm_rules"],
        "dm_whitelist": douyin["dm_whitelist"],
        "wechat_session_rules": ((saved.get("platform_rules") or {}).get("wechat") or {}).get("wechat_session_rules", {}),
    }


def _has_browser_session(root: Path) -> bool:
    """只检查已知固定路径的持久化 Cookie 文件（禁止 rglob 递归扫缓存导致界面卡顿），绝不启动浏览器。"""
    try:
        if not root.is_dir():
            return False
        for rel in (
            "msedge/Default/Network/Cookies",
            "chrome/Default/Network/Cookies",
            "chromium/Default/Network/Cookies",
            "Default/Network/Cookies",
            "Default/Cookies",
        ):
            p = root / rel
            if p.is_file() and p.stat().st_size > 0:
                return True
    except (OSError, RuntimeError):
        return False
    return False


def build_platform_statuses(settings: dict, health: dict) -> dict:
    """六平台统一的 connected / expired / disconnected 实时非阻塞状态（杜绝空 Cookies 误判已登录）。"""
    s = settings or {}
    h = health or {}
    definitions = {
        "douyin": {
            "roots": [config.DATA_DIR / "browser", config.DATA_DIR / "browser_douyin"],
            "health": ["douyin_collection", "douyin_like", "douyin_dm"],
            "primary_health": ["douyin_collection", "douyin_like"],
            "cookie": "",
        },
        "bilibili": {
            "roots": [config.BILI_BROWSER_DIR],
            "health": ["bilibili_toview", "bilibili_favorites"],
            "primary_health": ["bilibili_toview", "bilibili_favorites"],
            "cookie": s.get("bilibili_cookie") or "",
        },
        "xiaohongshu": {
            "roots": [config.SOCIAL_BROWSER_DIR],
            "health": ["xhs_favorites", "xiaohongshu"],
            "primary_health": ["xhs_favorites", "xiaohongshu"],
            "cookie": s.get("xiaohongshu_cookie") or "",
        },
        "zhihu": {
            "roots": [config.ZHIHU_BROWSER_DIR],
            "health": ["zhihu_favorites", "zhihu"],
            "primary_health": ["zhihu_favorites", "zhihu"],
            "cookie": s.get("zhihu_cookie") or "",
        },
        "x": {"roots": [config.X_BROWSER_DIR], "health": ["x", "x_bookmarks"], "primary_health": ["x", "x_bookmarks"], "cookie": ""},
        "facebook": {"roots": [config.FB_BROWSER_DIR], "health": ["facebook", "fb_saved"], "primary_health": ["facebook", "fb_saved"], "cookie": ""},
    }
    output = {}
    for platform, spec in definitions.items():
        states = [str((h.get(key) or {}).get("state") or "") for key in spec["health"]]
        primary_states = [str((h.get(key) or {}).get("state") or "") for key in spec["primary_health"]]
        has_ok = any(st_val == "ok" for st_val in primary_states) or any(st_val == "ok" for st_val in states)
        # 只有核心通道全部过期/报错（且无健康 ok 通道）时才标为 expired，避免单条子通道误伤整平台
        expired = (not has_ok) and any(st_val in ("login_required", "expired", "disconnected") for st_val in states)
        has_cookie_str = bool(str(spec["cookie"]).strip())
        # 严格规则：必须有明确的已验证健康态 ok 或显式 Cookie 才算 connected；绝不把未登录的空浏览器目录判成已登录！
        logged_in = (not expired) and (has_ok or has_cookie_str)
        state = "expired" if expired else ("connected" if logged_in else "disconnected")
        output[platform] = {
            "logged_in": state == "connected",
            "state": state,
            "needs_login": state != "connected",
            "label": "已连接" if state == "connected" else ("登录已过期，请扫码" if state == "expired" else "待扫码连接"),
        }
    return output


def _bili_api_get(url: str, cookie: str) -> dict:
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    req = urllib.request.Request(url, headers={
        "User-Agent": UA, "Referer": "https://www.bilibili.com/", "Cookie": cookie,
    })
    with opener.open(req, timeout=20) as r:
        return json.loads(r.read().decode("utf-8"))


# ---- 用户自选收录范围、游标续传与风控熔断
def timestamp_to_epoch(value) -> float | None:
    """兼容 Unix 秒/毫秒、ISO 日期时间与 YYYY-MM-DD，失败时返回 None。"""
    if value in (None, ""):
        return None
    if isinstance(value, (int, float)) or (isinstance(value, str) and value.strip().isdigit()):
        try:
            stamp = float(value)
            return stamp / 1000 if stamp > 10_000_000_000 else stamp
        except (ValueError, OverflowError):
            return None
    text = str(value).strip()
    try:
        dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
        return dt.timestamp()
    except (ValueError, OverflowError, OSError):
        return None


def epoch_to_iso(value) -> str:
    stamp = timestamp_to_epoch(value)
    if stamp is None:
        return str(value or "")
    return datetime.fromtimestamp(stamp).astimezone().isoformat(timespec="seconds")


def resolve_collection_policy(settings: dict | None = None, channel: str = "") -> dict:
    """读取全局 collection_policy，并允许 by_channel 按来源覆盖。"""
    s = settings if settings is not None else config.load_settings()
    channels_cfg = s.get("channels") or {}
    base = s.get("collection_policy") or channels_cfg.get("collection_policy") or {}
    policy = dict(base)
    override = (base.get("by_channel") or {}).get(channel) or {}
    policy.update(override)
    policy["_latest_n_explicit"] = bool("latest_n" in policy or "limit" in policy)
    mode = str(policy.get("mode") or "latest_n")
    policy["mode"] = mode if mode in ("latest_n", "recent_days", "full_history") else "latest_n"
    try:
        policy["latest_n"] = max(1, int(policy.get("latest_n") or policy.get("limit") or 20))
    except (TypeError, ValueError):
        policy["latest_n"] = 20
    try:
        policy["recent_days"] = max(1, int(policy.get("recent_days") or 7))
    except (TypeError, ValueError):
        policy["recent_days"] = 7
    return policy


def collection_cutoff_ts(policy: dict, *, now_ts: float | None = None) -> float | None:
    if (policy or {}).get("mode") != "recent_days":
        return None
    now = time.time() if now_ts is None else float(now_ts)
    days = max(1, int(policy.get("recent_days") or 7))
    return now - days * 86400


def _item_timestamp(item: dict):
    for key in ("published_at", "create_time", "created_at", "pubdate", "ctime", "fav_time", "collected_at"):
        if item.get(key) not in (None, ""):
            return item.get(key)
    return None


def filter_collection_items(items: list[dict], *, policy: dict, now_ts: float | None = None) -> tuple[list[dict], bool]:
    """返回 (范围内条目, 是否遇到历史边界应停止翻页)。"""
    selected = []
    cutoff = collection_cutoff_ts(policy, now_ts=now_ts)
    for item in items or []:
        stamp = timestamp_to_epoch(_item_timestamp(item))
        if cutoff is not None and stamp is not None and stamp < cutoff:
            return selected, True
        selected.append(item)
    return selected, False


def apply_collection_policy(items: list[dict], *, policy: dict, now_ts: float | None = None) -> list[dict]:
    return filter_collection_items(items, policy=policy, now_ts=now_ts)[0]


def apply_deep_read_budget(items: list[dict], *, policy: dict) -> list[dict]:
    """全量回溯可以广泛索引，但每日深读默认最多 10 条；其它模式保持原语义。"""
    if (policy or {}).get("mode") != "full_history":
        return list(items)
    try:
        budget = max(0, int(policy.get("daily_max_items", 10)))
    except (TypeError, ValueError):
        budget = 10
    return list(items)[:budget]


def _get_checkpoint(store, channel: str):
    if store is None or not hasattr(store, "get_checkpoint"):
        return None
    value = store.get_checkpoint(channel)
    return value.get("cursor") if isinstance(value, dict) else value


def _save_checkpoint(store, channel: str, cursor) -> None:
    if store is not None and hasattr(store, "save_checkpoint"):
        store.save_checkpoint(channel, cursor)


def _risk_event(exc=None, payload=None, platform: str = "") -> dict | None:
    if isinstance(exc, getattr(vdy, "DouyinUnavailableError", ())):
        return None
    status = getattr(exc, "status", None) or getattr(exc, "code", None)
    text = str(exc or "")
    if isinstance(exc, getattr(vdy, "DouyinCaptchaError", ())):
        return {"kind": "captcha_or_risk", "status": status, "platform": platform, "message": text[:240]}
    if isinstance(payload, dict):
        code = payload.get("status_code", payload.get("code"))
        if code in (403, 429, -412, -352, -401, 100053, 100026, 12002):
            status = code
        text += " " + str(payload.get("status_msg") or payload.get("message") or "")
    if status in (403, 429):
        return {"kind": "http_risk", "status": int(status), "platform": platform, "message": text[:240]}
    if status in (-412, -352, -401, 100053, 100026, 12002) or re.search(r"验证码|人机验证|安全验证|风控|captcha|verify|403|429", text, re.I):
        return {"kind": "captcha_or_risk", "status": status, "platform": platform, "message": text[:240]}
    return None


def _guard_allows(risk_guard, channel: str) -> bool:
    if risk_guard is None:
        return True
    if hasattr(risk_guard, "should_stop") and risk_guard.should_stop():
        return False
    for name in ("can_request", "allow_request", "allow"):
        if hasattr(risk_guard, name):
            return bool(getattr(risk_guard, name)(channel))
    if hasattr(risk_guard, "before_request"):
        result = risk_guard.before_request(channel)
        return result is not False
    return True


def _guard_report(risk_guard, event: dict) -> None:
    if risk_guard is None:
        return
    for name in ("report_risk", "on_risk", "record_risk", "report", "trip"):
        if hasattr(risk_guard, name):
            getattr(risk_guard, name)(event)
            return


def paginate_collection(fetch_page, *, policy: dict | None = None, store=None,
                        channel: str = "", risk_guard=None, now_ts: float | None = None,
                        on_item=None, max_pages: int = 1000) -> dict:
    """通用安全索引器：latest_n / recent_days / full_history 三模式。

    fetch_page(cursor) 返回 {items, next_cursor, has_more}；full_history 在每页成功后
    保存下一游标。风控时保留最后成功断点，不发起任何额外请求。
    """
    policy = resolve_collection_policy({"collection_policy": policy or {}}, channel)
    if risk_guard is None and store is not None:
        risk_guard = getattr(store, "risk_guard", None)
        if risk_guard is None and hasattr(store, "get_risk_guard"):
            risk_guard = store.get_risk_guard()
    mode = policy["mode"]
    cursor = _get_checkpoint(store, channel) if mode == "full_history" else None
    items, pages = [], 0
    state, risk = "complete", None
    latest_budget = policy["latest_n"] if mode == "latest_n" else max(0, int(policy.get("daily_max_items") or 0))

    while pages < max(1, int(max_pages)):
        if latest_budget and len(items) >= latest_budget:
            state = "budget_exhausted"
            break
        if not _guard_allows(risk_guard, channel):
            state = "risk_stopped"
            risk = {"kind": "risk_guard", "platform": channel, "message": "RiskGuard 已熔断"}
            break
        previous_cursor = cursor
        try:
            page = fetch_page(cursor)
        except Exception as exc:
            risk = _risk_event(exc, platform=channel)
            if not risk:
                raise
            _guard_report(risk_guard, risk)
            state = "risk_stopped"
            break
        risk = _risk_event(payload=page, platform=channel)
        if risk:
            _guard_report(risk_guard, risk)
            state = "risk_stopped"
            break
        pages += 1
        if isinstance(page, list):
            page_items, next_cursor, has_more = page, None, False
        else:
            data = page.get("data") if isinstance(page.get("data"), dict) else page
            page_items = data.get("items") or data.get("aweme_list") or data.get("medias") or data.get("list") or []
            next_cursor = data.get("next_cursor", data.get("next"))
            has_more = bool(data.get("has_more", next_cursor not in (None, "")))
        selected, hit_cutoff = filter_collection_items(page_items, policy=policy, now_ts=now_ts)
        if latest_budget:
            selected = selected[:max(0, latest_budget - len(items))]
        for item in selected:
            items.append(item)
            if on_item:
                on_item(item)
        if mode == "full_history":
            _save_checkpoint(store, channel, next_cursor)
        cursor = next_cursor
        if hit_cutoff:
            state = "cutoff_reached"
            break
        if latest_budget and len(items) >= latest_budget:
            state = "budget_exhausted"
            break
        if not has_more:
            state = "complete"
            break
        if next_cursor == previous_cursor:
            state = "cursor_stalled"
            break
    else:
        state = "page_budget_exhausted"
    return {
        "items": items, "state": state, "pages": pages, "cursor": cursor,
        "next_cursor": cursor, "risk_event": risk,
    }


# 语义化别名，方便收藏夹与测试共同复用。
collect_paginated_items = paginate_collection


def _ingest_bilibili_entries(entries: list[dict], *, store: Store, source: str,
                             policy: dict, log=print) -> dict:
    """逐条入库并保留收藏夹/稍后再看精确来源，不让多平台元数据串线。"""
    ok, failed, skipped = [], [], 0
    comments_halted = False
    total_n = len(entries)
    update_sync_progress(active=True, lane=source, platform="bilibili", phase="正在同步 B 站内容", current=0, total=total_n, new_ok=0, skipped=0, failed=0)
    for idx, entry in enumerate(entries, 1):
        url = entry["url"]
        update_sync_progress(current=idx, total=total_n, phase=f"正在处理 ({idx}/{total_n})", item_title=url.rsplit("/", 1)[-1])
        if pipeline.would_skip(url, store=store):
            skipped += 1
            update_sync_progress(skipped=skipped)
            continue
        try:
            rec = pipeline.ingest_one(url, store=store, source=source, log=log)
            if rec and rec.title:
                update_sync_progress(item_title=str(rec.title)[:42])
            metadata = {k: v for k, v in entry.items() if k not in ("url", "aid", "preloaded_comments")}
            rec.extra.update(metadata)
            rec.source = source
            if entry.get("preloaded_comments"):
                rec.extra["comment_threads"] = vbili.parse_comment_payload(entry["preloaded_comments"])
            elif policy.get("include_comments") is True and entry.get("aid") and not comments_halted:
                def on_risk(event):
                    nonlocal comments_halted
                    comments_halted = True
                    store.update_channel_health(source, "risk_stopped", "B站评论触发风控，已停止评论请求", event)

                rec.extra["comment_threads"] = vbili.fetch_comment_threads_once(
                    entry["aid"], cookie=bili_ad.active_cookie(interactive=False, log=log),
                    on_risk=on_risk, log=log,
                )
            store.upsert(rec, write_md=False)
            if rec.status == "failed":
                failed.append(url)
            else:
                ok.append(rec)
        except Exception as exc:
            failed.append(f"{url}:{exc}")
        update_sync_progress(new_ok=len(ok), skipped=skipped, failed=len(failed))
    return {"ok": ok, "failed": failed, "skipped": skipped}


def sync_bilibili_toview(store: Store, *, interactive: bool = False, log=print) -> dict:
    ck = bili_ad.active_cookie(interactive=interactive, log=log)
    if not ck:
        store.update_channel_health("bilibili_toview", "login_required", "未检测到 B 站登录态，请点击扫码登录或在设置粘贴 Cookie")
        return {"state": "login_required", "new": 0}
    j = _bili_api_get("https://api.bilibili.com/x/v2/history/toview?pn=1&ps=50", ck)
    if j.get("code") != 0:
        msg = f"B站接口返回 {j.get('code')}：{j.get('message')}（Cookie 可能已过期）"
        store.update_channel_health("bilibili_toview", "login_required", msg)
        return {"state": "login_required", "message": msg, "new": 0}
    entries = []
    collected_at = datetime.now().astimezone().isoformat(timespec="seconds")
    for it in (j.get("data") or {}).get("list") or []:
        bvid = it.get("bvid") or (f"av{it.get('aid')}" if it.get("aid") else None)
        if bvid:
            entries.append({
                "url": f"https://www.bilibili.com/video/{bvid}", "aid": it.get("aid"),
                "published_at": epoch_to_iso(it.get("pubdate") or it.get("ctime")),
                "collected_at": collected_at, "source_channel": "bilibili_toview",
            })
    policy = resolve_collection_policy(channel="bilibili_toview")
    entries = apply_collection_policy(entries, policy=policy)
    if policy["mode"] == "latest_n":
        entries = entries[:policy["latest_n"]]
    entries = apply_deep_read_budget(entries, policy=policy)
    res = _ingest_bilibili_entries(entries, store=store, source="bilibili_toview", policy=policy, log=log)
    stats = {"total": len(entries), "new": len(res["ok"]), "skipped": res["skipped"], "failed": len(res["failed"])}
    store.update_channel_health("bilibili_toview", "ok", f"最近扫描 {len(entries)} 条，新收录 {len(res['ok'])} 条", stats)
    return stats


def sync_bilibili_favorites(store: Store, *, limit: int = 40, interactive: bool = False, log=print) -> dict:
    ck = bili_ad.active_cookie(interactive=interactive, log=log)
    if not ck:
        store.update_channel_health("bilibili_favorites", "login_required", "未检测到 B 站登录态，请点击扫码登录")
        return {"state": "login_required", "new": 0}
    nav = _bili_api_get("https://api.bilibili.com/x/web-interface/nav", ck)
    mid = ((nav.get("data") or {}).get("mid")) if nav.get("code") == 0 else None
    if not mid:
        store.update_channel_health("bilibili_favorites", "login_required", "B 站登录态已失效，请重新扫码")
        return {"state": "login_required", "new": 0}
    fj = _bili_api_get(f"https://api.bilibili.com/x/v3/fav/folder/created/list-all?up_mid={mid}", ck)
    folders = (fj.get("data") or {}).get("list") or []
    entries, fnames = [], []
    policy = resolve_collection_policy(channel="bilibili_favorites")
    if policy["mode"] == "latest_n" and not policy.get("_latest_n_explicit"):
        policy["latest_n"] = max(1, int(limit))
    collected_at = datetime.now().astimezone().isoformat(timespec="seconds")
    sync_state = "ok"
    for f in folders:
        fid, fname = f.get("id"), f.get("title") or str(f.get("id"))
        fnames.append(fname)

        def fetch_page(cursor):
            pn = int(cursor or 1)
            j = _bili_api_get(
                f"https://api.bilibili.com/x/v3/fav/resource/list?media_id={fid}&pn={pn}&ps=20&order=mtime&type=0&platform=web",
                ck,
            )
            if j.get("code") != 0:
                if _risk_event(payload=j, platform="bilibili_favorites"):
                    return j
                raise RuntimeError(f"B站收藏夹接口返回 {j.get('code')}：{j.get('message')}")
            data = j.get("data") or {}
            medias = data.get("medias") or []
            page_items = []
            for m in medias:
                bvid = m.get("bvid")
                if not bvid or (int(m.get("attr") or 0) & 1) or (m.get("title") or "") in ("已失效视频", "已失效稿件"):
                    continue
                page_items.append({
                    "url": f"https://www.bilibili.com/video/{bvid}", "aid": m.get("aid"),
                    "published_at": epoch_to_iso(m.get("pubdate") or m.get("ctime")),
                    "favorited_at": epoch_to_iso(m.get("fav_time")),
                    "collected_at": collected_at, "source_channel": "bilibili_favorites",
                    "favorite_folder": fname, "container_name": fname,
                    "preloaded_comments": m.get("replies") or [],
                })
            return {
                "items": page_items, "next_cursor": pn + 1,
                "has_more": bool(data.get("has_more") and medias),
            }

        page_policy = dict(policy)
        if page_policy["mode"] == "latest_n":
            page_policy["latest_n"] = max(0, int(policy["latest_n"]) - len(entries))
            if page_policy["latest_n"] <= 0:
                break
        result = paginate_collection(
            fetch_page, policy=page_policy, store=store,
            channel=f"bilibili_favorites:{fid}",
        )
        entries.extend(result["items"])
        if result["state"] == "risk_stopped":
            sync_state = "risk_stopped"
            break
    entries = apply_deep_read_budget(entries, policy=policy)
    res = _ingest_bilibili_entries(entries, store=store, source="bilibili_favorites", policy=policy, log=log)
    stats = {
        "folders": fnames, "total": len(entries), "new": len(res["ok"]),
        "skipped": res["skipped"], "failed": len(res["failed"]), "state": sync_state,
    }
    store.update_channel_health("bilibili_favorites", sync_state, f"共 {len(fnames)} 个收藏夹，新收录 {len(res['ok'])} 条", stats)
    return stats


def sync_douyin_lane(store: Store, kind: str = "collection", *, limit: int = 20,
                     interactive: bool = False, log=print) -> dict:
    ch_key = f"douyin_{kind}"
    policy = resolve_collection_policy(channel=ch_key)
    if policy["mode"] == "latest_n" and not policy.get("_latest_n_explicit"):
        policy["latest_n"] = max(1, int(limit))
    fetch_limit = policy["latest_n"] if policy["mode"] == "latest_n" else max(1, int(policy.get("daily_index_limit") or 1000))
    cutoff = collection_cutoff_ts(policy)
    hit_history_boundary = False

    def in_scope(d):
        nonlocal hit_history_boundary
        stamp = timestamp_to_epoch(_item_timestamp(d))
        if cutoff is not None and stamp is not None and stamp < cutoff:
            hit_history_boundary = True
            return False
        return True

    try:
        update_sync_progress(active=True, lane=ch_key, platform="douyin", phase=f"正在读取抖音{'收藏夹' if kind == 'collection' else '喜欢'}列表…", current=0, total=0, new_ok=0, skipped=0, failed=0, item_title="")
        items = dy_ad.sync_favorites(
            kind=kind, limit=fetch_limit, log=log, interactive=interactive,
            should_stop=lambda: hit_history_boundary, item_filter=in_scope,
        )
    except vdy.NotLoggedIn as e:
        store.update_channel_health(ch_key, "login_required", str(e))
        return {"state": "login_required", "message": str(e), "new": 0}
    ad = dy_ad.DouyinAdapter()
    new_cnt = skipped = 0
    failed = []
    batch_cap = max(1, int(limit or 20))
    if policy["mode"] == "full_history":
        try:
            batch_cap = max(batch_cap, int(policy.get("daily_max_items", 20)))
        except (TypeError, ValueError):
            pass
    todo_items = []
    for d in items:
        aid = str(d.get("aweme_id") or "")
        if not aid:
            continue
        old = store.get(f"douyin_{aid}", with_segments=False)
        if old and old.status in pipeline.SKIP_STATUS:
            skipped += 1
            continue
        todo_items.append(d)
        if len(todo_items) >= batch_cap:
            break
    total_n = len(todo_items)
    update_sync_progress(total=total_n, skipped=skipped, phase=f"正在拉取与脱水 (0/{total_n})" if total_n else "当前范围均已收录")
    for idx, d in enumerate(todo_items, 1):
        aid = str(d.get("aweme_id") or "")
        desc_hint = str(d.get("desc") or d.get("title") or f"视频 {aid[-6:]}").strip()[:42]
        update_sync_progress(current=idx, total=total_n, phase=f"正在拉取与脱水 ({idx}/{total_n})", item_title=desc_hint)
        try:
            fr = ad.from_detail(d, log=log, headless=not interactive)
            rec = pipeline.process_fetch_result(fr, store=store, source=ch_key, log=log)
            if rec.status == "failed":
                failed.append(aid)
            else:
                new_cnt += 1
        except Exception as e:
            failed.append(f"{aid}:{e}")
        update_sync_progress(new_ok=new_cnt, skipped=skipped, failed=len(failed))
    stats = {
        "total": total_n, "candidates": len(items), "new": new_cnt, "skipped": skipped, "failed": len(failed),
        "collection_mode": policy["mode"], "cutoff_reached": hit_history_boundary,
    }
    store.update_channel_health(ch_key, "ok", f"本批处理 {total_n} 条，新增脱水 {new_cnt} 条" + (f"（跳过已收录 {skipped} 条）" if skipped else ""), stats)
    return stats


def _norm_dm_name(s: str) -> str:
    return re.sub(r"\s+", "", str(s or "")).replace("(", "（").replace(")", "）")


def _load_persisted_dm_index(store: Store, target: str) -> tuple[str, list[dict]]:
    """支持精确及包含匹配读取持久化私信索引（避免旧配置简称 '无意' 找不到 'dm_index:无意（四年之约版）'）。"""
    nt = _norm_dm_name(target)
    if not nt or not hasattr(store, "get_meta"):
        return "", []
    exact_key = f"dm_index:{nt}"
    try:
        raw = store.get_meta(exact_key)
        if raw:
            arr = json.loads(raw) if isinstance(raw, str) else list(raw)
            if isinstance(arr, list) and arr:
                return exact_key, arr
    except Exception:
        pass
    try:
        rows = store.con.execute("SELECT k, v FROM meta WHERE k LIKE 'dm_index:%'").fetchall()
        for k, v in rows:
            kn = _norm_dm_name(str(k)[len("dm_index:"):])
            if kn and (nt in kn or kn in nt):
                arr = json.loads(v) if isinstance(v, str) else list(v)
                if isinstance(arr, list) and arr:
                    return str(k), arr
    except Exception:
        pass
    return exact_key, []


def _load_unavailable_douyin_ids(store: Store) -> set[str]:
    if store is None or not hasattr(store, "get_meta"):
        return set()
    try:
        raw = store.get_meta("douyin_unavailable_ids")
        if not raw:
            return set()
        arr = json.loads(raw) if isinstance(raw, str) else list(raw)
        return {str(x).strip() for x in arr if str(x).strip()}
    except Exception:
        return set()


def _mark_unavailable_douyin_id(store: Store, aweme_id: str) -> None:
    aid = str(aweme_id or "").strip()
    if not aid or store is None or not hasattr(store, "set_meta"):
        return
    try:
        ids = _load_unavailable_douyin_ids(store)
        if aid in ids:
            return
        ids.add(aid)
        store.set_meta("douyin_unavailable_ids", json.dumps(sorted(ids)[-5000:], ensure_ascii=False))
    except Exception:
        pass


def count_pending_dm_drip(store: Store) -> int:
    """快速统计已开启自动同步的私信联系人中，还有多少条持久化历史视频尚未入库。"""
    s, dm_rules, dm_whitelist = _douyin_dm_settings()
    ch = s.get("channels") or {}
    if not ch.get("douyin_dm", False):
        return 0
    targets = [t for t, r in dm_rules.items() if r == "auto"]
    for t in dm_whitelist:
        if t and t not in targets and dm_rules.get(t) != "ignore":
            targets.append(t)
    if not targets:
        legacy = str(ch.get("douyin_dm_title") or "").strip()
        if legacy and dm_rules.get(legacy) != "ignore":
            targets.append(legacy)
    unavailable_ids = _load_unavailable_douyin_ids(store)
    pending = 0
    for target in targets:
        _k, arr = _load_persisted_dm_index(store, target)
        for it in arr:
            if not isinstance(it, dict):
                continue
            aid = str(it.get("aweme_id") or "").strip()
            if aid and aid not in unavailable_ids and not pipeline.would_skip(aid, store=store):
                pending += 1
                if pending >= 200:
                    return pending
    return pending


def sync_douyin_dm(store: Store, *, limit: int = 20, title_hint: str = "",
                   interactive: bool = False, drip: bool = False,
                   continuous: bool = False, batch_round: int = 1, log=print) -> dict:
    import random

    policy = resolve_collection_policy(channel="douyin_dm")
    batch_limit = max(1, int(limit or 20))
    if not drip and not continuous and policy["mode"] == "latest_n" and policy.get("_latest_n_explicit"):
        batch_limit = max(1, int(policy["latest_n"]))
    fetch_limit = max(batch_limit * 2, 40)
    s_all, dm_rules, dm_whitelist = _douyin_dm_settings()
    ch_cfg = s_all.get("channels") or {}
    if title_hint and dm_rules.get(title_hint) != "ignore":
        targets = [title_hint]
    else:
        targets = [t for t, r in dm_rules.items() if r == "auto"]
        for t in dm_whitelist:
            if t and t not in targets and dm_rules.get(t) != "ignore":
                targets.append(t)
        if not targets:
            legacy = str(ch_cfg.get("douyin_dm_title") or "").strip()
            targets = [legacy] if (legacy and dm_rules.get(legacy) != "ignore") else [""]

    items: list[dict] = []
    seen_aids: set[str] = set()
    last_err: Exception | None = None
    update_sync_progress(active=True, lane="douyin_dm", platform="douyin", phase="正在读取私信会话分享列表…", current=0, total=0, new_ok=0, skipped=0, failed=0, batch_round=batch_round, item_title="")
    for target in targets:
        if target:
            update_sync_progress(item_title=f"联系人：{target}")
        meta_key, persisted_for_target = _load_persisted_dm_index(store, target) if target else ("", [])
        # 后台滴灌或连续分批的第 2 批及以后，若本地已有全量索引，直接消费索引不反复开抽屉，稳防风控
        should_fetch_live = not ((drip or (continuous and batch_round > 1)) and len(persisted_for_target) >= 20)
        if should_fetch_live:
            try:
                batch = dy_ad.fetch_dm_share_items(
                    limit=fetch_limit,
                    log=log,
                    title_hint=target,
                    interactive=interactive,
                    allow_multi_sender=bool(target),
                )
                for it in batch:
                    aid = str(it.get("aweme_id") or "")
                    if aid and aid not in seen_aids:
                        seen_aids.add(aid)
                        items.append(it)
                if meta_key and batch and hasattr(store, "set_meta"):
                    try:
                        by_id = {str(x.get("aweme_id") or ""): x for x in persisted_for_target if isinstance(x, dict) and x.get("aweme_id")}
                        for x in batch:
                            aid = str(x.get("aweme_id") or "").strip()
                            if aid and aid not in by_id:
                                by_id[aid] = x
                        merged_idx = sorted(by_id.values(), key=lambda x: int(x["aweme_id"]) if str(x.get("aweme_id", "")).isdigit() else 0, reverse=True)
                        store.set_meta(meta_key, json.dumps(merged_idx[:10000], ensure_ascii=False))
                        persisted_for_target = merged_idx
                    except Exception:
                        pass
            except vdy.NotLoggedIn as e:
                if not persisted_for_target:
                    store.update_channel_health("douyin_dm", "login_required", str(e))
                    return {"state": "login_required", "message": str(e), "new": 0}
                log(f"[khub] 抖音私信实时列表跳过（{e}），改用本地已建索引 {len(persisted_for_target)} 条继续同步")
            except Exception as e:
                last_err = e
                log(f"[khub] 抖音私信「{target or '默认会话'}」实时抽屉未就绪（{e}），回退使用已持久化索引 {len(persisted_for_target)} 条")
        for it in persisted_for_target:
            if not isinstance(it, dict):
                continue
            aid = str(it.get("aweme_id") or "")
            if aid and aid not in seen_aids:
                seen_aids.add(aid)
                items.append(it)

    if not items and last_err is not None:
        raise last_err
    items = apply_collection_policy(items, policy=policy)
    unavailable_ids = _load_unavailable_douyin_ids(store)
    skipped = 0
    unseen_items: list[dict] = []
    for item in items:
        aid = str(item.get("aweme_id") or "")
        if not aid:
            continue
        if aid in unavailable_ids or pipeline.would_skip(aid, store=store):
            skipped += 1
        else:
            unseen_items.append(item)

    todo_items = unseen_items[:batch_limit]
    candidates_total = len(items)
    ad = dy_ad.DouyinAdapter()
    ok, failed = [], []
    unavailable_cnt = 0
    consecutive_errors = 0
    total_n = len(todo_items)
    stopped_by_user = False
    risk_hit = False
    login_hit = False
    mode_tag = "后台慢速滴灌" if drip else (f"第 {batch_round} 批连续同步" if continuous else "正在拉取与脱水")
    update_sync_progress(
        total=total_n, current=0, skipped=skipped,
        pulled_total=skipped, candidates_total=candidates_total, batch_round=batch_round,
        phase=f"{mode_tag} (0/{total_n})" if total_n else "全部候选均已收录",
    )
    for idx, item in enumerate(todo_items, 1):
        if continuous and is_continuous_sync_stopped():
            stopped_by_user = True
            log("[khub] 用户已手动暂停连续分批同步")
            break
        if drip and hasattr(store, "has_pending_manual_jobs") and store.has_pending_manual_jobs():
            log("[khub] 检测到用户手动拉取任务，后台滴灌立即让路")
            break
        aid = str(item.get("aweme_id") or "")
        hint_t = str(item.get("title") or item.get("dm_note") or f"待读取标题（ID尾号 {aid[-6:]}）").strip()[:42]
        update_sync_progress(
            current=idx, total=total_n,
            pulled_total=skipped + len(ok), candidates_total=candidates_total,
            phase=f"{mode_tag} ({idx}/{total_n})", item_title=hint_t,
        )
        try:
            fr = ad.fetch(aid, log=log, interactive=interactive)
            fr.extra.update(item)
            fr.extra["source_channel"] = "douyin_dm"
            rec = pipeline.process_fetch_result(fr, store=store, source="douyin_dm", log=log)
            if rec and rec.title:
                update_sync_progress(item_title=str(rec.title)[:42])
            if rec.status == "failed":
                failed.append(aid)
            else:
                ok.append(rec)
                consecutive_errors = 0
        except vdy.DouyinUnavailableError as exc:
            _mark_unavailable_douyin_id(store, aid)
            unavailable_cnt += 1
            skipped += 1
            log(f"[khub] 跳过失效/私密作品 {aid}：{exc}")
        except vdy.DouyinCaptchaError as exc:
            failed.append(f"{aid}:{exc}")
            risk_hit = True
            log(f"[khub] 抖音检测到真实验证码暂停（{aid}）：{exc}")
            store.update_channel_health("douyin_dm", "risk_stopped", f"检测到真实验证码暂停：{str(exc)[:100]}")
            break
        except vdy.NotLoggedIn as exc:
            failed.append(f"{aid}:{exc}")
            login_hit = True
            store.update_channel_health("douyin_dm", "login_required", str(exc)[:120])
            break
        except Exception as exc:
            failed.append(f"{aid}:{exc}")
            consecutive_errors += 1
            if _risk_event(exc=exc, platform="douyin_dm"):
                risk_hit = True
                store.update_channel_health("douyin_dm", "risk_stopped", f"触发风控暂停：{str(exc)[:100]}")
                break
            if consecutive_errors >= 3:
                risk_hit = True
                store.update_channel_health("douyin_dm", "risk_stopped", f"连续 {consecutive_errors} 条拉取异常，已安全暂停：{str(exc)[:80]}")
                break
        update_sync_progress(new_ok=len(ok), skipped=skipped, failed=len(failed), pulled_total=skipped + len(ok), candidates_total=candidates_total)
        # 防风控人类节奏：连续分批与后台滴灌均在每条之间温和停顿
        if idx < total_n:
            if drip:
                time.sleep(random.uniform(3.5, 6.5))
            elif continuous:
                time.sleep(random.uniform(1.8, 3.6))
    pulled_now = skipped + len(ok)
    remaining_unseen = max(0, len(unseen_items) - len(ok) - unavailable_cnt - len(failed))
    final_state = "login_required" if login_hit else ("risk_stopped" if risk_hit else "ok")
    stats = {
        "total": total_n, "candidates": candidates_total, "pulled_total": pulled_now,
        "new": len(ok), "skipped": skipped, "unavailable": unavailable_cnt, "failed": len(failed),
        "remaining": remaining_unseen, "drip": drip, "continuous": continuous,
        "batch_round": batch_round, "stopped_by_user": stopped_by_user,
        "state": final_state,
        "collection_mode": policy["mode"],
    }
    if not risk_hit and not login_hit:
        unavail_note = f" · 跳过失效 {unavailable_cnt} 条" if unavailable_cnt else ""
        msg = f"已拉取 {pulled_now}/{candidates_total} 条 · 本批新增 {len(ok)} 条{unavail_note}" + (f" · 剩余 {remaining_unseen} 条" if remaining_unseen else " · 全部完成")
        store.update_channel_health("douyin_dm", "ok", msg, stats)
    return stats


def _parse_rss_items(xml_text: str, limit: int) -> list[dict]:
    root = ET.fromstring(xml_text)
    items = []
    for el in root.iter():
        tag = el.tag.split("}")[-1].lower()
        if tag not in ("item", "entry"):
            continue
        url = title = content = author = ""
        for ch in el:
            ct = ch.tag.split("}")[-1].lower()
            if ct == "link" and not url:
                url = ch.get("href") or (ch.text or "").strip()
            elif ct == "guid" and not url and (ch.text or "").startswith("http"):
                url = ch.text.strip()
            elif ct == "title":
                title = (ch.text or "").strip()
            elif ct in ("encoded", "content", "description") and len(ch.text or "") > len(content):
                content = (ch.text or "").strip()
            elif ct in ("author", "creator"):
                author = (ch.text or "").strip()
        if url:
            items.append({"url": url, "title": title, "content": content, "author": author})
        if len(items) >= limit:
            break
    return items


def sync_rss(store: Store, *, feeds: list[str] | None = None, limit: int = 20, log=print) -> dict:
    s_ch = (config.load_settings().get("channels") or {})
    feeds = feeds if feeds is not None else (s_ch.get("rss_feeds") or [])
    if not feeds:
        store.update_channel_health("rss", "skipped", "未配置 RSS 订阅地址")
        return {"skipped": True, "new": 0}
    new_cnt = skipped = 0
    errors = []
    for feed in feeds:
        try:
            req = urllib.request.Request(feed, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=20) as r:
                xml_text = r.read(6 * 1024 * 1024).decode("utf-8", "replace")
            entries = _parse_rss_items(xml_text, limit)
            for ent in entries:
                u = urllib.parse.urlparse(ent["url"])
                norm = urllib.parse.urlunparse((u.scheme, u.netloc, u.path, "", u.query, ""))
                pid = hashlib.sha1(norm.encode("utf-8")).hexdigest()[:16]
                plat = "wechat" if "mp.weixin.qq.com" in norm else "web"
                rid = f"{plat}_{pid}"
                old = store.get(rid, with_segments=False)
                if old and old.status in pipeline.SKIP_STATUS:
                    skipped += 1
                    continue
                # 如果 RSS 已自带全文（如 wewe-rss fulltext），无需再爬原网页！
                clean_body = re.sub(r"<[^>]+>", "\n", ent.get("content") or "").strip()
                if len(clean_body) >= 120:
                    from .adapters.base import FetchResult
                    fr = FetchResult(
                        platform=plat, platform_id=pid, source_url=ent["url"],
                        title=ent["title"] or norm, author=ent["author"] or "RSS订阅",
                        media_type="article", text=clean_body,
                        extra={"text_source": "rss_fulltext"},
                    )
                    pipeline.process_fetch_result(fr, store=store, source="rss", log=log)
                    new_cnt += 1
                else:
                    pipeline.ingest_one(ent["url"], store=store, source="rss", log=log)
                    new_cnt += 1
        except Exception as e:
            errors.append(f"{feed}: {e}")
    if errors and new_cnt == 0:
        msg = "wewe-rss 本地服务(:4000)未启动或未扫码，公众号自动订阅待就绪（单篇链接仍可直接粘贴收录）" if "4000" in errors[0] else errors[0][:120]
        store.update_channel_health("rss", "skipped", msg, {"errors": errors})
    else:
        store.update_channel_health("rss", "ok", f"RSS 同步完成，新增 {new_cnt} 篇，跳过已存在 {skipped} 篇", {"new": new_cnt, "skipped": skipped})
    return {"new": new_cnt, "skipped": skipped, "errors": errors}


def sync_youtube_wl(store: Store, *, log=print) -> dict:
    ck = (config.load_settings().get("youtube_cookiefile") or "").strip()
    if not ck or not Path(ck).is_file():
        store.update_channel_health("youtube_watchlater", "skipped", "未配置 YouTube cookies.txt（单条 YouTube 链接可直接粘贴收录）")
        return {"skipped": True, "new": 0}
    from yt_dlp import YoutubeDL
    from .adapters.youtube import _detect_proxy
    opts = {"quiet": True, "extract_flat": True, "cookiefile": ck, "playlistend": 25}
    px = _detect_proxy()
    if px:
        opts["proxy"] = px
    with YoutubeDL(opts) as ydl:
        info = ydl.extract_info("https://www.youtube.com/playlist?list=WL", download=False)
    urls = [
        (e["id"] if str(e.get("id", "")).startswith("http") else f"https://www.youtube.com/watch?v={e['id']}")
        for e in (info.get("entries") or []) if e.get("id")
    ]
    res = pipeline.ingest_batch(urls, store=store, source="youtube_watchlater", log=log)
    stats = {"total": len(urls), "new": len(res["ok"])}
    store.update_channel_health("youtube_watchlater", "ok", f"扫描 {len(urls)} 条，新增 {len(res['ok'])} 条", stats)
    return stats


def sync_folder_inbox(store: Store, *, log=print) -> dict:
    config.ensure_dirs()
    files = [p for p in sorted(config.INBOX_DIR.iterdir()) if p.is_file() and not p.name.startswith(".")]
    new_cnt = 0
    for p in files:
        ext = p.suffix.lower()
        if ext in (".txt", ".url", ".webloc"):
            raw = p.read_text(encoding="utf-8-sig", errors="ignore")
            res = pipeline.ingest_batch(raw, store=store, source="folder_inbox", log=log)
            ok_flag = not res["failed"]
            new_cnt += len(res["ok"])
        else:
            # 拷贝到 inbox/done 后处理，或直接处理
            dest_dir = config.INBOX_DONE_DIR
            dest = dest_dir / f"{int(time.time())}_{p.name}"
            shutil.move(str(p), str(dest))
            rec = pipeline.ingest_one(str(dest), store=store, source="folder_inbox", log=log)
            ok_flag = rec.status != "failed"
            if ok_flag:
                new_cnt += 1
            continue
        target_dir = config.INBOX_DONE_DIR if ok_flag else config.INBOX_FAILED_DIR
        shutil.move(str(p), str(target_dir / f"{int(time.time())}_{p.name}"))
    store.update_channel_health("folder_watch", "ok", f"监控目录就绪，本次消化 {len(files)} 个文件", {"files": len(files), "new": new_cnt})
    return {"files": len(files), "new": new_cnt}


def sync_single_lane(lane: str, *, store: Store | None = None, interactive: bool = False, title_hint: str = "", limit_override: int | None = None, drip: bool = False, continuous: bool = False, batch_round: int = 1, log=print) -> dict:
    st = store or Store()
    s_all = config.load_settings()
    ch = s_all.get("channels") or {}
    pr = s_all.get("platform_rules") or {}
    dy_lim = int(limit_override or (pr.get("douyin") or {}).get("limit") or ch.get("douyin_limit", 20))
    bi_lim = int(limit_override or (pr.get("bilibili") or {}).get("limit") or ch.get("bilibili_limit", 40))
    try:
        if lane == "douyin_collection":
            return sync_douyin_lane(st, "collection", limit=dy_lim, interactive=interactive, log=log)
        if lane == "douyin_like":
            return sync_douyin_lane(st, "like", limit=dy_lim, interactive=interactive, log=log)
        if lane == "douyin_watch_later":
            return sync_douyin_lane(st, "watch_later", limit=dy_lim, interactive=interactive, log=log)
        if lane == "douyin_dm":
            # 严禁用旧配置 douyin_dm_title 覆盖用户在三栏面板勾选的 auto 私信联系人规则
            return sync_douyin_dm(st, limit=dy_lim, title_hint=str(title_hint or ""), interactive=interactive, drip=drip, continuous=continuous, batch_round=batch_round, log=log)
        if lane == "bilibili_toview":
            return sync_bilibili_toview(st, interactive=interactive, log=log)
        if lane == "bilibili_favorites":
            return sync_bilibili_favorites(st, limit=bi_lim, interactive=interactive, log=log)
        if lane == "rss":
            return sync_rss(st, limit=int(ch.get("rss_limit", 20)), log=log)
        if lane == "youtube_watchlater":
            return sync_youtube_wl(st, log=log)
        if lane == "folder_watch":
            return sync_folder_inbox(st, log=log)
        raise ValueError(f"未知同步通道：{lane}")
    except Exception as e:
        st.update_channel_health(lane, "error", f"{type(e).__name__}: {e}")
        return {"error": f"{type(e).__name__}: {e}"}
    finally:
        clear_sync_progress()


def sync_all_enabled(*, store: Store | None = None, interactive: bool = False, log=print) -> dict:
    """后台轮询统一入口（默认 interactive=False，绝不乱弹扫码窗！）。"""
    st = store or Store()
    ch = config.load_settings().get("channels") or {}
    out = {}
    for m in CHANNEL_META:
        key = m["key"]
        skey = m["setting_key"]
        if not ch.get(skey, False):
            continue
        out[key] = sync_single_lane(key, store=st, interactive=interactive, log=log)
    return out
