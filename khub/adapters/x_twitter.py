# -*- coding: utf-8 -*-
"""X / Twitter adapter with fxtwitter API, proxy detection, self-reply Thread stitching, and non-blocking bookmarks."""
from __future__ import annotations

import json
import re
import time
import urllib.request
from urllib.parse import urlsplit

from .. import config
from .base import Adapter, FetchResult
from .youtube import _detect_proxy

_STATUS_URL_RE = re.compile(
    r"https?://(?:www\.)?(?:x\.com|twitter\.com|fxtwitter\.com|vxtwitter\.com)/(?:([^/?#]+)/status|i/web/status)/(\d+)",
    re.I,
)
_ORIGIN_URLOPEN = urllib.request.urlopen


def _open_json(url: str, *, timeout: int = 30) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": "khub/2.0", "Accept": "application/json"})
    if urllib.request.urlopen is not _ORIGIN_URLOPEN:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8", "replace"))
    proxy = _detect_proxy()
    if proxy:
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({"http": proxy, "https": proxy}))
        with opener.open(req, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8", "replace"))
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8", "replace"))


def _tweet_obj(data: dict) -> dict:
    return data.get("tweet") or data.get("status") or data


def _extract_photos(tweet: dict) -> list[str]:
    media = tweet.get("media") or {}
    return [x.get("url") for x in (media.get("photos") or []) if isinstance(x, dict) and x.get("url")]


def _extract_video(tweet: dict) -> str:
    media = tweet.get("media") or {}
    videos = media.get("videos") or []
    return videos[0].get("url", "") if videos and isinstance(videos[0], dict) else ""


def _same_author(a: dict, b: dict) -> bool:
    sa = (a.get("screen_name") or a.get("id") or "").lower()
    sb = (b.get("screen_name") or b.get("id") or "").lower()
    return bool(sa and sb and sa == sb)


class XTwitterAdapter(Adapter):
    name = "x"

    @classmethod
    def match(cls, src: str) -> bool:
        return bool(
            re.match(r"https?://(?:www\.)?(?:x\.com|twitter\.com|fxtwitter\.com|vxtwitter\.com)/", src or "", re.I)
        )

    def _parse_status_target(self, src: str) -> tuple[str, str]:
        m = _STATUS_URL_RE.search(src or "")
        if not m:
            raise ValueError("X status URL required")
        user_seg = m.group(1) or "i"
        return user_seg, m.group(2)

    def fetch(self, src: str, *, log=print, fetch_thread: bool = True) -> FetchResult:
        user_seg, status_id = self._parse_status_target(src)
        api = f"https://api.fxtwitter.com/{user_seg}/status/{status_id}"
        data = _open_json(api)
        tweet = _tweet_obj(data)

        chain = [tweet]
        seen = {str(tweet.get("id") or status_id)}

        if fetch_thread and not isinstance(tweet.get("thread"), list):
            # Walk backward to thread root when target is a mid-thread self-reply.
            cur = tweet
            cur_author = cur.get("author") or {}
            for _ in range(15):
                parent_id = str(cur.get("replying_to_status") or "").strip()
                parent_user = (cur.get("replying_to") or "").strip()
                if not parent_id or parent_id in seen:
                    break
                if parent_user and cur_author.get("screen_name") and parent_user.lower() != cur_author["screen_name"].lower():
                    break
                try:
                    pdata = _open_json(f"https://api.fxtwitter.com/{parent_user or user_seg}/status/{parent_id}")
                    pt = _tweet_obj(pdata)
                except Exception:
                    break
                if not _same_author(cur_author, pt.get("author") or {}):
                    break
                seen.add(parent_id)
                chain.insert(0, pt)
                cur = pt

            # Walk forward along author_reply when present.
            cur = tweet
            cur_author = cur.get("author") or {}
            for _ in range(15):
                nxt = cur.get("author_reply")
                if not isinstance(nxt, dict):
                    break
                nid = str(nxt.get("id") or "").strip()
                if not nid or nid in seen or not _same_author(cur_author, nxt.get("author") or {}):
                    break
                seen.add(nid)
                chain.append(nxt)
                cur = nxt

        return self._result(data, src, chain=chain)

    def _result(self, data: dict, src: str, *, chain: list[dict] | None = None) -> FetchResult:
        t = _tweet_obj(data)
        thread_list = t.get("thread") if isinstance(t.get("thread"), list) and t.get("thread") else (chain or [t])
        author = t.get("author") or {}

        texts: list[str] = []
        imgs: list[str] = []
        video = _extract_video(t)
        for item in thread_list:
            body = (item.get("text") or item.get("description") or "").strip()
            if body and body not in texts:
                texts.append(body)
            for u in _extract_photos(item):
                if u not in imgs:
                    imgs.append(u)
            if not video:
                video = _extract_video(item)

        text = "\n\n---\n\n".join(texts)
        quoted = t.get("quote") or t.get("quoted_tweet")
        if isinstance(quoted, dict) and quoted.get("text"):
            text += "\n\n> " + quoted["text"]

        return FetchResult(
            platform="x",
            platform_id=str(t.get("id") or ""),
            source_url=src,
            title=(texts[0] if texts else text)[:100],
            author=author.get("name") or author.get("screen_name") or "",
            media_type="video" if (video and not imgs) else "note",
            text=text,
            images=imgs,
            media_path=video,
            extra={
                "likes": t.get("likes"),
                "retweets": t.get("retweets"),
                "quoted": quoted,
                "thread": thread_list if len(thread_list) > 1 else t.get("thread"),
                "thread_count": len(thread_list),
            },
        )


def _has_x_session(ctx) -> bool:
    try:
        for ck in ctx.cookies("https://x.com"):
            if ck.get("name") == "auth_token" and ck.get("value"):
                return True
        for ck in ctx.cookies("https://twitter.com"):
            if ck.get("name") == "auth_token" and ck.get("value"):
                return True
    except Exception:
        pass
    return False


def interactive_login_x(timeout: int = 240, log=print) -> bool:
    """Open persistent X browser for manual login using non-blocking cookie polling."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        log("Playwright not installed")
        return False

    user_dir = config.DATA_DIR / "browser_x"
    user_dir.mkdir(parents=True, exist_ok=True)
    pw = sync_playwright().start()
    ctx = None
    try:
        last_err = None
        for ch in ("msedge", "chrome", "chromium"):
            try:
                kw = {"headless": False, "viewport": {"width": 1280, "height": 840}}
                if ch != "chromium":
                    kw["channel"] = ch
                ctx = pw.chromium.launch_persistent_context(str(user_dir), **kw)
                break
            except Exception as e:
                last_err = e
        if ctx is None:
            raise RuntimeError(f"找不到可用浏览器（Edge/Chrome/Chromium）：{last_err}")
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        page.goto("https://x.com/i/flow/login", wait_until="domcontentloaded", timeout=60000)
        deadline = time.time() + max(5, int(timeout))
        while time.time() < deadline:
            if _has_x_session(ctx):
                time.sleep(1.0)
                return True
            if page.is_closed():
                return _has_x_session(ctx)
            page.wait_for_timeout(1500)
        return _has_x_session(ctx)
    except Exception as exc:
        log(f"X login error: {exc}")
        return False
    finally:
        for fn in (lambda: ctx and ctx.close(), lambda: pw.stop()):
            try:
                fn()
            except Exception:
                pass


def _normalize_bookmark_item(raw: dict) -> dict:
    url = raw.get("source_url") or raw.get("url") or ""
    tid = raw.get("id") or ""
    if not url and tid:
        url = f"https://x.com/i/web/status/{tid}"
    title = (raw.get("title") or raw.get("text") or "").strip().splitlines()[0] if (raw.get("title") or raw.get("text")) else url
    return {
        "item_key": f"x_bookmarks:{tid or url}",
        "platform": "x",
        "title": title[:120],
        "author": raw.get("author") or raw.get("handle") or "",
        "preview_text": (raw.get("preview_text") or raw.get("text") or "")[:240],
        "cover_url": raw.get("cover_url") or "",
        "source_url": url,
        "published_at": raw.get("published_at") or "",
        "media_type": raw.get("media_type") or "note",
    }


def fetch_x_bookmarks_preview(limit: int = 30, *, raw_items: list[dict] | None = None, log=print) -> list[dict]:
    if raw_items is not None:
        return [_normalize_bookmark_item(x) for x in raw_items[:max(0, limit)]]

    from playwright.sync_api import sync_playwright

    user_dir = config.DATA_DIR / "browser_x"
    user_dir.mkdir(parents=True, exist_ok=True)
    pw = sync_playwright().start()
    ctx = None
    try:
        ctx = pw.chromium.launch_persistent_context(str(user_dir), headless=True)
        if not _has_x_session(ctx):
            raise RuntimeError("X/Twitter 未登录，请先点击登录 X 账号")
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        page.goto("https://x.com/i/bookmarks", wait_until="domcontentloaded", timeout=45000)
        page.wait_for_timeout(2500)
        if "/login" in page.url:
            raise RuntimeError("X/Twitter 登录态已失效，请重新登录")
        items = page.evaluate(
            """(lim) => {
              const out = [];
              for (const art of document.querySelectorAll('article[data-testid="tweet"]')) {
                const link = art.querySelector('a[href*="/status/"]');
                if (!link) continue;
                const href = link.href.split('?')[0];
                const txt = (art.querySelector('[data-testid="tweetText"]')?.innerText || '').trim();
                const user = (art.querySelector('[data-testid="User-Name"]')?.innerText || '').split('\\n')[0];
                const img = art.querySelector('img[src*="pbs.twimg.com/media"]')?.src || '';
                out.push({source_url: href, text: txt, author: user, cover_url: img});
                if (out.length >= lim) break;
              }
              return out;
            }""",
            max(1, int(limit)),
        )
        return [_normalize_bookmark_item(x) for x in (items or [])]
    finally:
        for fn in (lambda: ctx and ctx.close(), lambda: pw.stop()):
            try:
                fn()
            except Exception:
                pass
