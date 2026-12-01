# -*- coding: utf-8 -*-
"""主动收藏夹同步与渠道健康管家：
涵盖抖音（收藏/喜欢/私信）、B站（稍后再看/收藏夹）、公众号 RSS（wewe-rss 或任意 RSS）、YouTube WatchLater、本地收件箱目录。
"""
import hashlib
import json
import re
import shutil
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

from . import adapters, config, pipeline
from .adapters import bilibili as bili_ad
from .adapters import douyin as dy_ad
from .store import Store
from .vendor import douyin as vdy

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36")

CHANNEL_META = [
    {"key": "douyin_collection", "title": "抖音 · 收藏夹", "group": "douyin", "setting_key": "douyin_collection",
     "desc": "手机刷抖音点星标收藏，后台静默读取并脱水"},
    {"key": "douyin_like", "title": "抖音 · 喜欢（红心）", "group": "douyin", "setting_key": "douyin_like",
     "desc": "同步点赞过的抖音视频与图文"},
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


def _bili_api_get(url: str, cookie: str) -> dict:
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    req = urllib.request.Request(url, headers={
        "User-Agent": UA, "Referer": "https://www.bilibili.com/", "Cookie": cookie,
    })
    with opener.open(req, timeout=20) as r:
        return json.loads(r.read().decode("utf-8"))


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
    urls = []
    for it in (j.get("data") or {}).get("list") or []:
        bvid = it.get("bvid") or (f"av{it.get('aid')}" if it.get("aid") else None)
        if bvid:
            urls.append(f"https://www.bilibili.com/video/{bvid}")
    todo = [u for u in urls if not pipeline.would_skip(u, store=store)]
    res = pipeline.ingest_batch(todo, store=store, source="bilibili_toview", log=log)
    stats = {"total": len(urls), "new": len(res["ok"]), "skipped": len(urls) - len(todo), "failed": len(res["failed"])}
    store.update_channel_health("bilibili_toview", "ok", f"最近扫描 {len(urls)} 条，新收录 {len(res['ok'])} 条", stats)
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
    urls, fnames = [], []
    for f in folders:
        fid, fname = f.get("id"), f.get("title") or str(f.get("id"))
        fnames.append(fname)
        pn = 1
        while len(urls) < limit:
            j = _bili_api_get(
                f"https://api.bilibili.com/x/v3/fav/resource/list?media_id={fid}&pn={pn}&ps=20&order=mtime&type=0&platform=web",
                ck,
            )
            if j.get("code") != 0:
                break
            data = j.get("data") or {}
            medias = data.get("medias") or []
            if not medias:
                break
            for m in medias:
                bvid = m.get("bvid")
                if not bvid or (int(m.get("attr") or 0) & 1) or (m.get("title") or "") in ("已失效视频", "已失效稿件"):
                    continue
                urls.append(f"https://www.bilibili.com/video/{bvid}")
                if len(urls) >= limit:
                    break
            if not data.get("has_more"):
                break
            pn += 1
    todo = [u for u in urls if not pipeline.would_skip(u, store=store)]
    res = pipeline.ingest_batch(todo, store=store, source="bilibili_favorites", log=log)
    stats = {"folders": fnames, "total": len(urls), "new": len(res["ok"]), "skipped": len(urls) - len(todo)}
    store.update_channel_health("bilibili_favorites", "ok", f"共 {len(fnames)} 个收藏夹，新收录 {len(res['ok'])} 条", stats)
    return stats


def sync_douyin_lane(store: Store, kind: str = "collection", *, limit: int = 20,
                     interactive: bool = False, log=print) -> dict:
    ch_key = f"douyin_{kind}"
    try:
        items = dy_ad.sync_favorites(kind=kind, limit=limit, log=log, interactive=interactive)
    except vdy.NotLoggedIn as e:
        store.update_channel_health(ch_key, "login_required", str(e))
        return {"state": "login_required", "message": str(e), "new": 0}
    ad = dy_ad.DouyinAdapter()
    new_cnt = skipped = 0
    failed = []
    for d in items:
        aid = str(d.get("aweme_id") or "")
        if not aid:
            continue
        old = store.get(f"douyin_{aid}", with_segments=False)
        if old and old.status in pipeline.SKIP_STATUS:
            skipped += 1
            continue
        try:
            fr = ad.from_detail(d, log=log, headless=not interactive)
            rec = pipeline.process_fetch_result(fr, store=store, source=ch_key, log=log)
            if rec.status == "failed":
                failed.append(aid)
            else:
                new_cnt += 1
        except Exception as e:
            failed.append(f"{aid}:{e}")
    stats = {"total": len(items), "new": new_cnt, "skipped": skipped, "failed": len(failed)}
    store.update_channel_health(ch_key, "ok", f"读取 {len(items)} 条，新增脱水 {new_cnt} 条", stats)
    return stats


def sync_douyin_dm(store: Store, *, limit: int = 20, title_hint: str = "",
                   interactive: bool = False, log=print) -> dict:
    try:
        ids = dy_ad.fetch_dm_shares(limit=limit, log=log, title_hint=title_hint, interactive=interactive)
    except vdy.NotLoggedIn as e:
        store.update_channel_health("douyin_dm", "login_required", str(e))
        return {"state": "login_required", "message": str(e), "new": 0}
    todo = [i for i in ids if not pipeline.would_skip(i, store=store)]
    res = pipeline.ingest_batch(todo, store=store, source="douyin_dm", interactive=interactive, log=log)
    stats = {"total": len(ids), "new": len(res["ok"]), "skipped": len(ids) - len(todo)}
    store.update_channel_health("douyin_dm", "ok", f"私信提取 {len(ids)} 条，新收录 {len(res['ok'])} 条", stats)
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


def sync_single_lane(lane: str, *, store: Store | None = None, interactive: bool = False, log=print) -> dict:
    st = store or Store()
    ch = config.load_settings().get("channels") or {}
    try:
        if lane == "douyin_collection":
            return sync_douyin_lane(st, "collection", limit=int(ch.get("douyin_limit", 20)), interactive=interactive, log=log)
        if lane == "douyin_like":
            return sync_douyin_lane(st, "like", limit=int(ch.get("douyin_limit", 20)), interactive=interactive, log=log)
        if lane == "douyin_dm":
            return sync_douyin_dm(st, limit=int(ch.get("douyin_limit", 20)), title_hint=str(ch.get("douyin_dm_title") or ""), interactive=interactive, log=log)
        if lane == "bilibili_toview":
            return sync_bilibili_toview(st, interactive=interactive, log=log)
        if lane == "bilibili_favorites":
            return sync_bilibili_favorites(st, limit=int(ch.get("bilibili_limit", 40)), interactive=interactive, log=log)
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
