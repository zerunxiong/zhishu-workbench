# -*- coding: utf-8 -*-
"""Unified zero-download preview facade for Douyin DM/collections, Bilibili favs, Xiaohongshu, and Zhihu."""
from __future__ import annotations

import json
import re
import time
import urllib.request
from pathlib import Path

from .. import config
from . import bilibili as bili_ad

_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
)


def _preview(
    title: str,
    url: str = "",
    platform: str = "",
    *,
    author: str = "",
    cover_url: str = "",
    duration_sec: float | None = None,
    media_type: str = "video",
    item_key: str = "",
    extra: dict | None = None,
) -> dict:
    row = {
        "platform": platform,
        "title": title,
        "author": author,
        "cover_url": cover_url,
        "source_url": url,
        "duration_sec": duration_sec,
        "media_type": media_type,
        "raw_meta": extra or {},
    }
    if item_key:
        row["item_key"] = item_key
    return row


def _cookie_snapshot(ctx, domain: str, names: tuple[str, ...]) -> dict[str, str]:
    out: dict[str, str] = {}
    try:
        for ck in ctx.cookies(domain):
            name = ck.get("name") or ""
            val = ck.get("value") or ""
            if name in names and val:
                out[name] = val
    except Exception:
        pass
    return out


def _has_any_cookie(ctx, domain: str, names: tuple[str, ...]) -> bool:
    return bool(_cookie_snapshot(ctx, domain, names))


def _login_poll(
    user_dir: Path,
    url: str,
    cookie_names: tuple[str, ...],
    *,
    timeout: int = 240,
    dom_check_js: str = "",
    log=print,
) -> bool:
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        log("Playwright not installed")
        return False

    user_dir.mkdir(parents=True, exist_ok=True)
    pw = sync_playwright().start()
    ctx = None
    try:
        last_err = None
        for ch in ("msedge", "chrome", "chromium"):
            try:
                kw = {"headless": False, "viewport": {"width": 1280, "height": 860}}
                if ch != "chromium":
                    kw["channel"] = ch
                ctx = pw.chromium.launch_persistent_context(str(user_dir), **kw)
                break
            except Exception as e:
                last_err = e
        if ctx is None:
            raise RuntimeError(f"找不到可用浏览器（Edge/Chrome/Chromium）：{last_err}")
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        page.goto(url, wait_until="domcontentloaded", timeout=60000)
        page.wait_for_timeout(2000)
        initial = _cookie_snapshot(ctx, url, cookie_names)
        deadline = time.time() + max(5, int(timeout))
        while time.time() < deadline:
            if page.is_closed():
                return _has_any_cookie(ctx, url, cookie_names)
            if dom_check_js:
                try:
                    logged_in_dom = bool(page.evaluate(dom_check_js))
                except Exception:
                    logged_in_dom = False
                if logged_in_dom and _has_any_cookie(ctx, url, cookie_names):
                    time.sleep(1.5)
                    return True
            else:
                cur = _cookie_snapshot(ctx, url, cookie_names)
                if cur and any(cur.get(k) != initial.get(k) for k in cur):
                    time.sleep(1.5)
                    return True
            page.wait_for_timeout(1500)
        return _has_any_cookie(ctx, url, cookie_names)
    except Exception as exc:
        log(f"Login polling failed for {url}: {exc}")
        return False
    finally:
        for fn in (lambda: ctx and ctx.close(), lambda: pw.stop()):
            try:
                fn()
            except Exception:
                pass


_XHS_LOGGED_IN_JS = """() => {
    const hasLoginModal = !!document.querySelector('.login-container, .login-modal, [class*="login-modal"]');
    if (hasLoginModal) return false;
    const profileLink = document.querySelector('a[href*="/user/profile/"]');
    const loginBtn = Array.from(document.querySelectorAll('button, a')).some(el => (el.innerText || '').trim() === '登录');
    return !!profileLink && !loginBtn;
}"""


def interactive_login_xhs(timeout: int = 240, log=print) -> bool:
    return _login_poll(
        config.SOCIAL_BROWSER_DIR,
        "https://www.xiaohongshu.com/",
        ("web_session",),
        timeout=timeout,
        dom_check_js=_XHS_LOGGED_IN_JS,
        log=log,
    )


def interactive_login_zhihu(timeout: int = 240, log=print) -> bool:
    return _login_poll(
        config.DATA_DIR / "browser_zhihu",
        "https://www.zhihu.com/",
        ("z_c0",),
        timeout=timeout,
        log=log,
    )


