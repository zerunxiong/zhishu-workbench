# -*- coding: utf-8 -*-
"""知枢工作台 HTTP 核心服务端 + 后台异步队列 Worker + 文件夹/收藏夹定时守候。"""
import base64
import hashlib
import json
import os
import re
import socket
import socketserver
import subprocess
import sys
import threading
import time
import traceback
import hmac
import mimetypes
import urllib.parse
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import (
    __version__,
    algo_flywheel,
    channels,
    clipboard_sync,
    cloud_sync,
    config,
    cruise,
    dehydrator,
    distiller,
    im_bridge,
    licensing,
    life_guides,
    media_frames,
    pairing,
    pipeline,
    secretary,
    semantic_search,
    settings_schema,
    taxonomy,
    user_profile,
    vision,
    weaver,
    workbench,
)
from .adapters import douyin as dy_ad
from .adapters import facebook as fb_ad
from .adapters import social_login
from .adapters import x_twitter as x_ad
from .adapters import youtube_enhanced as yt_enh
from .risk_guard import RiskGuard
from .schema import Record
from .store import Store
from .triage import TriageStore
from .vendor import bili as vbili

STATIC_DIR = Path(__file__).resolve().parent / "static"
ICON_PATH = config.ROOT_DIR / "assets" / "app.ico"

_tl = threading.local()
_all_stores: list[Store] = []
_all_triage_stores: list[TriageStore] = []
_wake = threading.Event()
_stop_event = threading.Event()
_state_lock = threading.Lock()
_worker_state = {
    "busy": False,
    "current_task": "",
    "last_sync": "",
    "last_error": "",
    "recent_logs": [],
}
_manual_ingest_batch = {"done": 0, "new_ok": 0, "skipped": 0, "failed": 0, "last_at": 0.0}
_last_manual_activity = 0.0
_continuous_dm_plan = {
    "active": False,
    "contact": "",
    "batch_round": 0,
    "next_at": 0.0,
    "cooldown_sec": 25.0,
    "pulled_total": 0,
    "candidates_total": 0,
    "remaining": 0,
}
_actual_port = 0
_actual_lan_access = False
_httpd = None
_ipc_token = ""
_handshake_file = ""


def get_store() -> Store:
    target = str(config.DB_PATH)
    if getattr(_tl, "store", None) is None or getattr(_tl, "store_path", None) != target:
        if getattr(_tl, "store", None) is not None:
            try:
                _tl.store.con.close()
            except Exception:
                pass
        st = Store()
        _tl.store = st
        _tl.store_path = target
        with _state_lock:
            _all_stores.append(st)
    return _tl.store


def get_triage_store() -> TriageStore:
    target = str(config.DATA_DIR / "triage.sqlite3")
    if getattr(_tl, "triage_store", None) is None or getattr(_tl, "triage_path", None) != target:
        if getattr(_tl, "triage_store", None) is not None:
            try:
                _tl.triage_store.close()
            except Exception:
                pass
        ts = TriageStore(db_path=target)
        _tl.triage_store = ts
        _tl.triage_path = target
        with _state_lock:
            _all_triage_stores.append(ts)
    return _tl.triage_store


def close_all_stores():
    """Close all thread-local Store and TriageStore connections cleanly."""
    with _state_lock:
        stores = list(_all_stores)
        triage_stores = list(_all_triage_stores)
        _all_stores.clear()
        _all_triage_stores.clear()
    for st in stores:
        try:
            st.con.close()
        except Exception:
            pass
    for ts in triage_stores:
        try:
            ts.close()
        except Exception:
            pass
    for attr in ("store", "triage_store"):
        if hasattr(_tl, attr):
            setattr(_tl, attr, None)


def _extract_intent_text(extra: dict) -> str:
    if not isinstance(extra, dict):
        return ""
    val = extra.get("user_intent")
    if isinstance(val, dict):
        return str(val.get("latest") or val.get("text") or val.get("note") or "").strip()
    if isinstance(val, list):
        return " ".join(str(x).strip() for x in val if str(x).strip())
    if isinstance(val, str):
        return val.strip()
    return str(extra.get("share_intent") or extra.get("share_note") or "").strip()


def _export_skill_markdown(bp: dict) -> str:
    fn = getattr(distiller, "export_skill_markdown", None)
    if callable(fn):
        return str(fn(bp))
    scope = str(bp.get("scope_label") or "zhishu-blueprint").strip() or "zhishu-blueprint"
    slug = re.sub(r"[^a-z0-9\u4e00-\u9fff]+", "-", scope.lower()).strip("-") or "zhishu-blueprint"
    goal = str(bp.get("user_goal") or scope).strip()
    body = str(bp.get("markdown") or "").strip()
    if not body and hasattr(distiller, "_render_markdown"):
        try:
            body = distiller._render_markdown(bp).strip()
        except Exception:
            body = ""
    frontmatter = [
        "---",
        f"name: {slug}",
        f"description: {json.dumps(goal, ensure_ascii=False)}",
        "generated_by: Zhishu Knowledge Studio V2.1 (Fuxi Distiller)",
        f"provider: {bp.get('provider') or 'local_structured'}",
        f"source_count: {len(bp.get('citations') or [])}",
        "---",
        "",
    ]
    return "\n".join(frontmatter) + (body or f"# {scope}\n") + "\n"


def _list_sync_checkpoints(st: Store) -> list[dict]:
    try:
        rows = st.con.execute(
            "SELECT * FROM sync_checkpoints ORDER BY updated_at DESC"
        ).fetchall()
        return [dict(r) for r in rows]
    except Exception:
        return []


def _enrich_record_dict(rd: dict) -> dict:
    extra = rd.get("extra") if isinstance(rd.get("extra"), dict) else {}
    crumb = extra.get("source_breadcrumb")
    if not isinstance(crumb, dict) or not crumb.get("breadcrumb"):
        crumb = taxonomy.format_source_breadcrumb(
            rd.get("platform", ""),
            rd.get("source", ""),
            {"author": rd.get("author", ""), "container_name": extra.get("container_name", "")},
        )
    rd["source_breadcrumb"] = crumb
    rd["keyframes"] = extra.get("keyframes") or []
    rd["vault_images"] = extra.get("vault_images") or []
    rd["user_intent"] = _extract_intent_text(extra)
    threads = (
        extra.get("comments_threads")
        or extra.get("comment_threads")
        or extra.get("hot_comments")
        or extra.get("comments")
        or []
    )
    rd["hot_comments"] = threads
    rd["comment_threads"] = threads
    rd["sub_channel"] = str(extra.get("sub_channel") or extra.get("source_channel") or rd.get("source") or "")
    rd["dm_contact"] = str(
        extra.get("dm_contact")
        or extra.get("sender_name")
        or extra.get("contact_name")
        or extra.get("sender")
        or ""
    ).strip()
    rd["published_at"] = str(
        extra.get("published_at")
        or extra.get("collected_at")
        or extra.get("dm_time")
        or rd.get("created_at")
        or ""
    )
    rd["short_title"] = str(
        extra.get("short_title")
        or dehydrator.clean_editorial_title(rd.get("title") or "", rd.get("one_liner") or "")
        or rd.get("title")
        or ""
    ).strip()
    rd["raw_caption"] = str(extra.get("raw_caption") or extra.get("raw_title") or rd.get("title") or "").strip()
    rd["tldr_one_liner"] = str(
        extra.get("tldr_one_liner") or rd.get("one_liner") or rd.get("summary") or ""
    ).strip()
    rd["content_genre"] = str(extra.get("content_genre") or dehydrator.detect_content_genre(rd))
    rd["secretary_suggestions"] = list(
        extra.get("secretary_suggestions") or workbench.build_secretary_suggestions(rd)
    )
    return rd


_PLATFORM_ALIASES = {
    "xhs": ("xiaohongshu", "xhs"),
    "xiaohongshu": ("xiaohongshu", "xhs"),
    "douyin": ("douyin",),
    "bilibili": ("bilibili",),
    "zhihu": ("zhihu",),
    "x": ("x",),
    "facebook": ("facebook", "fb"),
    "fb": ("facebook", "fb"),
}


def _normalise_channel_sub(platform: str, sub: str) -> str:
    value = str(sub or "").strip().lower()
    aliases = {
        "collection": "favorites", "fav": "favorites", "favorite": "favorites",
        "likes": "like", "liked": "like",
        "private": "dm", "message": "dm", "messages": "dm",
        "watchlater": "toview", "watch_later": "toview", "later": "toview",
        "saved": "favorites", "bookmarks": "favorites",
    }
    value = aliases.get(value, value)
    prefixes = _PLATFORM_ALIASES.get(platform, (platform,))
    for prefix in prefixes:
        marker = prefix + "_"
        if value.startswith(marker):
            value = value[len(marker):]
            value = aliases.get(value, value)
            break
    return value


def _channel_sub_candidates(platform: str, sub: str) -> set[str]:
    canonical = _normalise_channel_sub(platform, sub)
    candidates = {canonical} if canonical else set()
    if canonical == "favorites":
        candidates.update({"collection", "fav", "saved", "bookmarks"})
    elif canonical == "like":
        candidates.add("likes")
    elif canonical == "toview":
        candidates.update({"watchlater", "watch_later"})
    expanded = set(candidates)
    for prefix in _PLATFORM_ALIASES.get(platform, (platform,)):
        expanded.update(prefix + "_" + value for value in candidates)
    return expanded


def _matches_channel_sub(rec: Record, platform: str, sub: str) -> bool:
    if not sub:
        return True
    candidates = _channel_sub_candidates(platform, sub)
    values = [rec.source]
    for key in ("sub_channel", "source_channel", "channel"):
        values.append(str((rec.extra or {}).get(key) or ""))
    for raw in values:
        value = str(raw or "").strip().lower()
        if not value:
            continue
        pieces = [piece for piece in re.split(r"[:/]", value) if piece]
        if value in candidates or any(piece in candidates for piece in pieces):
            return True
    return False


_COVER_PROXY_ALLOWED_SUFFIXES = (
    ".hdslb.com", "hdslb.com",
    ".douyinpic.com", "douyinpic.com",
    ".byteimg.com", "byteimg.com",
    ".xhscdn.com", "xhscdn.com",
    ".zhimg.com", "zhimg.com",
)


def _proxy_cover_if_needed(url: str) -> str:
    raw = str(url or "").strip()
    if not raw.startswith(("http://", "https://")):
        return raw
    try:
        host = (urllib.parse.urlparse(raw).hostname or "").lower()
    except Exception:
        return raw
    if host.endswith(".hdslb.com") or host == "hdslb.com":
        return "/api/cover_proxy?url=" + urllib.parse.quote(raw, safe="")
    return raw


def _channel_preview_payload(st: Store, platform: str, sub: str = "", limit: int = 24, offset: int = 0) -> dict:
    platform = str(platform or "").strip().lower()
    if platform not in _PLATFORM_ALIASES:
        raise ValueError(f"不支持的平台：{platform or '（空）'}")
    canonical_sub = _normalise_channel_sub(platform, sub)
    platforms = _PLATFORM_ALIASES[platform]
    placeholders = ",".join("?" for _ in platforms)
    rows = st.con.execute(
        f"SELECT * FROM records WHERE platform IN ({placeholders}) "
        "ORDER BY COALESCE(NULLIF(created_at, ''), updated_at) DESC LIMIT ?",
        [*platforms, 1000],
    ).fetchall()
    matched_rows = []
    for row in rows:
        rec = st._row_to_record(row, False)
        if not _matches_channel_sub(rec, platform, canonical_sub):
            continue
        matched_rows.append((row, rec))
    off = max(0, int(offset or 0))
    lim = max(1, min(100, int(limit or 24)))
    page_rows = matched_rows[off : off + lim]
    items = []
    for row, rec in page_rows:
        extra = rec.extra or {}
        keyframes = list(extra.get("keyframes") or [])
        cover = str(
            extra.get("cover") or extra.get("cover_url") or extra.get("thumbnail")
            or extra.get("thumb") or ""
        )
        if not cover and rec.images:
            cover = str(rec.images[0])
        if not cover and keyframes:
            first = keyframes[0] if isinstance(keyframes[0], dict) else {}
            cover = str(first.get("api_url") or first.get("rel_vault_path") or first.get("abs_path") or "")
        cover = _proxy_cover_if_needed(cover)
        items.append({
            "record_id": rec.record_id,
            "title": rec.title,
            "tldr_one_liner": str(extra.get("tldr_one_liner") or rec.one_liner or rec.summary or ""),
            "cover": cover,
            "keyframes": keyframes,
            "author": rec.author,
            "density_score": rec.density_score,
            "is_read": bool(row["is_read"]),
            "source_url": rec.source_url,
            "created_at": rec.created_at,
        })
    payload = {
        "ok": True,
        "platform": platform,
        "sub": canonical_sub,
        "items": items,
        "records": items,
        "count": len(items),
        "total": len(matched_rows),
        "offset": off,
        "has_more": (off + len(items)) < len(matched_rows),
    }
    if canonical_sub == "dm":
        try:
            conversations = channels.get_douyin_dm_conversations(
                refresh=False, settings=config.load_settings(), log=lambda _msg: None,
            )
            payload["dm_conversations"] = list(
                conversations.get("items") or conversations.get("conversations") or []
            ) if isinstance(conversations, dict) else list(conversations or [])
        except Exception:
            payload["dm_conversations"] = []
    return payload


def _record_detail_payload(st: Store, rec: Record) -> dict:
    record_data = _enrich_record_dict(rec.to_dict(include_transcript=True))
    return {
        "record": record_data,
        "steps": st.list_action_steps(rec.record_id),
        "deliverables": st.list_deliverables(rec.record_id),
        "discussions": st.list_discussions(rec.record_id),
        "related_kb": workbench.find_related_kb_records(st, rec, limit=5),
        **{
            key: record_data[key]
            for key in ("short_title", "raw_caption", "tldr_one_liner", "secretary_suggestions")
        },
    }


def _build_cloud_client(settings: dict | None = None, overrides: dict | None = None) -> cloud_sync.CloudSyncClient:
    s = settings or config.load_settings()
    cm = s.get("cloud_mobile") or {}
    ov = overrides or {}
    url = ov.get("worker_url") if ov.get("worker_url") is not None else cm.get("worker_url", "")
    tok = ov.get("bearer_token") if ov.get("bearer_token") is not None else cm.get("bearer_token", "")
    return cloud_sync.CloudSyncClient(str(url or ""), str(tok or ""))


