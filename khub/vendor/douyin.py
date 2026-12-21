"""抖音相关：解析分享链接、用你自己的浏览器登录态读取视频信息 / 收藏夹、下载视频。

原理：打开一个真实浏览器窗口（优先用电脑上已有的 Edge / Chrome），你扫码登录一次，
登录态保存在 data/browser 里。之后程序打开视频页或收藏页，网页自己会去请求视频数据，
程序只是"旁听"这些数据，不自己伪造签名，所以比直接调接口稳定。
"""
import random
import re
import time
import urllib.error
import urllib.request
from pathlib import Path

from .dyconfig import BROWSER_DIR

UA_MOBILE = ("Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 "
             "(KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1")

URL_RE = re.compile(r"https?://[^\s　-〿＀-￯<>\"']+")
ID_PATTERNS = [
    (re.compile(r"douyin\.com/video/(\d{8,})"), "video"),
    (re.compile(r"douyin\.com/note/(\d{8,})"), "note"),
    (re.compile(r"iesdouyin\.com/share/video/(\d{8,})"), "video"),
    (re.compile(r"iesdouyin\.com/share/note/(\d{8,})"), "note"),
    (re.compile(r"[?&](?:modal_id|aweme_id|vid)=(\d{8,})"), "video"),
]


class DouyinError(Exception):
    pass


class NotLoggedIn(DouyinError):
    pass


class DouyinCaptchaError(DouyinError):
    """抖音页面真实弹出人机验证/滑块安全验证。"""
    pass


class DouyinUnavailableError(DouyinError):
    """单条抖音作品已删除、设为私密或不可访问（非平台风控）。"""
    pass


# ---------------------------------------------------------------- 链接解析

def extract_links(text: str):
    """从一大段粘贴内容里找出所有抖音链接（支持"复制打开抖音"那种分享口令）。"""
    found = []
    for m in URL_RE.finditer(text or ""):
        u = m.group(0).rstrip(".,;:!?)）】」'\"")
        if "douyin.com" in u or "iesdouyin.com" in u:
            if u not in found:
                found.append(u)
    # 也接受一行只写视频 ID 的情况
    for line in (text or "").splitlines():
        line = line.strip()
        if re.fullmatch(r"\d{15,20}", line) and line not in found:
            found.append(line)
    return found


def _match_id(url: str):
    for pat, kind in ID_PATTERNS:
        m = pat.search(url)
        if m:
            return m.group(1), kind
    return None, None


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


def resolve(url: str):
    """把链接变成 (视频ID, 类型)。短链 v.douyin.com 需要跟一下跳转。"""
    if re.fullmatch(r"\d{15,20}", url):
        return url, "video"
    vid, kind = _match_id(url)
    if vid:
        return vid, kind
    opener = urllib.request.build_opener(_NoRedirect)
    current = url
    for _ in range(6):
        req = urllib.request.Request(current, headers={"User-Agent": UA_MOBILE})
        try:
            resp = opener.open(req, timeout=15)
            final = resp.geturl()
            resp.close()
            vid, kind = _match_id(final)
            if vid:
                return vid, kind
            break
        except urllib.error.HTTPError as e:
            loc = e.headers.get("Location")
            if e.code in (301, 302, 303, 307, 308) and loc:
                current = urllib.request.urljoin(current, loc)
                vid, kind = _match_id(current)
                if vid:
                    return vid, kind
                continue
            raise DouyinError(f"链接打不开（HTTP {e.code}）")
        except urllib.error.URLError as e:
            raise DouyinError(f"网络连不上抖音：{e.reason}")
    raise DouyinError("没能从链接里识别出视频 ID，请确认是抖音视频的分享链接")


# ---------------------------------------------------------------- 数据整理

def _https(u):
    if not u:
        return u
    return "https:" + u if u.startswith("//") else u