def list_douyin_dm_conversations(headless: bool = True, log=print) -> list[dict]:
    """在独立隔离线程拉取抖音私信会话列表（含头像），避免与后台 Worker 线程的 Playwright 事件循环冲突。"""
    import threading
    from ..vendor import douyin as dy
    from .douyin import _JS_CONV_LIST, _JS_OPEN_MSG, close_browser

    close_browser()
    box: dict = {"items": [], "err": None}

    def _run():
        b = dy.Browser("auto", log=log)
        try:
            b.start(headless=headless)
            b.page.goto("https://www.douyin.com/jingxuan", wait_until="domcontentloaded", timeout=60000)
            b.page.wait_for_timeout(2800)
            hit = b.page.evaluate(_JS_OPEN_MSG)
            if not hit:
                b.page.wait_for_timeout(2000)
                hit = b.page.evaluate(_JS_OPEN_MSG)
            convs = []
            if hit:
                b.page.mouse.move(hit["x"], hit["y"])
                b.page.wait_for_timeout(1200)
                convs = b.page.evaluate(_JS_CONV_LIST) or []
                if not convs:
                    b.page.mouse.click(hit["x"], hit["y"])
                    # 抖音私信抽屉常先显示“私信加载中...”，轮询等待最多 12 秒直到会话行渲染出来
                    for _ in range(24):
                        b.page.wait_for_timeout(500)
                        convs = b.page.evaluate(_JS_CONV_LIST) or []
                        if convs:
                            break
            box["items"] = [
                {
                    "index": c.get("i", idx),
                    "title": c.get("title") or f"会话 {idx + 1}",
                    "avatar": c.get("avatar") or "",
                    "last_msg": c.get("last_msg") or "",
                    "x": c.get("x"),
                    "y": c.get("y"),
                }
                for idx, c in enumerate(convs)
            ]
        except Exception as exc:
            box["err"] = exc
        finally:
            try:
                b.close()
            except Exception:
                pass

    t = threading.Thread(target=_run, daemon=True, name="khub-douyin-dm-list")
    t.start()
    t.join(timeout=45)
    if box["err"] is not None:
        raise box["err"]
    return box["items"]


def fetch_douyin_dm_preview(
    conv_title_or_index,
    limit: int = 30,
    *,
    raw_pb: bytes | None = None,
    headless: bool = True,
    log=print,
) -> list[dict]:
    """Fetch preview item list from ANY Douyin DM conversation (friend/self) without downloading MP4 or ASR."""
    from .douyin import _JS_CONV_LIST, _JS_OPEN_MSG, extract_dm_ids, get_browser

    if raw_pb is not None:
        ids = extract_dm_ids(raw_pb)[:max(0, int(limit))]
        return [
            _preview(
                f"抖音分享 {vid}",
                f"https://www.douyin.com/video/{vid}",
                "douyin",
                item_key=f"douyin_dm:{conv_title_or_index}:{vid}",
                extra={"aweme_id": vid, "conversation": str(conv_title_or_index)},
            )
            for vid in ids
        ]

    b = get_browser(log=log, headless=headless)
    b.ensure_login(interactive=not headless)
    page = b.page
    page.goto("https://www.douyin.com/", wait_until="domcontentloaded", timeout=60000)
    page.wait_for_timeout(2000)
    hit = page.evaluate(_JS_OPEN_MSG)
    if not hit:
        raise RuntimeError("未找到抖音消息入口，请检查登录状态")
    page.mouse.click(hit["x"], hit["y"])
    page.wait_for_timeout(2000)
    convs = page.evaluate(_JS_CONV_LIST) or []
    if not convs:
        raise RuntimeError("消息抽屉未返回会话列表")

    target = None
    if isinstance(conv_title_or_index, int) or (isinstance(conv_title_or_index, str) and conv_title_or_index.isdigit()):
        idx = int(conv_title_or_index)
        target = next((c for c in convs if c.get("i") == idx), convs[idx] if 0 <= idx < len(convs) else None)
    else:
        hint = str(conv_title_or_index or "").strip()
        target = next((c for c in convs if hint and hint in (c.get("title") or "")), None)
    if target is None:
        raise RuntimeError(f"未找到抖音私信会话：{conv_title_or_index}")

    with page.expect_response(lambda r: "get_by_conversation" in r.url, timeout=15000) as wi:
        page.mouse.click(target["x"], target["y"])
    pb = wi.value.body()
    ids = extract_dm_ids(pb)[:max(0, int(limit))]
    conv_name = target.get("title") or str(conv_title_or_index)
    return [
        _preview(
            f"抖音分享 {vid}",
            f"https://www.douyin.com/video/{vid}",
            "douyin",
            item_key=f"douyin_dm:{conv_name}:{vid}",
            extra={"aweme_id": vid, "conversation": conv_name},
        )
        for vid in ids
    ]


