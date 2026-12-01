# -*- coding: utf-8 -*-
"""YouTube 适配器：自动识别系统代理（修复旧版强行清空 proxy 导致连不上 YouTube 的问题）+ 人工字幕优先 + 音频 ASR 兜底。"""
import json
import re
import urllib.request
from pathlib import Path

from .. import asr, config
from .base import Adapter, FetchResult

_URL_RE = re.compile(r"https?://[^\s<>\"']*?(?:youtube\.com|youtu\.be)[^\s<>\"')）】]*", re.I)
_LANG_PREF = ("zh-Hans", "zh-CN", "zh", "zh-Hant", "en")


def _detect_proxy() -> str | None:
    proxies = urllib.request.getproxies() or {}
    return proxies.get("https") or proxies.get("http") or None


def _parse_sub_raw(raw: str, ext: str | None) -> list[dict]:
    if ext == "json3":
        data = json.loads(raw)
        segs = []
        for ev in data.get("events") or []:
            txt = "".join(s.get("utf8") or "" for s in ev.get("segs") or []).strip()
            if txt:
                t = ev.get("tStartMs", ev.get("t_ms", 0)) or 0
                d = ev.get("dDurationMs", ev.get("d_ms", 0)) or 0
                segs.append({"start": t / 1000.0, "end": (t + d) / 1000.0, "text": txt.replace("\n", " ")})
        return segs
    return [s.to_dict() if hasattr(s, "to_dict") else s for s in asr.subtitle_segments(raw)]


class YouTubeAdapter(Adapter):
    name = "youtube"

    @classmethod
    def match(cls, src: str) -> bool:
        return bool(_URL_RE.search(src or ""))

    def fetch(self, src: str, *, log=print) -> FetchResult:
        from yt_dlp import YoutubeDL
        m = _URL_RE.search(src)
        url = m.group(0) if m else src.strip()
        proxy = _detect_proxy()
        s_cfg = config.load_settings()
        ck_file = (s_cfg.get("youtube_cookiefile") or "").strip()

        opts = {"quiet": True, "no_warnings": True, "noplaylist": True, "skip_download": True}
        if proxy:
            opts["proxy"] = proxy
        if ck_file and Path(ck_file).is_file():
            opts["cookiefile"] = ck_file

        with YoutubeDL(opts) as ydl:
            info = ydl.extract_info(url, download=False)
        vid = info.get("id") or "unknown"
        fr = FetchResult(
            platform="youtube",
            platform_id=vid,
            source_url=info.get("webpage_url") or url,
            title=info.get("title") or f"YouTube {vid}",
            author=info.get("uploader") or info.get("channel") or "",
            duration_sec=info.get("duration"),
            media_type="video",
        )

        # 优先人工字幕；自动字幕仅在启用字幕优先时作备选
        if s_cfg.get("use_subtitles", True):
            for is_auto, pool in ((False, info.get("subtitles") or {}), (True, info.get("automatic_captions") or {})):
                lang = next(
                    (l for l in _LANG_PREF if l in pool),
                    next((l for l in pool if l.startswith(("zh", "en"))), None),
                )
                if not lang:
                    continue
                fmts = {f.get("ext"): f for f in pool[lang]}
                chosen = fmts.get("json3") or fmts.get("vtt") or next(iter(fmts.values()), None)
                if not chosen or not chosen.get("url"):
                    continue
                try:
                    req = urllib.request.Request(chosen["url"], headers={"User-Agent": "Mozilla/5.0"})
                    with urllib.request.urlopen(req, timeout=30) as r:
                        raw = r.read().decode("utf-8", "ignore")
                    segs = _parse_sub_raw(raw, chosen.get("ext"))
                    if segs:
                        fr.text = " ".join(s["text"] for s in segs)
                        fr.segments = segs
                        fr.extra["text_source"] = f"subtitle:{lang}{'(auto)' if is_auto else ''}"
                        return fr
                except Exception:
                    continue

        config.ensure_dirs()
        opts2 = {
            "quiet": True, "no_warnings": True, "noplaylist": True,
            "format": "ba/bestaudio/best",
            "outtmpl": str(config.MEDIA_DIR / f"youtube_{vid}.%(ext)s"),
        }
        if proxy:
            opts2["proxy"] = proxy
        if ck_file and Path(ck_file).is_file():
            opts2["cookiefile"] = ck_file
        with YoutubeDL(opts2) as ydl:
            info2 = ydl.sanitize_info(ydl.extract_info(url, download=True))
        path = None
        for rd in info2.get("requested_downloads") or []:
            if rd.get("filepath"):
                path = rd["filepath"]
        if not path:
            cand = list(config.MEDIA_DIR.glob(f"youtube_{vid}.*"))
            path = str(cand[0]) if cand else None
        if not path or not Path(path).is_file():
            raise RuntimeError("YouTube 音频拉取失败，请确认本机网络代理已开启")
        fr.media_path = path
        return fr
