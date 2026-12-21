# -*- coding: utf-8 -*-
"""Bilibili 适配器：BV/av/b23.tv 分享口令 → CC 字幕直出 → DASH 音频 / yt-dlp 兜底 → ASR。"""
import json
import re
import urllib.error
import urllib.request
from pathlib import Path

from .. import asr, config
from ..vendor import bili as vbili
from .base import Adapter, FetchResult

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36")
_BV_RE = re.compile(r"(BV[0-9A-Za-z]{10})")
_AV_RE = re.compile(r"(?:^|/|av)(\d{5,15})", re.I)
_B23_RE = re.compile(r"https?://b23\.tv/[A-Za-z0-9_\-]+")
_URL_RE = re.compile(r"https?://[^\s\u3000-\u303f\uff00-\uffef<>\"')）】]+")

_buvid = {"b3": "", "b4": ""}


def active_cookie(interactive: bool = False, log=print) -> str:
    ck = config.pick_bilibili_cookie()
    if "SESSDATA" in ck:
        return ck
    try:
        return vbili.cookie_header(log=log, interactive=interactive)
    except Exception:
        return ck


def _cookie_header() -> str:
    parts = []
    user = active_cookie(interactive=False)
    if user:
        parts.append(user.rstrip(";"))
    if not any(p.strip().startswith("buvid3") for p in parts):
        if _buvid["b3"]:
            parts.append(f"buvid3={_buvid['b3']}")
        if _buvid["b4"]:
            parts.append(f"buvid4={_buvid['b4']}")
    return "; ".join(parts)


def _headers(json_api: bool = True) -> dict:
    h = {
        "User-Agent": UA,
        "Referer": "https://www.bilibili.com/",
        "Origin": "https://www.bilibili.com",
        "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
        "Accept": "application/json, text/plain, */*" if json_api else "*/*",
    }
    ck = _cookie_header()
    if ck:
        h["Cookie"] = ck
    return h


def _get(url: str, *, binary: bool = False):
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))  # 国内直连防代理 412
    req = urllib.request.Request(url, headers=_headers(json_api=not binary))
    with opener.open(req, timeout=30) as r:
        data = r.read()
    return data if binary else json.loads(data.decode("utf-8"))


def _bootstrap_buvid(log):
    if _buvid["b3"]:
        return
    try:
        d = _get("https://api.bilibili.com/x/frontend/finger/spi")
        data = d.get("data") or {}
        _buvid["b3"] = data.get("b_3") or ""
        _buvid["b4"] = data.get("b_4") or ""
    except Exception as e:
        log(f"[khub] B 站 buvid 获取跳过：{e}")


def _resolve_ids(src: str, log) -> tuple[str | None, int | None]:
    m = _BV_RE.search(src)
    if m:
        return m.group(1), None
    mb23 = _B23_RE.search(src)
    if mb23:
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        req = urllib.request.Request(mb23.group(0), headers={"User-Agent": UA})
        with opener.open(req, timeout=20) as r:
            return _resolve_ids(r.geturl(), log)
    ma = re.search(r"\bav(\d+)\b", src, re.I)
    if ma:
        return None, int(ma.group(1))
    raise ValueError(f"无法识别 B 站视频编号：{src[:80]}")


def _segs_from_body(body) -> list[dict]:
    segs = [
        {"start": float(x.get("from", 0) or 0), "end": float(x.get("to", 0) or 0),
         "text": (x.get("content") or "").strip()}
        for x in (body or [])
    ]
    return [s for s in segs if s["text"]]


def _ytdlp_info(url: str):
    from yt_dlp import YoutubeDL
    opts = {"quiet": True, "no_warnings": True, "noplaylist": True, "skip_download": True, "proxy": ""}
    ck = active_cookie(interactive=False)
    if ck:
        opts["http_headers"] = {"Cookie": ck, "Referer": "https://www.bilibili.com/", "User-Agent": UA}
    with YoutubeDL(opts) as ydl:
        return ydl.sanitize_info(ydl.extract_info(url, download=False))


def _ytdlp_audio(url: str, stem: str):
    from yt_dlp import YoutubeDL
    config.ensure_dirs()
    opts = {
        "quiet": True, "no_warnings": True, "noplaylist": True, "proxy": "",
        "format": "ba/bestaudio/best",
        "outtmpl": str(config.MEDIA_DIR / f"{stem}.%(ext)s"),
    }
    ck = active_cookie(interactive=False)
    if ck:
        opts["http_headers"] = {"Cookie": ck, "Referer": "https://www.bilibili.com/", "User-Agent": UA}
    with YoutubeDL(opts) as ydl:
        info = ydl.sanitize_info(ydl.extract_info(url, download=True))
    for rd in info.get("requested_downloads") or []:
        if rd.get("filepath"):
            return rd["filepath"], info
    cands = sorted(config.MEDIA_DIR.glob(f"{stem}.*"))
    return (str(cands[0]) if cands else None), info