def _run_triage_refresh(ts: TriageStore, payload: dict, log=None) -> dict:
    log = log or app_log
    lane = (payload.get("lane") or "").strip()
    limit = int(payload.get("limit") or 30)
    if lane == "douyin_dm":
        target = payload.get("container")
        if target in (None, ""):
            convs = social_login.list_douyin_dm_conversations(headless=True, log=log)
            synced = []
            for conv in convs[:5]:
                cid = f"douyin_dm:{conv['title']}"
                items = social_login.fetch_douyin_dm_preview(conv["title"], limit=limit, headless=True, log=log)
                ts.upsert_container(cid, "douyin", "dm", conv["title"], item_count=len(items))
                ts.upsert_items(cid, items)
                synced.append({"container_id": cid, "count": len(items)})
            return {"lane": lane, "containers": synced}
        cid = f"douyin_dm:{target}"
        items = social_login.fetch_douyin_dm_preview(target, limit=limit, raw_pb=payload.get("raw_pb"), headless=True, log=log)
        ts.upsert_container(cid, "douyin", "dm", str(target), item_count=len(items))
        ts.upsert_items(cid, items)
        return {"lane": lane, "container_id": cid, "count": len(items)}
    if lane == "douyin_collection":
        items = social_login.sync_douyin_collection_preview(limit=limit, raw_items=payload.get("raw_items"), log=log)
        ts.upsert_container("douyin_collection:default", "douyin", "favorites", "抖音收藏夹", item_count=len(items))
        ts.upsert_items("douyin_collection:default", items)
        return {"lane": lane, "count": len(items)}
    if lane == "douyin_like":
        items = social_login.sync_douyin_like_preview(limit=limit, raw_items=payload.get("raw_items"), log=log)
        ts.upsert_container("douyin_like:default", "douyin", "like", "抖音喜欢预览", item_count=len(items))
        ts.upsert_items("douyin_like:default", items)
        return {"lane": lane, "count": len(items)}
    if lane == "bilibili_favorites":
        folders = social_login.list_bilibili_fav_folders(data=payload.get("folders_data"), log=log)
        synced = []
        for f in folders:
            mid = f.get("media_id")
            title = f.get("title") or str(mid)
            cid = f"bilibili_fav:{mid}"
            items = social_login.fetch_bilibili_folder_preview(mid, title, limit=limit, data=payload.get("folder_items_data"), log=log)
            ts.upsert_container(cid, "bilibili", "favorites", title, item_count=len(items))
            ts.upsert_items(cid, items)
            synced.append({"container_id": cid, "count": len(items)})
        return {"lane": lane, "containers": synced}
    if lane == "youtube_rss":
        ch = (payload.get("channel") or "").strip()
        items = yt_enh.fetch_channel_rss(ch, limit=limit)
        cid = f"youtube_rss:{ch}"
        ts.upsert_container(cid, "youtube", "rss", payload.get("title") or ch, item_count=len(items))
        ts.upsert_items(cid, items)
        return {"lane": lane, "container_id": cid, "count": len(items)}
    if lane == "youtube_playlist":
        url = (payload.get("url") or "").strip()
        items = yt_enh.fetch_playlist_preview(url, limit=limit)
        cid = f"youtube_playlist:{abs(hash(url))}"
        ts.upsert_container(cid, "youtube", "playlist", payload.get("title") or "YouTube 播放列表", item_count=len(items))
        ts.upsert_items(cid, items)
        return {"lane": lane, "container_id": cid, "count": len(items)}
    if lane == "x_bookmarks":
        items = x_ad.fetch_x_bookmarks_preview(limit=limit, raw_items=payload.get("raw_items"), log=log)
        ts.upsert_container("x_bookmarks:default", "x", "bookmarks", "X 书签", item_count=len(items))
        ts.upsert_items("x_bookmarks:default", items)
        return {"lane": lane, "count": len(items)}
    if lane == "fb_saved":
        items = fb_ad.fetch_fb_saved_preview(limit=limit, raw_items=payload.get("raw_items"), log=log)
        ts.upsert_container("fb_saved:default", "facebook", "saved", "Facebook 收藏", item_count=len(items))
        ts.upsert_items("fb_saved:default", items)
        return {"lane": lane, "count": len(items)}
    if lane == "xhs_favorites":
        items = social_login.fetch_xhs_favorites_preview(limit=limit, raw_items=payload.get("raw_items"), log=log)
        ts.upsert_container("xhs_fav:default", "xiaohongshu", "favorites", "小红书收藏", item_count=len(items))
        ts.upsert_items("xhs_fav:default", items)
        return {"lane": lane, "count": len(items)}
    if lane == "zhihu_favorites":
        items = social_login.fetch_zhihu_favorites_preview(limit=limit, raw_items=payload.get("raw_items"), log=log)
        ts.upsert_container("zhihu_fav:default", "zhihu", "favorites", "知乎收藏夹", item_count=len(items))
        ts.upsert_items("zhihu_fav:default", items)
        return {"lane": lane, "count": len(items)}
    raise ValueError(f"不支持的分拣刷新通道：{lane}")


def app_log(msg: str):
    ts = time.strftime("%H:%M:%S")
    line = f"[{ts}] {msg}"
    with _state_lock:
        _worker_state["recent_logs"].append(line)
        if len(_worker_state["recent_logs"]) > 80:
            _worker_state["recent_logs"] = _worker_state["recent_logs"][-80:]
    try:
        with open(config.LOG_PATH, "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except Exception:
        pass


def _lan_ip() -> str:
    """优先识别真实局域网网卡 IP（192.168.x.x / 10.x.x.x），自动排除 Clash TUN(198.18.*) 等虚拟网卡。"""
    try:
        infos = socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET)
        ips = [x[4][0] for x in infos if x[4] and not x[4][0].startswith(("127.", "169.254.", "198.18."))]
        for ip in ips:
            if ip.startswith("192.168."):
                return ip
        for ip in ips:
            if ip.startswith("10."):
                return ip
        if ips:
            return ips[0]
    except Exception:
        pass
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("223.5.5.5", 80))
        ip = s.getsockname()[0]
        s.close()
        if not ip.startswith("198.18."):
            return ip
    except Exception:
        pass
    return "127.0.0.1"


def enqueue_job(kind: str, payload: dict | None = None, idem: str | None = None) -> tuple[int, bool]:
    jid, reused = get_store().enqueue(kind, payload, idem=idem)
    _wake.set()
    return jid, reused


def _execute_job(st: Store, job: dict):
    jid = job["id"]
    kind = job["kind"]
    payload = json.loads(job.get("payload_json") or "{}") if job.get("payload_json") else {}
    desc_map = {
        "ingest": f"正在脱水收录：{str(payload.get('input', ''))[:55]}",
        "sync_all": "正在静默同步全部开启的收藏夹…",
        "sync_lane": f"正在同步渠道：{payload.get('lane', '')}",
        "backfill": f"正在批量补齐存量 AI 脱水（本批 {payload.get('limit', 15)} 条）…",
        "login_douyin": "正在打开抖音扫码登录窗口，请在弹出的浏览器中扫码…",
        "login_bilibili": "正在打开 B 站扫码登录窗口，请在弹出的浏览器中扫码…",
        "login_x": "正在打开 X/Twitter 登录窗口…",
        "login_fb": "正在打开 Facebook 登录窗口…",
        "login_xhs": "正在打开小红书登录窗口…",
        "login_zhihu": "正在打开知乎登录窗口…",
        "triage_refresh": f"正在刷新分拣台预览：{payload.get('lane', '')}",
        "cloud_pull": "正在从云端中转站拉取移动端投递队列…",
    }
    with _state_lock:
        _worker_state["busy"] = True
        _worker_state["current_task"] = desc_map.get(kind, f"执行任务 {kind}")

    try:
        if kind == "ingest":
            global _last_manual_activity
            _last_manual_activity = time.time()
            src_lane = str(payload.get("source") or "ui")
            plat_guess = "douyin" if "douyin" in src_lane or "douyin" in str(payload.get("input") or "") else ("bilibili" if "bili" in src_lane or "bili" in str(payload.get("input") or "") else "")
            now_m = time.time()
            if now_m - _manual_ingest_batch["last_at"] > 120.0:
                _manual_ingest_batch.update(done=0, new_ok=0, skipped=0, failed=0)
            _manual_ingest_batch["last_at"] = now_m
            try:
                rem_ingest = sum(1 for j in st.list_jobs(status="pending", limit=100) if j.get("kind") == "ingest")
            except Exception:
                rem_ingest = 0
            cur_idx = _manual_ingest_batch["done"] + 1
            tot_est = cur_idx + rem_ingest
            raw_in = str(payload.get("input") or "")
            m_aid = re.search(r"(?:video|note)/(\d{15,20})", raw_in)
            title_hint_txt = str(payload.get("dm_note") or (f"待读取标题（ID尾号 {m_aid.group(1)[-6:]}）" if m_aid else raw_in))[:42]
            channels.update_sync_progress(
                active=True, lane=src_lane, platform=plat_guess,
                phase=f"手动入库 ({cur_idx}/{tot_est})", current=cur_idx, total=tot_est,
                new_ok=_manual_ingest_batch["new_ok"], skipped=_manual_ingest_batch["skipped"], failed=_manual_ingest_batch["failed"],
                item_title=title_hint_txt,
            )
            res = pipeline.ingest_smart(
                raw_in,
                store=st,
                force=bool(payload.get("force")),
                source=src_lane,
                interactive=False,
                log=app_log,
            )
            _manual_ingest_batch["done"] += 1
            _manual_ingest_batch["last_at"] = time.time()
            _last_manual_activity = time.time()
            ok_list = (res.get("ok") or []) if isinstance(res, dict) else []
            skip_list = (res.get("skipped") or []) if isinstance(res, dict) else []
            fail_list = (res.get("failed") or []) if isinstance(res, dict) else []
            if ok_list:
                _manual_ingest_batch["new_ok"] += len(ok_list)
                first_t = str((ok_list[0] or {}).get("title") or "").strip() if isinstance(ok_list[0], dict) else ""
                if first_t:
                    title_hint_txt = first_t[:42]
            if skip_list:
                _manual_ingest_batch["skipped"] += len(skip_list)
            if fail_list:
                _manual_ingest_batch["failed"] += len(fail_list)
            try:
                still_pending = sum(1 for j in st.list_jobs(status="pending", limit=100) if j.get("kind") == "ingest")
            except Exception:
                still_pending = 0
            channels.update_sync_progress(
                active=still_pending > 0, lane=src_lane, platform=plat_guess,
                phase=f"手动入库 ({_manual_ingest_batch['done']}/{_manual_ingest_batch['done'] + still_pending})",
                current=_manual_ingest_batch["done"], total=_manual_ingest_batch["done"] + still_pending,
                new_ok=_manual_ingest_batch["new_ok"], skipped=_manual_ingest_batch["skipped"], failed=_manual_ingest_batch["failed"],
                item_title=title_hint_txt,
            )
            if still_pending == 0:
                channels.clear_sync_progress()
            st.finish_job(jid, "done", result=res)
        elif kind == "sync_all":
            if not str(job.get("idem") or "").startswith("auto-"):
                _last_manual_activity = time.time()
            res = channels.sync_all_enabled(store=st, interactive=False, log=app_log)
            st.finish_job(jid, "done", result=res)
            with _state_lock:
                _worker_state["last_sync"] = time.strftime("%H:%M")
        elif kind == "sync_lane":
            is_cont = bool(payload.get("continuous", False))
            b_round = max(1, int(payload.get("batch_round") or 1))
            if not bool(payload.get("drip")) and not str(job.get("idem") or "").startswith("auto-"):
                _last_manual_activity = time.time()
            res = channels.sync_single_lane(
                payload.get("lane") or "",
                store=st,
                interactive=bool(payload.get("interactive", False)),
                title_hint=str(payload.get("title_hint") or ""),
                limit_override=int(payload["limit"]) if payload.get("limit") else None,
                drip=bool(payload.get("drip", False)),
                continuous=is_cont,
                batch_round=b_round,
                log=app_log,
            )
            st.finish_job(jid, "done", result=res)
            with _state_lock:
                _worker_state["last_sync"] = time.strftime("%H:%M")
                if is_cont and payload.get("lane") == "douyin_dm":
                    rem = int((res or {}).get("remaining") or 0) if isinstance(res, dict) else 0
                    bad = (
                        not isinstance(res, dict)
                        or bool(res.get("error"))
                        or bool(res.get("stopped_by_user"))
                        or res.get("state") in ("login_required", "risk_stopped")
                        or channels.is_continuous_sync_stopped()
                    )
                    _continuous_dm_plan["pulled_total"] = int((res or {}).get("pulled_total") or _continuous_dm_plan["pulled_total"])
                    _continuous_dm_plan["candidates_total"] = int((res or {}).get("candidates") or _continuous_dm_plan["candidates_total"])
                    _continuous_dm_plan["remaining"] = rem
                    if bad or rem <= 0:
                        _continuous_dm_plan["active"] = False
                        _continuous_dm_plan["next_at"] = 0.0
                    elif _continuous_dm_plan["active"]:
                        _continuous_dm_plan["batch_round"] = b_round + 1
                        _continuous_dm_plan["next_at"] = time.time() + float(_continuous_dm_plan["cooldown_sec"])
                        app_log(
                            f"第 {b_round} 批同步完成（已拉取 {_continuous_dm_plan['pulled_total']}/{_continuous_dm_plan['candidates_total']}），"
                            f"冷却 {int(_continuous_dm_plan['cooldown_sec'])} 秒后自动续跑第 {b_round + 1} 批"
                        )
        elif kind == "backfill":
            res = pipeline.backfill_dehydrate(store=st, limit=int(payload.get("limit") or 15), log=app_log)
            st.finish_job(jid, "done", result=res)
        elif kind == "login_douyin":
            dy_ad.close_browser()
            box: dict = {"ok": False, "err": None}

            def _run_dy():
                try:
                    box["ok"] = bool(dy_ad.interactive_login(log=app_log))
                except Exception as exc:
                    box["err"] = exc

            lt = threading.Thread(target=_run_dy, daemon=True, name="khub-login-douyin")
            lt.start()
            lt.join()
            if box["err"] is not None:
                raise box["err"]
            if box["ok"]:
                st.update_channel_health("douyin_collection", "ok", "抖音扫码登录成功")
                st.update_channel_health("douyin_like", "ok", "抖音扫码登录成功")
                st.update_channel_health("douyin_dm", "ok", "抖音扫码登录成功")
            st.finish_job(jid, "done", result={"ok": box["ok"]})
        elif kind == "login_bilibili":
            vbili.drop_browser()
            box_b: dict = {"ck": "", "err": None}

            def _run_bili():
                try:
                    box_b["ck"] = vbili.interactive_login(log=app_log) or ""
                except Exception as exc:
                    box_b["err"] = exc

            lt = threading.Thread(target=_run_bili, daemon=True, name="khub-login-bilibili")
            lt.start()
            lt.join()
            if box_b["err"] is not None:
                raise box_b["err"]
            if box_b["ck"]:
                st.update_channel_health("bilibili_toview", "ok", "B站扫码登录成功")
                st.update_channel_health("bilibili_favorites", "ok", "B站扫码登录成功")
            st.finish_job(jid, "done", result={"ok": bool(box_b["ck"])})
        elif kind in ("login_x", "login_fb", "login_xhs", "login_zhihu"):
            fn_map = {
                "login_x": x_ad.interactive_login_x,
                "login_fb": fb_ad.interactive_login_fb,
                "login_xhs": social_login.interactive_login_xhs,
                "login_zhihu": social_login.interactive_login_zhihu,
            }
            box: dict = {"ok": False, "err": None}

            def _run_login():
                try:
                    box["ok"] = bool(fn_map[kind](log=app_log))
                except Exception as exc:
                    box["err"] = exc

            lt = threading.Thread(target=_run_login, daemon=True, name=f"khub-{kind}")
            lt.start()
            lt.join()
            if box["err"] is not None:
                raise box["err"]
            if box["ok"]:
                health_map = {
                    "login_x": ("x", "X 登录成功"),
                    "login_fb": ("facebook", "Facebook 登录成功"),
                    "login_xhs": ("xiaohongshu", "小红书扫码登录成功"),
                    "login_zhihu": ("zhihu", "知乎扫码登录成功"),
                }
                hkey, hmsg = health_map[kind]
                st.update_channel_health(hkey, "ok", hmsg)
            st.finish_job(jid, "done", result={"ok": box["ok"]})
        elif kind == "triage_refresh":
            res = _run_triage_refresh(get_triage_store(), payload, log=app_log)
            st.finish_job(jid, "done", result=res)
        elif kind == "cloud_pull":
            client = _build_cloud_client()
            res = client.sync_pending_with_handler(
                lambda item: pipeline.ingest_smart(
                    item.get("payload_text") or item.get("local_image_path") or "",
                    store=st,
                    source=item.get("source_app") or "cloud_relay",
                    log=app_log,
                ),
                download_dir=config.INBOX_DONE_DIR,
            )
            st.finish_job(jid, "done", result=res)
        else:
            st.finish_job(jid, "skipped", result={"reason": f"未知任务 {kind}"})
    except Exception as e:
        err_msg = f"{type(e).__name__}: {e}"
        app_log(f"任务 #{jid}({kind}) 异常：{err_msg}")
        with _state_lock:
            _worker_state["last_error"] = err_msg
        st.fail_job(jid, err_msg)
    finally:
        with _state_lock:
            _worker_state["busy"] = False
            _worker_state["current_task"] = ""


_DEFAULT_CLIPBOARD_SETTINGS = {
    "enabled": False,
    "auto_ai_ingest": True,
    "sources": {"windows": False, "tiez": False, "sogou": False},
}


def _bool_setting(value, default=False) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.strip().lower() in ("1", "true", "yes", "on")
    if isinstance(value, (int, float)):
        return bool(value)
    return bool(default)


