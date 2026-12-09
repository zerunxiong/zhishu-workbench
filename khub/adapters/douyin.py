# -*- coding: utf-8 -*-
"""抖音适配器（分享链接 / 视频 ID / 图文 / 收藏夹 / 喜欢 / 分享给自己私信）。

关键升级：
- 后台定时同步强制 interactive=False（headless），未登录时秒级返回状态而不乱弹窗阻塞！
- 仅在用户主动点击「扫码重连」或手动投递且允许交互时打开登录窗口。
"""
import re
import threading

from .. import asr, config
from ..vendor import douyin as dy
from .base import Adapter, FetchResult

_LINK_RE = re.compile(r"https?://[^\s\u3000-\u303f\uff00-\uffef<>\"']*?(?:v\.douyin\.com|douyin\.com|iesdouyin\.com)[^\s\u3000-\u303f\uff00-\uffef<>\"')）】]*")
_ID_RE = re.compile(r"^\d{15,20}$")

_browser = None
_browser_lock = threading.Lock()


def get_browser(log=print, headless: bool = True):
    global _browser
    with _browser_lock:
        if _browser is None:
            _browser = dy.Browser("auto", log=log)
        _browser.start(headless=headless)
        return _browser


def interactive_login(log=print) -> bool:
    """供「渠道与管家」面板在 Worker 同一线程内触发可见窗口扫码登录（避免 Playwright 跨线程冲突）。"""
    global _browser
    with _browser_lock:
        if _browser is not None:
            try:
                _browser.close()
            except Exception:
                pass
            _browser = None
        _browser = dy.Browser("auto", log=log)
        _browser.start(headless=False)
        b = _browser
    ok = b.ensure_login(timeout=240, interactive=True)
    # 扫码完成后关闭可见窗口释放目录锁，后续后台静默同步自动切回无头模式
    with _browser_lock:
        try:
            b.close()
        except Exception:
            pass
        _browser = None
    return bool(ok)


def check_logged_in(log=print) -> bool:
    try:
        b = get_browser(log=log, headless=True)
        return b.logged_in()
    except Exception:
        return False


def _resilient(fn, headless: bool = True, log=print):
    global _browser
    b = get_browser(log=log, headless=headless)
    try:
        return fn(b)
    except RuntimeError as e:
        msg = str(e)
        if "event loop" not in msg.lower() and "Event loop is closed" not in msg:
            raise
        log(f"[khub] 抖音浏览器事件循环失效，正在自愈重建…")
        with _browser_lock:
            try:
                _browser and _browser.close()
            except Exception:
                pass
            _browser = dy.Browser("auto", log=log)
            _browser.start(headless=headless)
            b = _browser
        return fn(b)


class DouyinAdapter(Adapter):
    name = "douyin"

    @classmethod
    def match(cls, src: str) -> bool:
        s = (src or "").strip()
        return bool(_ID_RE.match(s)) or (bool(_LINK_RE.search(s)) and "douyin" in s)

    def fetch(self, src: str, *, log=print, interactive: bool = False) -> FetchResult:
        src = src.strip()
        if _ID_RE.match(src):
            aweme_id, kind = src, "video"
        else:
            m = _LINK_RE.search(src)
            if not m:
                raise ValueError(f"未找到有效抖音链接：{src[:80]}")
            aweme_id, kind = dy.resolve(m.group(0))

        def _detail(b):
            try:
                return b.fetch_detail(aweme_id, kind)
            except dy.NotLoggedIn:
                if not interactive:
                    raise
                b.ensure_login(interactive=True)
                return b.fetch_detail(aweme_id, kind)

        d = _resilient(_detail, headless=not interactive, log=log)
        return self.from_detail(d, log=log, headless=not interactive)

    def from_detail(self, d: dict, *, log=print, headless: bool = True) -> FetchResult:
        s = config.load_settings()
        aweme_id = str(d.get("aweme_id") or "")
        fr = FetchResult(
            platform="douyin",
            platform_id=aweme_id,
            source_url=d.get("url") or f"https://www.douyin.com/video/{aweme_id}",
            title=d.get("title") or f"抖音内容 {aweme_id}",
            author=d.get("author") or "",
            duration_sec=d.get("duration"),
            media_type="note" if d.get("is_note") else "video",
            extra={"cover": d.get("cover"), "is_ad": bool(d.get("is_ad"))},
        )

        if d.get("is_note"):
            imgs = d.get("images") or []
            dest = config.MEDIA_DIR / f"douyin_{aweme_id}_img"
            if imgs:
                files = _resilient(lambda bb: bb.download_images(imgs, dest), headless=headless, log=log)
                fr.images = [str(f) for f in files]
            if d.get("desc"):
                fr.text = d["desc"]
                fr.extra["body_text"] = d["desc"]
            return fr

        if s.get("use_subtitles", True) and d.get("subtitle_urls"):
            for su in d["subtitle_urls"]:
                try:
                    raw = _resilient(lambda bb: bb.fetch_text(su), headless=headless, log=log)
                    text = asr.parse_subtitle(raw)
                except Exception:
                    continue
                if len(text) >= 25:
                    fr.text = text
                    fr.segments = [
                        seg.to_dict() if hasattr(seg, "to_dict") else seg
                        for seg in asr.subtitle_segments(raw)
                    ]
                    fr.extra["text_source"] = "subtitle"
                    return fr

        dest = config.MEDIA_DIR / f"douyin_{aweme_id}.mp4"
        if not dest.is_file():
            _resilient(lambda bb: bb.download(d.get("play_urls") or [], dest), headless=headless, log=log)
        fr.media_path = str(dest)
        return fr