class BilibiliAdapter(Adapter):
    name = "bilibili"

    @classmethod
    def match(cls, src: str) -> bool:
        s = src or ""
        return ("bilibili.com" in s) or ("b23.tv" in s) or bool(_BV_RE.search(s)) or bool(re.search(r"\bav\d+\b", s, re.I))

    def fetch(self, src: str, *, log=print) -> FetchResult:
        _bootstrap_buvid(log)
        um = _URL_RE.search(src)
        clean_src = um.group(0) if um else src.strip()
        canonical = clean_src if clean_src.startswith("http") else f"https://www.bilibili.com/video/{clean_src}"

        bvid = aid = cid = None
        title = author = None
        duration = None
        extra = {}
        try:
            bvid, aid = _resolve_ids(clean_src, log)
            q = f"bvid={bvid}" if bvid else f"aid={aid}"
            view = _get(f"https://api.bilibili.com/x/web-interface/view?{q}")
            if view.get("code") != 0:
                raise RuntimeError(f"view code={view.get('code')}")
            d = view["data"]
            bvid, aid, cid = d["bvid"], d["aid"], d["cid"]
            title = d.get("title")
            author = (d.get("owner") or {}).get("name")
            duration = d.get("duration")
            pic = str(d.get("pic") or "").strip()
            if pic.startswith("//"):
                pic = "https:" + pic
            elif pic.startswith("http://"):
                pic = "https://" + pic[len("http://"):]
            extra = {"aid": aid, "cid": cid, "tname": d.get("tname") or "", "desc": (d.get("desc") or "")[:400], "cover": pic}
            canonical = f"https://www.bilibili.com/video/{bvid}"
        except Exception as e:
            log(f"[khub] B 站接口回退 yt-dlp：{e}")

        ydl_info = None
        if bvid is None:
            ydl_info = _ytdlp_info(canonical)
            bvid = ydl_info.get("id") or "unknown"
            title = ydl_info.get("title")
            author = ydl_info.get("uploader")
            duration = ydl_info.get("duration")
            canonical = ydl_info.get("webpage_url") or canonical
            if ydl_info.get("thumbnail"):
                extra["cover"] = str(ydl_info.get("thumbnail"))

        fr = FetchResult(
            platform="bilibili", platform_id=str(bvid), source_url=canonical,
            title=title or f"B站视频 {bvid}", author=author or "",
            duration_sec=duration, media_type="video", extra=extra,
        )

        s_cfg = config.load_settings()
        if s_cfg.get("use_subtitles", True):
            try:
                if cid:
                    player = _get(f"https://api.bilibili.com/x/player/v2?bvid={bvid}&cid={cid}")
                    subs = ((player.get("data") or {}).get("subtitle") or {}).get("subtitles") or []
                    for sub in subs:
                        url = sub.get("subtitle_url") or ""
                        if url.startswith("//"):
                            url = "https:" + url
                        if not url:
                            continue
                        segs = _segs_from_body((_get(url) or {}).get("body"))
                        if segs:
                            fr.text = " ".join(s["text"] for s in segs)
                            fr.segments = segs
                            fr.extra["text_source"] = f"subtitle:{sub.get('lan', 'zh')}"
                            return fr
            except Exception as e:
                log(f"[khub] B 站 CC 字幕跳过：{e}")

            try:
                info = ydl_info or _ytdlp_info(canonical)
                pool = info.get("subtitles") or {}
                lang = next((l for l in ("ai-zh", "zh-Hans", "zh-CN", "zh", "zh-Hant", "en") if l in pool), None)
                if lang:
                    chosen = (pool[lang] or [{}])[0]
                    raw = _get(chosen["url"], binary=True).decode("utf-8", "ignore")
                    segs = _segs_from_body((json.loads(raw) or {}).get("body")) if chosen.get("ext") == "json" else [
                        s.to_dict() if hasattr(s, "to_dict") else s for s in asr.subtitle_segments(raw)
                    ]
                    if segs:
                        fr.text = " ".join(s["text"] for s in segs)
                        fr.segments = segs
                        fr.extra["text_source"] = f"subtitle:{lang}"
                        return fr
            except Exception:
                pass

        stem = f"bilibili_{bvid}"
        dest = config.MEDIA_DIR / f"{stem}.m4s"
        if dest.is_file() and dest.stat().st_size > 10240:
            fr.media_path = str(dest)
            return fr

        if cid:
            try:
                play = _get(f"https://api.bilibili.com/x/player/playurl?bvid={bvid}&cid={cid}&fnval=16")
                audios = (((play.get("data") or {}).get("dash")) or {}).get("audio") or []
                if audios:
                    audio = max(audios, key=lambda a: a.get("bandwidth") or 0)
                    config.ensure_dirs()
                    data = _get(audio["baseUrl"], binary=True)
                    dest.write_bytes(data)
                    fr.media_path = str(dest)
                    return fr
            except Exception as e:
                log(f"[khub] B 站音频直连回退 yt-dlp：{e}")

        path, info = _ytdlp_audio(canonical, stem)
        if not path:
            raise RuntimeError("B 站音轨获取失败（建议检查登录 Cookie 或网络）")
        fr.media_path = path
        if fr.duration_sec is None:
            fr.duration_sec = (info or {}).get("duration")
        return fr
