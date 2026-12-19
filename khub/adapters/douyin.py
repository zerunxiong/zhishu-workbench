# -*- coding: utf-8 -*-
"""抖音适配器（分享链接 / 视频 ID / 图文 / 收藏夹 / 喜欢 / 分享给自己私信）。

关键升级：
- 后台定时同步强制 interactive=False（headless），未登录时秒级返回状态而不乱弹窗阻塞！
- 仅在用户主动点击「扫码重连」或手动投递且允许交互时打开登录窗口。
"""
import json
import re
import threading
import time
from datetime import datetime
from urllib.error import HTTPError

from .. import asr, config
from ..comment_filter import select_comment_threads
from ..vendor import douyin as dy
from .base import Adapter, FetchResult

_LINK_RE = re.compile(r"https?://[^\s\u3000-\u303f\uff00-\uffef<>\"']*?(?:v\.douyin\.com|douyin\.com|iesdouyin\.com)[^\s\u3000-\u303f\uff00-\uffef<>\"')）】]*")
_ID_RE = re.compile(r"^\d{15,20}$")

import queue

_browser = None
_browser_lock = threading.Lock()


class _DouyinBrowserActor:
    """所有抖音 Playwright 操作统一在同一个专属线程串行执行，彻底根治跨线程 greenlet 崩溃、孤儿浏览器锁死目录与无 IndexedDB 抽屉为空问题。"""

    def __init__(self):
        self._q: "queue.Queue[tuple]" = queue.Queue()
        self._thread: threading.Thread | None = None
        self._init_lock = threading.Lock()

    def _ensure_thread(self):
        with self._init_lock:
            if self._thread is None or not self._thread.is_alive():
                self._thread = threading.Thread(target=self._loop, daemon=True, name="khub-douyin-actor")
                self._thread.start()

    def _loop(self):
        while True:
            fn, done_evt, box = self._q.get()
            try:
                box["res"] = fn()
            except BaseException as exc:
                box["err"] = exc
            finally:
                done_evt.set()

    def run(self, fn, timeout: float | None = 300.0):
        if threading.current_thread() is self._thread:
            return fn()
        self._ensure_thread()
        evt = threading.Event()
        box: dict = {}
        self._q.put((fn, evt, box))
        if not evt.wait(timeout=timeout):
            raise TimeoutError("抖音浏览器任务排队或执行超时")
        if "err" in box:
            raise box["err"]
        return box.get("res")


_ACTOR = _DouyinBrowserActor()


def run_on_douyin_actor(fn, timeout: float | None = 300.0):
    return _ACTOR.run(fn, timeout=timeout)


# 旧 vendor.parse_aweme 会丢掉原始发布时间。只在适配器进程内包一层元数据 shim，
# 不修改 vendor 文件，也不改变其既有字段或返回值结构以外的行为。
if not getattr(dy.parse_aweme, "_khub_preserves_source_time", False):
    _vendor_parse_aweme = dy.parse_aweme

    def _parse_aweme_with_source_time(a: dict) -> dict:
        parsed = _vendor_parse_aweme(a)
        parsed["create_time"] = a.get("create_time") or a.get("createTime")
        return parsed

    _parse_aweme_with_source_time._khub_preserves_source_time = True
    dy.parse_aweme = _parse_aweme_with_source_time


def _iso_timestamp(value) -> str:
    """保留已有精确时间字符串；Unix 秒/毫秒统一转成本机 ISO 时间。"""
    if value in (None, ""):
        return ""
    if isinstance(value, (int, float)) or (isinstance(value, str) and value.strip().isdigit()):
        try:
            stamp = float(value)
            if stamp > 10_000_000_000:
                stamp /= 1000
            return datetime.fromtimestamp(stamp).astimezone().isoformat(timespec="seconds")
        except (ValueError, OverflowError, OSError):
            return str(value)
    return str(value)


def get_browser(log=print, headless: bool = True):
    def _get():
        global _browser
        if _browser is None:
            _browser = dy.Browser("auto", log=log)
        _browser.start(headless=headless)
        return _browser
    return _ACTOR.run(_get)


def close_browser():
    """在专属 Actor 线程内安全关闭缓存的抖音浏览器实例，100% 释放目录锁，绝不残留孤儿 msedge 进程。"""
    def _close():
        global _browser
        if _browser is not None:
            try:
                _browser.close()
            except Exception:
                pass
            _browser = None
    return _ACTOR.run(_close, timeout=30.0)