def parse_aweme(a: dict) -> dict:
    """把抖音返回的一条视频数据整理成我们需要的字段。"""
    video = a.get("video") or {}
    urls = []

    def add(lst):
        for u in lst or []:
            u = _https(u)
            if u and u.startswith("http") and u not in urls:
                urls.append(u)

    add((video.get("play_addr") or {}).get("url_list"))
    add((video.get("play_addr_h264") or {}).get("url_list"))
    for br in sorted(video.get("bit_rate") or [], key=lambda b: b.get("bit_rate", 0)):
        add((br.get("play_addr") or {}).get("url_list"))
    add((video.get("download_addr") or {}).get("url_list"))

    cover = None
    for key in ("cover", "origin_cover", "dynamic_cover"):
        lst = (video.get(key) or {}).get("url_list") or []
        if lst:
            cover = _https(lst[0])
            break

    # 视频自带的字幕（作者上传的或抖音自动生成的），有的话可以跳过下载和转写
    subs = []
    for s in (video.get("subtitle_infos") or []) + (a.get("subtitle_infos") or []):
        if not isinstance(s, dict):
            continue
        su = _https(s.get("Url") or s.get("url") or s.get("SubtitleUrl") or "")
        lang = str(s.get("LanguageCodeName") or s.get("language_code_name") or s.get("Language") or "")
        if su and su.startswith("http") and (not lang or lang.lower().startswith(("zh", "cmn", "chs"))):
            subs.append(su)

    raw_imgs = a.get("images") or (a.get("image_post_info") or {}).get("images") or []
    images = []
    for img in raw_imgs:
        if not isinstance(img, dict):
            continue
        cands = []
        for key in ("url_list", "download_url_list"):  # url_list 是无水印原图，download_url_list 带水印，作备用
            for u in img.get(key) or []:
                u = _https(u)
                if u and u.startswith("http") and u not in cands:
                    cands.append(u)
        # jpeg 最通用（有的是 webp/heic），排前面
        cands.sort(key=lambda u: 0 if ("jpeg" in u or ".jpg" in u) else (1 if "webp" in u else 2))
        if cands:
            images.append(cands)
    is_note = bool(images) or a.get("aweme_type") in (68, 150)
    dur = video.get("duration") or a.get("duration") or 0
    aweme_id = str(a.get("aweme_id") or "")
    return {
        "aweme_id": aweme_id,
        "title": (a.get("desc") or "").strip() or f"抖音{'图文' if (raw_imgs or a.get('aweme_type') in (68, 150)) else '视频'} {aweme_id}",
        "desc": (a.get("desc") or "").strip(),
        "author": (a.get("author") or {}).get("nickname") or "",
        "duration": round(dur / 1000, 1) if dur > 1000 else dur,
        "cover": cover,
        "play_urls": urls,
        "subtitle_urls": subs,
        "is_ad": bool(a.get("is_ads") or a.get("raw_ad_data")),
        "is_note": is_note,
        "images": images,
        "url": (f"https://www.douyin.com/{'note' if is_note else 'video'}/{aweme_id}") if aweme_id else None,
    }


# ---------------------------------------------------------------- 浏览器

