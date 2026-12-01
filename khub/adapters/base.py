# -*- coding: utf-8 -*-
"""内容源适配器基类与统一抓取结果 FetchResult。"""
from dataclasses import dataclass, field


@dataclass
class FetchResult:
    platform: str
    platform_id: str
    source_url: str = ""
    title: str = ""
    author: str = ""
    duration_sec: float | None = None
    media_type: str = "video"          # video | audio | note | article
    text: str = ""                     # 平台原生字幕或文章正文
    segments: list[dict] = field(default_factory=list)
    media_path: str = ""               # 下载待 ASR 的音视频路径
    images: list[str] = field(default_factory=list)
    extra: dict = field(default_factory=dict)


class Adapter:
    name = "base"

    @classmethod
    def match(cls, src: str) -> bool:
        return False

    def fetch(self, src: str, *, log=print) -> FetchResult:
        raise NotImplementedError