def _clipboard_settings(settings: dict | None = None) -> dict:
    s = settings if settings is not None else config.load_settings()
    raw = s.get("clipboard_sync") if isinstance(s.get("clipboard_sync"), dict) else {}
    legacy = ((s.get("cloud_mobile") or {}).get("clipboard_sync") or {})
    result = {
        **_DEFAULT_CLIPBOARD_SETTINGS,
        **raw,
        "sources": {
            **_DEFAULT_CLIPBOARD_SETTINGS["sources"],
            **(raw.get("sources") if isinstance(raw.get("sources"), dict) else {}),
        },
    }
    result["enabled"] = _bool_setting(result.get("enabled"), False)
    result["auto_ai_ingest"] = _bool_setting(result.get("auto_ai_ingest"), True)
    result["sources"] = {
        key: _bool_setting(result["sources"].get(key), False)
        for key in ("windows", "tiez", "sogou")
    }
    # 数据库路径等高级选项继续复用旧配置，但不要隐式打开任何新来源。
    for key in ("tiez_db_path", "ignored_domains"):
        if key not in result and key in legacy:
            result[key] = legacy[key]
    return result


def _clipboard_settings_payload(settings: dict | None = None) -> dict:
    cfg = _clipboard_settings(settings)
    return {"ok": True, "clipboard_sync": cfg, "settings": cfg, **cfg}


def _normalise_clipboard_source(value: str) -> str:
    source = str(value or "windows").strip().lower()
    if source in ("system", "windows_clipboard", "win"):
        return "windows"
    if source in ("tie_z", "tiezclipboard"):
        return "tiez"
    if source in ("sogoucloud", "sogoucloud.exe", "sogou_cloud"):
        return "sogou"
    return source


def _clipboard_raw_source(raw: dict, explicit: str = "") -> str:
    if explicit:
        return _normalise_clipboard_source(explicit)
    if str(raw.get("source_app") or "").strip().lower() == "sogoucloud.exe":
        return "sogou"
    return _normalise_clipboard_source(str(raw.get("adapter") or "windows"))


def _auto_ingest_clipboard(
    st: Store,
    payload: dict | None = None,
    *,
    settings: dict | None = None,
    tiez_adapter=None,
    win_adapter=None,
    last_win_seq: int | None = None,
) -> tuple[dict, int | None]:
    """过滤剪贴板并把知识链接/群通知直接送入统一收件口，不写分拣台。"""
    payload = payload or {}
    s = settings if settings is not None else config.load_settings()
    cfg = _clipboard_settings(s)
    stats = {
        "ok": True,
        "enabled": cfg["enabled"],
        "auto_ai_ingest": cfg["auto_ai_ingest"],
        "scanned": 0,
        "ingested": 0,
        "discarded_ephemeral": 0,
        "discarded_sensitive": 0,
        "skipped_disabled": 0,
        "skipped_duplicate": 0,
        "errors": [],
        "results": [],
        "windows_seq": last_win_seq,
    }
    if not cfg["enabled"]:
        stats["message"] = "剪贴板同步未开启"
        return stats, last_win_seq
    if not cfg["auto_ai_ingest"]:
        stats["message"] = "AI 自动直入未开启"
        return stats, last_win_seq

    raw_items: list[tuple[dict, str]] = []
    supplied_text = payload.get("text") if "text" in payload else payload.get("content")
    if supplied_text is not None:
        raw_items.append(({
            "adapter": _normalise_clipboard_source(str(payload.get("source") or "windows")),
            "content": str(supplied_text or ""),
            "content_type": str(payload.get("content_type") or "text"),
            "source_app": str(payload.get("source_app") or ""),
            "timestamp_ms": int(time.time() * 1000),
        }, str(payload.get("source") or "")))
    elif isinstance(payload.get("items"), list):
        for item in payload["items"]:
            if isinstance(item, dict):
                raw_items.append((item, str(item.get("source") or "")))
    else:
        sources = cfg["sources"]
        if sources["tiez"] or sources["sogou"]:
            try:
                adapter = tiez_adapter or clipboard_sync.TieZClipboardAdapter(cfg.get("tiez_db_path") or None)
                since_ms = int(s.get("clipboard_last_tiez_ts_ms") or 0)
                for item in adapter.read_recent(
                    since_ms=since_ms,
                    limit=max(1, min(300, int(payload.get("limit") or 80))),
                    sogou_only=False,
                ):
                    raw_items.append((item, ""))
            except Exception as exc:
                stats["errors"].append(f"TieZ 读取失败：{type(exc).__name__}")
        if sources["windows"] or sources["sogou"]:
            try:
                adapter = win_adapter or clipboard_sync.WindowsSystemClipboardAdapter()
                current = adapter.read_current()
                if current:
                    sequence = current.get("seq")
                    if sequence is not None:
                        stats["windows_seq"] = int(sequence)
                    if sequence is None or last_win_seq is None or int(sequence) != int(last_win_seq):
                        raw_items.append((current, ""))
            except Exception as exc:
                stats["errors"].append(f"Windows 剪贴板读取失败：{type(exc).__name__}")

    latest_tiez_ms = int(s.get("clipboard_last_tiez_ts_ms") or 0)
    seen = set()
    for raw, explicit_source in raw_items:
        stats["scanned"] += 1
        source = _clipboard_raw_source(raw, explicit_source)
        if source not in cfg["sources"] or not cfg["sources"].get(source):
            stats["skipped_disabled"] += 1
            continue
        text = str(raw.get("content") or "").strip()
        digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
        if digest in seen:
            stats["skipped_duplicate"] += 1
            continue
        seen.add(digest)
        if raw.get("adapter") == "tiez":
            latest_tiez_ms = max(latest_tiez_ms, int(raw.get("timestamp_ms") or 0))
        classified = clipboard_sync.classify_clipboard_item(
            text,
            content_type=str(raw.get("content_type") or "text"),
            source_app=str(raw.get("source_app") or ""),
            ignored_domains=list(cfg.get("ignored_domains") or []),
        )
        decision = classified.get("decision")
        if decision == "blocked_sensitive":
            stats["discarded_sensitive"] += 1
            continue
        if decision not in ("knowledge_link", "schedule_notice"):
            stats["discarded_ephemeral"] += 1
            continue
        try:
            # 不在日志中转发原始剪贴板；敏感内容已在上方直接丢弃。
            ingested = pipeline.ingest_smart(
                text,
                store=st,
                source=f"clipboard_{source}",
                log=lambda _msg: None,
            )
            failed = list(ingested.get("failed") or [])
            accepted = bool(ingested.get("ok")) or ingested.get("track") in ("notice", "xianyu")
            if failed or not accepted:
                stats["errors"].append("一条内容未能入库")
                continue
            stats["ingested"] += 1
            if len(stats["results"]) < 20:
                stats["results"].append({"source": source, "decision": decision, "result": ingested})
        except Exception as exc:
            stats["errors"].append(f"自动入库失败：{type(exc).__name__}")

    if latest_tiez_ms > int(s.get("clipboard_last_tiez_ts_ms") or 0):
        config.save_settings({"clipboard_last_tiez_ts_ms": latest_tiez_ms})
    stats["ok"] = not stats["errors"]
    stats["message"] = (
        f"已直接入库 {stats['ingested']} 条；丢弃日常复制 {stats['discarded_ephemeral']} 条、"
        f"敏感文本 {stats['discarded_sensitive']} 条"
    )
    return stats, stats["windows_seq"]


def run_clipboard_auto_tick(
    st: Store | None = None,
    *,
    last_win_seq: int | None = None,
    now_ts: float | None = None,
    tiez_adapter=None,
    win_adapter=None,
) -> tuple[dict | None, int | None]:
    """后台静默轮询一次 TieZ / Windows(搜狗) 剪贴板，过滤隐私后入分拣台。"""
    s = config.load_settings()
    if "clipboard_sync" in s:
        return _auto_ingest_clipboard(
            st or get_store(),
            settings=s,
            tiez_adapter=tiez_adapter,
            win_adapter=win_adapter,
            last_win_seq=last_win_seq,
        )
    cm = s.get("cloud_mobile") if isinstance(s.get("cloud_mobile"), dict) else {}
    clip_cfg = cm.get("clipboard_sync") if isinstance(cm.get("clipboard_sync"), dict) else {}
    if not bool(clip_cfg.get("enabled", True)):
        return None, last_win_seq

    next_win_seq = last_win_seq
    cfg_read_win = bool(clip_cfg.get("read_windows_clipboard", True))
    if win_adapter is not None:
        include_windows = cfg_read_win
    elif cfg_read_win:
        cur_seq = clipboard_sync.WindowsSystemClipboardAdapter().current_sequence()
        if cur_seq > 0 and last_win_seq is not None and cur_seq == last_win_seq:
            include_windows = False
        else:
            include_windows = True
            if cur_seq > 0:
                next_win_seq = cur_seq
    else:
        include_windows = False

    now = float(now_ts if now_ts is not None else time.time())
    saved_wm = int(s.get("clipboard_last_tiez_ts_ms") or 0)
    since_override = int((now - 1800) * 1000) if saved_wm <= 0 else None

    on_link = None
    if bool(clip_cfg.get("auto_ingest_links", False)):
        target_store = st or get_store()

        def on_link(raw_text: str, src: str):
            src_label = "clipboard_sogou" if "sogou" in src else "clipboard_tiez"
            idem = "clip:" + hashlib.sha1(raw_text.encode("utf-8")).hexdigest()[:16]
            target_store.enqueue("ingest", {"input": raw_text, "source": src_label}, idem=idem)
            _wake.set()

    res = clipboard_sync.sync_clipboard_to_triage(
        get_triage_store(),
        s,
        limit=40,
        dry_run=False,
        include_windows=include_windows,
        since_ms_override=since_override,
        tiez_adapter=tiez_adapter,
        win_adapter=win_adapter,
        on_knowledge_link=on_link,
    )
    if res.get("windows_seq"):
        next_win_seq = int(res["windows_seq"])

    latest_tiez = int(res.get("latest_ts_ms") or 0)
    if saved_wm <= 0:
        target_wm = max(latest_tiez, int(now * 1000))
        config.save_settings({"clipboard_last_tiez_ts_ms": target_wm})
    elif latest_tiez > saved_wm:
        config.save_settings({"clipboard_last_tiez_ts_ms": latest_tiez})

    if res.get("inserted_pending", 0) > 0:
        app_log(
            f"后台剪贴板自动捕获：{res['inserted_pending']} 条待分拣"
            f"（搜狗跨端 {res.get('sogou_synced', 0)} 条，拦截敏感 {res.get('blocked_sensitive', 0)} 条）"
        )
    return res, next_win_seq


def _worker_loop():
    st = get_store()
    recovered = st.recover_stale_jobs()
    if recovered:
        app_log(f"启动恢复了 {recovered} 个上次未完成的队列任务")
    last_auto_sync = time.time() - 60  # 启动后先给界面留1分钟安静期，不抢资源
    last_dm_drip = time.time() - 150   # 若有未收录的持久化私信历史，启动后约 90 秒即开始温和滴灌
    last_clip_poll = 0.0
    last_win_clip_seq = None
    last_cloud_pull = 0.0
    while not _stop_event.is_set():
        job = None
        try:
            job = st.claim_job()
        except Exception as e:
            app_log(f"队列读取异常：{e}")
        if job:
            _execute_job(st, job)
            continue

        # 连续分批全量同步续跑器：当用户开启「按批全量同步」且冷却期满，自动按设置批量（20/40/80）续跑下一批
        cont_due = None
        with _state_lock:
            if _continuous_dm_plan["active"] and _continuous_dm_plan["next_at"] > 0 and time.time() >= _continuous_dm_plan["next_at"]:
                if not channels.is_continuous_sync_stopped():
                    cont_due = (str(_continuous_dm_plan["contact"] or ""), int(_continuous_dm_plan["batch_round"] or 2))
                    _continuous_dm_plan["next_at"] = 0.0
                else:
                    _continuous_dm_plan["active"] = False
                    _continuous_dm_plan["next_at"] = 0.0
        if cont_due:
            c_contact, c_round = cont_due
            enqueue_job(
                "sync_lane",
                {"lane": "douyin_dm", "title_hint": c_contact, "continuous": True, "batch_round": c_round},
                idem=f"cont-dm:{c_contact or 'all'}:{c_round}",
            )
            continue

        s = config.load_settings()
        manual_quiet = (time.time() - _last_manual_activity) >= 90.0
        poll_sec = float(s.get("poll_minutes") or 0) * 60
        if manual_quiet and poll_sec > 0 and (time.time() - last_auto_sync >= poll_sec):
            enqueue_job("sync_all", {}, idem="auto-sync-all")
            last_auto_sync = time.time()

        # 持续性温和历史滴灌：手动操作优先，仅在手动空闲 >= 90 秒后才自动滴灌，绝不和手点冲突
        col_mode = str((s.get("collection_policy") or {}).get("mode") or "full_history")
        if manual_quiet and col_mode == "full_history" and (time.time() - last_dm_drip >= 240.0):
            last_dm_drip = time.time()
            try:
                dm_health = (st.list_channel_health() or {}).get("douyin_dm") or {}
                if dm_health.get("state") not in ("login_required", "risk_stopped"):
                    pending_dm = channels.count_pending_dm_drip(st)
                    if pending_dm > 0:
                        enqueue_job(
                            "sync_lane",
                            {"lane": "douyin_dm", "limit": 6, "drip": True},
                            idem="auto-drip-douyin-dm",
                        )
            except Exception as e:
                app_log(f"历史滴灌检查跳过：{e}")

        # 检查本地收件箱文件夹是否有新文件
        ch = s.get("channels") or {}
        if ch.get("folder_watch", True):
            try:
                has_files = any(
                    p.is_file() and not p.name.startswith(".")
                    for p in config.INBOX_DIR.iterdir()
                )
                if has_files:
                    enqueue_job("sync_lane", {"lane": "folder_watch"}, idem="inbox-folder")
            except Exception:
                pass

        now_ts = time.time()
        if now_ts - last_clip_poll >= 15.0:
            last_clip_poll = now_ts
            try:
                _, last_win_clip_seq = run_clipboard_auto_tick(
                    st, last_win_seq=last_win_clip_seq, now_ts=now_ts
                )
            except Exception:
                pass

        cm = s.get("cloud_mobile") if isinstance(s.get("cloud_mobile"), dict) else {}
        if (
            cm.get("sync_enabled")
            and (cm.get("worker_url") or "").strip()
            and (cm.get("bearer_token") or "").strip()
            and (now_ts - last_cloud_pull >= 60.0)
        ):
            last_cloud_pull = now_ts
            enqueue_job("cloud_pull", {}, idem="auto-cloud-pull")

        _wake.wait(timeout=2.0)
        _wake.clear()


_WEWE_RSS_CACHE = {"alive": False, "checked_at": 0.0, "checking": False}


def _check_wewe_rss() -> bool:
    """非阻塞毫秒级返回 WeWe-RSS 在线状态（后台每 60 秒异步探测一次，绝不卡死 Windows TCP 2s 超时）。"""
    now = time.time()
    if now - _WEWE_RSS_CACHE["checked_at"] > 60.0 and not _WEWE_RSS_CACHE["checking"]:
        _WEWE_RSS_CACHE["checking"] = True

        def _probe():
            alive = False
            try:
                import socket
                with socket.create_connection(("127.0.0.1", 4000), timeout=0.2):
                    alive = True
            except Exception:
                alive = False
            _WEWE_RSS_CACHE["alive"] = alive
            _WEWE_RSS_CACHE["checked_at"] = time.time()
            _WEWE_RSS_CACHE["checking"] = False

        threading.Thread(target=_probe, daemon=True, name="khub-wewe-probe").start()
    return bool(_WEWE_RSS_CACHE["alive"])


def _build_health_alerts(st: Store, s: dict, ws: dict) -> list[dict]:
    """生成顶部温和内联提示条（仅当模型欠费/缺Key 或 已开启渠道掉线时出现）。"""
    alerts = []
    if not (s.get("llm_api_key") or "").strip():
        alerts.append({
            "kind": "llm",
            "level": "warn",
            "message": "尚未配置大模型 API Key，目前仅启用本地转写与启发式初筛",
            "action_label": "前往设置模型",
            "action_target": "settings",
        })
    else:
        # 检查最近一条记录是否有欠费/401 错误
        last_err = (ws.get("last_error") or "")
        if any(k in last_err for k in ("Arrearage", "欠费", "余额不足", "401", "402", "API Key")):
            alerts.append({
                "kind": "llm",
                "level": "warn",
                "message": "当前 AI 模型接口余额不足或密钥失效，AI 脱水与工作台核查已暂停",
                "action_label": "前往更换 Key",
                "action_target": "settings",
            })
    health = st.list_channel_health()
    ch_cfg = s.get("channels") or {}
    expired_names = []
    for m in channels.CHANNEL_META:
        if ch_cfg.get(m["setting_key"], False):
            h = health.get(m["key"]) or {}
            if h.get("state") == "login_required":
                expired_names.append(m["title"])
    if expired_names:
        alerts.append({
            "kind": "channel",
            "level": "info",
            "message": f"{'、'.join(expired_names[:2])} 登录已过期",
            "action_label": "去扫码重连",
            "action_target": "channels",
        })
    return alerts