def _normalize_douyin_preview(items: list[dict], kind: str) -> list[dict]:
    out = []
    for d in items:
        vid = str(d.get("aweme_id") or "")
        url = d.get("url") or (f"https://www.douyin.com/video/{vid}" if vid else "")
        out.append(
            _preview(
                d.get("title") or d.get("desc") or f"抖音 {vid}",
                url,
                "douyin",
                author=d.get("author") or "",
                cover_url=d.get("cover") or "",
                duration_sec=d.get("duration"),
                media_type="note" if d.get("is_note") else "video",
                item_key=f"douyin_{kind}:{vid or url}",
                extra={"aweme_id": vid, "kind": kind},
            )
        )
    return out


def sync_douyin_collection_preview(limit: int = 30, *, raw_items: list[dict] | None = None, log=print) -> list[dict]:
    if raw_items is not None:
        return _normalize_douyin_preview(raw_items[:max(0, limit)], "collection")
    from .douyin import sync_favorites

    return _normalize_douyin_preview(sync_favorites(kind="collection", limit=limit, log=log), "collection")


def sync_douyin_like_preview(limit: int = 30, *, raw_items: list[dict] | None = None, log=print) -> list[dict]:
    """Preview Douyin likes ONLY; never auto-writes to main records library."""
    if raw_items is not None:
        return _normalize_douyin_preview(raw_items[:max(0, limit)], "like")
    from .douyin import sync_favorites

    return _normalize_douyin_preview(sync_favorites(kind="like", limit=limit, log=log), "like")


def _bili_get(url: str, cookie: str) -> dict:
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    req = urllib.request.Request(
        url,
        headers={"User-Agent": _UA, "Referer": "https://www.bilibili.com/", "Cookie": cookie},
    )
    with opener.open(req, timeout=20) as r:
        return json.loads(r.read().decode("utf-8"))


def list_bilibili_fav_folders(data=None, *, cookie: str | None = None, log=print) -> list[dict]:
    if data is None:
        ck = cookie if cookie is not None else bili_ad.active_cookie(interactive=False, log=log)
        if not ck or "SESSDATA" not in ck:
            raise RuntimeError("B 站未登录或 Cookie 缺少 SESSDATA")
        nav = _bili_get("https://api.bilibili.com/x/web-interface/nav", ck)
        mid = ((nav.get("data") or {}).get("mid")) if nav.get("code") == 0 else None
        if not mid:
            raise RuntimeError("B 站登录态已过期，请重新扫码")
        data = _bili_get(f"https://api.bilibili.com/x/v3/fav/folder/created/list-all?up_mid={mid}", ck)
    elif isinstance(data, str):
        data = json.loads(data)

    raw_list = data.get("data", {}).get("list") if isinstance(data.get("data"), dict) else data.get("list", [])
    return [
        {
            "media_id": x.get("id") or x.get("media_id"),
            "title": x.get("title") or x.get("name", ""),
            "media_count": x.get("media_count", x.get("count", 0)),
        }
        for x in (raw_list or [])
    ]


def fetch_bilibili_folder_preview(
    media_id,
    folder_title: str = "",
    limit: int = 40,
    *,
    data: dict | None = None,
    cookie: str | None = None,
    log=print,
) -> list[dict]:
    if limit <= 0:
        return []
    medias = []
    if data is not None:
        medias = ((data.get("data") or {}).get("medias") if isinstance(data.get("data"), dict) else data.get("medias")) or []
    else:
        ck = cookie if cookie is not None else bili_ad.active_cookie(interactive=False, log=log)
        if not ck or "SESSDATA" not in ck:
            raise RuntimeError("B 站未登录或 Cookie 缺少 SESSDATA")
        pn = 1
        while len(medias) < limit:
            resp = _bili_get(
                f"https://api.bilibili.com/x/v3/fav/resource/list?media_id={media_id}&pn={pn}&ps=20&order=mtime&type=0&platform=web",
                ck,
            )
            if resp.get("code") != 0:
                break
            d = resp.get("data") or {}
            batch = d.get("medias") or []
            if not batch:
                break
            medias.extend(batch)
            if not d.get("has_more"):
                break
            pn += 1

    rows = []
    for m in medias:
        bvid = m.get("bvid")
        title = m.get("title") or ""
        if not bvid or (int(m.get("attr") or 0) & 1) or title in ("已失效视频", "已失效稿件"):
            continue
        upper = m.get("upper") or {}
        rows.append(
            _preview(
                title,
                f"https://www.bilibili.com/video/{bvid}",
                "bilibili",
                author=upper.get("name") or "",
                cover_url=m.get("cover") or "",
                duration_sec=m.get("duration"),
                media_type="video",
                item_key=f"bilibili_fav:{media_id}:{bvid}",
                extra={"media_id": media_id, "container_title": folder_title, "bvid": bvid},
            )
        )
        if len(rows) >= limit:
            break
    return rows


