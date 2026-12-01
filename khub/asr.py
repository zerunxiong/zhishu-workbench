# -*- coding: utf-8 -*-
"""语音转写（faster-whisper + PyAV）与图文识别（RapidOCR）统一调用层。"""
from . import config
from .vendor import ocr as _ocr_mod
from .vendor import transcribe as _tr_mod


def transcribe_media(path: str, *, size: str | None = None, max_minutes: int | None = None,
                     log=print, on_progress=None) -> dict:
    s = config.load_settings()
    return _tr_mod.transcribe(
        path,
        engine="faster",
        size=size or s.get("whisper_model", "medium"),
        use_mirror=False,
        max_minutes=max_minutes if max_minutes is not None else s.get("max_minutes", 35),
        log=log,
        on_progress=on_progress or (lambda f: None),
    )


def parse_subtitle(raw: str) -> str:
    return _tr_mod.parse_subtitle(raw)


def subtitle_segments(raw: str) -> list:
    return _tr_mod.subtitle_segments(raw)


def ocr_image(path: str) -> str:
    if _ocr_mod.backend() is None:
        return ""
    try:
        return _ocr_mod.recognize(path) or ""
    except Exception:
        return ""