class FastThreadingHTTPServer(ThreadingHTTPServer):
    """跳过标准库 HTTPServer.server_bind 中的 socket.getfqdn 反向 DNS 阻塞，实现毫秒级启动。"""
    allow_reuse_address = True

    def server_bind(self):
        socketserver.TCPServer.server_bind(self)
        self.server_name = "127.0.0.1"
        self.server_port = self.server_address[1]


class KHubHandler(BaseHTTPRequestHandler):
    server_version = f"KnowledgeStudio/{__version__}"

    def log_message(self, fmt, *args):
        pass  # 保持后台安静，不刷控制台

    def _send_json(self, obj, code: int = 200):
        raw = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(raw)

    def _send_file(self, path: Path, content_type: str):
        if not path.is_file():
            self.send_error(404)
            return
        data = path.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        self.wfile.write(data)

    def _read_json(self) -> dict:
        length = int(self.headers.get("Content-Length") or 0)
        if length <= 0:
            return {}
        raw = self.rfile.read(min(length, 60 * 1024 * 1024))
        return json.loads(raw.decode("utf-8"))

    def _authorized(self):
        if not _ipc_token:
            return True
        supplied = self.headers.get("X-Zhishu-Token", "")
        if _actual_lan_access:
            path = self.path.split("?", 1)[0]
            if path == "/api/shutdown":
                return hmac.compare_digest(supplied, _ipc_token) and self.client_address[0] in ("127.0.0.1", "::1")
            return True
        return hmac.compare_digest(supplied, _ipc_token)

    # ---------------------------------------------------------- GET
    def do_GET(self):
        if not self._authorized():
            return self._send_json({"error": "forbidden"}, 403)
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        qs = urllib.parse.parse_qs(parsed.query)
        q1 = lambda k, d=None: (qs.get(k) or [d])[0]

        if path in ("/", "/index.html"):
            return self._send_file(STATIC_DIR / "index.html", "text/html; charset=utf-8")
        if path == "/static/styles.css":
            return self._send_file(STATIC_DIR / "styles.css", "text/css; charset=utf-8")
        if path == "/static/tour.css":
            return self._send_file(STATIC_DIR / "tour.css", "text/css; charset=utf-8")
        if path == "/static/v21_views.css":
            return self._send_file(STATIC_DIR / "v21_views.css", "text/css; charset=utf-8")
        if path == "/static/v22_views.css":
            return self._send_file(STATIC_DIR / "v22_views.css", "text/css; charset=utf-8")
        if path == "/static/app.js":
            return self._send_file(STATIC_DIR / "app.js", "application/javascript; charset=utf-8")
        if path == "/static/brand_icons.js":
            return self._send_file(STATIC_DIR / "brand_icons.js", "application/javascript; charset=utf-8")
        if path == "/static/tour.js":
            return self._send_file(STATIC_DIR / "tour.js", "application/javascript; charset=utf-8")
        if path == "/static/v21_views.js":
            return self._send_file(STATIC_DIR / "v21_views.js", "application/javascript; charset=utf-8")
        if path == "/static/v22_views.js":
            return self._send_file(STATIC_DIR / "v22_views.js", "application/javascript; charset=utf-8")
        if path == "/static/brand-icon.svg":
            return self._send_file(STATIC_DIR / "brand-icon.svg", "image/svg+xml; charset=utf-8")
        if path == "/favicon.ico":
            return self._send_file(ICON_PATH, "image/x-icon")

        if path.startswith("/vault/"):
            # 仅暴露 VAULT_DIR 内的真实文件；resolve 同时阻止 .. 与符号链接逃逸。
            try:
                vault_root = config.VAULT_DIR.resolve()
                relative = urllib.parse.unquote(path[len("/vault/"):])
                target = (vault_root / relative).resolve()
            except (OSError, ValueError):
                return self._send_json({"error": "无效的 Vault 路径"}, 400)
            if target == vault_root or vault_root not in target.parents:
                return self._send_json({"error": "Vault 路径越界"}, 403)
            mime = "video/mp4" if target.suffix.lower() == ".mp4" else (
                mimetypes.guess_type(str(target))[0] or "application/octet-stream"
            )
            return self._send_file(target, mime)

        if path.startswith("/api/assets/"):
            rest = path[len("/api/assets/"):]
            parts = rest.split("/", 1)
            if len(parts) != 2:
                return self._send_json({"error": "无效的资产路径"}, 404)
            rid = urllib.parse.unquote(parts[0])
            fname = urllib.parse.unquote(parts[1])
            asset_path = media_frames.resolve_vault_asset_path(
                rid, fname, assets_root=config.VAULT_DIR / "assets"
            )
            if asset_path is None:
                return self._send_json({"error": "资产不存在或路径非法"}, 404)
            ext = asset_path.suffix.lower()
            mime = {
                ".webp": "image/webp",
                ".jpg": "image/jpeg",
                ".jpeg": "image/jpeg",
                ".png": "image/png",
            }.get(ext, "application/octet-stream")
            return self._send_file(asset_path, mime)

        if path == "/api/ping":
            return self._send_json({"ok": True, "app": "zhishu", "version": __version__, "protocol": 1, "pid": os.getpid(), "port": _actual_port, "lan_access": _actual_lan_access})

        st = get_store()
        try:

            # ---- V2.2 方向 A：混合语义模糊检索
            if path == "/api/search":
                query = str(q1("q", "") or "")
                limit = max(1, min(200, int(q1("limit", "20") or 20)))
                results = semantic_search.hybrid_search(
                    st,
                    query,
                    platform=str(q1("platform", "") or ""),
                    category=str(q1("category", "") or ""),
                    limit=limit,
                    settings=config.load_settings(),
                )
                return self._send_json({
                    "ok": True, "query": query, "items": results, "count": len(results),
                })

            # ---- V2.2 方向 B：本地只读 IM 会话规则
            if path == "/api/im/rules":
                return self._send_json({"ok": True, "items": im_bridge.list_chat_rules(st)})

            # ---- V2.2 方向 C：跨平台算法偏差审计
            if path == "/api/algo/audit":
                days = max(1, min(3650, int(q1("days", "30") or 30)))
                audit = algo_flywheel.audit_algorithm_drift(
                    st,
                    user_profile=user_profile.load_cached_user_profile(st),
                    days=days,
                )
                return self._send_json({"ok": True, **audit})

            # ---- V2.2 方向 D：通用生活实践闭环（含自定义栏目、可学视频清单、单品清单与 SKILL.md 导出）
            if path == "/api/life/domains":
                life_guides.load_custom_domains(st)
                con = life_guides.ensure_life_tables(st)
                counts = {
                    str(row["domain"]): int(row["count"])
                    for row in con.execute(
                        "SELECT domain, COUNT(*) AS count FROM life_entries GROUP BY domain"
                    ).fetchall()
                }
                domains = []
                for template in life_guides.list_domain_templates():
                    count = counts.get(template["domain"], 0)
                    domains.append({**template, "entry_count": count, "record_count": count})
                return self._send_json({"ok": True, "domains": domains})

            if path == "/api/life/guide":
                life_guides.load_custom_domains(st)
                domain = str(q1("domain", "wardrobe") or "wardrobe")
                study = life_guides.list_domain_study_videos(st, domain, limit=24)
                return self._send_json({
                    "ok": True,
                    "domain": domain,
                    "guide": life_guides.get_domain_guide(st, domain),
                    "entries": life_guides.list_life_entries(st, domain, limit=30),
                    "study_videos": study.get("videos") or [],
                    "shop_items": study.get("shop_items") or [],
                })

            if path == "/api/life/study_videos":
                domain = str(q1("domain", "wardrobe") or "wardrobe")
                limit = max(1, min(60, int(q1("limit", "24") or 24)))
                return self._send_json({"ok": True, **life_guides.list_domain_study_videos(st, domain, limit=limit)})

            if path == "/api/life/export_skill":
                domain = str(q1("domain", "wardrobe") or "wardrobe")
                md = life_guides.export_domain_skill_markdown(st, domain)
                return self._send_json({"ok": True, "domain": domain, "filename": f"zhishu-{domain}-SKILL.md", "markdown": md})

            if path == "/api/cover_proxy":
                raw_url = str(q1("url", "") or "").strip()
                parsed_u = urllib.parse.urlparse(raw_url)
                host = (parsed_u.hostname or "").lower()
                if parsed_u.scheme not in ("http", "https") or not any(host == suf or host.endswith(suf) for suf in _COVER_PROXY_ALLOWED_SUFFIXES):
                    return self._send_json({"ok": False, "error": "不允许的封面域名"}, 400)
                referer = "https://www.bilibili.com/" if "hdslb.com" in host else ("https://www.douyin.com/" if ("douyin" in host or "byteimg" in host) else "")
                headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/126.0.0.0 Safari/537.36"}
                if referer:
                    headers["Referer"] = referer
                try:
                    req_c = urllib.request.Request(raw_url, headers=headers)
                    with urllib.request.urlopen(req_c, timeout=8) as resp_c:
                        data_c = resp_c.read(4 * 1024 * 1024)
                        ctype_c = resp_c.headers.get("Content-Type") or "image/jpeg"
                    self.send_response(200)
                    self.send_header("Content-Type", ctype_c)
                    self.send_header("Cache-Control", "public, max-age=86400")
                    self.send_header("Content-Length", str(len(data_c)))
                    self.end_headers()
                    self.wfile.write(data_c)
                    return
                except Exception:
                    self.send_response(404)
                    self.end_headers()
                    return

            if path == "/api/adapters/hotfix/status":
                from . import adapter_updater
                return self._send_json(adapter_updater.status())
            if path == "/api/telemetry/status":
                from . import telemetry
                return self._send_json(telemetry.status())

            if path == "/api/summary":
                s = config.load_settings()
                stats = st.dashboard_stats()
                with _state_lock:
                    ws = dict(_worker_state)
                    ws["continuous_sync"] = dict(_continuous_dm_plan)
                ws["sync_progress"] = channels.get_sync_progress()
                try:
                    ws["queued_jobs"] = len(st.list_jobs(status="pending", limit=100))
                except Exception:
                    ws["queued_jobs"] = 0
                alerts = _build_health_alerts(st, s, ws)
                return self._send_json({
                    "stats": stats,
                    "worker": ws,
                    "alerts": alerts,
                    "lan_url": f"http://{_lan_ip()}:{_actual_port}/" if _actual_lan_access else "",
                    "vault_dir": str(config.VAULT_DIR),
                    "has_llm_key": bool((s.get("llm_api_key") or "").strip()),
                    "onboarding_done": bool(s.get("onboarding_done", False)),
                    "demo_count": st.demo_count(),
                })

            if path == "/api/briefing":
                s = config.load_settings()
                stats = st.dashboard_stats()
                step_map = st.record_step_counts()
                # 1) 今日精选 15 秒速读卡（优先高密未读，不含词汇子库与噪音）
                picks_raw = st.list_records(exclude_low=True, vocab_mode="exclude", unread_only=True, limit=6)
                picks = []
                for r in picks_raw:
                    rd = r.to_dict(include_transcript=False)
                    rd["progress"] = step_map.get(r.record_id) or {"steps_total": 0, "steps_done": 0, "deliverables": 0}
                    picks.append(_enrich_record_dict(rd))
                # 2) 正在推进的落地课题
                wb_raw = st.list_records(workbench_state="open_wb", vocab_mode="exclude", limit=8)
                active_tasks = []
                for r in wb_raw:
                    rd = r.to_dict(include_transcript=False)
                    rd["progress"] = step_map.get(r.record_id) or {"steps_total": 0, "steps_done": 0, "deliverables": 0}
                    active_tasks.append(_enrich_record_dict(rd))
                # 3) 底部可展开抽查的低密水文折叠列表
                low_raw = st.list_records(tier="low", vocab_mode="exclude", limit=30)
                folded_low = [_enrich_record_dict(r.to_dict(include_transcript=False)) for r in low_raw]
                with _state_lock:
                    ws = dict(_worker_state)
                return self._send_json({
                    "stats": stats,
                    "picks": picks,
                    "active_tasks": active_tasks,
                    "folded_low": folded_low,
                    "xianyu_matched": st.list_xianyu_watches(status="matched"),
                    "alerts": _build_health_alerts(st, s, ws),
                    "demo_count": st.demo_count(),
                })

            if path == "/api/kanban":
                step_map = st.record_step_counts()
                cols = {}
                for col_key in ("inbox", "active", "archived"):
                    rows = st.list_records(workbench_state=col_key, vocab_mode="exclude", limit=80)
                    enriched = []
                    for r in rows:
                        rd = r.to_dict(include_transcript=False)
                        rd["progress"] = step_map.get(r.record_id) or {"steps_total": 0, "steps_done": 0, "deliverables": 0}
                        enriched.append(_enrich_record_dict(rd))
                    cols[col_key] = enriched
                return self._send_json(cols)

            if path == "/api/gtd/overview":
                aid = q1("area_id")
                return self._send_json(st.gtd_overview(
                    context_filter=q1("context", ""),
                    area_id=int(aid) if (aid and aid.isdigit()) else None,
                    energy_filter=q1("energy", ""),
                ))

            if path == "/api/gtd/tasks":
                pid = q1("project_id")
                return self._send_json({
                    "items": st.list_gtd_tasks(
                        status=q1("status"),
                        project_id=int(pid) if (pid and pid.isdigit()) else None,
                    )
                })

            if path == "/api/xianyu/watches":
                return self._send_json({"items": st.list_xianyu_watches(status=q1("status"))})

            if path == "/api/records":
                rows = st.list_records(
                    tier=q1("tier"),
                    platform=q1("platform"),
                    source=q1("source"),
                    content_type=q1("content_type"),
                    horizon_dim=q1("horizon_dim"),
                    workbench_state=q1("workbench_state"),
                    category=q1("category"),
                    tag=q1("tag"),
                    q=q1("q"),
                    starred_only=q1("starred") == "1",
                    exclude_low=q1("exclude_low") == "1",
                    vocab_mode=q1("vocab_mode", "exclude"),
                    unread_only=q1("unread_only") == "1",
                    limit=int(q1("limit", "100")),
                    offset=int(q1("offset", "0")),
                )
                step_map = st.record_step_counts()
                items = []
                for r in rows:
                    rd = r.to_dict(include_transcript=False)
                    rd["progress"] = step_map.get(r.record_id) or {"steps_total": 0, "steps_done": 0, "deliverables": 0}
                    items.append(_enrich_record_dict(rd))
                return self._send_json({
                    "items": items,
                    "count": len(items),
                })

            if path in ("/api/record", "/api/workbench/detail"):
                rid = q1("id", "")
                rid = rid or q1("record_id", "")
                rec = st.get(rid, with_segments=True)
                if not rec:
                    return self._send_json({"error": "记录不存在"}, 404)
                return self._send_json(_record_detail_payload(st, rec))

            if path == "/api/steps":
                return self._send_json({
                    "items": st.list_action_steps(record_id=q1("record_id"), status=q1("status")),
                })

            if path == "/api/deliverables":
                return self._send_json({
                    "items": st.list_deliverables(record_id=q1("record_id"), limit=int(q1("limit", "40"))),
                })

            if path == "/api/topics":
                return self._send_json(weaver.build_topic_clusters(st))

            if path == "/api/channels/dm_conversations":
                want_refresh = q1("refresh", "0") in ("1", "true", "yes")
                want_bg = q1("bg", "0") in ("1", "true", "yes")
                if not hasattr(channels, "_DM_BG_STATE"):
                    channels._DM_BG_STATE = {"running": False, "last_ok_at": 0.0, "error": ""}
                bg_state = channels._DM_BG_STATE

                # 显式同步刷新（refresh=1 且未指定 bg=1）：保持既有同步接口契约并落盘最新缓存
                if want_refresh and not want_bg:
                    sync_res = channels.get_douyin_dm_conversations(
                        refresh=True, settings=config.load_settings(), log=app_log,
                    )
                    fresh_live = [
                        x for x in (sync_res.get("items") or [])
                        if isinstance(x, dict) and not x.get("configured_only")
                    ]
                    if fresh_live and not sync_res.get("degraded"):
                        bg_state["last_ok_at"] = time.time()
                        bg_state["error"] = ""
                        try:
                            st.set_channel_health("douyin_dm", "ok", f"已读取 {len(fresh_live)} 个私信联系人")
                            st.set_meta("douyin_dm_contacts_cache", json.dumps(fresh_live[:80], ensure_ascii=False))
                        except Exception:
                            pass
                    return self._send_json(sync_res)

                # 1) 毫秒级读取内存或 SQLite 持久化联系人缓存（SWR 模式，绝不阻塞页面秒开）
                s_now = config.load_settings()
                _s, rule_map, whitelist = channels._douyin_dm_settings(s_now)
                configured_title = str((s_now.get("channels") or {}).get("douyin_dm_title") or "").strip()
                with channels._DM_CACHE_LOCK:
                    mem_items = [dict(x) for x in (channels._DM_CONVERSATION_CACHE.get("items") or [])]
                    mem_loaded_at = float(channels._DM_CONVERSATION_CACHE.get("loaded_at") or 0.0)
                if not mem_items:
                    try:
                        raw_cached = st.get_meta("douyin_dm_contacts_cache")
                        if raw_cached:
                            parsed_cached = json.loads(raw_cached) if isinstance(raw_cached, str) else list(raw_cached)
                            if isinstance(parsed_cached, list) and parsed_cached:
                                mem_items = [dict(x) for x in parsed_cached if isinstance(x, dict)]
                                with channels._DM_CACHE_LOCK:
                                    if not channels._DM_CONVERSATION_CACHE.get("items"):
                                        channels._DM_CONVERSATION_CACHE.update(items=mem_items, loaded_at=time.time() - 660)
                    except Exception:
                        pass

                # 2) 若请求刷新、或缓存超过 10 分钟、或尚无任何联系人，启动后台单实例静默刷新
                cache_stale = (time.time() - mem_loaded_at) > 600.0
                if (want_refresh or want_bg or cache_stale or not mem_items) and not bg_state["running"]:
                    bg_state["running"] = True
                    bg_state["error"] = ""

                    def _bg_refresh_contacts():
                        try:
                            fresh_res = channels.get_douyin_dm_conversations(
                                refresh=True, settings=config.load_settings(), log=app_log,
                            )
                            fresh_live = [
                                x for x in (fresh_res.get("items") or [])
                                if isinstance(x, dict) and not x.get("configured_only")
                            ]
                            if fresh_live and not fresh_res.get("degraded"):
                                bg_state["last_ok_at"] = time.time()
                                try:
                                    st_bg = Store()
                                    try:
                                        st_bg.set_channel_health("douyin_dm", "ok", f"已读取 {len(fresh_live)} 个私信联系人")
                                        st_bg.set_meta("douyin_dm_contacts_cache", json.dumps(fresh_live[:80], ensure_ascii=False))
                                    finally:
                                        st_bg.close()
                                except Exception:
                                    pass
                            elif fresh_res.get("error"):
                                bg_state["error"] = str(fresh_res.get("error") or "")[:200]
                        except Exception as exc:
                            bg_state["error"] = str(exc)[:200]
                        finally:
                            bg_state["running"] = False

                    threading.Thread(target=_bg_refresh_contacts, daemon=True, name="khub-dm-contacts-swr").start()

                # 3) 组装当前立即可用的联系人列表 + 关联已持久化视频条数
                norm_fn = lambda s: re.sub(r"\s+", "", str(s or "")).replace("(", "（").replace(")", "）")
                by_title = {}
                for idx, item in enumerate(mem_items):
                    t = str(item.get("title") or item.get("name") or "").strip()
                    if t:
                        by_title[t] = {**item, "title": t, "index": item.get("index", item.get("i", idx))}
                for t in [*rule_map, *whitelist, configured_title]:
                    if t and t not in by_title:
                        by_title[t] = {"title": t, "index": None, "configured_only": True}

                # 一次性拉出库里所有已收录抖音 aweme_id，快速算出每个联系人「已拉取 / 共」
                ingested_aids = set()
                try:
                    for (rid,) in st.con.execute("SELECT record_id FROM records WHERE platform='douyin'"):
                        s_rid = str(rid or "")
                        if s_rid.startswith("douyin_"):
                            ingested_aids.add(s_rid[7:])
                except Exception:
                    pass
                out_items = []
                for t, item in by_title.items():
                    rule = rule_map.get(t) or ("auto" if t in whitelist else "manual")
                    cnt = int(item.get("count") or 0)
                    pulled_cnt = 0
                    try:
                        raw_idx = st.get_meta(f"dm_index:{norm_fn(t)}")
                        if raw_idx:
                            arr_idx = json.loads(raw_idx)
                            if isinstance(arr_idx, list):
                                cnt = max(cnt, len(arr_idx))
                                pulled_cnt = sum(1 for x in arr_idx if isinstance(x, dict) and str(x.get("aweme_id") or "") in ingested_aids)
                    except Exception:
                        pass
                    out_items.append({
                        **item,
                        "count": cnt,
                        "ingested_count": pulled_cnt,
                        "rule": rule,
                        "rule_label": channels._DM_RULE_LABELS.get(rule, rule),
                        "auto": rule == "auto",
                    })
                return self._send_json({
                    "ok": True,
                    "items": out_items,
                    "conversations": out_items,
                    "rules": rule_map,
                    "dm_whitelist": whitelist,
                    "cached": True,
                    "refreshing": bool(bg_state["running"]),
                    "degraded": bool(bg_state["error"] and not mem_items),
                    "error": bg_state["error"] if not mem_items else "",
                })

            if path == "/api/channels/dm_messages":
                contact = str(q1("contact", "") or "").strip()
                refresh = q1("refresh", "0") in ("1", "true", "yes")
                full_scan = q1("full", "0") in ("1", "true", "yes")
                scrolls = max(0, min(250, int(q1("scrolls", "0") or 0)))
                limit = max(1, min(5000, int(q1("limit", "5000") or 5000)))
                if not contact:
                    return self._send_json({"ok": False, "error": "请指定联系人名称", "items": []}, 400)
                norm = lambda s: re.sub(r"\s+", "", str(s or "")).replace("(", "（").replace(")", "）")
                norm_contact = norm(contact)
                meta_key = f"dm_index:{norm_contact}"
                if not hasattr(channels, "_DM_SCAN_STATE"):
                    channels._DM_SCAN_STATE = {}
                # 1) 先查本地库里该联系人已收录的私信视频
                db_rows = st.list_records(platform="douyin", limit=1000)
                db_by_aid = {}
                for r in db_rows:
                    if r.source != "douyin_dm":
                        continue
                    ex = r.extra if isinstance(r.extra, dict) else {}
                    sender = str(ex.get("dm_sender") or "")
                    if sender and norm_contact not in norm(sender) and norm(sender) not in norm_contact:
                        continue
                    aid = str(ex.get("aweme_id") or r.record_id.replace("douyin_", ""))
                    rd = _enrich_record_dict(r.to_dict(include_transcript=False))
                    raw_t = str(rd.get("title") or "").strip()
                    if any(m in raw_t for m in ("已保留画面分镜", "视觉理解暂不可用")):
                        raw_t = f"私信视频（ID尾号 {aid[-6:]}）"
                    db_by_aid[aid] = {
                        "aweme_id": aid,
                        "record_id": r.record_id,
                        "ingested": True,
                        "title": raw_t or f"抖音视频 {aid}",
                        "summary": rd.get("tldr_one_liner") or rd.get("one_liner") or rd.get("summary") or "",
                        "dm_note": str(ex.get("dm_note") or ""),
                        "dm_sender": sender or contact,
                        "cover": str(ex.get("cover") or rd.get("cover") or ""),
                        "source_url": r.source_url or f"https://www.douyin.com/video/{aid}",
                        "created_at": r.created_at or "",
                    }
                # 2) 读取持久化断点索引（重启不丢）
                def _load_persisted():
                    try:
                        raw_idx = st.get_meta(meta_key)
                        if raw_idx:
                            return json.loads(raw_idx) if isinstance(raw_idx, str) else list(raw_idx)
                    except Exception:
                        pass
                    return []

                def _merge_save_batch(new_items):
                    cur = _load_persisted()
                    by_id = {str(x.get("aweme_id") or ""): x for x in cur if isinstance(x, dict) and x.get("aweme_id")}
                    for x in (new_items or []):
                        aid = str(x.get("aweme_id") or "").strip()
                        if aid:
                            if aid in by_id:
                                if not by_id[aid].get("dm_note") and x.get("dm_note"):
                                    by_id[aid]["dm_note"] = x["dm_note"]
                                if not by_id[aid].get("title") and x.get("title"):
                                    by_id[aid]["title"] = x["title"]
                            else:
                                by_id[aid] = x
                    merged_list = list(by_id.values())
                    merged_list.sort(key=lambda x: int(x["aweme_id"]) if str(x.get("aweme_id", "")).isdigit() else 0, reverse=True)
                    try:
                        st.set_meta(meta_key, json.dumps(merged_list[:10000], ensure_ascii=False))
                    except Exception:
                        pass
                    return merged_list

                persisted_live = _load_persisted()
                live_err = ""
                scan_state = channels._DM_SCAN_STATE.get(norm_contact) or {}
                if full_scan:
                    # 后台慢速全量翻页建索引（每翻一页实时持久化，不阻塞 HTTP）
                    if not scan_state.get("running"):
                        from .adapters import douyin as dy_ad
                        channels._DM_SCAN_STATE[norm_contact] = {"running": True, "error": "", "started_at": time.time()}
                        def _bg_full():
                            try:
                                def _on_batch(raw_pb, sender_name):
                                    batch = dy_ad.extract_dm_share_items(raw_pb, default_sender=sender_name)
                                    if batch:
                                        _merge_save_batch(batch)
                                items_all = dy_ad.fetch_dm_share_items(
                                    limit=10000,
                                    log=app_log,
                                    title_hint=contact,
                                    interactive=False,
                                    allow_multi_sender=True,
                                    max_scrolls=250,
                                    isolated=True,
                                    on_batch=_on_batch,
                                )
                                _merge_save_batch(items_all)
                                channels._DM_SCAN_STATE[norm_contact] = {"running": False, "error": "", "finished_at": time.time()}
                            except Exception as exc:
                                channels._DM_SCAN_STATE[norm_contact] = {"running": False, "error": str(exc)[:220], "finished_at": time.time()}
                        threading.Thread(target=_bg_full, daemon=True, name=f"khub-dm-full-{norm_contact[:8]}").start()
                    scan_state = channels._DM_SCAN_STATE.get(norm_contact) or {}
                elif refresh or scrolls > 0:
                    from .adapters import douyin as dy_ad
                    box = {"items": [], "err": None}
                    def _fetch_live():
                        try:
                            box["items"] = dy_ad.fetch_dm_share_items(
                                limit=max(limit, 1000),
                                log=app_log,
                                title_hint=contact,
                                interactive=False,
                                allow_multi_sender=True,
                                max_scrolls=scrolls,
                                isolated=True,
                            )
                        except Exception as exc:
                            box["err"] = exc
                    th = threading.Thread(target=_fetch_live, daemon=True, name="khub-dm-messages")
                    th.start()
                    th.join(timeout=max(50, 40 + scrolls * 6))
                    if box["err"] is not None:
                        live_err = str(box["err"])[:220]
                    else:
                        persisted_live = _merge_save_batch(box["items"] or [])
                if not live_err and scan_state.get("error"):
                    live_err = str(scan_state.get("error") or "")
                cached_live = persisted_live
                merged = []
                seen = set()
                for it in cached_live:
                    aid = str(it.get("aweme_id") or "").strip()
                    if not aid or aid in seen:
                        continue
                    seen.add(aid)
                    if aid in db_by_aid:
                        row = dict(db_by_aid[aid])
                        if not row.get("dm_note") and it.get("dm_note"):
                            row["dm_note"] = str(it.get("dm_note") or "")
                        merged.append(row)
                    else:
                        merged.append({
                            "aweme_id": aid,
                            "record_id": f"douyin_{aid}",
                            "ingested": False,
                            "title": str(it.get("title") or "").strip() or f"未收录分享（ID尾号 {aid[-6:]}）",
                            "summary": "",
                            "dm_note": str(it.get("dm_note") or ""),
                            "dm_sender": str(it.get("dm_sender") or contact),
                            "cover": "",
                            "source_url": f"https://www.douyin.com/video/{aid}",
                            "created_at": str(it.get("published_at") or it.get("collected_at") or ""),
                        })
                for aid, row in db_by_aid.items():
                    if aid not in seen:
                        seen.add(aid)
                        merged.append(row)
                return self._send_json({
                    "ok": not live_err or bool(merged),
                    "contact": contact,
                    "items": merged[:limit],
                    "total_indexed": len(merged),
                    "live_count": len(cached_live),
                    "ingested_count": sum(1 for x in merged if x.get("ingested")),
                    "scanning": bool(scan_state.get("running")),
                    "error": live_err,
                })

            if path == "/api/channels/preview":
                try:
                    preview = _channel_preview_payload(
                        st,
                        str(q1("platform", "") or ""),
                        str(q1("sub", "") or ""),
                        limit=max(1, min(100, int(q1("limit", "24") or 24))),
                        offset=max(0, int(q1("offset", "0") or 0)),
                    )
                except ValueError as exc:
                    return self._send_json({"ok": False, "error": str(exc)}, 400)
                return self._send_json(preview)

            if path == "/api/channels":
                s = config.load_settings()
                ch_cfg = s.get("channels") or {}
                health = st.list_channel_health()
                plat_status = channels.build_platform_statuses(s, health)
                for m in channels.CHANNEL_META:
                    grp = m.get("group")
                    ps_entry = plat_status.get(grp) if grp else None
                    cur_h = health.get(m["key"])
                    if ps_entry and ps_entry.get("logged_in") and cur_h and cur_h.get("state") == "login_required":
                        health[m["key"]] = {**cur_h, "state": "ok", "message": "平台已连接，等待同步"}
                        try:
                            st.update_channel_health(m["key"], "ok", "平台已连接，等待同步")
                        except Exception:
                            pass
                items = []
                for m in channels.CHANNEL_META:
                    h = health.get(m["key"]) or {"state": "ready", "message": "就绪，等待同步", "last_run_at": "", "stats": {}}
                    items.append({
                        **m,
                        "enabled": bool(ch_cfg.get(m["setting_key"], False)),
                        "health": h,
                    })
                has_bili_cookie = bool((s.get("bilibili_cookie") or "").strip())
                return self._send_json({
                    "channels": items,
                    "wewe_rss_alive": _check_wewe_rss(),
                    "has_bili_cookie": has_bili_cookie,
                    "onboarding_done": bool(s.get("onboarding_done", False)),
                    "platform_status": plat_status,
                    "sync_progress": channels.get_sync_progress(),
                })

            if path == "/api/jobs":
                return self._send_json({"items": st.list_jobs(status=q1("status"), limit=35)})

            if path == "/api/settings":
                s = config.load_settings()
                safe = settings_schema.export_settings_bundle(s, include_secrets=False)["settings"]
                safe["llm_api_key_masked"] = (
                    (s["llm_api_key"][:6] + "••••" + s["llm_api_key"][-4:])
                    if len(s.get("llm_api_key") or "") >= 10 else ("已配置" if s.get("llm_api_key") else "")
                )
                return self._send_json(safe)

            if path == "/api/settings/schema":
                s = config.load_settings()
                safe_all = settings_schema.export_settings_bundle(s, include_secrets=False)["settings"]
                return self._send_json({
                    "schema": settings_schema.get_settings_schema_meta(),
                    "values": {k: safe_all.get(k) for k in settings_schema.CUSTOM_SETTINGS_SCHEMA},
                })

            if path == "/api/taxonomy":
                s = config.load_settings()
                return self._send_json({
                    "categories": taxonomy.list_categories(s),
                    "counts": st.category_counts(),
                    "isolated_vocab": taxonomy.ISOLATED_VOCAB_CATEGORY,
                    "entertainment_category": taxonomy.ENTERTAINMENT_CATEGORY,
                })

            if path == "/api/triage/containers":
                ts = get_triage_store()
                return self._send_json({
                    "items": ts.list_containers(platform=q1("platform"), container_kind=q1("kind")),
                })

            if path == "/api/triage/items":
                ts = get_triage_store()
                return self._send_json({
                    "items": ts.list_items(
                        container_id=q1("container_id"),
                        status=q1("status"),
                        limit=int(q1("limit", "100")),
                    ),
                })

            if path == "/api/triage/summary":
                ts = get_triage_store()
                return self._send_json(ts.summary_counts())

            if path == "/api/cloud/status":
                s = config.load_settings()
                cm = s.get("cloud_mobile") or {}
                client = _build_cloud_client(s)
                return self._send_json({
                    "configured": client.is_configured(),
                    "worker_url": cm.get("worker_url", ""),
                    "sync_enabled": bool(cm.get("sync_enabled", False)),
                    "push_schedule": bool(cm.get("push_schedule", False)),
                })

            if path == "/api/cloud/pairing_qr":
                s = config.load_settings()
                cm = s.get("cloud_mobile") if isinstance(s.get("cloud_mobile"), dict) else {}
                wurl = str(cm.get("worker_url") or "").strip()
                tok = str(cm.get("bearer_token") or "").strip()
                if not wurl or not tok:
                    return self._send_json({"ok": False, "error": "请先保存 Cloudflare 中继地址与 Bearer Token"}, 400)
                uri = pairing.build_pairing_uri(wurl, tok, mode="cloudflare")
                svg = pairing.render_qr_svg(uri, size=200)
                return self._send_json({"ok": True, "uri": uri, "svg": svg})

            if path == "/api/license/status":
                s = config.load_settings()
                return self._send_json({"ok": True, **licensing.get_license_status(s)})

            if path == "/api/clipboard/status":
                s = config.load_settings()
                cm = s.get("cloud_mobile") if isinstance(s.get("cloud_mobile"), dict) else {}
                clip_cfg = cm.get("clipboard_sync") if isinstance(cm.get("clipboard_sync"), dict) else {}
                tz = clipboard_sync.TieZClipboardAdapter(clip_cfg.get("tiez_db_path") or None)
                return self._send_json({
                    "ok": True,
                    "tiez": tz.get_stats(),
                    "sogou": clipboard_sync.probe_sogou_clipboard(),
                    "windows_clipboard_supported": sys.platform == "win32",
                    "last_tiez_ts_ms": int(s.get("clipboard_last_tiez_ts_ms") or 0),
                    "auto_poll_interval_sec": 15,
                    "config": {
                        "enabled": bool(clip_cfg.get("enabled", True)),
                        "read_tiez": bool(clip_cfg.get("read_tiez", True)),
                        "read_windows_clipboard": bool(clip_cfg.get("read_windows_clipboard", True)),
                        "sogou_only": bool(clip_cfg.get("sogou_only", False)),
                        "record_ephemeral_as_ignored": bool(clip_cfg.get("record_ephemeral_as_ignored", True)),
                        "auto_ingest_links": bool(clip_cfg.get("auto_ingest_links", False)),
                        "tiez_db_path": str(clip_cfg.get("tiez_db_path") or ""),
                        "ignored_domains": list(clip_cfg.get("ignored_domains") or []),
                    },
                })

            if path == "/api/clipboard/settings":
                return self._send_json(_clipboard_settings_payload(config.load_settings()))

            if path == "/api/records/blocked":
                limit = max(1, min(500, int(q1("limit", "100") or 100)))
                items = st.list_blocked(limit=limit)
                return self._send_json({"ok": True, "items": items, "count": len(items)})

            if path == "/api/authors":
                plat = (q1("platform", "") or "").strip()
                cat = (q1("category", "") or "").strip()
                limit = max(1, min(500, int(q1("limit", "100") or 100)))
                with_records = q1("with_records", "0") in ("1", "true", "yes")
                authors = st.list_authors(platform=plat, category=cat, limit=limit)
                if with_records:
                    scoped = st.list_records_by_scope(platform=plat, category=cat, limit=500)
                    by_key: dict[tuple[str, str, str], list[dict]] = {}
                    for item in scoped:
                        k = (
                            str(item.get("author") or ""),
                            str(item.get("platform") or ""),
                            str(item.get("category") or ""),
                        )
                        by_key.setdefault(k, []).append(_enrich_record_dict(item))
                    for a in authors:
                        k = (
                            str(a.get("author") or ""),
                            str(a.get("platform") or ""),
                            str(a.get("category") or ""),
                        )
                        a["records"] = by_key.get(k, [])
                return self._send_json({"ok": True, "items": authors, "count": len(authors)})

            if path == "/api/blueprints":
                limit = max(1, min(200, int(q1("limit", "30") or 30)))
                items = st.list_blueprints(limit=limit)
                return self._send_json({"ok": True, "items": items, "count": len(items)})

            if path == "/api/profile":
                refresh = q1("refresh", "0") in ("1", "true", "yes")
                use_llm = q1("use_llm", "0") in ("1", "true", "yes")
                recent_days = max(1, min(365, int(q1("recent_days", "30") or 30)))
                cached = None if (refresh or use_llm) else user_profile.load_cached_user_profile(st)
                if cached is None:
                    prof = user_profile.build_user_profile(
                        st,
                        recent_days=recent_days,
                        use_llm=use_llm,
                    )
                    user_profile.save_user_profile(st, prof)
                    from_cache = False
                else:
                    prof = cached
                    from_cache = True
                return self._send_json({**prof, "ok": True, "cached": from_cache})

            if path == "/api/risk/status":
                guard = RiskGuard(st)
                status_data = guard.status()
                checkpoints = _list_sync_checkpoints(st)
                return self._send_json({
                    "ok": True,
                    **status_data,
                    "risk": status_data,
                    "checkpoints": checkpoints,
                })

            if path == "/api/cruise/briefing":
                date_str = (q1("date", "") or "").strip()
                limit = max(1, min(500, int(q1("limit", "100") or 100)))
                rows = st.list_records(exclude_low=True, vocab_mode="exclude", limit=limit)
                recs = [_enrich_record_dict(r.to_dict(include_transcript=False)) for r in rows]
                md = cruise.generate_daily_briefing_markdown(recs, date_str=date_str)
                return self._send_json({
                    "ok": True,
                    "date": date_str or time.strftime("%Y-%m-%d"),
                    "record_count": len(recs),
                    "markdown": md,
                })

            self._send_json({"error": f"未知路径 {path}"}, 404)
        except Exception as e:
            traceback.print_exc()
            self._send_json({"error": f"{type(e).__name__}: {e}"}, 500)

    # ---------------------------------------------------------- POST
    def do_POST(self):
        if not self._authorized():
            return self._send_json({"error": "forbidden"}, 403)
        path = urllib.parse.urlparse(self.path).path
        st = get_store()
        try:
            body = self._read_json()

            # ---- V2.2 方向 A：增量重建语义索引
            if path == "/api/search/reindex":
                limit = max(1, min(10000, int(body.get("limit") or 100)))
                stats = semantic_search.index_records(
                    st, limit=limit, settings=config.load_settings()
                )
                return self._send_json({"ok": True, **stats})

            # ---- V2.2 方向 B：解析用户主动导出的微信/QQ 内容并只读入库
            if path == "/api/im/import":
                fmt = str(body.get("format") or "").strip().lower()
                content = body.get("content")
                try:
                    if fmt == "weflow_json":
                        envelopes = im_bridge.parse_weflow_export(content)
                        source = str(body.get("source") or "").strip()
                        if source:
                            # source 参与消息哈希，覆盖来源时必须重新构造信封。
                            envelopes = [
                                im_bridge.MessageEnvelope.from_dict({
                                    **env, "source": source, "msg_hash": "",
                                }).to_dict()
                                for env in envelopes
                            ]
                    elif fmt == "text":
                        if not isinstance(content, str):
                            raise TypeError("format=text 时 content 必须是字符串")
                        envelopes = im_bridge.parse_wechat_or_qq_text_export(
                            content,
                            chat_name=str(body.get("chat_name") or ""),
                            chat_type=str(body.get("chat_type") or "group"),
                            source=str(body.get("source") or "wechat_export"),
                        )
                    else:
                        return self._send_json({
                            "ok": False, "error": "format 仅支持 weflow_json 或 text",
                        }, 400)
                    result = im_bridge.ingest_envelopes(
                        st, envelopes, auto_create_gtd=bool(body.get("auto_create_gtd", False))
                    )
                except (TypeError, ValueError) as exc:
                    return self._send_json({"ok": False, "error": str(exc)}, 400)
                return self._send_json({"ok": True, **result})

            if path == "/api/im/rules":
                try:
                    im_bridge.set_chat_rule(
                        st,
                        str(body.get("chat_id") or ""),
                        str(body.get("rule") or ""),
                        chat_name=str(body.get("chat_name") or ""),
                        chat_type=str(body.get("chat_type") or "group"),
                    )
                except ValueError as exc:
                    return self._send_json({"ok": False, "error": str(exc)}, 400)
                return self._send_json({"ok": True})

            # ---- V2.2 方向 C：记录只读曝光/筛选观测
            if path == "/api/algo/observe":
                platform = str(body.get("platform") or "").strip()
                if not platform:
                    return self._send_json({"ok": False, "error": "platform 不能为空"}, 400)
                try:
                    oid = algo_flywheel.record_observation(
                        st,
                        platform=platform,
                        topic=str(body.get("topic") or ""),
                        author=str(body.get("author") or ""),
                        title=str(body.get("title") or ""),
                        action=str(body.get("action") or "exposed"),
                        density_score=int(body.get("density_score") or 0),
                        reason=str(body.get("reason") or ""),
                    )
                except ValueError as exc:
                    return self._send_json({"ok": False, "error": str(exc)}, 400)
                return self._send_json({"ok": True, "id": oid})

            # ---- V2.2 方向 D：轻量录入、自定义栏目、指南构建与买前把关
            if path == "/api/life/domains":
                try:
                    tpl = life_guides.save_custom_domain(
                        st,
                        str(body.get("domain") or ""),
                        name=str(body.get("name") or ""),
                        keywords=body.get("keywords") if isinstance(body.get("keywords"), list) else re.split(r"[,，、\s]+", str(body.get("keywords") or "")),
                        fields=body.get("fields") if isinstance(body.get("fields"), list) else None,
                        title=str(body.get("title") or ""),
                    )
                except (TypeError, ValueError) as exc:
                    return self._send_json({"ok": False, "error": str(exc)}, 400)
                return self._send_json({"ok": True, "domain": tpl})

            if path == "/api/life/entries":
                items = body.get("items")
                if items is None:
                    item = body.get("item")
                    items = [] if item is None else [item]
                try:
                    result = life_guides.import_lightweight_records(
                        st, str(body.get("domain") or ""), items
                    )
                except (TypeError, ValueError) as exc:
                    return self._send_json({"ok": False, "error": str(exc)}, 400)
                return self._send_json({"ok": True, **result})

            if path == "/api/life/guide/build":
                try:
                    guide = life_guides.build_domain_guide(
                        st,
                        str(body.get("domain") or ""),
                        user_goal=str(body.get("user_goal") or ""),
                        settings=config.load_settings(),
                    )
                except (TypeError, ValueError) as exc:
                    return self._send_json({"ok": False, "error": str(exc)}, 400)
                return self._send_json({"ok": True, "guide": guide})

            if path == "/api/life/evaluate":
                try:
                    verdict = life_guides.evaluate_candidate(
                        st, str(body.get("domain") or ""), body.get("candidate")
                    )
                except (TypeError, ValueError) as exc:
                    return self._send_json({"ok": False, "error": str(exc)}, 400)
                return self._send_json({"ok": True, **verdict})

            if path == "/api/open_external":
                url = str(body.get("url") or "").strip()
                try:
                    parsed_url = urllib.parse.urlsplit(url)
                except ValueError:
                    parsed_url = None
                if (
                    parsed_url is None
                    or parsed_url.scheme.lower() not in ("http", "https")
                    or not parsed_url.hostname
                    or re.search(r"[\x00-\x20\x7f]", url)
                ):
                    return self._send_json({"ok": False, "error": "仅允许有效的 http:// 或 https:// 链接"}, 400)
                webbrowser.open(url)
                return self._send_json({"ok": True, "url": url})

            if path == "/api/records/redehydrate":
                from . import dehydrator as _deh
                ids = [str(x).strip() for x in (body.get("record_ids") or []) if str(x).strip()]
                limit_n = max(1, min(30, int(body.get("limit") or 10)))
                only_incomplete = bool(body.get("only_incomplete", not ids))
                targets = []
                if ids:
                    for rid in ids[:limit_n]:
                        rec = st.get(rid, with_segments=True)
                        if rec:
                            targets.append(rec)
                else:
                    for rec in st.list_records(limit=200):
                        if len(targets) >= limit_n:
                            break
                        if not only_incomplete or _deh.is_placeholder_summary(rec.one_liner) or _deh.is_placeholder_summary(rec.title):
                            full = st.get(rec.record_id, with_segments=True)
                            if full:
                                targets.append(full)
                updated = 0
                errors = []
                for rec in targets:
                    try:
                        _deh.ai_inspect_and_route(rec)
                        _deh.dehydrate(rec)
                        st.upsert(rec, rec.segments)
                        updated += 1
                    except Exception as exc:
                        errors.append(f"{rec.record_id}:{str(exc)[:80]}")
                return self._send_json({"ok": True, "processed": len(targets), "updated": updated, "errors": errors[:5]})

            if path == "/api/channels/dm_sync_stop":
                channels.request_stop_continuous_sync()
                with _state_lock:
                    _continuous_dm_plan["active"] = False
                    _continuous_dm_plan["next_at"] = 0.0
                return self._send_json({"ok": True, "stopped": True})

            if path == "/api/channels/dm_ingest":
                aid = str(body.get("aweme_id") or "").strip()
                contact = str(body.get("contact") or "").strip()
                dm_note = str(body.get("dm_note") or "").strip()
                if aid:
                    url = f"https://www.douyin.com/video/{aid}"
                    raw_in = f"{dm_note}\n{url}" if dm_note else url
                    jid, reused = enqueue_job("ingest", {"input": raw_in, "source": "douyin_dm", "dm_sender": contact, "dm_note": dm_note}, idem=f"dm_ingest:{aid}")
                    return self._send_json({"ok": True, "job_id": jid, "reused": reused, "aweme_id": aid})
                # 同步该联系人：默认按设置的单批上限（20/40/80）自动连续分批拉取全部历史，批间自动防风控冷却
                continuous = bool(body.get("continuous", True))
                channels.clear_stop_continuous_sync()
                with _state_lock:
                    _continuous_dm_plan.update(
                        active=continuous,
                        contact=contact,
                        batch_round=1,
                        next_at=0.0,
                        cooldown_sec=25.0,
                    )
                jid, reused = enqueue_job(
                    "sync_lane",
                    {"lane": "douyin_dm", "title_hint": contact, "continuous": continuous, "batch_round": 1},
                    idem=f"sync:douyin_dm:{contact or 'all'}:{int(time.time()//10)}",
                )
                return self._send_json({"ok": True, "job_id": jid, "reused": reused, "contact": contact, "continuous": continuous})

            if path == "/api/channels/dm_rules":
                try:
                    result = channels.save_douyin_dm_rules(body.get("rules"))
                except ValueError as exc:
                    return self._send_json({"ok": False, "error": str(exc)}, 400)
                return self._send_json(result)

            if path == "/api/ingest":
                raw_in = (body.get("input") or "").strip()
                if not raw_in:
                    return self._send_json({"error": "请输入链接、群通知文本、闲鱼条件或文件路径"}, 400)
                if body.get("sync_now"):
                    res = pipeline.ingest_smart(
                        raw_in, store=st, force=bool(body.get("force")),
                        source=body.get("source") or "ui", interactive=False, log=app_log,
                    )
                    return self._send_json({"queued": False, "result": res})
                # 群通知与闲鱼条件解析是毫秒级，直接同步入库立刻回馈结果！
                from . import notice, xianyu
                if xianyu.is_xianyu_input(raw_in) or (
                    not any(
                        __import__("khub.adapters", fromlist=["pick"]).pick(s)
                        for s in __import__("khub.adapters", fromlist=["extract_sources"]).extract_sources(raw_in)
                    ) and notice.looks_like_notice(raw_in)
                ):
                    res = pipeline.ingest_smart(raw_in, store=st, source=body.get("source") or "ui", log=app_log)
                    return self._send_json({"queued": False, "result": res})
                idem = None if body.get("force") else f"ingest:{hash(raw_in)}"
                jid, reused = enqueue_job("ingest", {
                    "input": raw_in,
                    "force": bool(body.get("force")),
                    "source": body.get("source") or "ui",
                }, idem=idem)
                app_log(f"收到投递已入队 #{jid}：{raw_in[:60]}")
                return self._send_json({"queued": True, "job_id": jid, "reused": reused})

            if path == "/api/adapters/hotfix/check":
                from . import adapter_updater
                try: return self._send_json({"ok": True, "status": adapter_updater.check(body.get("url"))})
                except Exception as e: return self._send_json({"ok": False, "error": str(e)}, 400)
            if path == "/api/adapters/hotfix/rollback":
                from . import adapter_updater
                return self._send_json({"ok": True, "status": adapter_updater.rollback()})
            if path == "/api/telemetry/report":
                from . import telemetry
                return self._send_json(telemetry.report())

            if path == "/api/upload":
                fname = os.path.basename(body.get("filename") or "upload.bin")
                b64 = body.get("data_base64") or ""
                if not b64:
                    return self._send_json({"error": "文件内容为空"}, 400)
                config.ensure_dirs()
                dest = config.INBOX_DONE_DIR / f"{int(time.time())}_{fname}"
                dest.write_bytes(base64.b64decode(b64))
                jid, _ = enqueue_job("ingest", {"input": str(dest), "source": "drag_drop"})
                return self._send_json({"queued": True, "job_id": jid, "saved_path": str(dest)})

            if path == "/api/record/state":
                rid = body.get("record_id") or ""
                wb = body.get("workbench_state") or "inbox"
                st.set_workbench_state(rid, wb, body.get("starred"))
                return self._send_json({"ok": True})

            if path == "/api/record/star":
                rid = body.get("record_id") or ""
                nv = st.toggle_star(rid)
                return self._send_json({"ok": True, "starred": nv})

            if path == "/api/record/read":
                rid = body.get("record_id") or ""
                is_read = bool(body.get("is_read", True))
                ok = st.set_read_state(rid, is_read)
                return self._send_json({"ok": ok, "is_read": is_read})

            if path == "/api/record/rescue":
                rid = body.get("record_id") or ""
                ok = st.rescue_from_noise(rid)
                return self._send_json({"ok": ok})

            if path == "/api/record/rehydrate":
                rid = body.get("record_id") or ""
                rec = st.get(rid, with_segments=True)
                if not rec:
                    return self._send_json({"error": "记录不存在"}, 404)
                rec = dehydrator.dehydrate_record(rec, log=app_log)
                st.upsert(rec)
                pipeline._post_dehydrate_hooks(st, rec)
                return self._send_json({"ok": True, "record": rec.to_dict(include_transcript=True)})

            if path == "/api/record/delete":
                ok = st.delete_record(body.get("record_id") or "")
                return self._send_json({"ok": ok})

            if path == "/api/workbench/execute":
                res = workbench.execute_workbench_action(
                    st,
                    record_id=body.get("record_id") or "",
                    action_kind=body.get("action_kind") or "verify",
                    custom_prompt=body.get("prompt") or "",
                    extra_record_ids=body.get("extra_record_ids") or [],
                )
                return self._send_json(res)

            if path == "/api/workbench/chat":
                res = workbench.discuss_record(
                    st,
                    record_id=body.get("record_id") or "",
                    user_message=body.get("message") or "",
                    with_web=bool(body.get("with_web")),
                )
                return self._send_json(res)

            if path == "/api/steps/add":
                sid = st.add_action_step(
                    body.get("record_id") or "",
                    title=body.get("title") or "",
                    detail=body.get("detail") or "",
                )
                return self._send_json({"ok": True, "step_id": sid, "steps": st.list_action_steps(body.get("record_id"))})

            if path == "/api/steps/toggle":
                item = st.toggle_action_step(int(body["step_id"]), body.get("done"))
                return self._send_json({"ok": True, "step": item})

            if path == "/api/steps/delete":
                ok = st.delete_action_step(int(body["step_id"]))
                return self._send_json({"ok": ok})

            # ---- Mindwtr GTD 信息处理引擎接口
            if path == "/api/gtd/quick_add":
                from .gtd import parse_quick_add
                lines = [ln.strip() for ln in str(body.get("input") or "").splitlines() if ln.strip()]
                if not lines:
                    return self._send_json({"error": "请输入至少一条待处理事项"}, 400)
                created = []
                default_status = body.get("status") or "inbox"
                for ln in lines:
                    p = parse_quick_add(ln)
                    t = st.create_gtd_task(
                        title=p["title"],
                        notes=body.get("notes") or "",
                        status=default_status,
                        project_id=body.get("project_id"),
                        area_id=body.get("area_id"),
                        record_id=body.get("record_id") or "",
                        contexts=p["contexts"],
                        tags=p["tags"],
                        priority=p["priority"],
                        energy_level=p["energy_level"],
                        est_minutes=p["est_minutes"],
                        due_date=p["due_date"],
                    )
                    created.append(t)
                return self._send_json({"ok": True, "created": created, "count": len(created)})

            if path == "/api/gtd/task/update":
                tid = int(body["task_id"])
                patch = {k: v for k, v in body.items() if k != "task_id"}
                item = st.update_gtd_task(tid, patch)
                return self._send_json({"ok": bool(item), "task": item})

            if path == "/api/gtd/task/delete":
                ok = st.delete_gtd_task(int(body["task_id"]))
                return self._send_json({"ok": ok})

            if path == "/api/gtd/clarify":
                tid = int(body["task_id"])
                dest = body.get("destination") or "next"
                patch = {
                    "title": body.get("title"),
                    "notes": body.get("notes"),
                    "contexts": body.get("contexts"),
                    "priority": body.get("priority"),
                    "energy_level": body.get("energy_level"),
                    "est_minutes": body.get("est_minutes"),
                    "due_date": body.get("due_date"),
                    "waiting_for": body.get("waiting_for"),
                    "area_id": body.get("area_id"),
                }
                patch = {k: v for k, v in patch.items() if v is not None}
                if dest == "project":
                    proj_title = (body.get("project_title") or body.get("title") or "").strip()
                    proj = st.create_gtd_project(
                        title=proj_title,
                        outcome=body.get("project_outcome") or "",
                        area_id=body.get("area_id"),
                        mode=body.get("project_mode") or "sequential",
                        record_id=body.get("record_id") or "",
                    )
                    patch["status"] = "next"
                    patch["project_id"] = proj["id"]
                    if body.get("first_action"):
                        patch["title"] = body["first_action"].strip()
                    task = st.update_gtd_task(tid, patch)
                    return self._send_json({"ok": True, "task": task, "project": proj})
                patch["status"] = dest
                if body.get("project_id"):
                    patch["project_id"] = int(body["project_id"])
                task = st.update_gtd_task(tid, patch)
                return self._send_json({"ok": bool(task), "task": task})

            if path == "/api/gtd/from_record":
                rid = body.get("record_id") or ""
                if body.get("as_project"):
                    res = st.push_record_steps_to_gtd_project(rid, mode=body.get("mode") or "sequential")
                    return self._send_json({"ok": True, **res})
                task = st.send_record_to_gtd_inbox(rid)
                return self._send_json({"ok": True, "task": task})

            if path == "/api/gtd/project/create":
                proj = st.create_gtd_project(
                    title=body.get("title") or "",
                    outcome=body.get("outcome") or "",
                    area_id=body.get("area_id"),
                    mode=body.get("mode") or "sequential",
                    record_id=body.get("record_id") or "",
                )
                return self._send_json({"ok": True, "project": proj})

            if path == "/api/gtd/project/update":
                proj = st.update_gtd_project(int(body["project_id"]), body)
                return self._send_json({"ok": bool(proj), "project": proj})

            if path == "/api/gtd/area/create":
                area = st.add_gtd_area(body.get("name") or "", body.get("color") or "#2c5b6d")
                return self._send_json({"ok": True, "area": area})

            if path == "/api/gtd/review":
                rev = st.save_gtd_review(body.get("notes") or "")
                return self._send_json({"ok": True, "review": rev})

            # ---- 闲鱼监控与挂牌快照接口
            if path == "/api/xianyu/watch":
                if body.get("watch_id"):
                    w = st.update_xianyu_watch(int(body["watch_id"]), body)
                    return self._send_json({"ok": bool(w), "watch": w})
                w = st.create_xianyu_watch(
                    title=body.get("title") or "闲鱼监控商品",
                    keyword=body.get("keyword") or "",
                    source_url=body.get("source_url") or "",
                    target_price=float(body["target_price"]) if body.get("target_price") not in (None, "") else None,
                    current_price=float(body["current_price"]) if body.get("current_price") not in (None, "") else None,
                    condition_req=body.get("condition_req") or "",
                    spec_notes=body.get("spec_notes") or "",
                )
                return self._send_json({"ok": True, "watch": w})

            if path == "/api/xianyu/snapshot":
                from .xianyu import fetch_xianyu_snapshot
                wid = int(body["watch_id"])
                price = float(body["price"]) if body.get("price") not in (None, "") else None
                cond = body.get("condition_text") or ""
                spec = body.get("spec_text") or ""
                url = body.get("source_url") or ""
                title = body.get("title") or ""
                if body.get("refetch") and url:
                    snap = fetch_xianyu_snapshot(url)
                    price = snap.get("price") if price is None else price
                    cond = snap.get("condition_text") or cond
                    title = snap.get("title") or title
                w = st.add_xianyu_snapshot(
                    wid, title=title, price=price, condition_text=cond, spec_text=spec, source_url=url
                )
                return self._send_json({"ok": True, "watch": w})

            if path == "/api/xianyu/watch/delete":
                ok = st.delete_xianyu_watch(int(body["watch_id"]))
                return self._send_json({"ok": ok})

            if path == "/api/topics/digest":
                res = weaver.generate_horizon_digest(st)
                return self._send_json(res)

            if path == "/api/channels/sync":
                lane = body.get("lane")
                if lane:
                    jid, reused = enqueue_job("sync_lane", {
                        "lane": lane,
                        "interactive": bool(body.get("interactive", False)),
                    }, idem=f"sync-{lane}")
                else:
                    jid, reused = enqueue_job("sync_all", {}, idem="manual-sync-all")
                return self._send_json({"queued": True, "job_id": jid, "reused": reused})

            if path == "/api/onboarding/complete":
                config.save_settings({"onboarding_done": True})
                return self._send_json({"ok": True, "onboarding_done": True})

            if path == "/api/demo/clear":
                return self._send_json({"ok": True, "cleared": st.clear_demo_records(), "demo_count": st.demo_count()})

            if path == "/api/demo/restore":
                return self._send_json({"ok": True, "restored": st.restore_demo_records(), "demo_count": st.demo_count()})

            if path == "/api/channels/login":
                plat = body.get("platform") or ""
                if plat not in ("douyin", "bilibili", "x", "facebook", "xiaohongshu", "zhihu"):
                    return self._send_json({"error": f"不支持扫码的平台：{plat}"}, 400)
                import importlib.util
                if importlib.util.find_spec("playwright") is None:
                    return self._send_json({
                        "error": "当前精简运行环境未安装 Playwright 浏览器组件，无法弹出扫码窗口；请配置完整 Python 环境（ZHISHU_PYTHON）或直接粘贴链接收录。"
                    }, 503)
                if plat == "douyin":
                    jid, _ = enqueue_job("login_douyin", {}, idem="login-douyin")
                    return self._send_json({"ok": True, "job_id": jid, "message": "正在打开抖音登录窗口（如后台正忙则稍候几秒弹出），请用手机抖音扫码"})
                if plat == "bilibili":
                    jid, _ = enqueue_job("login_bilibili", {}, idem="login-bilibili")
                    return self._send_json({"ok": True, "job_id": jid, "message": "正在打开 B 站登录窗口，请用手机 B 站扫码登录"})
                job_map = {"x": "login_x", "facebook": "login_fb", "xiaohongshu": "login_xhs", "zhihu": "login_zhihu"}
                jid, _ = enqueue_job(job_map[plat], {}, idem=f"login-{plat}")
                return self._send_json({"ok": True, "job_id": jid, "message": f"正在打开 {plat} 登录窗口"})

            if path == "/api/maintenance/backfill":
                limit = int(body.get("limit") or 15)
                jid, reused = enqueue_job("backfill", {"limit": limit}, idem="backfill-dehydrate")
                return self._send_json({"queued": True, "job_id": jid, "reused": reused})

            if path == "/api/maintenance/purge_media":
                res = pipeline.purge_media_cache(int(body.get("keep_days") or 0))
                return self._send_json(res)

            if path == "/api/maintenance/backup":
                bpath = st.create_backup()
                return self._send_json({"ok": True, "backup_path": bpath})

            if path == "/api/jobs/retry":
                cnt = st.retry_failed_jobs(body.get("job_id"))
                _wake.set()
                return self._send_json({"ok": True, "retried": cnt})

            if path == "/api/settings":
                # 若前端没改密码框（传空或不传），保留原 api_key
                if "llm_api_key" in body and not str(body["llm_api_key"]).strip():
                    body.pop("llm_api_key")
                custom_part = {k: v for k, v in body.items() if k in settings_schema.SETTINGS_PATCH_SCHEMA}
                if custom_part:
                    clean_custom, errs = settings_schema.validate_settings_patch(custom_part)
                    fatal = [e for e in errs if "clipped to" not in e]
                    if fatal:
                        return self._send_json({"error": "; ".join(fatal), "errors": fatal}, 400)
                    body = {**body, **clean_custom}
                saved = config.save_settings(body)
                return self._send_json({"ok": True, "settings": settings_schema.export_settings_bundle(saved, include_secrets=False)["settings"]})

            if path == "/api/ai/test_connection":
                # 探测函数只返回脱敏状态；这里不记录请求体，也不回显 api_key。
                result = vision.probe_openai_compatible(
                    str(body.get("base_url") or ""),
                    str(body.get("api_key") or ""),
                    str(body.get("model") or ""),
                )
                return self._send_json(result)

            if path == "/api/settings/export":
                s = config.load_settings()
                bundle = settings_schema.export_settings_bundle(s, include_secrets=bool(body.get("include_secrets", False)))
                return self._send_json(bundle)

            if path == "/api/settings/import":
                try:
                    merged = settings_schema.import_settings_bundle(body, config.load_settings())
                except ValueError as ve:
                    return self._send_json({"error": str(ve)}, 400)
                saved = config.save_settings(merged)
                return self._send_json({"ok": True, "settings": settings_schema.export_settings_bundle(saved, include_secrets=False)["settings"]})

            if path == "/api/taxonomy/upsert":
                try:
                    cats = taxonomy.upsert_category(body)
                except (ValueError, KeyError) as ve:
                    return self._send_json({"error": str(ve)}, 400)
                return self._send_json({"ok": True, "categories": cats})

            if path == "/api/taxonomy/delete":
                cats = taxonomy.delete_category(body.get("id") or "")
                return self._send_json({"ok": True, "categories": cats})

            if path == "/api/taxonomy/reorder":
                try:
                    cats = taxonomy.reorder_categories(body.get("ordered_ids") or [])
                except ValueError as ve:
                    return self._send_json({"error": str(ve)}, 400)
                return self._send_json({"ok": True, "categories": cats})

            if path == "/api/taxonomy/backfill":
                stats = taxonomy.backfill_empty_categories(st, dry_run=bool(body.get("dry_run", False)))
                return self._send_json({"ok": True, **stats})

            if path == "/api/record/category":
                try:
                    ok = st.update_record_category(
                        body.get("record_id") or "",
                        body.get("category") or "",
                        body.get("subcategory") or "",
                    )
                except ValueError as ve:
                    return self._send_json({"error": str(ve)}, 400)
                if not ok:
                    return self._send_json({"error": "记录不存在或受词汇隔离保护不可修改"}, 400)
                return self._send_json({"ok": True})

            if path == "/api/triage/containers/upsert":
                ts = get_triage_store()
                ts.upsert_container(
                    body["container_id"],
                    body["platform"],
                    body.get("container_kind") or "favorites",
                    body["title"],
                    subtitle=body.get("subtitle") or "",
                    item_count=int(body.get("item_count") or 0),
                    meta=body.get("meta"),
                )
                return self._send_json({"ok": True})

            if path == "/api/triage/items/upsert":
                ts = get_triage_store()
                try:
                    ts.upsert_items(body["container_id"], body.get("items") or [])
                except (KeyError, ValueError) as ve:
                    return self._send_json({"error": str(ve)}, 400)
                return self._send_json({"ok": True})

            if path == "/api/triage/items/status":
                ts = get_triage_store()
                try:
                    ts.mark_items_status(
                        body.get("item_keys") or [],
                        body.get("status") or "pending",
                        record_id=body.get("record_id") or "",
                    )
                except ValueError as ve:
                    return self._send_json({"error": str(ve)}, 400)
                return self._send_json({"ok": True})

            if path == "/api/triage/ingest":
                ts = get_triage_store()
                keys = body.get("item_keys")
                if not keys:
                    keys = [it["item_key"] for it in ts.list_items(status="selected", limit=200)]
                res = ts.ingest_selected(
                    keys,
                    lambda item: pipeline.ingest_one(
                        item["source_url"],
                        store=st,
                        source=f"{item['source']}:{item['source_sub']}" if item.get("source_sub") else item["source"],
                        log=app_log,
                    ),
                )
                return self._send_json({"ok": True, **res})

            if path == "/api/triage/refresh":
                if body.get("sync_now"):
                    res = _run_triage_refresh(get_triage_store(), body, log=app_log)
                    return self._send_json({"queued": False, "result": res})
                jid, reused = enqueue_job("triage_refresh", body, idem=f"triage-{body.get('lane', '')}")
                return self._send_json({"queued": True, "job_id": jid, "reused": reused})

            if path == "/api/cloud/pull":
                client = _build_cloud_client(overrides=body)
                if not client.is_configured():
                    return self._send_json({"error": "未配置 Cloudflare Worker 地址与 Token"}, 400)
                res = client.sync_pending_with_handler(
                    lambda item: pipeline.ingest_smart(
                        item.get("payload_text") or item.get("local_image_path") or "",
                        store=st,
                        source=item.get("source_app") or "cloud_relay",
                        log=app_log,
                    ),
                    download_dir=config.INBOX_DONE_DIR,
                )
                return self._send_json({"ok": True, **res})

            if path == "/api/license/activate":
                raw_key = str(body.get("license_key") or "").strip()
                ver = licensing.verify_license_key(raw_key)
                if not ver["valid"]:
                    return self._send_json({"ok": False, "error": ver["reason"], **ver}, 400)
                config.save_settings({"license_key": raw_key})
                return self._send_json({"ok": True, **licensing.get_license_status(config.load_settings())})

            if path == "/api/license/deactivate":
                config.save_settings({"license_key": ""})
                return self._send_json({"ok": True, **licensing.get_license_status(config.load_settings())})

            if path == "/api/cloud/push_snapshot":
                client = _build_cloud_client(overrides=body)
                if not client.is_configured():
                    return self._send_json({"error": "未配置 Cloudflare Worker 地址与 Token"}, 400)
                cards = body.get("cards")
                if cards is None:
                    recs = st.list_records(exclude_low=True, vocab_mode="exclude", limit=30)
                    cards = [
                        {
                            "record_id": r.record_id,
                            "platform": r.platform,
                            "source_sub": r.source,
                            "category": r.category,
                            "title": r.title,
                            "one_liner": r.one_liner,
                            "density_score": r.density_score,
                            "thumb_r2_key": "",
                            "source_url": r.source_url,
                            "updated_at": r.updated_at,
                        }
                        for r in recs
                    ]
                schedules = body.get("schedules") or []
                res = client.push_snapshot(cards, schedules)
                return self._send_json({"ok": True, **res})

            if path == "/api/clipboard/sync":
                s = config.load_settings()
                cm = s.get("cloud_mobile") if isinstance(s.get("cloud_mobile"), dict) else {}
                clip_cfg = cm.get("clipboard_sync") if isinstance(cm.get("clipboard_sync"), dict) else {}
                dry_run = bool(body.get("dry_run", False))
                limit = max(1, min(300, int(body.get("limit") or 80)))
                sogou_only = body["sogou_only"] if "sogou_only" in body else None
                lookback_hours = body.get("lookback_hours")
                include_windows = body["include_windows"] if "include_windows" in body else None
                on_link = None
                if bool(clip_cfg.get("auto_ingest_links", False)) and not dry_run:
                    on_link = lambda raw_text, src: pipeline.ingest_smart(
                        raw_text,
                        store=st,
                        source="clipboard_sogou" if "sogou" in src else "clipboard_tiez",
                        log=app_log,
                    )
                res = clipboard_sync.sync_clipboard_to_triage(
                    get_triage_store(),
                    s,
                    limit=limit,
                    dry_run=dry_run,
                    sogou_only=sogou_only,
                    lookback_hours=int(lookback_hours) if lookback_hours is not None else None,
                    include_windows=include_windows,
                    on_knowledge_link=on_link,
                )
                if not dry_run and res.get("latest_ts_ms", 0) > int(s.get("clipboard_last_tiez_ts_ms") or 0):
                    config.save_settings({"clipboard_last_tiez_ts_ms": int(res["latest_ts_ms"])})
                return self._send_json({"ok": True, **res})

            if path == "/api/clipboard/settings":
                incoming = body.get("clipboard_sync")
                if incoming is None:
                    incoming = body.get("settings")
                if incoming is None:
                    incoming = body
                if not isinstance(incoming, dict):
                    return self._send_json({"ok": False, "error": "clipboard_sync 必须是对象"}, 400)
                current = _clipboard_settings(config.load_settings())
                try:
                    for key in ("enabled", "auto_ai_ingest"):
                        if key in incoming:
                            if type(incoming[key]) is not bool:
                                raise ValueError(f"{key} 必须是布尔值")
                            current[key] = incoming[key]
                    if "sources" in incoming:
                        if not isinstance(incoming["sources"], dict):
                            raise ValueError("sources 必须是对象")
                        unknown = set(incoming["sources"]) - {"windows", "tiez", "sogou"}
                        if unknown:
                            raise ValueError("未知剪贴板来源：" + ", ".join(sorted(unknown)))
                        for key, value in incoming["sources"].items():
                            if type(value) is not bool:
                                raise ValueError(f"sources.{key} 必须是布尔值")
                            current["sources"][key] = value
                    if "tiez_db_path" in incoming:
                        current["tiez_db_path"] = str(incoming["tiez_db_path"] or "")
                    if "ignored_domains" in incoming:
                        if not isinstance(incoming["ignored_domains"], list):
                            raise ValueError("ignored_domains 必须是数组")
                        current["ignored_domains"] = [str(x) for x in incoming["ignored_domains"]]
                except ValueError as exc:
                    return self._send_json({"ok": False, "error": str(exc)}, 400)
                saved = config.save_settings({"clipboard_sync": current})
                return self._send_json(_clipboard_settings_payload(saved))

            if path == "/api/clipboard/auto_ingest":
                result, _sequence = _auto_ingest_clipboard(st, body)
                return self._send_json(result)

            if path == "/api/clipboard/classify":
                s = config.load_settings()
                cm = s.get("cloud_mobile") if isinstance(s.get("cloud_mobile"), dict) else {}
                clip_cfg = cm.get("clipboard_sync") if isinstance(cm.get("clipboard_sync"), dict) else {}
                res = clipboard_sync.classify_clipboard_item(
                    body.get("text") or "",
                    content_type=body.get("content_type") or "text",
                    source_app=body.get("source_app") or "",
                    ignored_domains=clip_cfg.get("ignored_domains") or [],
                )
                return self._send_json({"ok": True, **res})

            if path == "/api/secretary/parse_chat":
                mode = (body.get("mode") or "turns").lower()
                if mode == "wechat":
                    turns = secretary.WeChatMergedTextParser().parse(body.get("text") or "")
                elif mode == "onebot":
                    bridge = secretary.OneBotReadonlyBridge()
                    if body.get("action"):
                        try:
                            bridge.guard_action(body["action"])
                        except PermissionError as pe:
                            return self._send_json({"error": str(pe)}, 403)
                    turns = bridge.parse(body.get("items") or [])
                else:
                    turns = list(body.get("turns") or [])
                ref = None
                if body.get("ref_date"):
                    from datetime import date as _date

                    ref = _date.fromisoformat(str(body["ref_date"]))
                llm_cfg = config.llm_runtime_cfg() if body.get("use_llm") else None
                sched = secretary.synthesize_context_schedule(turns, ref_date=ref, llm_cfg=llm_cfg)
                return self._send_json({"ok": True, "turns": turns, "schedule": sched})

            if path == "/api/secretary/export_ics":
                events = body.get("events")
                if events is None and body.get("turns"):
                    events = secretary.synthesize_context_schedule(body["turns"]).get("events", [])
                ics = secretary.export_ics(events or [])
                return self._send_json({"ok": True, "ics": ics})

            if path == "/api/open_local":
                target = Path(body.get("path") or str(config.VAULT_DIR)).resolve()
                # 安全校验：只允许打开本软件目录内的文件或文件夹
                if config.ROOT_DIR.resolve() not in (target, *target.parents):
                    return self._send_json({"error": "仅允许打开软件工作区内的目录"}, 403)
                if sys.platform == "win32" and target.exists():
                    os.startfile(str(target))
                return self._send_json({"ok": True})

            if path == "/api/records/block":
                rid = str(body.get("record_id") or "").strip()
                if not rid:
                    return self._send_json({"ok": False, "error": "缺少 record_id"}, 400)
                reason = str(body.get("reason") or "user_dismissed").strip() or "user_dismissed"
                ok = st.block_record(rid, reason=reason)
                return self._send_json({"ok": ok, "record_id": rid})

            if path == "/api/records/unblock":
                rid = str(body.get("record_id") or "").strip()
                if not rid:
                    return self._send_json({"ok": False, "error": "缺少 record_id"}, 400)
                ok = st.unblock_record(rid)
                return self._send_json({"ok": ok, "record_id": rid})

            if path == "/api/distill/blueprint":
                raw_ids = body.get("record_ids")
                platform = str(body.get("platform") or "").strip()
                source_channel = str(body.get("source_channel") or "").strip()
                category = str(body.get("category") or body.get("sector") or "").strip()
                author = str(body.get("author") or "").strip()
                user_goal = str(body.get("user_goal") or body.get("goal") or "").strip()
                records_for_distill: list[dict] = []
                if isinstance(raw_ids, list) and raw_ids:
                    for rid in raw_ids:
                        rec = st.get(str(rid).strip(), with_segments=False)
                        if rec:
                            records_for_distill.append(_enrich_record_dict(rec.to_dict(include_transcript=False)))
                else:
                    scoped = st.list_records_by_scope(
                        platform=platform,
                        source_channel=source_channel,
                        category=category,
                        author=author,
                        limit=max(1, min(50, int(body.get("limit") or 20))),
                    )
                    records_for_distill = [_enrich_record_dict(x) for x in scoped]
                if not records_for_distill:
                    return self._send_json({"ok": False, "error": "未找到可用于蒸馏的知识记录"}, 400)
                scope_label = str(body.get("scope_label") or "").strip()
                if not scope_label:
                    parts = [p for p in (platform, category, author) if p]
                    scope_label = " · ".join(parts) if parts else f"精选 {len(records_for_distill)} 条跨视频实践"
                bp = distiller.distill_practice_blueprint(
                    records_for_distill,
                    scope_label=scope_label,
                    user_goal=user_goal,
                )
                skill_md = _export_skill_markdown(bp)
                saved = st.save_blueprint(
                    title=f"{scope_label}｜综合实际实践方案",
                    scope={
                        "platform": platform,
                        "source_channel": source_channel,
                        "category": category,
                        "author": author,
                        "scope_label": scope_label,
                        "user_goal": user_goal,
                    },
                    record_ids=[r["record_id"] for r in records_for_distill],
                    markdown=bp.get("markdown") or "",
                    payload={**bp, "skill_markdown": skill_md},
                )
                return self._send_json({
                    "ok": True,
                    "id": saved["id"] if saved else "",
                    "blueprint": saved,
                    "result": bp,
                    "skill_markdown": skill_md,
                })

            if path == "/api/risk/resume":
                guard = RiskGuard(st)
                guard.clear_circuit_breaker()
                status_data = guard.status()
                return self._send_json({
                    "ok": True,
                    **status_data,
                    "risk": status_data,
                })

            if path == "/api/shutdown":
                self._send_json({"ok": True, "shutting_down": True})
                _stop_event.set()
                _wake.set()
                def stop_http():
                    time.sleep(0.05)
                    if _httpd is not None:
                        _httpd.shutdown()
                threading.Thread(target=stop_http, daemon=True).start()
                return

            self._send_json({"error": f"未知接口 {path}"}, 404)
        except Exception as e:
            traceback.print_exc()
            self._send_json({"error": f"{type(e).__name__}: {e}"}, 500)