class Browser:
    """一个保存了登录态的真实浏览器窗口。只能在同一个线程里使用。"""

    def __init__(self, preference="auto", log=print):
        self.preference = preference
        self.log = log
        self.pw = None
        self.ctx = None
        self.page = None
        self._headless = False

    def _channels(self):
        p = self.preference
        if p in ("msedge", "chrome", "chromium"):
            return [p]
        return ["msedge", "chrome", "chromium"]

    def _state_file(self) -> Path:
        return BROWSER_DIR / "douyin_state.json"

    def save_storage_state(self):
        """将当前已登录态导出为无锁 JSON 快照，供后台静默任务在目录被占用时无缝复用。"""
        if not self.ctx:
            return
        try:
            if self.logged_in():
                BROWSER_DIR.mkdir(parents=True, exist_ok=True)
                self.ctx.storage_state(path=str(self._state_file()))
        except Exception:
            pass

    def _start_ephemeral_from_state(self, ch: str, headless: bool) -> bool:
        sf = self._state_file()
        if not sf.exists() or not headless:
            return False
        try:
            launch_kw = dict(
                headless=True,
                args=["--disable-blink-features=AutomationControlled"],
                ignore_default_args=["--enable-automation"],
            )
            if ch != "chromium":
                launch_kw["channel"] = ch
            self._browser = self.pw.chromium.launch(**launch_kw)
            self.ctx = self._browser.new_context(
                storage_state=str(sf),
                viewport={"width": 1280, "height": 860},
                locale="zh-CN",
            )
            self.ctx.add_init_script(
                "Object.defineProperty(navigator,'webdriver',{get:()=>undefined})")
            self.page = self.ctx.new_page()
            self._headless = True
            return True
        except Exception:
            try:
                if getattr(self, "_browser", None):
                    self._browser.close()
            except Exception:
                pass
            self._browser = None
            return False

    def start(self, headless=None):
        if headless is None:
            if self.ctx:
                return
            headless = True
        if self.ctx and self._headless != bool(headless):
            self.close()
        if self.ctx:
            return
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            raise DouyinError("缺少 playwright 组件：请检查内置运行环境")
        self.pw = sync_playwright().start()
        self._browser = None
        errors = []
        for ch in self._channels():
            prof_dir = BROWSER_DIR / ch
            has_existing_profile = (prof_dir / "Default" / "Network" / "Cookies").exists() or (prof_dir / "Default" / "Cookies").exists()
            try:
                kw = dict(
                    user_data_dir=str(prof_dir),
                    headless=bool(headless),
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
                self._headless = bool(headless)
                self.save_storage_state()
                return
            except Exception as e:
                err_line = str(e).splitlines()[0][:160]
                errors.append(f"{ch}: {err_line}")
                # 若已有已登录目录被其它窗口占用：优先用无锁 storage_state 快照无缝启动，绝不切到空白浏览器
                if has_existing_profile and getattr(self, "browser", "auto") == "auto":
                    if headless and self._start_ephemeral_from_state(ch, True):
                        return
                    self.close()
                    raise DouyinError("抖音专用浏览器窗口仍在运行，请先关闭弹出的抖音浏览器窗口后重试")
        self.close()
        raise DouyinError("找不到可用的浏览器（Edge/Chrome/Chromium）：\n" + "\n".join(errors))

    def close(self):
        self.save_storage_state()
        for fn in (
            lambda: self.ctx and self.ctx.close(),
            lambda: getattr(self, "_browser", None) and self._browser.close(),
            lambda: self.pw and self.pw.stop(),
        ):
            try:
                fn()
            except Exception:
                pass
        self.pw = self.ctx = self.page = self._browser = None
        self._headless = False

    # ---- 登录
    def logged_in(self) -> bool:
        try:
            for c in self.ctx.cookies("https://www.douyin.com"):
                if c["name"] in ("sessionid", "sessionid_ss", "sid_tt") and c.get("value"):
                    return True
        except Exception:
            pass
        return False

    def ensure_login(self, timeout=300, should_stop=lambda: False, interactive=True):
        self.start(headless=not interactive)
        if not self.page:
            self.close()
            self.start(headless=not interactive)
        if self.logged_in():
            return True
        if not (getattr(self.page, "url", "") or "").startswith("https://www.douyin.com"):
            self.page.goto("https://www.douyin.com/", wait_until="domcontentloaded", timeout=60000)
        if self.logged_in():
            return True
        if not interactive:
            raise NotLoggedIn("抖音登录态已过期，请在「平台与同步」点击扫码重连")
        self.start(headless=False)
        if not self.page:
            self.close()
            self.start(headless=False)
        if not (getattr(self.page, "url", "") or "").startswith("https://www.douyin.com"):
            self.page.goto("https://www.douyin.com/", wait_until="domcontentloaded", timeout=60000)
        self.log("请在弹出的浏览器窗口里用抖音 App 扫码登录（右上角「登录」）。最多等 5 分钟……")
        try:
            self.page.bring_to_front()
            btn = self.page.get_by_text("登录", exact=True).first
            btn.click(timeout=5000)
        except Exception:
            pass
        end = time.time() + timeout
        while time.time() < end:
            if should_stop():
                return False
            if self.logged_in():
                self.log("登录成功，登录状态已保存，下次不用再扫码。")
                self.page.wait_for_timeout(1500)
                return True
            self.page.wait_for_timeout(2000)
        raise NotLoggedIn("等了 5 分钟还没登录，已取消。")

    # ---- 单个视频信息
    def fetch_detail(self, aweme_id: str, kind: str = "video") -> dict:
        self.start()
        hits = []
        comment_hits = []

        def on_resp(r):
            u = r.url or ""
            if "douyin.com" not in u:
                return
            if "/aweme/" in u and "/detail" in u:
                hits.append(r)
            elif "/comment/list" in u:
                comment_hits.append(r)

        def _extract_comments() -> list[dict]:
            out = []
            seen_cid = set()
            while comment_hits:
                cr = comment_hits.pop(0)
                try:
                    cj = cr.json()
                except Exception:
                    continue
                raw = cj.get("comments") or (cj.get("data") or {}).get("comments") or []
                if not isinstance(raw, list):
                    continue
                for c in raw:
                    if not isinstance(c, dict):
                        continue
                    cid = str(c.get("cid") or c.get("id") or "")
                    if cid and cid in seen_cid:
                        continue
                    if cid:
                        seen_cid.add(cid)
                    out.append(c)
            return out

        self.page.on("response", on_resp)
        try:
            self.page.goto(f"https://www.douyin.com/{'note' if kind == 'note' else 'video'}/{aweme_id}",
                           wait_until="domcontentloaded", timeout=60000)
            detail = None
            unavailable_msg = ""
            for _ in range(40):  # 最多等 20 秒
                while hits and detail is None:
                    r = hits.pop(0)
                    try:
                        j = r.json()
                        if j.get("aweme_detail"):
                            detail = j["aweme_detail"]
                        elif isinstance(j, dict):
                            fd = j.get("filter_detail")
                            if isinstance(fd, dict) and (fd.get("detail_msg") or fd.get("notice") or fd.get("filter_reason")):
                                unavailable_msg = str(fd.get("detail_msg") or fd.get("notice") or fd.get("filter_reason") or "").strip()
                            elif j.get("status_code") == 0 and "aweme_detail" in j and j.get("aweme_detail") is None:
                                unavailable_msg = str(j.get("status_msg") or "作品已删除或设为私密").strip()
                    except Exception:
                        pass
                if detail or unavailable_msg:
                    break
                self.page.wait_for_timeout(500)
            # 详情到达后，顺带被动等最多 2 秒让页面自带的首屏评论包落完（不额外发请求、不翻页）
            if detail and not comment_hits:
                for _ in range(4):
                    self.page.wait_for_timeout(500)
                    if comment_hits:
                        break
            captured_comments = _extract_comments()
        finally:
            self.page.remove_listener("response", on_resp)

        if detail:
            parsed = parse_aweme(detail)
            if captured_comments:
                parsed["comments"] = captured_comments
            return parsed

        # 兜底（图文）：提取正文全部原图（严格限定 aweme_images 正文图，解码 SSR 脚本并自动翻完轮播，排除评论表情包与侧栏推荐封面）
        if kind == "note" or "/note/" in self.page.url:
            def _collect_note_imgs():
                return self.page.evaluate("""() => {
                    const out = [];
                    const seenKey = new Set();
                    const addUrl = (raw) => {
                      if (!raw) return;
                      let u = String(raw).replace(/\\\\u002F/g, '/').replace(/\\\\u0026/g, '&').replace(/&amp;/g, '&');
                      try { if (u.includes('%2F') || u.includes('%3A')) u = decodeURIComponent(u); } catch (_) {}
                      if (!/^https?:\\/\\//.test(u)) return;
                      if (/sticker_comment|aweme_comment|pcweb_cover|emblem|avatar/i.test(u)) return;
                      if (!/biz_tag=aweme_images|tplv-dy-aweme-images/i.test(u)) return;
                      const m = u.match(/\\/(tos-[^~?]+)/);
                      const key = m ? m[1] : u.split('?')[0];
                      if (seenKey.has(key)) return;
                      seenKey.add(key);
                      out.push(u);
                    };
                    document.querySelectorAll('img').forEach(i => {
                      addUrl(i.currentSrc);
                      addUrl(i.src);
                      addUrl(i.getAttribute('data-src'));
                    });
                    for (const s of document.querySelectorAll('script')) {
                      let txt = s.textContent || '';
                      if (!txt) continue;
                      if (txt.includes('%22') && txt.includes('aweme_images')) {
                        try { txt = decodeURIComponent(txt); } catch (_) {}
                      }
                      if (!txt.includes('aweme_images')) continue;
                      const matches = txt.match(/https?:(?:\\\\u002F|\\/){2}[^"'\\s<>\\\\]+?(?:aweme_images|tplv-dy-aweme-images)[^"'\\s<>\\\\]*/g) || [];
                      matches.forEach(addUrl);
                    }
                    // 检测轮播总张数（如 "1/9" 或进度圆点）
                    let expected = out.length;
                    for (const el of document.querySelectorAll('div, span')) {
                      const t = (el.innerText || '').trim();
                      const m = t.match(/^1\\s*\\/\\s*(\\d{1,2})$/);
                      if (m) { expected = Math.max(expected, parseInt(m[1], 10)); break; }
                    }
                    const meta = document.querySelector('meta[name="description"]');
                    return {imgs: out, expected, desc: meta ? meta.content : '', title: document.title};
                }""") or {}

            info = _collect_note_imgs()
            expected_n = min(36, int(info.get("expected") or 0))
            if expected_n > len(info.get("imgs") or []):
                for _ in range(expected_n - 1):
                    clicked = self.page.evaluate("""() => {
                      const btn = document.querySelector('[class*="next"], [data-e2e*="next"], [aria-label*="下一张"]');
                      if (btn) { btn.click(); return true; }
                      return false;
                    }""")
                    if not clicked:
                        self.page.keyboard.press("ArrowRight")
                    self.page.wait_for_timeout(350)
                    more = _collect_note_imgs()
                    if len(more.get("imgs") or []) >= expected_n:
                        info = more
                        break
                    info = more
            if info.get("imgs"):
                title = re.sub(r"\s*-\s*抖音\s*$", "", info.get("title") or "").strip()
                res_note = {"aweme_id": aweme_id, "title": title or f"抖音图文 {aweme_id}", "desc": info.get("desc") or "",
                        "author": "", "duration": 0, "cover": info["imgs"][0], "play_urls": [], "subtitle_urls": [],
                        "images": [[u] for u in info["imgs"]], "is_ad": False, "is_note": True,
                        "url": f"https://www.douyin.com/note/{aweme_id}"}
                if captured_comments:
                    res_note["comments"] = captured_comments
                return res_note

        # 兜底：直接从页面的播放器里拿视频地址
        info = self.page.evaluate("""() => {
            const v = document.querySelector('video');
            if (!v) return null;
            const s = [...v.querySelectorAll('source')].map(x => x.src);
            if (v.currentSrc) s.unshift(v.currentSrc);
            return {sources: s, title: document.title};
        }""")
        urls = [u for u in (info or {}).get("sources", []) if u and u.startswith("http")]
        if urls:
            title = re.sub(r"\s*-\s*抖音\s*$", "", (info or {}).get("title") or "").strip()
            return {"aweme_id": aweme_id, "title": title or f"抖音视频 {aweme_id}", "author": "",
                    "duration": 0, "cover": None, "play_urls": list(dict.fromkeys(urls)),
                    "is_ad": False, "is_note": False, "url": f"https://www.douyin.com/video/{aweme_id}"}
        if not self.logged_in():
            raise NotLoggedIn("没读到视频信息，可能需要先登录抖音")
        page_diag = {}
        try:
            page_diag = self.page.evaluate("""() => {
                const bodyText = ((document.body && document.body.innerText) || '').slice(0, 1800);
                const captchaSel = [
                    '#captcha_container',
                    '.secsdk-captcha-drag-wrapper',
                    'iframe[src*="verify"]',
                    'iframe[src*="captcha"]',
                    '[id*="captcha"]',
                    '[class*="captcha"]'
                ];
                let matchedSel = '';
                for (const sel of captchaSel) {
                    const els = document.querySelectorAll(sel);
                    for (const el of els) {
                        const st = window.getComputedStyle(el);
                        if (!st || st.display === 'none' || st.visibility === 'hidden' || parseFloat(st.opacity || '1') <= 0.05) continue;
                        const rect = el.getBoundingClientRect();
                        if (rect.width <= 80 || rect.height <= 80 || rect.bottom <= 0 || rect.right <= 0) continue;
                        // 抖音正常页面常驻一个空的 1280x860 #captcha_container 占位层，必须内部有真实可见子内容/iframe/canvas 才算真实验证码
                        const hasRealContent = Boolean(
                            el.tagName === 'IFRAME'
                            || el.querySelector('iframe, canvas, img, input, button')
                            || ((el.innerText || '').trim().length >= 4)
                        );
                        if (!hasRealContent) continue;
                        matchedSel = sel + '(' + Math.round(rect.width) + 'x' + Math.round(rect.height) + ')';
                        break;
                    }
                    if (matchedSel) break;
                }
                const capMatch = bodyText.match(/(请完成安全验证|拖动滑块|人机验证|图形验证|滑动拼图|完成下列验证|验证后继续)/);
                const unavailMatch = bodyText.match(/(作品不见了|该作品已删除|作品已删除|已设为私密|无法查看|内容不存在|暂无权限|作品已下架|找不到该作品|私密作品|作者已设置私密)/);
                return {
                    captcha: Boolean(matchedSel || capMatch),
                    matched_sel: matchedSel,
                    matched_cap_text: capMatch ? capMatch[1] : '',
                    unavail: unavailMatch ? unavailMatch[1] : '',
                    title: document.title || '',
                    url: location.href || '',
                    body_head: bodyText.replace(/\\s+/g, ' ').slice(0, 160)
                };
            }""") or {}
        except Exception:
            page_diag = {}
        self.log(
            f"[douyin] 未读到作品 {aweme_id}：api_unavail={unavailable_msg!r} "
            f"captcha={page_diag.get('captcha')} sel={page_diag.get('matched_sel')!r} "
            f"cap_txt={page_diag.get('matched_cap_text')!r} unavail_txt={page_diag.get('unavail')!r} "
            f"title={str(page_diag.get('title') or '')[:40]!r} url={str(page_diag.get('url') or '')[:80]!r}"
        )
        # 若抖音 /aweme/detail API 已明确返回 filter_detail / status_code=0 且无作品，优先判定为单条作品失效
        if unavailable_msg and not page_diag.get("matched_cap_text"):
            raise DouyinUnavailableError(f"作品 {aweme_id} 不可访问（{unavailable_msg}），已跳过")
        if page_diag.get("captcha"):
            raise DouyinCaptchaError("检测到抖音页面弹出真实安全验证，请在浏览器完成验证后重试")
        reason = unavailable_msg or str(page_diag.get("unavail") or "").strip()
        if reason:
            raise DouyinUnavailableError(f"作品 {aweme_id} 不可访问（{reason}），已跳过")
        raise DouyinUnavailableError(f"作品 {aweme_id} 未返回有效媒体数据（可能已删除或设为私密），已跳过")

    # ---- 字幕
    def fetch_text(self, url) -> str:
        self.start()
        resp = self.ctx.request.get(url, headers={"Referer": "https://www.douyin.com/"}, timeout=30000)
        if not resp.ok:
            raise DouyinError(f"字幕下载失败 HTTP {resp.status}")
        return resp.body().decode("utf-8", "ignore")

    # ---- 图文图片
    def download_images(self, images, dest_dir: Path):
        """images 是 [[候选地址...], ...]，返回保存好的文件路径列表（按顺序）。"""
        self.start()
        dest_dir.mkdir(parents=True, exist_ok=True)
        saved = []
        for n, cands in enumerate(images, 1):
            for u in cands:
                try:
                    resp = self.ctx.request.get(u, headers={"Referer": "https://www.douyin.com/"}, timeout=60000)
                    if not resp.ok:
                        continue
                    body = resp.body()
                    if len(body) < 2048:
                        continue
                    ctype = (resp.headers.get("content-type") or "").lower()
                    ext = (".webp" if "webp" in ctype else ".png" if "png" in ctype else
                           ".heic" if "heic" in ctype else ".jpg")
                    f = dest_dir / f"{n:02d}{ext}"
                    f.write_bytes(body)
                    saved.append(f)
                    break
                except Exception:
                    continue
            time.sleep(0.3)
        if not saved:
            raise DouyinError("图文的图片都下载失败了")
        return saved

    # ---- 下载
    def download(self, urls, dest: Path) -> Path:
        self.start()
        dest.parent.mkdir(parents=True, exist_ok=True)
        part = dest.with_suffix(dest.suffix + ".part")
        last = "没有可用的视频地址"
        for u in urls:
            try:
                resp = self.ctx.request.get(u, headers={"Referer": "https://www.douyin.com/"},
                                            timeout=180000)
                if not resp.ok:
                    last = f"HTTP {resp.status}"
                    continue
                body = resp.body()
                if len(body) < 10 * 1024:  # 抖音 CDN 出错时返回的是几 KB 的错误页
                    last = "下载到的文件太小，可能是错误页"
                    continue
                part.write_bytes(body)
                part.replace(dest)
                return dest
            except Exception as e:
                last = str(e).splitlines()[0][:150]
        raise DouyinError(f"视频下载失败：{last}")

    # ---- 收藏夹 / 喜欢
    def sync_list(self, kind="collection", limit=50, on_item=lambda d: None,
                  should_stop=lambda: False, interactive=True):
        """kind = collection（收藏）或 like（喜欢）。返回读到的条数。"""
        self.ensure_login(should_stop=should_stop, interactive=interactive)
        # 抖音网页版会自己去请求列表数据，这里在旁边「听」这些请求。
        # 只认接口路径里的关键词，不死认完整路径：抖音把 v1 换成 v2、换个前缀，也还能读到。
        if kind == "like":
            tab_url, tab_text = "https://www.douyin.com/user/self?showTab=like", "喜欢"
            match = lambda u: "douyin.com" in u and "/aweme/" in u and "favorite" in u
        elif kind in ("watch_later", "toview", "history"):
            tab_url = ("https://www.douyin.com/user/self?from_tab_name=main"
                       "&showTab=watch_later")
            tab_text = "稍后再看"
            match = lambda u: "douyin.com" in u and "/aweme/" in u and ("watchlater" in u or "watch_later" in u or "history" in u)
        else:
            tab_url = ("https://www.douyin.com/user/self?from_tab_name=main"
                       "&showSubTab=video&showTab=favorite_collection")
            tab_text = "收藏"
            match = lambda u: "douyin.com" in u and "/aweme/" in u and "collect" in u
        hits = []

        def on_resp(r):
            if match(r.url):
                hits.append(r)

        self.page.on("response", on_resp)
        seen = set()
        try:
            self.page.goto(tab_url, wait_until="domcontentloaded", timeout=60000)
            self.page.wait_for_timeout(3000)
            if not hits:
                try:
                    self.page.get_by_text(tab_text, exact=True).first.click(timeout=5000)
                except Exception:
                    pass
            idle, has_more = 0, True
            while len(seen) < limit and idle < 6 and has_more:
                if should_stop():
                    break
                self.page.wait_for_timeout(random.randint(1200, 2200))  # 慢一点，别被风控
                new = 0
                while hits:
                    r = hits.pop(0)
                    try:
                        j = r.json()
                    except Exception:
                        continue
                    lst = j.get("aweme_list")
                    if lst is None:
                        continue
                    if j.get("has_more") in (0, False):
                        has_more = False
                    for a in lst:
                        d = parse_aweme(a)
                        if d["aweme_id"] and d["aweme_id"] not in seen and len(seen) < limit:
                            seen.add(d["aweme_id"])
                            new += 1
                            on_item(d)
                idle = 0 if new else idle + 1
                try:
                    self.page.mouse.move(640, 560)
                    self.page.mouse.wheel(0, random.randint(1800, 2800))
                except Exception:
                    pass
            if not seen and not should_stop():
                # 备用方式：接口没读到（多半是抖音改版了），直接从网页上读视频卡片的链接，
                # 之后每一条再按「粘贴链接」的方式单独读取详情
                self.log(f"没从抖音的接口读到「{tab_text}」列表，换备用方式：直接从网页上读视频链接……")
                self._sync_from_page(tab_text, limit, seen, on_item, should_stop)
                if seen:
                    self.log(f"备用方式读到 {len(seen)} 条。抖音可能改版了，如果之后一直要用备用方式，"
                             "到「设置 → 版本与更新」看看有没有新版本。")
            if not seen:
                raise DouyinError(f"没读到「{tab_text}」列表（接口和网页备用方式都没读到）。"
                                  f"如果{tab_text}列表不是空的，多半是弹了验证或者抖音改版了")
            return len(seen)
        finally:
            self.page.remove_listener("response", on_resp)

    _PAGE_LINKS_JS = r"""() => {
        // 找出页面上指向视频 / 图文的链接，按所在的列表分组，取最大的那一组（就是收藏列表本身，
        // 避免把侧边栏、推荐位里的视频也算进来）
        const groups = new Map();
        for (const a of document.querySelectorAll('a[href*="/video/"], a[href*="/note/"]')) {
            const m = (a.href || '').match(/\/(video|note)\/(\d{8,})/);
            if (!m) continue;
            const box = a.closest('ul') || (a.parentElement && a.parentElement.parentElement) || document.body;
            if (!groups.has(box)) groups.set(box, []);
            const img = a.querySelector('img');
            const text = (a.innerText || a.textContent || '').split('\n').map(s => s.trim()).filter(s => s.length > 4)[0] || '';
            groups.get(box).push({id: m[2], kind: m[1], title: ((img && img.alt) || a.title || text || '').trim().slice(0, 200),
                                  cover: (img && (img.currentSrc || img.src)) || ''});
        }
        let best = [];
        for (const g of groups.values()) if (g.length > best.length) best = g;
        return best;
    }"""

    def _sync_from_page(self, tab_text, limit, seen, on_item, should_stop):
        try:
            self.page.get_by_text(tab_text, exact=True).first.click(timeout=5000)
            self.page.wait_for_timeout(2000)
        except Exception:
            pass
        idle = 0
        while len(seen) < limit and idle < 4 and not should_stop():
            try:
                found = self.page.evaluate(self._PAGE_LINKS_JS) or []
            except Exception:
                found = []
            new = 0
            for f in found:
                vid = str(f.get("id") or "")
                if not vid or vid in seen or len(seen) >= limit:
                    continue
                seen.add(vid)
                new += 1
                is_note = f.get("kind") == "note"
                cover = _https(f.get("cover") or "")
                on_item({"aweme_id": vid, "title": f.get("title") or f"抖音{'图文' if is_note else '视频'} {vid}",
                         "author": "", "duration": 0, "cover": cover if cover.startswith("http") else None,
                         "is_note": is_note, "url": f"https://www.douyin.com/{'note' if is_note else 'video'}/{vid}"})
            idle = 0 if new else idle + 1
            try:
                self.page.mouse.move(640, 560)
                self.page.mouse.wheel(0, random.randint(1800, 2800))
            except Exception:
                pass
            self.page.wait_for_timeout(random.randint(1500, 2500))
