# -*- coding: utf-8 -*-
"""微信公众号（mp.weixin.qq.com）精准正文抽取器 + 通用网页长文兜底适配器。"""
import hashlib
import html as _html
import re
import urllib.parse
import urllib.request
from html.parser import HTMLParser

from .base import Adapter, FetchResult

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36 MicroMessenger/8.0")

_SKIP = {"script", "style", "noscript", "template", "svg", "iframe", "nav",
         "header", "footer", "aside", "form", "button", "select", "textarea"}
_BLOCK = {"p", "section", "h1", "h2", "h3", "h4", "h5", "h6", "li", "blockquote", "pre"}
_TITLE_SUFFIX = re.compile(
    r"\s*[-_|–—]\s*(微信公众号|少数派|36氪|掘金|CSDN|简书|博客园|澎湃新闻|虎嗅|Medium|GitHub)(\s*[-_|–—].*)?$"
)


class _DOMExtractor(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.title = ""
        self.metas = {}
        self.paragraphs = []
        self.all_text = []
        self._skip_depth = 0
        self._in_title = False
        self._buf = None

    def handle_starttag(self, tag, attrs):
        if tag in _SKIP:
            self._skip_depth += 1
            return
        if self._skip_depth:
            return
        a = dict(attrs)
        if tag == "title":
            self._in_title = True
        elif tag == "meta":
            key = (a.get("property") or a.get("name") or "").lower()
            if key and a.get("content") is not None:
                self.metas.setdefault(key, a["content"].strip())
        elif tag in _BLOCK and self._buf is None:
            self._buf = []
        elif tag == "br" and self._buf is not None:
            self._buf.append("\n")

    def handle_endtag(self, tag):
        if tag in _SKIP:
            self._skip_depth = max(0, self._skip_depth - 1)
            return
        if self._skip_depth:
            return
        if tag == "title":
            self._in_title = False
        elif tag in _BLOCK and self._buf is not None:
            text = re.sub(r"[ \t]+", " ", "".join(self._buf)).strip()
            self._buf = None
            if text and len(text) >= 2:
                if not self.paragraphs or self.paragraphs[-1] != text:
                    self.paragraphs.append(text)

    def handle_data(self, data):
        if self._skip_depth:
            return
        if self._in_title:
            self.title += data
        if self._buf is not None:
            self._buf.append(data)
        elif data.strip():
            self.all_text.append(re.sub(r"\s+", " ", data).strip())


def _decode(raw: bytes, ctype: str) -> str:
    m = re.search(r"charset=([\w\-]+)", (ctype or "").lower())
    enc = m.group(1) if m else None
    if not enc:
        head = raw[:4096].decode("ascii", "ignore").lower()
        m2 = re.search(r'charset=["\']?([\w\-]+)', head)
        enc = m2.group(1) if m2 else None
    if enc:
        try:
            return raw.decode(enc, "replace")
        except LookupError:
            pass
    for e in ("utf-8", "gb18030"):
        try:
            return raw.decode(e)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", "replace")


def _extract_wechat_mp(html_text: str) -> tuple[str, str, str]:
    """专门针对微信公众号 #js_content 提取干净正文、公众号名与标题。"""
    title = ""
    author = ""
    mt = re.search(r'property=["\']og:title["\'][^>]+content=["\']([^"\']+)["\']', html_text, re.I)
    if mt:
        title = _html.unescape(mt.group(1)).strip()
    if not title:
        m_act = re.search(r'id=["\']activity-name["\'][^>]*>(.*?)</h[12]>', html_text, re.S | re.I)
        if m_act:
            title = re.sub(r"<[^>]+>", "", _html.unescape(m_act.group(1))).strip()

    ma = re.search(r'id=["\']js_name["\'][^>]*>(.*?)</a>', html_text, re.S | re.I)
    if ma:
        author = re.sub(r"<[^>]+>", "", _html.unescape(ma.group(1))).strip()
    if not author:
        mn = re.search(r'var\s+nickname\s*=\s*htmlDecode\(["\']([^"\']+)["\']\)', html_text)
        if mn:
            author = _html.unescape(mn.group(1)).strip()

    # 截取 #js_content 主体，避免底部推荐阅读污染，并彻底移除脚本与样式块
    idx = html_text.find('id="js_content"')
    if idx < 0:
        idx = html_text.find("id='js_content'")
    sub = html_text[idx: idx + 400000] if idx >= 0 else html_text
    end_idx = sub.find("<script")
    if end_idx > 0:
        sub = sub[:end_idx]
    sub = re.sub(r"<(?:script|style|noscript)[^>]*>.*?</(?:script|style|noscript)>", "", sub, flags=re.S | re.I)

    txt = re.sub(r"<br\s*/?>", "\n", sub, flags=re.I)
    txt = re.sub(r"</(?:p|section|h[1-6]|li|blockquote)>", "\n\n", txt, flags=re.I)
    txt = re.sub(r"<[^>]+>", "", txt)
    txt = _html.unescape(txt).replace("\u200b", "").replace("\xa0", " ")
    lines = [ln.strip() for ln in txt.splitlines() if ln.strip()]
    # 去重相邻重复行（微信嵌套 section 常见）
    deduped = []
    for ln in lines:
        if not deduped or deduped[-1] != ln:
            deduped.append(ln)
    return title, author, "\n\n".join(deduped)


class WeChatWebAdapter(Adapter):
    name = "web"

    @classmethod
    def match(cls, src: str) -> bool:
        s = (src or "").strip().lower()
        return s.startswith("http://") or s.startswith("https://")

    def fetch(self, src: str, *, log=print) -> FetchResult:
        url = src.strip()
        is_wx = "mp.weixin.qq.com" in url.lower()

        req = urllib.request.Request(url, headers={
            "User-Agent": UA,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
        })
        with urllib.request.urlopen(req, timeout=30) as r:
            ctype = r.headers.get("Content-Type", "")
            raw = r.read(10 * 1024 * 1024)
            final_url = r.geturl()

        if "json" in (ctype or "").lower():
            raise ValueError(f"链接返回 JSON 而非网页文章：{url[:80]}")

        html_text = _decode(raw, ctype)
        u = urllib.parse.urlparse(final_url or url)
        norm = urllib.parse.urlunparse((u.scheme, u.netloc, u.path, "", u.query, ""))
        pid = hashlib.sha1(norm.encode("utf-8")).hexdigest()[:16]

        if is_wx or "mp.weixin.qq.com" in final_url.lower():
            title, author, body = _extract_wechat_mp(html_text)
            if len(body) < 40:
                raise RuntimeError("公众号文章可能已被删除、违规下架或需要环境验证")
            return FetchResult(
                platform="wechat",
                platform_id=pid,
                source_url=final_url or url,
                title=title or f"公众号文章 {pid[:8]}",
                author=author or "微信公众号",
                media_type="article",
                text=body,
                extra={"domain": "mp.weixin.qq.com", "text_source": "wechat_mp", "chars": len(body)},
            )

        ex = _DOMExtractor()
        try:
            ex.feed(html_text)
            ex.close()
        except Exception:
            pass

        text = "\n\n".join(ex.paragraphs)
        if len(text) < 200:
            text = "\n".join(ex.all_text)
        text = text.replace("\u200b", "").strip()
        if len(text) < 50:
            raise RuntimeError("网页正文过短（可能是纯前端动态页或登录拦截页）")

        raw_title = ex.metas.get("og:title") or ex.title or norm
        title = _TITLE_SUFFIX.sub("", raw_title.strip()).strip()
        author = ex.metas.get("author") or ex.metas.get("article:author") or ex.metas.get("og:site_name") or u.netloc

        return FetchResult(
            platform="web",
            platform_id=pid,
            source_url=final_url or url,
            title=title,
            author=author,
            media_type="article",
            text=text,
            extra={"domain": u.netloc, "text_source": "html", "chars": len(text)},
        )