# ---- 列表与私信同步
_JS_OPEN_MSG = """() => {
  for (const el of document.querySelectorAll('div,span,a')) {
    const t = (el.innerText||'').trim();
    if (t === '消息' && el.offsetParent !== null) {
      const r = el.getBoundingClientRect();
      if (r.width > 0 && r.height > 0) return {x: r.x + r.width/2, y: r.y + r.height/2};
    }
  }
  return null;
}"""

_JS_CONV_LIST = """() => {
  const out = [];
  document.querySelectorAll('[data-e2e="conversation-item"]').forEach((el, i) => {
    const tEl = el.querySelector('[class*="onversationItemtitle"]');
    const title = tEl ? (tEl.innerText||'').trim().split('\\n')[0] : (el.innerText||'').split('\\n')[0];
    const r = el.getBoundingClientRect();
    out.push({i, title, x: Math.round(r.x + r.width/2), y: Math.round(r.y + 20)});
  });
  return out;
}"""


def extract_dm_ids(pb: bytes) -> list[str]:
    ids = [m.decode() for m in re.findall(rb'"itemId":"(\d{15,20})"', pb)]
    for m in re.finditer(rb"share_item_id", pb):
        mm = re.search(rb"(\d{15,20})", pb[m.end(): m.end() + 40])
        if mm:
            ids.append(mm.group(1).decode())
    uniq = list(dict.fromkeys(ids))
    uniq.sort(key=int, reverse=True)
    return uniq


def fetch_dm_shares(limit: int = 20, log=print, title_hint: str = "", interactive: bool = False) -> list[str]:
    def _do(b):
        b.ensure_login(interactive=interactive)
        page = b.page
        page.goto("https://www.douyin.com/", wait_until="domcontentloaded", timeout=60000)
        page.wait_for_timeout(3000)
        hit = page.evaluate(_JS_OPEN_MSG)
        if not hit:
            raise dy.NotLoggedIn("未找到抖音消息入口（登录态可能已过期）")
        page.mouse.click(hit["x"], hit["y"])
        page.wait_for_timeout(3200)
        convs = page.evaluate(_JS_CONV_LIST)
        if not convs:
            raise RuntimeError("消息抽屉未返回会话列表")
        target = None
        if title_hint:
            for c in convs:
                if title_hint in (c.get("title") or ""):
                    target = c
                    break
            if target is None:
                raise RuntimeError(f"未找到标题包含「{title_hint}」的自聊会话")
        target = target or convs[0]
        pb = None
        for attempt in (1, 2):
            try:
                with page.expect_response(lambda r: "get_by_conversation" in r.url, timeout=15000) as wi:
                    page.mouse.click(target["x"], target["y"])
                pb = wi.value.body()
                break
            except Exception:
                if attempt == 1:
                    other = next((c for c in convs if c.get("i") != target.get("i")), None)
                    if other:
                        page.mouse.click(other["x"], other["y"])
                        page.wait_for_timeout(1000)
        if not pb:
            raise RuntimeError("未捕获到私信分享数据流")
        prefixes = {m.decode() for m in re.findall(rb'"share_id":"(\d+)_', pb)}
        if len(prefixes) > 1:
            raise RuntimeError("检测到多个发送者，疑似群聊/好友会话而非自聊，已安全中止")
        return extract_dm_ids(pb)[:limit]

    return _resilient(_do, headless=not interactive, log=log)


def sync_favorites(kind: str = "collection", limit: int = 20, log=print, interactive: bool = False) -> list[dict]:
    def _do(b):
        items = []
        b.sync_list(kind=kind, limit=limit, on_item=items.append, interactive=interactive)
        return items

    return _resilient(_do, headless=not interactive, log=log)
