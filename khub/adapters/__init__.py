# -*- coding: utf-8 -*-
"""适配器路由与分享口令清洗提取器（支持混合口令文本一次抽多条链接）。"""
import re
from pathlib import Path

from .bilibili import BilibiliAdapter
from .douyin import DouyinAdapter
from .facebook import FacebookAdapter
from .local import LocalAdapter
from .social_post import XiaohongshuAdapter, ZhihuAdapter
from .wechat_web import WeChatWebAdapter
from .x_twitter import XTwitterAdapter
from .youtube import YouTubeAdapter

# 注意顺序：专用平台优先，通用网页 WeChatWebAdapter 放最后兜底
ADAPTERS = [
    LocalAdapter(),
    DouyinAdapter(),
    BilibiliAdapter(),
    XiaohongshuAdapter(),
    ZhihuAdapter(),
    YouTubeAdapter(),
    XTwitterAdapter(),
    FacebookAdapter(),
    WeChatWebAdapter(),
]

_URL_FINDER = re.compile(r"https?://[^\s\u3000-\u303f\uff00-\uffef<>\"'】）》\]]+")
_TRAILING_PUNCT = ".,;:!?)）】」'\"》]"


def extract_sources(raw_input: str) -> list[str]:
    """从粘贴的一整段分享文案（如抖音/小红书/B站分享口令或多行链接）提取干净的待处理源列表。"""
    raw = (raw_input or "").strip()
    if not raw:
        return []

    # 1) 直接是本地存在的文件路径
    try:
        if len(raw) < 260 and Path(raw.strip('"')).is_file():
            return [str(Path(raw.strip('"')).resolve())]
    except Exception:
        pass

    out: list[str] = []
    # 2) 提取文本中所有 http(s) 链接
    for m in _URL_FINDER.finditer(raw):
        u = m.group(0).rstrip(_TRAILING_PUNCT)
        if u and u not in out:
            out.append(u)
    if out:
        return out

    # 3) 逐行识别纯 BV 号 / av 号 / 抖音数字 ID / 本地路径
    for line in raw.splitlines():
        s = line.strip().strip('"')
        if not s:
            continue
        try:
            if len(s) < 260 and Path(s).is_file():
                out.append(str(Path(s).resolve()))
                continue
        except Exception:
            pass
        if re.fullmatch(r"\d{15,20}", s) or re.fullmatch(r"BV[0-9A-Za-z]{10}", s) or re.fullmatch(r"av\d+", s, re.I):
            if s not in out:
                out.append(s)
    return out or [raw]


def pick(src: str):
    s = (src or "").strip()
    for ad in ADAPTERS:
        try:
            if ad.match(s):
                return ad
        except Exception:
            continue
    return None
