# -*- coding: utf-8 -*-
"""Lightweight YouTube catalog, RSS, playlist preview, and chapter helpers."""
from __future__ import annotations

import math
import re
from urllib.parse import urlsplit
from urllib.request import ProxyHandler, Request, build_opener, urlopen
from xml.etree import ElementTree as ET

from .youtube import _detect_proxy

_ORIG_URLOPEN = urlopen
_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
)


def _open_url(url: str, *, timeout: int = 20):
    req = Request(url, headers={"User-Agent": _UA, "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8"})
    # Preserve mockability if tests patch module-level urlopen; otherwise honor detected system proxy.
    if urlopen is not _ORIG_URLOPEN:
        return urlopen(req, timeout=timeout)
    proxy = _detect_proxy()
    if proxy:
        opener = build_opener(ProxyHandler({"http": proxy, "https": proxy}))
        return opener.open(req, timeout=timeout)
    return urlopen(req, timeout=timeout)


def fetch_channel_rss(channel_id_or_handle_url: str, *, limit: int = 20) -> list[dict]:
    value = channel_id_or_handle_url.strip()
    if limit <= 0:
        return []
    channel = re.fullmatch(r"(UC[\w-]{22})", value)
    if not channel:
        url = "https://www.youtube.com/" + value if value.startswith("@") else value
        parts = urlsplit(url)
        if parts.scheme != "https" or parts.hostname not in {"www.youtube.com", "youtube.com", "m.youtube.com"}:
            raise ValueError("Expected a YouTube channel ID or URL")
        channel = re.fullmatch(r"/channel/(UC[\w-]{22})/?", parts.path)
        if not channel:
            with _open_url(url, timeout=20) as reply:
                html = reply.read().decode("utf-8", "replace")
            channel = re.search(
                r'(?:itemprop="channelId" content="|/feeds/videos\.xml\?channel_id=|"externalId"\s*:\s*")(UC[\w-]{22})',
                html,
            )
    if not channel:
        raise ValueError("Channel ID missing from page")
    rss_url = "https://www.youtube.com/feeds/videos.xml?channel_id=" + channel[1]
    with _open_url(rss_url, timeout=20) as reply:
        root = ET.fromstring(reply.read())
    rows = []
    for entry in root.findall("{*}entry")[:limit]:
        video = entry.findtext("{*}videoId")
        if video:
            thumb = entry.find(".//{*}thumbnail")
            rows.append(
                dict(
                    platform="youtube",
                    title=entry.findtext("{*}title") or "",
                    author=entry.findtext("{*}author/{*}name") or "",
                    published_at=entry.findtext("{*}published") or "",
                    cover_url=thumb.get("url") if thumb is not None else "",
                    media_type="video",
                    source_url="https://www.youtube.com/watch?v=" + video,
                )
            )
    return rows


def fetch_playlist_preview(playlist_url: str, *, limit: int = 40) -> list[dict]:
    import yt_dlp

    if limit <= 0:
        return []
    opts = dict(extract_flat=True, playlistend=limit, quiet=True)
    if proxy := _detect_proxy():
        opts["proxy"] = proxy
    with yt_dlp.YoutubeDL(opts) as dl:
        info = dl.extract_info(playlist_url, download=False)
    return [
        dict(
            platform="youtube",
            title=e.get("title") or "",
            author=e.get("channel") or e.get("uploader") or "",
            duration_sec=e.get("duration"),
            cover_url=(e.get("thumbnails") or [{}])[-1].get("url", ""),
            media_type="video",
            source_url="https://www.youtube.com/watch?v=" + e["id"],
        )
        for e in (info.get("entries") or [])[:limit]
        if e and e.get("id")
    ]


def extract_chapters(ydl_info: dict) -> list[dict]:
    rows = []
    for ch in ydl_info.get("chapters") or []:
        try:
            start, end = float(ch["start_time"]), float(ch["end_time"])
        except (KeyError, TypeError, ValueError):
            continue
        if 0 <= start < end and math.isfinite(end):
            rows.append(dict(index=len(rows) + 1, start=start, end=end, title=ch.get("title", "")))
    return rows


def chapter_target_timestamps(chapters: list[dict]) -> list[float]:
    return [(c["start"] + c["end"]) / 2 for c in chapters]