def fetch_xhs_favorites_preview(limit: int = 30, *, raw_items: list[dict] | None = None, log=print) -> list[dict]:
    if raw_items is not None:
        return [
            _preview(
                x.get("title") or x.get("source_url") or "",
                x.get("source_url") or x.get("url") or "",
                "xiaohongshu",
                author=x.get("author") or "",
                cover_url=x.get("cover_url") or "",
                media_type=x.get("media_type") or "note",
                item_key=f"xhs_fav:{x.get('id') or x.get('source_url') or x.get('url')}",
            )
            for x in raw_items[:max(0, limit)]
        ]

    from playwright.sync_api import sync_playwright

    config.SOCIAL_BROWSER_DIR.mkdir(parents=True, exist_ok=True)
    pw = sync_playwright().start()
    ctx = None
    try:
        ctx = pw.chromium.launch_persistent_context(str(config.SOCIAL_BROWSER_DIR), headless=True)
        if not _has_any_cookie(ctx, "https://www.xiaohongshu.com/", ("web_session",)):
            raise RuntimeError("小红书未登录，请先扫码登录")
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        page.goto("https://www.xiaohongshu.com/user/profile/me", wait_until="domcontentloaded", timeout=45000)
        page.wait_for_timeout(2000)
        items = page.evaluate(
            """(lim) => {
              const out = [];
              for (const a of document.querySelectorAll('a[href*="/explore/"], a[href*="/discovery/item/"]')) {
                const href = (a.href || '').split('?')[0];
                const card = a.closest('section, article, div');
                const title = (card?.querySelector('.title, span')?.innerText || a.innerText || '').trim();
                const img = card?.querySelector('img')?.src || '';
                if (!href) continue;
                out.push({source_url: href, title: title || href, cover_url: img});
                if (out.length >= lim) break;
              }
              return out;
            }""",
            max(1, int(limit)),
        )
        return fetch_xhs_favorites_preview(limit=limit, raw_items=items or [], log=log)
    finally:
        for fn in (lambda: ctx and ctx.close(), lambda: pw.stop()):
            try:
                fn()
            except Exception:
                pass


def fetch_zhihu_favorites_preview(limit: int = 30, *, raw_items: list[dict] | None = None, log=print) -> list[dict]:
    if raw_items is not None:
        return [
            _preview(
                x.get("title") or x.get("source_url") or "",
                x.get("source_url") or x.get("url") or "",
                "zhihu",
                author=x.get("author") or "",
                cover_url=x.get("cover_url") or "",
                media_type="article",
                item_key=f"zhihu_fav:{x.get('id') or x.get('source_url') or x.get('url')}",
            )
            for x in raw_items[:max(0, limit)]
        ]

    from playwright.sync_api import sync_playwright

    zhihu_dir = config.DATA_DIR / "browser_zhihu"
    zhihu_dir.mkdir(parents=True, exist_ok=True)
    pw = sync_playwright().start()
    ctx = None
    try:
        ctx = pw.chromium.launch_persistent_context(str(zhihu_dir), headless=True)
        if not _has_any_cookie(ctx, "https://www.zhihu.com/", ("z_c0",)):
            raise RuntimeError("知乎未登录，请先扫码登录")
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        page.goto("https://www.zhihu.com/collections/mine", wait_until="domcontentloaded", timeout=45000)
        page.wait_for_timeout(2000)
        items = page.evaluate(
            """(lim) => {
              const out = [];
              for (const a of document.querySelectorAll('a[href*="/collection/"], a[href*="/p/"], a[href*="/answer/"]')) {
                const href = (a.href || '').split('?')[0];
                const title = (a.innerText || '').trim();
                if (!href || !title) continue;
                out.push({source_url: href, title});
                if (out.length >= lim) break;
              }
              return out;
            }""",
            max(1, int(limit)),
        )
        return fetch_zhihu_favorites_preview(limit=limit, raw_items=items or [], log=log)
    finally:
        for fn in (lambda: ctx and ctx.close(), lambda: pw.stop()):
            try:
                fn()
            except Exception:
                pass
