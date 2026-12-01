# -*- coding: utf-8 -*-
"""本地文件适配器：支持音视频、图片截图 OCR、以及本地文档(.txt/.md/.srt/.vtt/.html)直接拖入。"""
import hashlib
import re
from pathlib import Path

from .. import asr
from .base import Adapter, FetchResult

MEDIA_EXT = {".mp4", ".mov", ".m4v", ".mkv", ".webm", ".flv", ".avi", ".m4s",
             ".mp3", ".m4a", ".wav", ".aac", ".flac", ".ogg", ".opus"}
IMAGE_EXT = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".heic", ".heif"}
DOC_EXT = {".txt", ".md", ".markdown", ".srt", ".vtt", ".html", ".htm"}


class LocalAdapter(Adapter):
    name = "local"

    @classmethod
    def match(cls, src: str) -> bool:
        try:
            s = (src or "").strip().strip('"')
            if s.startswith(("http://", "https://")) or len(s) > 260:
                return False
            p = Path(s)
            return p.is_file() and p.suffix.lower() in (MEDIA_EXT | IMAGE_EXT | DOC_EXT)
        except Exception:
            return False

    def fetch(self, src: str, *, log=print) -> FetchResult:
        p = Path(src.strip().strip('"')).resolve()
        stat = p.stat()
        pid = hashlib.sha1(f"{p}:{stat.st_size}".encode("utf-8")).hexdigest()[:16]
        ext = p.suffix.lower()
        clean_title = re.sub(r"^\d{10,}_", "", p.stem)

        if ext in IMAGE_EXT:
            return FetchResult(
                platform="local",
                platform_id=pid,
                source_url=str(p),
                title=clean_title,
                media_type="note",
                images=[str(p)],
                extra={"local_file": True},
            )

        if ext in DOC_EXT:
            raw = p.read_text(encoding="utf-8-sig", errors="replace")
            if ext in (".srt", ".vtt"):
                segs = [
                    s.to_dict() if hasattr(s, "to_dict") else s
                    for s in asr.subtitle_segments(raw)
                ]
                text = asr.parse_subtitle(raw)
                return FetchResult(
                    platform="local",
                    platform_id=pid,
                    source_url=str(p),
                    title=clean_title,
                    media_type="article",
                    text=text,
                    segments=segs,
                    extra={"text_source": "subtitle_file", "local_file": True},
                )
            if ext in (".html", ".htm"):
                text = re.sub(r"<[^>]+>", " ", raw)
                text = re.sub(r"\s+", " ", text).strip()
            else:
                text = raw.strip()
            return FetchResult(
                platform="local",
                platform_id=pid,
                source_url=str(p),
                title=clean_title,
                media_type="article",
                text=text,
                extra={"text_source": "local_doc", "local_file": True},
            )

        return FetchResult(
            platform="local",
            platform_id=pid,
            source_url=str(p),
            title=clean_title,
            media_type="audio" if ext in {".mp3", ".m4a", ".wav", ".aac", ".flac", ".ogg", ".opus"} else "video",
            media_path=str(p),
            extra={"local_file": True},  # 用户拖入的本地原文件不会被自动清理删除！
        )