def interactive_login(log=print, timeout: int = 240) -> bool:
    """在独立线程内打开可见浏览器扫码/续期：先在 Actor 线程干净释放后台浏览器锁，再对比初始 Cookie 变化。"""
    close_browser()
    b = dy.Browser("auto", log=log)
    try:
        b.start(headless=False)
        try:
            b.page.bring_to_front()
        except Exception:
            pass
        b.page.goto("https://www.douyin.com/", wait_until="domcontentloaded", timeout=60000)
        b.page.wait_for_timeout(1500)
        markers = ("sessionid", "sessionid_ss", "sid_tt")

        def _snap() -> dict[str, str]:
            out: dict[str, str] = {}
            try:
                for c in b.ctx.cookies("https://www.douyin.com"):
                    n = c.get("name") or ""
                    v = c.get("value") or ""
                    if n in markers and v:
                        out[n] = v
            except Exception:
                pass
            return out

        initial = _snap()
        deadline = time.time() + max(10, int(timeout))
        while time.time() < deadline:
            if b.page.is_closed():
                return bool(_snap())
            cur = _snap()
            if cur and any(cur.get(k) != initial.get(k) for k in cur):
                b.page.wait_for_timeout(1500)
                return True
            b.page.wait_for_timeout(1500)
        return bool(_snap())
    finally:
        try:
            b.close()
        except Exception:
            pass


def check_logged_in(log=print) -> bool:
    def _chk():
        try:
            b = get_browser(log=log, headless=True)
            return b.logged_in()
        except Exception:
            return False
    try:
        return bool(_ACTOR.run(_chk, timeout=45.0))
    except Exception:
        return False


