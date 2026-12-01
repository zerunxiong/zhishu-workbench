# -*- coding: utf-8 -*-
"""B 站持久登录浏览器（扫码一次，登录态落盘，复刻抖音同款机制）。

独立 Edge/Chrome profile（kb/browser/<channel>），与抖音的 profile 互不干扰，
可与抖音浏览器同时运行。登录态过期时弹窗等扫码（ensure_login）。

对外主要入口：
    cookie_header(log=..., interactive=True/False, should_stop=...) -> str
        返回完整 Cookie 头字符串（含 SESSDATA）。拿不到返回 ""。
        interactive=False 时绝不弹窗等扫码（后台轮询用），只读已有登录态。
"""
from __future__ import annotations

import threading
import time
from pathlib import Path

from ..config import BILI_BROWSER_DIR


class BiliError(RuntimeError):
    pass


class NotLoggedIn(BiliError):
    pass


_HOME = "https://www.bilibili.com/"
_LOGIN_MARKERS = ("SESSDATA", "DedeUserID")   # 任一存在即视为已登录


class BiliBrowser:
    """持久 context 浏览器，只管登录态与 cookie 提取。"""

    def __init__(self, preference: str = "auto", log=print):
        self.preference = preference
        self.log = log
        self.pw = None
        self.ctx = None
        self.page = None

    def _channels(self):
        p = self.preference
        if p in ("msedge", "chrome", "chromium"):
            return [p]
        return ["msedge", "chrome", "chromium"]

    def start(self, headless=False):
        if self.ctx:
            return
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            raise BiliError("缺少 playwright 组件，无法使用 B 站扫码登录")
        self.pw = sync_playwright().start()
        errors = []
        for ch in self._channels():
            try:
                kw = dict(
                    user_data_dir=str(BILI_BROWSER_DIR / ch),
                    headless=headless,
                    viewport={"width": 1280, "height": 860},
                    locale="zh-CN",
                    args=["--disable-blink-features=AutomationControlled"],
                    ignore_default_args=["--enable-automation"],
                )
                if ch != "chromium":
                    kw["channel"] = ch
                self.ctx = self.pw.chromium.launch_persistent_context(**kw)
                self.ctx.add_init_script(
                    "Object.defineProperty(navigator,'webdriver',{get:()=>undefined})")
                self.page = self.ctx.pages[0] if self.ctx.pages else self.ctx.new_page()
                return
            except Exception as e:
                errors.append(f"{ch}: {str(e).splitlines()[0][:120]}")
        self.close()
        raise BiliError("找不到可用的浏览器（Edge/Chrome/内置 Chromium）：\n" + "\n".join(errors))

    def close(self):
        for fn in (lambda: self.ctx and self.ctx.close(), lambda: self.pw and self.pw.stop()):
            try:
                fn()
            except Exception:
                pass
        self.pw = self.ctx = self.page = None

    # ---- 登录态
    def logged_in(self) -> bool:
        try:
            for c in self.ctx.cookies("https://www.bilibili.com"):
                if c["name"] in _LOGIN_MARKERS and c.get("value"):
                    return True
        except Exception:
            pass
        return False

    def ensure_login(self, timeout=300, should_stop=lambda: False):
        self.start()
        if self.logged_in():
            return True
        if not self.page.url.startswith("https://www.bilibili.com"):
            self.page.goto(_HOME, wait_until="domcontentloaded", timeout=60000)
        if self.logged_in():
            return True
        self.log("请在弹出的浏览器窗口里登录 B 站（右上角「登录」→ 扫码或手机号）。最多等 5 分钟……")
        try:
            self.page.bring_to_front()
        except Exception:
            pass
        end = time.time() + timeout
        while time.time() < end:
            if should_stop():
                return False
            if self.logged_in():
                self.log("B 站登录成功，登录状态已保存，下次不用再扫码。")
                self.page.wait_for_timeout(1500)
                return True
            self.page.wait_for_timeout(2000)
        raise NotLoggedIn("等了 5 分钟还没登录 B 站，已取消。")

    def cookie_header(self) -> str:
        """当前 profile 的 bilibili cookie → 'k=v; k=v' 完整头。未登录返回 ''。"""
        if not self.ctx:
            return ""
        if not self.logged_in():
            return ""
        parts = []
        seen = set()
        for c in self.ctx.cookies("https://www.bilibili.com"):
            n = c.get("name")
            if not n or n in seen or not c.get("value"):
                continue
            seen.add(n)
            parts.append(f"{n}={c['value']}")
        return "; ".join(parts)


# ---- 模块级单例（与 douyin 适配器同款：懒启动 + 死 loop 自愈）
_browser: BiliBrowser | None = None
_lock = threading.Lock()


def get_browser(log=print) -> BiliBrowser:
    global _browser
    with _lock:
        if _browser is None:
            _browser = BiliBrowser(log=log)
        return _browser


def drop_browser():
    """登录态浏览器出问题时丢弃单例，下次重建。"""
    global _browser
    with _lock:
        b, _browser = _browser, None
    if b is not None:
        try:
            b.close()
        except Exception:
            pass


def _resilient(fn, *args, log=print, **kw):
    """playwright 死 event loop 自愈：重建浏览器重试一次。"""
    b = get_browser(log)
    try:
        return fn(b, *args, **kw)
    except RuntimeError as e:
        msg = str(e)
        if "event loop" not in msg and "Event loop is closed" not in msg:
            raise
        log("浏览器连接失效，正在重建…")
        drop_browser()
        b = get_browser(log)
        return fn(b, *args, **kw)


def cookie_header(log=print, interactive=True, should_stop=lambda: False,
                  timeout=300) -> str:
    """取 B 站 cookie 头。

    interactive=False：headless 静默读持久登录态，未登录返回 ""（绝不弹窗）。
    interactive=True ：已有登录态直接用；没有则弹 Edge 窗口等扫码（前台场景）。
    """
    if not interactive:
        return _quiet_cookie(log)

    def _do(b: BiliBrowser) -> str:
        b.start(headless=False)
        if b.logged_in():
            return b.cookie_header()
        b.ensure_login(timeout=timeout, should_stop=should_stop)
        return b.cookie_header()

    try:
        return _resilient(_do, log=log)
    except NotLoggedIn as e:
        log(str(e))
        return ""
    except BiliError as e:
        log(f"B 站登录浏览器不可用：{e}")
        return ""


def _quiet_cookie(log=print) -> str:
    """headless 静默读持久登录态；未登录/出错返回 ''，不留窗口。"""
    with _lock:
        existing = _browser
    if existing is not None and existing.ctx is not None:
        try:                                  # 已有可见实例（如抖音式同步在用）直接读
            return existing.cookie_header() if existing.logged_in() else ""
        except Exception:
            return ""
    tmp = BiliBrowser(log=log)
    try:
        tmp.start(headless=True)
        return tmp.cookie_header() if tmp.logged_in() else ""
    except Exception as e:
        log(f"[bili] headless 读取登录态失败：{type(e).__name__}: {str(e).splitlines()[0][:100]}")
        return ""
    finally:
        tmp.close()
