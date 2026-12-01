# -*- coding: utf-8 -*-
"""小红书（xiaohongshu.com / xhslink.com）与知乎（zhihu.com / zhuanlan.zhihu.com）专用适配器。

防崩双层策略：
1) 优先轻量 HTTP 带浏览器头（及用户可选 Cookie）提取页面内嵌 SSR JSON（__INITIAL_STATE__ / js-initialData）与 OG 元数据；
2) 若遇动态渲染/风控拦截导致正文为空，自动启用本地 Playwright 无头持久上下文二次提取（图文还会下载图片走 OCR 识别图中干货）。
"""
import hashlib
import html as _html
import json
import re
import urllib.request
from pathlib import Path

from .. import config
from .base import Adapter, FetchResult

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36")

_XHS_RE = re.compile(r"https?://[^\s<>\"']*?(?:xiaohongshu\.com|xhslink\.com)[^\s<>\"')）】]*", re.I)
_ZHIHU_RE = re.compile(r"https?://[^\s<>\"']*?zhihu\.com[^\s<>\"')）】]*", re.I)


def _http_get_html(url: str, cookie: str = "", referer: str = "") -> tuple[str, str]:
    headers = {
        "User-Agent": UA,
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
    }
    if cookie:
        headers["Cookie"] = cookie.strip()
    if referer:
        headers["Referer"] = referer
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    req = urllib.request.Request(url, headers=headers)
    with opener.open(req, timeout=25) as r:
        raw = r.read(8 * 1024 * 1024)
        final_url = r.geturl()
    return raw.decode("utf-8", "replace"), final_url


def _strip_html(raw_html: str) -> str:
    txt = re.sub(r"<br\s*/?>", "\n", raw_html or "", flags=re.I)
    txt = re.sub(r"</(?:p|div|li|h[1-6]|blockquote)>", "\n\n", txt, flags=re.I)
    txt = re.sub(r"<[^>]+>", "", txt)
    txt = _html.unescape(txt)
    txt = re.sub(r"\n{3,}", "\n\n", txt)
    return txt.strip()


def _playwright_render(url: str, profile_sub: str, wait_ms: int = 2800) -> tuple[str, str, str]:
    """无头浏览器兜底抓取渲染后的 HTML 与 innerText。"""
    from playwright.sync_api import sync_playwright
    pdir = config.SOCIAL_BROWSER_DIR / profile_sub
    pdir.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as pw:
        ctx = None
        for ch in ("msedge", "chrome", "chromium"):
            try:
                kw = dict(
                    user_data_dir=str(pdir / ch),
                    headless=True,
                    viewport={"width": 1280, "height": 900},
                    locale="zh-CN",
                    args=["--disable-blink-features=AutomationControlled"],
                )
                if ch != "chromium":
                    kw["channel"] = ch
                ctx = pw.chromium.launch_persistent_context(**kw)
                break
            except Exception:
                continue
        if ctx is None:
            raise RuntimeError("未找到可用浏览器组件执行动态页面渲染")
        try:
            page = ctx.pages[0] if ctx.pages else ctx.new_page()
            page.goto(url, wait_until="domcontentloaded", timeout=35000)
            page.wait_for_timeout(wait_ms)
            html_str = page.content()
            body_txt = page.evaluate("""() => {
                const sels = ['#detail-desc', '.note-content', '.Post-RichText', '.RichContent-inner', 'article', 'main'];
                for (const s of sels) {
                    const el = document.querySelector(s);
                    if (el && (el.innerText || '').trim().length > 30) return el.innerText.trim();
                }
                return document.body ? document.body.innerText.trim() : '';
            }""") or ""
            return html_str, page.url, body_txt
        finally:
            ctx.close()