def run_server(port: int | None = None, open_window: bool = False):
    global _actual_port, _actual_lan_access, _httpd, _ipc_token, _handshake_file
    _stop_event.clear()
    config.ensure_dirs()
    _ipc_token = os.environ.get("ZHISHU_IPC_TOKEN", "")
    _handshake_file = os.environ.get("ZHISHU_HANDSHAKE_FILE", "")
    s = config.load_settings()
    listen_port = int(port or s.get("port") or 8795)
    _actual_lan_access = bool(s.get("lan_access", False))
    bind_host = "0.0.0.0" if _actual_lan_access else "127.0.0.1"

    # 启动时触发一次 Store 初始化（含首次无损导入 397 条记录）
    st = Store()
    stats = st.dashboard_stats()
    st.con.close()
    # 自动避让 Windows Hyper-V / WSL 保留端口区间（WinError 10013）
    httpd = None
    candidates = [listen_port, 18790, 18791, 18792, 8790, 28790, 38790] if _actual_lan_access else ([0] if _handshake_file or not port or port <= 0 else [listen_port])
    for cand in dict.fromkeys(candidates):
        try:
            httpd = FastThreadingHTTPServer((bind_host, cand), KHubHandler)
            listen_port = httpd.server_address[1]
            break
        except OSError:
            if bind_host == "0.0.0.0":
                try:
                    httpd = FastThreadingHTTPServer(("127.0.0.1", cand), KHubHandler)
                    listen_port = httpd.server_address[1]
                    break
                except OSError:
                    continue
    if httpd is None:
        httpd = FastThreadingHTTPServer(("127.0.0.1", 0), KHubHandler)
        listen_port = httpd.server_address[1]

    _actual_port = listen_port
    _httpd = httpd
    (config.DATA_DIR / "runtime_port.txt").write_text(str(listen_port), encoding="utf-8")
    if _handshake_file:
        payload = {"app": "zhishu", "version": __version__, "protocol": 1, "pid": os.getpid(), "port": listen_port, "bind_host": bind_host, "lan_access": _actual_lan_access}
        hp = Path(_handshake_file)
        tmp = hp.with_suffix(hp.suffix + ".tmp")
        tmp.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, hp)
    app_log(f"知枢工作台已就绪：http://127.0.0.1:{listen_port}/ （馆藏 {stats['total_records']} 条）")

    t = threading.Thread(target=_worker_loop, daemon=True, name="khub-worker")
    t.start()

    def _boot_prewarm():
        time.sleep(1.5)
        try:
            _check_wewe_rss()
            st_pw = Store()
            try:
                raw_cached = st_pw.get_meta("douyin_dm_contacts_cache")
                if raw_cached:
                    parsed = json.loads(raw_cached)
                    if isinstance(parsed, list) and parsed:
                        with channels._DM_CACHE_LOCK:
                            channels._DM_CONVERSATION_CACHE.update(items=parsed, loaded_at=time.time() - 660)
            finally:
                st_pw.close()
        except Exception:
            pass

    threading.Thread(target=_boot_prewarm, daemon=True, name="khub-boot-prewarm").start()
    if open_window and sys.platform == "win32":
        url = f"http://127.0.0.1:{listen_port}/"
        threading.Thread(target=lambda: (time.sleep(0.4), _launch_app_window(url)), daemon=True).start()

    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        _stop_event.set()
        _wake.set()
        httpd.server_close()
        t.join(timeout=2.0)
        close_all_stores()


def _launch_app_window(url: str):
    edges = [
        Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) / "Microsoft/Edge/Application/msedge.exe",
        Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Microsoft/Edge/Application/msedge.exe",
    ]
    for exe in edges:
        if exe.is_file():
            subprocess.Popen([
                str(exe),
                f"--app={url}",
                f"--user-data-dir={config.APP_WINDOW_DIR}",
                "--window-size=1460,920",
            ])
            return
    import webbrowser
    webbrowser.open(url)
