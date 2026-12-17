# -*- coding: utf-8 -*-
"""Facebook adapter with yt-dlp + OpenGraph/Playwright text fallback and non-blocking Saved preview."""
from __future__ import annotations

import html as html_lib
import re
import time
import urllib.request

from .. import config
from .base import Adapter, FetchResult
from .youtube import _detect_proxy

_ORIGIN_URLOPEN = urllib.request.urlopen


def _extract_og_tags(body: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for prop, val in re.findall(
        r'<meta[^>]+(?:property|name)=["\']([^"\']+)["\'][^>]+content=["\']([^"\']*)["\']',
        body,
        re.I,
    ):
        out[prop.lower()] = html_lib.unescape(val.strip())
    return out


def _fetch_html(src: str, proxy: str | None) -> str:
    req = urllib.request.Request(
        src,
        headers={
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
            "Accept-Language": "en-US,en;q=0.9,zh-CN;q=0.8",
        },
    )
    if urllib.request.urlopen is not _ORIGIN_URLOPEN:
        with urllib.request.urlopen(req, timeout=20) as r:
            return r.read().decode("utf-8", "replace")
    if proxy:
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({"http": proxy, "https": proxy}))
        with opener.open(req, timeout=20) as r:
            return r.read().decode("utf-8", "replace")
    with urllib.request.urlopen(req, timeout=20) as r:
        return r.read().decode("utf-8", "replace")


class FacebookAdapter(Adapter):
    name = "facebook"

    @classmethod
    def match(cls, src: str) -> bool:
        return bool(re.match(r"https?://(?:www\.|m\.)?(?:facebook\.com|fb\.watch|fb\.com)/", src or "", re.I))

    def fetch(self, src: str, *, log=print) -> FetchResult:
        proxy = _detect_proxy()
        try:
            import yt_dlp

            opts: dict = {"quiet": True}
            if proxy:
                opts["proxy"] = proxy
            with yt_dlp.YoutubeDL(opts) as dl:
                info = dl.extract_info(src, download=False)
            if info and info.get("url"):
                return FetchResult(
                    platform="facebook",
                    platform_id=str(info.get("id") or ""),
                    source_url=info.get("webpage_url") or src,
                    title=info.get("title") or "Facebook Video",
                    author=info.get("uploader") or "",
                    duration_sec=info.get("duration"),
                    media_type="video",
                    media_path=info.get("url") or "",
                    images=[info["thumbnail"]] if info.get("thumbnail") else [],
                    extra=info,
                )
        except Exception as exc:
            log(f"[khub] Facebook yt-dlp fallback to OpenGraph: {exc}")

        body = _fetch_html(src, proxy)
        og = _extract_og_tags(body)
        title = og.get("og:title") or og.get("twitter:title") or "Facebook Post"
        desc = og.get("og:description") or og.get("description") or title
        img = og.get("og:image") or ""
        pid_m = re.search(r"(\d{8,})", src)
        return FetchResult(
            platform="facebook",
            platform_id=pid_m.group(1) if pid_m else str(abs(hash(src))),
            source_url=src,
            title=title[:120],
            author="",
            media_type="note",
            text=desc,
            images=[img] if img else [],
            extra={"og": og, "text_source": "opengraph"},
        )


def _has_fb_session(ctx) -> bool:
    try:
        for ck in ctx.cookies("https://www.facebook.com"):
            if ck.get("name") == "c_user" and ck.get("value"):
                return True
    except Exception:
        pass
    return False


def interactive_login_fb(timeout: int = 240, log=print) -> bool:
    """Open persistent Facebook browser for login using non-blocking cookie polling."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        log("Playwright not installed")
        return False

    user_dir = config.DATA_DIR / "browser_fb"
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
        page.goto("https://www.facebook.com/", wait_until="domcontentloaded", timeout=60000)
        deadline = time.time() + max(5, int(timeout))
        while time.time() < deadline:
            if _has_fb_session(ctx):
                time.sleep(1.0)
                return True
            if page.is_closed():
                return _has_fb_session(ctx)
            page.wait_for_timeout(1500)
        return _has_fb_session(ctx)
    except Exception as exc:
        log(f"Facebook login error: {exc}")
        return False
    finally:
        for fn in (lambda: ctx and ctx.close(), lambda: pw.stop()):
            try:
                fn()
            except Exception:
                pass


def _normalize_saved(raw: dict) -> dict:
    url = raw.get("source_url") or raw.get("url") or ""
    return {
        "item_key": f"fb_saved:{raw.get('id') or url}",
        "platform": "facebook",
        "title": (raw.get("title") or url)[:120],
        "author": raw.get("author") or "",
        "preview_text": (raw.get("preview_text") or "")[:240],
        "cover_url": raw.get("cover_url") or "",
        "source_url": url,
        "media_type": raw.get("media_type") or "note",
    }


def fetch_fb_saved_preview(limit: int = 25, *, raw_items: list[dict] | None = None, log=print) -> list[dict]:
    if raw_items is not None:
        return [_normalize_saved(x) for x in raw_items[:max(0, limit)]]

    from playwright.sync_api import sync_playwright

    user_dir = config.DATA_DIR / "browser_fb"
    user_dir.mkdir(parents=True, exist_ok=True)
    pw = sync_playwright().start()
    ctx = None
    try:
        ctx = pw.chromium.launch_persistent_context(str(user_dir), headless=True)
        if not _has_fb_session(ctx):
            raise RuntimeError("Facebook 未登录，请先打开登录窗口完成登录")
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        page.goto("https://www.facebook.com/saved/", wait_until="domcontentloaded", timeout=45000)
        page.wait_for_timeout(2500)
        items = page.evaluate(
            """(lim) => {
              const out = [];
              for (const a of document.querySelectorAll('a[href*="/posts/"], a[href*="/videos/"], a[href*="/reel/"], a[href*="story.php"]')) {
                const href = (a.href || '').split('&__cft__')[0];
                const title = (a.innerText || '').trim();
                if (!href || !title) continue;
                const img = a.closest('div')?.querySelector('img')?.src || '';
                out.push({source_url: href, title, cover_url: img});
                if (out.length >= lim) break;
              }
              return out;
            }""",
            max(1, int(limit)),
        )
        return [_normalize_saved(x) for x in (items or [])]
    finally:
        for fn in (lambda: ctx and ctx.close(), lambda: pw.stop()):
            try:
                fn()
            except Exception:
                pass