def _download_imgs(urls: list[str], dest_dir: Path, referer: str) -> list[str]:
    dest_dir.mkdir(parents=True, exist_ok=True)
    saved = []
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    for idx, u in enumerate(urls[:12], 1):
        if u.startswith("//"):
            u = "https:" + u
        try:
            req = urllib.request.Request(u, headers={"User-Agent": UA, "Referer": referer})
            with opener.open(req, timeout=25) as r:
                data = r.read(15 * 1024 * 1024)
            if len(data) < 2048:
                continue
            f = dest_dir / f"{idx:02d}.jpg"
            f.write_bytes(data)
            saved.append(str(f))
        except Exception:
            continue
    return saved


class XiaohongshuAdapter(Adapter):
    name = "xiaohongshu"

    @classmethod
    def match(cls, src: str) -> bool:
        return bool(_XHS_RE.search(src or ""))

    def fetch(self, src: str, *, log=print) -> FetchResult:
        m = _XHS_RE.search(src)
        url = m.group(0) if m else src.strip()
        s_cfg = config.load_settings()
        ck = s_cfg.get("xiaohongshu_cookie") or ""

        html_text, final_url, rendered_body = "", url, ""
        try:
            html_text, final_url = _http_get_html(url, cookie=ck, referer="https://www.xiaohongshu.com/")
        except Exception as e:
            log(f"[khub] 小红书静态抓取受阻（{e}），启用无头浏览器…")

        nid_m = re.search(r"/(?:explore|discovery/item)/([0-9a-fA-F]{16,32})", final_url)
        nid = nid_m.group(1) if nid_m else hashlib.sha1(final_url.encode("utf-8")).hexdigest()[:16]

        title, desc, author, img_urls, video_url = "", "", "", [], ""

        def _parse_xhs_html(ht: str):
            nonlocal title, desc, author, img_urls, video_url
            mt = re.search(r'<meta[^>]+property=["\']og:title["\'][^>]+content=["\']([^"\']+)["\']', ht, re.I)
            if mt:
                title = re.sub(r"\s*-\s*小红书.*$", "", _html.unescape(mt.group(1))).strip()
            md = re.search(r'<meta[^>]+name=["\']description["\'][^>]+content=["\']([^"\']+)["\']', ht, re.I)
            if md:
                desc = _html.unescape(md.group(1)).strip()
            imgs = re.findall(r'<meta[^>]+property=["\']og:image["\'][^>]+content=["\']([^"\']+)["\']', ht, re.I)
            if imgs:
                img_urls = list(dict.fromkeys(_html.unescape(x) for x in imgs))
            mv = re.search(r'<meta[^>]+property=["\']og:video["\'][^>]+content=["\']([^"\']+)["\']', ht, re.I)
            if mv:
                video_url = _html.unescape(mv.group(1)).strip()
            st_m = re.search(r"window\.__INITIAL_STATE__\s*=\s*(\{.*?\})\s*</script>", ht, re.S)
            if st_m:
                raw_json = re.sub(r"\bundefined\b", "null", st_m.group(1))
                try:
                    st = json.loads(raw_json)
                    nd_map = ((st.get("note") or {}).get("noteDetailMap") or {})
                    for v in nd_map.values():
                        note = (v or {}).get("note") or {}
                        if note:
                            title = note.get("title") or title
                            desc = note.get("desc") or desc
                            author = ((note.get("user") or {}).get("nickname")) or author
                            for im in note.get("imageList") or []:
                                u = im.get("urlDefault") or im.get("urlPre") or ""
                                if u and u not in img_urls:
                                    img_urls.append(u)
                            break
                except Exception:
                    pass

        if html_text:
            _parse_xhs_html(html_text)

        if len(desc) < 15 and not img_urls and not video_url:
            try:
                html_text, final_url, rendered_body = _playwright_render(final_url, "xhs")
                _parse_xhs_html(html_text)
                if not desc and len(rendered_body) > 20:
                    desc = rendered_body
            except Exception as e:
                log(f"[khub] 小红书无头渲染警告：{e}")

        saved_imgs = _download_imgs(img_urls, config.MEDIA_DIR / f"xhs_{nid}_img", "https://www.xiaohongshu.com/") if img_urls else []
        media_path = ""
        if video_url and not desc and not saved_imgs:
            dest = config.MEDIA_DIR / f"xhs_{nid}.mp4"
            try:
                opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
                req = urllib.request.Request(video_url, headers={"User-Agent": UA, "Referer": "https://www.xiaohongshu.com/"})
                with opener.open(req, timeout=60) as r:
                    dest.write_bytes(r.read())
                media_path = str(dest)
            except Exception:
                pass

        if not desc and not saved_imgs and not media_path:
            raise RuntimeError("小红书帖子受登录墙限制未读到正文（可在「设置」填入小红书 Cookie 提升抓取率）")

        return FetchResult(
            platform="xiaohongshu",
            platform_id=nid,
            source_url=final_url,
            title=title or (desc.splitlines()[0][:36] if desc else f"小红书笔记 {nid}"),
            author=author or "小红书作者",
            media_type="video" if media_path else "note",
            text=desc,
            media_path=media_path,
            images=saved_imgs,
            extra={"text_source": "xhs_note", "image_count": len(saved_imgs)},
        )