def _resilient(fn, headless: bool = True, log=print, timeout: float | None = 300.0):
    def _exec():
        global _browser
        b = get_browser(log=log, headless=headless)
        try:
            return fn(b)
        except Exception as e:
            msg = str(e)
            if not any(k in msg.lower() for k in ("event loop", "target page, context or browser has been closed", "browser has been closed", "nonetype")):
                raise
            log(f"[khub] 抖音浏览器连接失效（{msg[:60]}），正在 Actor 线程内自愈重建…")
            try:
                _browser and _browser.close()
            except Exception:
                pass
            _browser = dy.Browser("auto", log=log)
            _browser.start(headless=headless)
            return fn(_browser)
    return _ACTOR.run(_exec, timeout=timeout)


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
        source_channel = str(d.get("source_channel") or "douyin")
        fr = FetchResult(
            platform="douyin",
            platform_id=aweme_id,
            source_url=d.get("url") or f"https://www.douyin.com/video/{aweme_id}",
            title=d.get("title") or f"抖音内容 {aweme_id}",
            author=d.get("author") or "",
            duration_sec=d.get("duration"),
            media_type="note" if d.get("is_note") else "video",
            extra={
                "cover": d.get("cover"), "is_ad": bool(d.get("is_ad")),
                "source_channel": source_channel,
                "dm_sender": str(d.get("dm_sender") or ""),
                "dm_note": str(d.get("dm_note") or ""),
                "raw_caption": str(d.get("desc") or d.get("title") or ""),
                "collected_at": _iso_timestamp(d.get("collected_at")) or datetime.now().astimezone().isoformat(timespec="seconds"),
                "published_at": _iso_timestamp(d.get("published_at") or d.get("create_time")),
            },
        )
        c_pol = s.get("comments_policy") if isinstance(s.get("comments_policy"), dict) else {}
        if c_pol.get("enabled", True) and (d.get("comments") or d.get("comment_list")):
            fr.extra["comment_threads"] = parse_comment_payload(
                d.get("comments") or d.get("comment_list"),
                max_threads=int(c_pol.get("max_threads") or 8),
                max_replies=int(c_pol.get("max_replies") or 3),
                min_score=int(c_pol.get("min_score") or 30),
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
  const sels = [
    '[data-e2e="im-entry"]',
    '[data-e2e="im-icon"]',
    '[class*="im-entry"]',
    '[aria-label*="私信"]',
    '[aria-label*="消息"]',
    'a[href*="/im"]'
  ];
  for (const s of sels) {
    const direct = document.querySelector(s);
    if (direct) {
      const r = direct.getBoundingClientRect();
      if (r.width > 0 && r.height > 0 && r.top < 140) {
        return {x: r.x + r.width/2, y: r.y + r.height/2};
      }
    }
  }
  let best = null;
  for (const el of document.querySelectorAll('header div, header span, header a, header li, header button, div, span, a, li, button')) {
    if (el.offsetParent === null) continue;
    const t = (el.innerText || '').trim().replace(/\\s+/g, ' ');
    if (!t || t.length > 16) continue;
    if (/^(?:\\d+\\+?\\s*)?(消息|私信)(?:\\s*\\d+\\+?)?$/.test(t)) {
      const r = el.getBoundingClientRect();
      if (r.width > 0 && r.height > 0 && r.width < 180 && r.height < 100 && r.top < 140) {
        if (!best || r.width * r.height < best.area) {
          best = {x: r.x + r.width/2, y: r.y + r.height/2, area: r.width * r.height};
        }
      }
    }
  }
  return best ? {x: best.x, y: best.y} : null;
}"""

_JS_IS_DRAWER_OPEN = """() => {
  if (document.querySelector('[data-e2e="conversation-item"], [class*="conversationConversationList"], [class*="ConversationItem"], [class*="im-list-item"]')) {
    return true;
  }
  for (const el of document.querySelectorAll('div, section, aside')) {
    const r = el.getBoundingClientRect();
    if (r.width >= 220 && r.width <= 540 && r.height >= 260 && r.left >= window.innerWidth * 0.45) {
      const txt = (el.innerText || '').slice(0, 220);
      if (txt.includes('私信加载中') || (txt.includes('消息') && (txt.includes('搜索') || el.querySelector('input')))) {
        return true;
      }
    }
  }
  return false;
}"""


def open_msg_drawer_and_wait_convs(page) -> list[dict]:
    """直接点击抖音顶部「消息」按钮展开完整私信抽屉并轮询等待会话行渲染（不先悬停驻留，避免停在迷你提示浮层）。"""
    convs = page.evaluate(_JS_CONV_LIST) or []
    if convs:
        return convs
    hit = page.evaluate(_JS_OPEN_MSG)
    if not hit:
        page.wait_for_timeout(2200)
        hit = page.evaluate(_JS_OPEN_MSG)
    if not hit:
        return []
    for attempt in (1, 2):
        page.mouse.click(hit["x"], hit["y"])
        for _ in range(26):
            page.wait_for_timeout(500)
            convs = page.evaluate(_JS_CONV_LIST) or []
            if convs:
                return convs
        # 若首次点击被页面遮罩吃掉，移开鼠标再补点一次
        page.mouse.move(40, 40)
        page.wait_for_timeout(600)
        hit = page.evaluate(_JS_OPEN_MSG) or hit
    return page.evaluate(_JS_CONV_LIST) or []


_JS_CONV_LIST = """() => {
  const out = [];
  const seen = new Set();
  const pushRow = (el, titleRaw, avatar, lastMsg) => {
    const title = (titleRaw || '').trim();
    if (!title || title.length > 60) return;
    if (/^(消息|搜索|去设置|通知|投稿|充钻石|客户端|壁纸|全部|精选|推荐)$/.test(title)) return;
    if (seen.has(title)) return;
    seen.add(title);
    const r = el.getBoundingClientRect();
    out.push({
      i: out.length,
      title,
      avatar: avatar || '',
      last_msg: (lastMsg || '').trim().slice(0, 80),
      x: Math.round(r.x + r.width / 2),
      y: Math.round(r.y + Math.min(28, Math.max(12, r.height / 2)))
    });
  };

  // 1) 优先匹配显式会话节点
  const explicit = document.querySelectorAll('[data-e2e="conversation-item"], [class*="conversation-item"], [class*="ConversationItem"], [class*="conv-item"], [class*="im-list-item"]');
  explicit.forEach((el) => {
    const r = el.getBoundingClientRect();
    if (r.width < 120 || r.height < 36) return;
    const tEl = el.querySelector('[class*="onversationItemtitle"], [class*="title"], [class*="name"], [class*="nick"]');
    const lines = (el.innerText || '').split('\\n').map((s) => s.trim()).filter(Boolean);
    const title = tEl ? (tEl.innerText || '').trim().split('\\n')[0].trim() : (lines[0] || '');
    const lastMsg = lines.find((l) => l !== title && !/^\\d+\\+?$/.test(l) && !/^(刚刚|\\d+分钟前|\\d+小时前|\\d{1,2}:\\d{2}|昨天)$/.test(l)) || '';
    const img = el.querySelector('img');
    const avatar = img ? (img.currentSrc || img.src || '') : '';
    pushRow(el, title, avatar, lastMsg);
  });
  if (out.length > 0) return out;

  // 2) 结构兜底：定位右侧“消息 (99+)”抽屉面板内的“圆形头像 + 昵称”行
  let drawer = null;
  for (const el of document.querySelectorAll('div, section, aside')) {
    const r = el.getBoundingClientRect();
    if (r.width >= 240 && r.width <= 520 && r.height >= 300 && r.left >= window.innerWidth * 0.4) {
      const txt = (el.innerText || '').slice(0, 160);
      if (txt.includes('消息') && (txt.includes('搜索') || el.querySelector('input'))) {
        if (!drawer || r.width * r.height < drawer.area) {
          drawer = {el, area: r.width * r.height};
        }
      }
    }
  }
  const root = drawer ? drawer.el : document;
  const imgs = root.querySelectorAll('img');
  imgs.forEach((img) => {
    const ir = img.getBoundingClientRect();
    if (ir.width < 26 || ir.width > 68 || ir.height < 26 || ir.height > 68) return;
    if (Math.abs(ir.width - ir.height) > 12) return;
    let row = img.parentElement;
    for (let d = 0; d < 5 && row && row !== root; d++) {
      const rr = row.getBoundingClientRect();
      if (rr.width >= 180 && rr.width <= 480 && rr.height >= 44 && rr.height <= 110) {
        const lines = (row.innerText || '').split('\\n').map((s) => s.trim()).filter(Boolean);
        if (lines.length >= 1) {
          const title = lines.find((l) => !/^\\d+\\+?$/.test(l) && !/^(刚刚|\\d+分钟前|\\d+小时前|\\d{1,2}:\\d{2}|昨天)$/.test(l)) || lines[0];
          const lastMsg = lines.find((l) => l !== title && !/^\\d+\\+?$/.test(l) && !/^(刚刚|\\d+分钟前|\\d+小时前|\\d{1,2}:\\d{2}|昨天)$/.test(l)) || '';
          const avatar = img.currentSrc || img.src || '';
          pushRow(row, title, avatar, lastMsg);
          break;
        }
      }
      row = row.parentElement;
    }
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


def _json_string(value: str) -> str:
    try:
        return json.loads(f'"{value}"')
    except Exception:
        return value


def extract_dm_share_items(pb: bytes, *, default_sender: str = "", collected_at: str = "") -> list[dict]:
    """从已捕获的私信数据流提取视频 ID、会话发送者与紧邻文字附言。

    不额外请求接口；群聊发送者安全校验仍由浏览器采集入口负责。
    """
    text = pb.decode("utf-8", "ignore") if isinstance(pb, (bytes, bytearray)) else str(pb or "")
    matches = []
    for m in re.finditer(r'"itemId"\s*:\s*"(\d{15,20})"', text):
        matches.append((m.start(), m.group(1)))
    for m in re.finditer(r'"share_item_id"', text):
        mm = re.search(r"(\d{15,20})", text[m.end():m.end() + 40])
        if mm:
            matches.append((m.start(), mm.group(1)))
    matches.sort()
    seen = set()
    items = []
    for pos, aweme_id in matches:
        if aweme_id in seen:
            continue
        seen.add(aweme_id)
        nearby = text[max(0, pos - 1400):pos + 1400]

        def nearest(keys: tuple[str, ...]) -> str:
            candidates = []
            for key in keys:
                pat = rf'"{key}"\s*:\s*"((?:\\.|[^"\\])*)"'
                for m in re.finditer(pat, nearby):
                    value = _json_string(m.group(1)).strip()
                    if value:
                        candidates.append((abs((max(0, pos - 1400) + m.start()) - pos), value))
            return min(candidates, default=(0, ""), key=lambda x: x[0])[1]

        note = nearest(("dm_note", "note", "text")) or nearest(("content",))
        raw_title = nearest(("content_title", "aweTitle", "title", "desc"))
        sender = default_sender or nearest(("conversation_title", "nickname", "display_name", "sender_name"))
        create_time = nearest(("published_at",)) if '"published_at"' in nearby else ""
        if not create_time:
            raw_time = re.search(r'"(?:create_time|createTime)"\s*:\s*"?(\d{10,13})"?', nearby)
            create_time = raw_time.group(1) if raw_time else ""
        items.append({
            "aweme_id": aweme_id,
            "title": raw_title[:80] if raw_title and not raw_title.startswith("http") else "",
            "source_channel": "douyin_dm",
            "dm_sender": sender,
            "dm_note": note,
            "published_at": _iso_timestamp(create_time),
            "collected_at": _iso_timestamp(collected_at) or datetime.now().astimezone().isoformat(timespec="seconds"),
        })
    return items


# 语义化别名，供不经过浏览器的离线解析与测试复用。
extract_dm_metadata = extract_dm_share_items


def _fetch_dm_payload(
    log=print,
    title_hint: str = "",
    interactive: bool = False,
    allow_multi_sender: bool = False,
    max_scrolls: int = 0,
    isolated: bool = False,
    on_batch=None,
) -> tuple[bytes, str]:
    import random

    def _do(b):
        b.ensure_login(interactive=interactive)
        page = b.page
        captured: list[bytes] = []

        def _on_resp(r):
            u = r.url or ""
            if "get_by_conversation" in u or "messages_in_conversation" in u or ("/v1/message/" in u) or ("/im/" in u and "message" in u):
                try:
                    body = r.body()
                    if body:
                        captured.append(body)
                except Exception:
                    pass

        page.on("response", _on_resp)
        try:
            page.goto("https://www.douyin.com/jingxuan", wait_until="domcontentloaded", timeout=60000)
            page.wait_for_timeout(2800)
            hit = page.evaluate(_JS_OPEN_MSG)
            if not hit:
                page.wait_for_timeout(2200)
                hit = page.evaluate(_JS_OPEN_MSG)
            if not hit:
                raise dy.NotLoggedIn("未找到抖音消息入口（登录态可能已过期）")
            convs = open_msg_drawer_and_wait_convs(page)
            if not convs:
                raise RuntimeError("消息抽屉未返回会话列表")
            target = None
            if title_hint:
                norm_hint = re.sub(r"\s+", "", title_hint).replace("(", "（").replace(")", "）")
                for c in convs:
                    ct = str(c.get("title") or "")
                    norm_ct = re.sub(r"\s+", "", ct).replace("(", "（").replace(")", "）")
                    if title_hint in ct or norm_hint in norm_ct or norm_ct in norm_hint:
                        target = c
                        break
                if target is None:
                    raise RuntimeError(f"未找到标题包含「{title_hint}」的私信会话")
            target = target or convs[0]
            pb = None
            for attempt in (1, 2):
                captured.clear()
                try:
                    with page.expect_response(
                        lambda r: ("get_by_conversation" in (r.url or "")) or ("messages_in_conversation" in (r.url or "")),
                        timeout=12000,
                    ) as wi:
                        page.mouse.click(target["x"], target["y"])
                    pb = wi.value.body()
                    if pb:
                        break
                except Exception:
                    page.wait_for_timeout(2000)
                    if captured:
                        pb = b"\n".join(captured)
                        break
                    if attempt == 1:
                        other = next((c for c in convs if c.get("i") != target.get("i")), None)
                        if other:
                            page.mouse.click(other["x"], other["y"])
                            page.wait_for_timeout(1200)
            # 防风控向上滚动翻页：定位聊天区 messageMessageListlist，把视觉最顶部的消息节点 scrollIntoView + 滚轮上推
            scroll_budget = max(0, min(300, int(max_scrolls or 0)))
            if scroll_budget > 0 and (pb or captured):
                empty_streak = 0
                if callable(on_batch):
                    try:
                        on_batch(b"\n".join(([pb] if pb else []) + captured), str(target.get("title") or title_hint or ""))
                    except Exception:
                        pass
                for step in range(scroll_budget):
                    prev_count = len(captured)
                    scrolled = page.evaluate(
                        """() => {
                          let el = document.querySelector('[class*="messageMessageListlist"], [class*="MessageListlist"], [class*="message-list"]');
                          if (!el) {
                            for (const cand of document.querySelectorAll('div, ul, section')) {
                              const st = getComputedStyle(cand);
                              if (!/(auto|scroll)/.test(st.overflowY)) continue;
                              const r = cand.getBoundingClientRect();
                              if (r.left >= window.innerWidth * 0.5 && r.width >= 220 && r.height >= 260 && cand.scrollHeight > cand.clientHeight + 40) {
                                if (!el || cand.scrollHeight > el.scrollHeight) el = cand;
                              }
                            }
                          }
                          if (!el) return null;
                          const br = el.getBoundingClientRect();
                          // 找到容器内视觉位置最靠上的子消息块并触发 scrollIntoView，激活虚拟列表顶部 IntersectionObserver
                          let topChild = null;
                          let minTop = Infinity;
                          for (const ch of el.children) {
                            const cr = ch.getBoundingClientRect();
                            if (cr.height > 10 && cr.top < minTop) {
                              minTop = cr.top;
                              topChild = ch;
                            }
                          }
                          if (topChild) {
                            try { topChild.scrollIntoView({block: 'start'}); } catch (_) {}
                          }
                          const st = getComputedStyle(el);
                          if (st.flexDirection === 'column-reverse') {
                            el.scrollTop = -el.scrollHeight;
                          } else {
                            el.scrollTop = 0;
                          }
                          el.dispatchEvent(new Event('scroll', {bubbles: true}));
                          return {x: Math.round(br.x + br.width / 2), y: Math.round(br.y + Math.min(160, br.height / 2))};
                        }"""
                    )
                    if scrolled:
                        page.mouse.move(scrolled["x"], scrolled["y"])
                        if empty_streak > 0:
                            # 先微幅下滚离开顶部哨兵，再重新上推以 100% 重新激活虚拟列表 IntersectionObserver
                            page.mouse.wheel(0, 500)
                            page.wait_for_timeout(220)
                        page.mouse.wheel(0, -2000)
                        page.wait_for_timeout(350)
                        page.mouse.wheel(0, -2000)
                    # 等待新分页包到达（远期历史消息接口较慢，最多等 6 秒），随后加随机防风控呼吸停顿
                    for _ in range(24):
                        page.wait_for_timeout(250)
                        if len(captured) > prev_count:
                            break
                    page.wait_for_timeout(int(random.uniform(1100, 2000)))
                    if len(captured) > prev_count:
                        empty_streak = 0
                        if callable(on_batch):
                            try:
                                on_batch(b"\n".join(captured[prev_count:]), str(target.get("title") or title_hint or ""))
                            except Exception:
                                pass
                    else:
                        empty_streak += 1
                        if empty_streak >= 6:
                            break
            chunks = []
            if pb:
                chunks.append(pb)
            chunks.extend(captured)
            if chunks:
                pb = b"\n".join(chunks)
            if not pb:
                # DOM 兜底：若私信已通过 WebSocket/内存缓存直接渲染在聊天窗内，尝试提取视频链接 ID
                dom_ids = page.evaluate(
                    """() => {
                      const ids = [];
                      for (const a of document.querySelectorAll('a[href*="/video/"], a[href*="/note/"]')) {
                        const m = (a.getAttribute('href') || '').match(/(?:video|note)\\/(\\d{15,20})/);
                        if (m) ids.push(m[1]);
                      }
                      return Array.from(new Set(ids));
                    }"""
                ) or []
                if dom_ids:
                    pb = "".join(f'{{"itemId":"{vid}"}}' for vid in dom_ids).encode("utf-8")
            if not pb:
                raise RuntimeError("未捕获到私信分享数据流")
            if not allow_multi_sender:
                prefixes = {m.decode() for m in re.findall(rb'"share_id":"(\d+)_', pb)}
                if len(prefixes) > 1:
                    raise RuntimeError("检测到多个发送者，疑似群聊/好友会话而非自聊，已安全中止")
            return pb, str(target.get("title") or title_hint or "")
        finally:
            try:
                page.remove_listener("response", _on_resp)
            except Exception:
                pass

    # 始终走单线程 Actor 共享真实 msedge 持久化上下文（保留 IndexedDB 私信库，绝不争抢目录锁）
    return _resilient(_do, headless=not interactive, log=log, timeout=900.0)


def fetch_dm_share_items(
    limit: int = 20,
    log=print,
    title_hint: str = "",
    interactive: bool = False,
    allow_multi_sender: bool = False,
    max_scrolls: int = 0,
    isolated: bool = False,
    on_batch=None,
) -> list[dict]:
    pb, sender = _fetch_dm_payload(
        log=log,
        title_hint=title_hint,
        interactive=interactive,
        allow_multi_sender=allow_multi_sender,
        max_scrolls=max_scrolls,
        isolated=isolated,
        on_batch=on_batch,
    )
    return extract_dm_share_items(pb, default_sender=sender)[:max(0, int(limit))]


def fetch_dm_shares(limit: int = 20, log=print, title_hint: str = "", interactive: bool = False) -> list[str]:
    """兼容旧调用：仍只返回视频 ID；需要来源元数据时使用 fetch_dm_share_items。"""
    ids = [str(i["aweme_id"]) for i in fetch_dm_share_items(limit, log, title_hint, interactive)]
    ids.sort(key=int, reverse=True)
    return ids


def sync_favorites(kind: str = "collection", limit: int = 20, log=print, interactive: bool = False,
                   should_stop=lambda: False, item_filter=None) -> list[dict]:
    def _do(b):
        items = []
        collected_at = datetime.now().astimezone().isoformat(timespec="seconds")

        def on_item(d):
            d["source_channel"] = f"douyin_{kind}"
            d["collected_at"] = d.get("collected_at") or collected_at
            d["published_at"] = _iso_timestamp(d.get("published_at") or d.get("create_time"))
            if item_filter is not None and not item_filter(d):
                return
            items.append(d)

        b.sync_list(kind=kind, limit=limit, on_item=on_item, interactive=interactive, should_stop=should_stop)
        return items

    return _resilient(_do, headless=not interactive, log=log)


def parse_comment_payload(payload, *, max_threads: int = 5, max_replies: int = 3, min_score: int = 40) -> list[dict]:
    """解析页面已加载或单次评论请求返回的数据，绝不主动翻页。"""
    if isinstance(payload, list):
        raw = payload
    elif isinstance(payload, dict):
        data = payload.get("data") if isinstance(payload.get("data"), dict) else payload
        raw = data.get("comments") or data.get("comment_list") or data.get("replies") or []
    else:
        raw = []
    return select_comment_threads(raw, max_threads=max_threads, max_replies=max_replies, min_score=min_score)


def _risk_event(exc=None, payload=None) -> dict | None:
    status = getattr(exc, "status", None) or getattr(exc, "code", None)
    text = str(exc or "")
    if isinstance(payload, dict):
        code = payload.get("status_code", payload.get("code"))
        if code in (403, 429, -412, -352, 100053, 100026):
            status = code
        text += " " + str(payload.get("status_msg") or payload.get("message") or "")
    if status in (403, 429) or isinstance(exc, HTTPError) and exc.code in (403, 429):
        return {"platform": "douyin", "kind": "http_risk", "status": int(status), "message": text[:240]}
    if re.search(r"验证码|人机验证|安全验证|captcha|verify|403|429", text, re.I):
        return {"platform": "douyin", "kind": "captcha_or_risk", "status": status, "message": text[:240]}
    return None


def collect_comment_threads(*, aweme_id: str = "", preloaded=None, request_once=None,
                            on_risk=None, log=print, max_threads: int = 5,
                            max_replies: int = 3, min_score: int = 40) -> list[dict]:
    """顺带抓取精华评论：页面数据优先，否则只调用一次 request_once。

    403/429/验证码立即返回空列表并上报，不重试、不翻页、不尝试绕过验证。
    """
    payload = preloaded
    if payload is None and request_once is not None:
        try:
            payload = request_once(aweme_id)
        except Exception as exc:
            event = _risk_event(exc)
            if event:
                if on_risk:
                    on_risk(event)
                log(f"[khub] 抖音评论触发风控，已停止：{event['message']}")
            else:
                log(f"[khub] 抖音顺带评论读取跳过：{exc}")
            return []
    event = _risk_event(payload=payload)
    if event:
        if on_risk:
            on_risk(event)
        log("[khub] 抖音评论响应含风控标记，已停止")
        return []
    return parse_comment_payload(payload, max_threads=max_threads, max_replies=max_replies, min_score=min_score)


fetch_comment_threads_once = collect_comment_threads
