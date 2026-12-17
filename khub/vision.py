# -*- coding: utf-8 -*-
"""显式授权的分镜视觉理解，以及完全本地的 OCR 降级路径。"""
from __future__ import annotations

import base64
import io
import json
import time
import urllib.error
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

from PIL import Image

from . import asr, config

WORKBUDDY_HY4_MODELS = frozenset({
    "workbuddy/hy4flash",
    "workbuddy/hy4std",
    "workbuddy/hy4flash-free",
})


def _is_loopback_base_url(base_url: str) -> bool:
    try:
        host = (urlsplit(str(base_url or "").strip()).hostname or "").lower()
    except ValueError:
        return False
    return host == "localhost" or host == "::1" or host.startswith("127.")


def _auth_headers(api_key: str) -> dict:
    return {"Authorization": f"Bearer {api_key}"} if api_key else {}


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
    force: bool = False,
) -> dict:
    """上传一张分镜图做一次视觉请求；失败时只使用本地 OCR。

    ``force`` 供 BGM 歌词隔离后的强制读屏使用；本地回环网关允许无 Key，
    workbuddy/hy4* 与其他 OpenAI 兼容模型名均原样透传。
    """
    s = settings if settings is not None else config.load_settings()
    multimodal = s.get("multimodal") or {}
    enabled = force or multimodal.get("vision_upload_enabled") is True
    api_key = str(s.get("llm_api_key") or "").strip()
    base_url = str(s.get("llm_base_url") or "").strip().rstrip("/")
    vision_error = ""

    if enabled and base_url and (api_key or _is_loopback_base_url(base_url)):
        try:
            # 只有授权/强制读屏且网关可用时，才读取并编码待上传图片。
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
            response = post(url, _auth_headers(api_key), payload, timeout=90)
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


def _safe_connection_message(exc: Exception, *, api_key: str, base_url: str) -> str:
    """生成可展示错误，确保密钥与带凭据的地址不会进入响应或日志。"""
    if isinstance(exc, urllib.error.HTTPError):
        return f"AI 网关返回 HTTP {exc.code}"
    message = f"{type(exc).__name__}: {exc}"
    for secret in (api_key, base_url):
        if secret:
            message = message.replace(secret, "[已隐藏]")
    return message[:240]


def probe_openai_compatible(
    base_url: str,
    api_key: str = "",
    model: str = "",
    *,
    http_post=None,
    timeout: float = 8.0,
) -> dict:
    """以一次极短 chat/completions 请求检测 Workbuddy/OpenAI 兼容网关。"""
    started = time.perf_counter()
    base_url = str(base_url or "").strip().rstrip("/")
    api_key = str(api_key or "").strip()
    model = str(model or "").strip()

    def result(ok: bool, status: int, message: str) -> dict:
        return {
            "ok": bool(ok),
            "status": int(status),
            "latency_ms": max(0, round((time.perf_counter() - started) * 1000, 1)),
            "model": model,
            "message": message,
        }

    if not base_url or not model:
        return result(False, 0, "base_url 与 model 不能为空")
    try:
        parsed = urlsplit(base_url)
    except ValueError:
        return result(False, 0, "base_url 不是有效地址")
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        return result(False, 0, "base_url 仅支持有效的 http/https 地址")
    if not api_key and not _is_loopback_base_url(base_url):
        return result(False, 0, "非本地网关需要 api_key")

    url = base_url if base_url.endswith("/chat/completions") else base_url + "/chat/completions"
    payload = {
        "model": model,
        "messages": [{"role": "user", "content": "连通测试，请只回复 OK"}],
        "temperature": 0,
        "max_tokens": 8,
        "stream": False,
    }
    try:
        post = http_post or _post
        response = post(url, _auth_headers(api_key), payload, timeout=timeout)
        text = _response_text(response)
        if not text:
            return result(False, 200, "网关已响应，但未返回有效模型内容")
        return result(True, 200, "连接成功：" + text[:100])
    except Exception as exc:
        status = exc.code if isinstance(exc, urllib.error.HTTPError) else 0
        return result(False, status, _safe_connection_message(exc, api_key=api_key, base_url=base_url))


# 语义化别名，供设置页和外部调用方共用。
test_connection = probe_openai_compatible