class ZhihuAdapter(Adapter):
    name = "zhihu"

    @classmethod
    def match(cls, src: str) -> bool:
        return bool(_ZHIHU_RE.search(src or ""))

    def fetch(self, src: str, *, log=print) -> FetchResult:
        m = _ZHIHU_RE.search(src)
        url = m.group(0) if m else src.strip()
        ck = (config.load_settings().get("zhihu_cookie") or "").strip()

        html_text, final_url, body = "", url, ""
        title, author = "", ""

        try:
            html_text, final_url = _http_get_html(url, cookie=ck, referer="https://www.zhihu.com/")
        except Exception as e:
            log(f"[khub] 知乎直连受限（{e}），切换无头浏览器提取…")

        def _extract_zhihu(ht: str):
            nonlocal title, author, body
            mt = re.search(r"<title[^>]*>(.*?)</title>", ht, re.I | re.S)
            if mt:
                title = re.sub(r"\s*[-–—]\s*知乎.*$", "", _html.unescape(mt.group(1))).strip()
            jm = re.search(r'<script[^>]+id=["\']js-initialData["\'][^>]*>(.*?)</script>', ht, re.S)
            if jm:
                try:
                    init = json.loads(jm.group(1))
                    entities = (init.get("initialState") or {}).get("entities") or {}
                    for bucket in ("articles", "answers", "questions"):
                        items = entities.get(bucket) or {}
                        for item in items.values():
                            if not isinstance(item, dict):
                                continue
                            content_html = item.get("content") or item.get("detail") or ""
                            if content_html and len(content_html) > len(body):
                                body = _strip_html(content_html)
                                title = item.get("title") or ((item.get("question") or {}).get("title")) or title
                                author = ((item.get("author") or {}).get("name")) or author
                except Exception:
                    pass
            if len(body) < 60:
                rm = re.search(r'class=["\'][^"\']*(?:Post-RichText|RichContent-inner|RichText)[^"\']*["\'][^>]*>(.*?)</(?:div|article)>', ht, re.S | re.I)
                if rm:
                    body = _strip_html(rm.group(1))

        if html_text:
            _extract_zhihu(html_text)

        if len(body) < 80:
            try:
                html_text, final_url, rendered = _playwright_render(final_url, "zhihu")
                _extract_zhihu(html_text)
                if len(body) < 80 and len(rendered) >= 80 and "安全验证" not in rendered[:100]:
                    body = rendered
            except Exception as e:
                log(f"[khub] 知乎动态提取失败：{e}")

        if len(body) < 50 or "安全验证" in title:
            raise RuntimeError("知乎页面触发登录/安全验证拦截（可在「设置」补充知乎 Cookie，或复制正文投递）")

        pid = hashlib.sha1(final_url.encode("utf-8")).hexdigest()[:16]
        return FetchResult(
            platform="zhihu",
            platform_id=pid,
            source_url=final_url,
            title=title or f"知乎精选 {pid[:8]}",
            author=author or "知乎答主",
            media_type="article",
            text=body,
            extra={"text_source": "zhihu_article", "chars": len(body)},
        )
