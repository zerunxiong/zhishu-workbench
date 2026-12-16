# -*- coding: utf-8 -*-
"""显式授权的分镜视觉理解，以及完全本地的 OCR 降级路径。"""
from __future__ import annotations

import base64
import io
import json
from pathlib import Path
from urllib.request import Request, urlopen

from PIL import Image

from . import asr, config


def _post(url, headers, payload, timeout=90):
    request = Request(
        url,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json", **headers},
        method="POST",
    )
    with urlopen(request, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))


def _incomplete(*, error: str = "", ocr_texts: list[str] | None = None) -> dict:
    result = {
        "ok": False,
        "provider": "incomplete",
        "summary": "",
        "completeness": "partial_no_vision",
        "key_points": [],
        "steps": [],
        "ocr_texts": ocr_texts or [],
    }
    if error:
        result["error"] = error
    return result


def _ocr_fallback(paths: list[Path] | None) -> dict:
    texts = []
    for path in paths or []:
        try:
            text = (asr.ocr_image(str(path)) or "").strip()
        except Exception:
            text = ""
        if text:
            texts.append(text)
    if not texts:
        return _incomplete()
    summary = "\n".join(f"【关键画面 {index} OCR】{text}" for index, text in enumerate(texts, 1))
    return {
        "ok": True,
        "provider": "local_ocr",
        "summary": summary,
        "completeness": "partial_ocr",
        "key_points": texts,
        "steps": [],
        "ocr_texts": texts,
    }


def _response_text(data) -> str:
    if isinstance(data, str):
        return data.strip()
    if not isinstance(data, dict):
        return ""
    try:
        content = data["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError):
        content = data.get("summary") or data.get("content") or ""
    if isinstance(content, list):
        content = "\n".join(
            str(part.get("text") or "") for part in content if isinstance(part, dict)
        )
    return str(content or "").strip()


def _parse_vision_content(content: str) -> dict:
    if not content:
        return {}
    try:
        return json.loads(content)
    except (ValueError, TypeError):
        pass
    start, end = content.find("{"), content.rfind("}")
    if start >= 0 and end > start:
        try:
            data = json.loads(content[start:end + 1])
            return data if isinstance(data, dict) else {}
        except (ValueError, TypeError):
            pass
    # 某些兼容视觉接口忽略 JSON 约束；保留真实文字，不为了格式丢弃理解结果。
    cleaned = content.removeprefix("```json").removeprefix("```").removesuffix("```").strip()
    return {"summary": cleaned}


def analyze_storyboard(
    storyboard_path: Path,
    *,
    title: str = "",
    user_intent: str = "",
    settings: dict | None = None,
    ocr_fallback_paths: list[Path] | None = None,
    http_post=None,
) -> dict:
    """上传一张分镜图做一次视觉请求；未授权或失败时只使用本地 OCR。"""
    s = settings if settings is not None else config.load_settings()
    multimodal = s.get("multimodal") or {}
    enabled = multimodal.get("vision_upload_enabled") is True
    api_key = str(s.get("llm_api_key") or "").strip()
    base_url = str(s.get("llm_base_url") or "").strip().rstrip("/")
    vision_error = ""

    if enabled and api_key and base_url:
        try:
            # 只有显式开关、Key 与接口地址三者齐备后，才读取并编码待上传图片。
            with Image.open(storyboard_path) as source:
                image = source.convert("RGB")
                buffer = io.BytesIO()
                image.save(buffer, format="JPEG", quality=88)
            encoded = base64.b64encode(buffer.getvalue()).decode("ascii")
            model = str(
                multimodal.get("vision_model") or s.get("llm_model") or "qwen-vl-plus"
            ).strip()
            intent = (
                f"\n用户分享目的：{user_intent.strip()}\n请让结论、操作步骤和避坑提示紧扣这个目的。"
                if user_intent.strip() else ""
            )
            prompt = (
                "你是视频分镜理解助手。这张拼图按从左到右、从上到下排列，每格左上角是时间戳。"
                "请逐格辨认画面中的图表、PPT 文字、软件界面和步骤操作，再综合提炼核心结论。"
                "只依据可见内容，不要编造看不清的文字；没有语音不等于没有干货。"
                f"\n视频标题：{title or '（未知）'}{intent}\n"
                "请用简体中文，只输出 JSON："
                '{"summary":"综合画面理解","key_points":["画面/PPT/图表要点"],'
                '"steps":["可确认的操作步骤"],"conclusions":["核心结论"]}'
            )
            url = base_url if base_url.endswith("/chat/completions") else base_url + "/chat/completions"
            payload = {
                "model": model,
                "messages": [{
                    "role": "user",
                    "content": [
                        {"type": "text", "text": prompt},
                        {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + encoded}},
                    ],
                }],
                "temperature": 0.2,
                "stream": False,
            }
            post = http_post or _post
            response = post(url, {"Authorization": f"Bearer {api_key}"}, payload, timeout=90)
            data = _parse_vision_content(_response_text(response))
            summary = str(data.get("summary") or "").strip()
            points = [str(x).strip() for x in (data.get("key_points") or []) if str(x).strip()]
            steps = [str(x).strip() for x in (data.get("steps") or []) if str(x).strip()]
            conclusions = [str(x).strip() for x in (data.get("conclusions") or []) if str(x).strip()]
            if not summary:
                summary = "\n".join(points + conclusions).strip()
            if summary:
                return {
                    "ok": True,
                    "provider": "openai_compatible_vision",
                    "summary": summary,
                    "completeness": "complete",
                    "key_points": points,
                    "steps": steps,
                    "conclusions": conclusions,
                    "ocr_texts": [],
                }
            vision_error = "视觉接口未返回有效文字"
        except Exception as exc:
            # 包括纯文本模型拒绝 image_url、网络错误和损坏图片；均允许本地降级。
            vision_error = f"{type(exc).__name__}: {exc}"[:500]

    result = _ocr_fallback(ocr_fallback_paths)
    if vision_error:
        result["vision_error"] = vision_error
    return result
