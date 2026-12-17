# -*- coding: utf-8 -*-
"""Permanent vault assets and timestamped study-note illustrations."""
from __future__ import annotations

import hashlib
import io
import ipaddress
import math
import re
import socket
from contextlib import contextmanager
from pathlib import Path, PureWindowsPath
from tempfile import NamedTemporaryFile
from urllib.parse import quote, urlsplit
from urllib.request import Request, urlopen

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageOps, features

from . import config

VAULT_ASSETS_DIR = config.VAULT_DIR / "assets"

_REFERER_RULES = (
    (".qpic.cn", "https://mp.weixin.qq.com/"),
    (".xhscdn.com", "https://www.xiaohongshu.com/"),
    (".zhimg.com", "https://www.zhihu.com/"),
    (".hdslb.com", "https://www.bilibili.com/"),
    (".douyinpic.com", "https://www.douyin.com/"),
)
_MAX_REMOTE_IMAGE_BYTES = 20 * 1024 * 1024


def safe_asset_dir(record_id: str, *, assets_root: Path | None = None) -> Path:
    root = Path(assets_root or VAULT_ASSETS_DIR).resolve()
    if not re.fullmatch(r"[\w-]{1,120}", record_id) or PureWindowsPath(record_id).is_reserved():
        record_id = "record-" + hashlib.sha256(record_id.encode("utf-8")).hexdigest()
    folder = root / record_id
    if folder.resolve() != folder:
        raise ValueError("Redirected asset directory")
    return folder


def resolve_vault_asset_path(record_id: str, filename: str, *, assets_root: Path | None = None) -> Path | None:
    if not re.fullmatch(r"[\w-]+\.(?:webp|jpe?g|png)", filename, re.I) or PureWindowsPath(filename).is_reserved():
        return None
    try:
        folder = safe_asset_dir(record_id, assets_root=assets_root)
        path = folder / filename
        if folder.name == record_id and path.resolve() == path and path.is_file():
            return path
    except (ValueError, OSError, RuntimeError):
        pass
    return None


def _is_forbidden_ip(ip_obj) -> bool:
    return bool(
        ip_obj.is_private
        or ip_obj.is_loopback
        or ip_obj.is_link_local
        or ip_obj.is_reserved
        or ip_obj.is_multicast
        or ip_obj.is_unspecified
    )


def _is_safe_remote_url(url: str) -> bool:
    try:
        parts = urlsplit(str(url))
    except Exception:
        return False
    if parts.scheme.lower() not in ("http", "https") or not parts.hostname:
        return False
    host = parts.hostname.strip().lower()
    if host in ("localhost",) or host.endswith((".local", ".internal")):
        return False
    if parts.port is not None and parts.port not in (80, 443):
        return False
    try:
        ip_obj = ipaddress.ip_address(host)
        return not _is_forbidden_ip(ip_obj)
    except ValueError:
        pass
    try:
        infos = socket.getaddrinfo(host, None)
        for info in infos:
            addr = info[4][0]
            try:
                if _is_forbidden_ip(ipaddress.ip_address(addr)):
                    return False
            except ValueError:
                continue
    except Exception:
        # Offline environments cannot DNS-resolve external hostnames; allow non-numeric domain hosts.
        return True
    return True


def _referer_for(host: str, explicit_referer: str) -> str:
    if explicit_referer:
        return explicit_referer
    low = (host or "").lower()
    for suffix, ref in _REFERER_RULES:
        if low.endswith(suffix):
            return ref
    return ""


def _save(image: Image.Image, folder: Path, stem: str, index: int, max_width: int, quality: int) -> dict:
    image = ImageOps.exif_transpose(image).convert("RGB")
    if image.width > max_width:
        image = image.resize((max_width, max(1, round(image.height * max_width / image.width))), Image.Resampling.LANCZOS)
    folder.mkdir(parents=True, exist_ok=True)
    suffix = ".webp" if features.check("webp") else ".jpg"
    path = folder / (stem + suffix)
    with NamedTemporaryFile(dir=folder, delete=False) as tmp:
        temporary = Path(tmp.name)
    try:
        image.save(temporary, format="WEBP" if suffix == ".webp" else "JPEG", quality=quality)
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)
    relative = f"assets/{folder.name}/{path.name}"
    return dict(
        index=index,
        filename=path.name,
        abs_path=str(path),
        rel_vault_path=relative,
        api_url="/api/" + quote(relative),
        caption="",
    )


@contextmanager
def _video_reader(path, use_av: bool):
    if use_av:
        import av

        with av.open(str(path)) as container:
            if not container.streams.video:
                raise ValueError("No video stream")
            stream = container.streams.video[0]
            base = float(stream.time_base)
            origin = stream.start_time or 0
            duration = stream.duration * base if stream.duration else (container.duration or 0) / av.time_base
            if duration <= 0:
                raise ValueError("Unknown video duration")

            def read(ts):
                container.seek(origin + int(ts / base), stream=stream)
                for frame in container.decode(stream):
                    if frame.pts is not None:
                        actual = (frame.pts - origin) * base
                        if actual + 1e-6 >= ts:
                            return actual, frame.to_ndarray(format="bgr24")
                return None

            yield duration, read
    else:
        cap = cv2.VideoCapture(str(path))
        try:
            fps = cap.get(cv2.CAP_PROP_FPS)
            if not cap.isOpened() or fps <= 0:
                raise ValueError(f"Unreadable video: {path}")

            def read(ts):
                number = round(ts * fps)
                cap.set(cv2.CAP_PROP_POS_FRAMES, number)
                ok, frame = cap.read()
                return (number / fps, frame) if ok else None

            yield cap.get(cv2.CAP_PROP_FRAME_COUNT) / fps, read
        finally:
            cap.release()


def _label(ts: float) -> str:
    minutes, seconds = divmod(max(0, int(ts)), 60)
    return f"{minutes:02}:{seconds:02}"


def extract_video_keyframes(
    video_path: str | Path,
    record_id: str,
    *,
    adaptive: bool = True,
    min_frames: int = 1,
    max_frames: int = 9,
    target_timestamps: list[float] | None = None,
    min_interval_sec: float = 3.0,
    dedupe_hamming: int = 10,
    prefer_slides_over_faces: bool = True,
    max_width: int = 1280,
    quality: int = 82,
    assets_root: Path | None = None,
) -> list[dict]:
    if int(max_frames) <= 0:
        return []
    max_frames = max(1, min(9, int(max_frames)))
    min_frames = max(1, min(max_frames, int(min_frames)))
    folder = safe_asset_dir(record_id, assets_root=assets_root)
    for use_av in (True, False):
        try:
            with _video_reader(video_path, use_av) as (duration, read):
                anchors = {t for t in (target_timestamps or []) if 0 <= t < duration}
                step = max(1.0, duration / 600)
                samples = sorted(anchors.union(i * step for i in range(max(1, math.ceil(duration / step)))))
                candidates = []
                fallback_candidates = []
                previous = None
                previous_hist = None
                for sample in samples:
                    result = read(sample)
                    if result is None:
                        continue
                    ts, frame = result
                    h, w = frame.shape[:2]
                    if h <= 0 or w <= 0:
                        continue
                    thumb = cv2.resize(frame, (320, max(1, round(320 * h / w))), interpolation=cv2.INTER_AREA)
                    gray = cv2.cvtColor(thumb, cv2.COLOR_BGR2GRAY)
                    pixel_change = 0.0 if previous is None else float(cv2.absdiff(previous, gray).mean() / 255)
                    hist = cv2.calcHist([gray], [0], None, [32], [0, 256])
                    cv2.normalize(hist, hist)
                    hist_change = (
                        0.0 if previous_hist is None
                        else float(cv2.compareHist(previous_hist, hist, cv2.HISTCMP_BHATTACHARYYA))
                    )
                    change = 0.65 * pixel_change + 0.35 * hist_change
                    previous = gray
                    previous_hist = hist
                    sharp = float(cv2.Laplacian(gray, cv2.CV_64F).var())
                    edges = cv2.Canny(gray, 60, 150).mean() / 255
                    info = math.log1p(sharp) + (12 * edges if prefer_slides_over_faces else 0)
                    tiny = cv2.resize(gray, (9, 8), interpolation=cv2.INTER_AREA)
                    dhash = int.from_bytes(np.packbits(tiny[:, 1:] > tiny[:, :-1]).tobytes(), "big")
                    entry = (
                        sample in anchors, info + 6 * change, -ts, sample, dhash, sharp, info,
                        change, hist_change, float(edges),
                    )
                    if sharp >= 12:
                        candidates.append(entry)
                    else:
                        fallback_candidates.append(entry)

                pool = candidates if candidates else fallback_candidates
                effective_interval = (
                    min(min_interval_sec, max(0.5, duration / max_frames))
                    if adaptive else min_interval_sec
                )
                selected = []
                for candidate in sorted(pool, reverse=True):
                    if any(
                        abs(candidate[2] - other[2]) < effective_interval
                        or (
                            (candidate[4] ^ other[4]).bit_count() <= dedupe_hamming
                            and candidate[7] < 0.045
                            and candidate[8] < 0.08
                        )
                        for other in selected
                    ):
                        continue
                    selected.append(candidate)
                    if len(selected) == max_frames:
                        break

                if adaptive and len(selected) > min_frames:
                    # 先数真正发生过视觉转场的时刻，再用边缘/文字复杂度补足 PPT、
                    # 代码和板书等同背景换页的场景。纯口播的小幅面部变化不会刷出九张图。
                    chronological = sorted(pool, key=lambda c: c[3])
                    scene_changes = sum(
                        1 for c in chronological[1:]
                        if c[7] >= 0.055 or (c[7] >= 0.018 and (c[8] >= 0.025 or c[9] >= 0.025))
                    )
                    complex_scenes = sum(1 for c in chronological if c[5] >= 25 and c[9] >= 0.025)
                    desired = 1 + scene_changes + (1 if scene_changes and complex_scenes >= 2 else 0)
                    if scene_changes >= 3:
                        desired = max(desired, math.ceil(len(selected) * 0.75))
                    desired = max(min_frames, min(len(selected), min(max_frames, desired)))
                    desired = max(desired, min(len(selected), len(anchors), max_frames))
                    selected = sorted(selected, reverse=True)[:desired]

                output = []
                for _, _, _, sample, _, sharp, info, change, hist_change, edges in sorted(selected, key=lambda c: c[3]):
                    res = read(sample)
                    if res is None:
                        continue
                    ts, frame = res
                    index = len(output) + 1
                    minutes, seconds = divmod(max(0, int(ts)), 60)
                    stem = f"frame_{index:02}_{minutes:02}m{seconds:02}s"
                    image = Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
                    item = _save(image, folder, stem, index, max_width, quality)
                    output.append(dict(
                        item, ts=ts, ts_label=_label(ts), sharpness=sharp, info_score=float(info),
                        scene_change=float(change), histogram_change=float(hist_change), edge_density=edges,
                    ))
                return output
        except (ImportError, OSError, ValueError, IndexError):
            if not use_av:
                raise
    return []


def persist_record_images(
    image_sources: list[str],
    record_id: str,
    *,
    referer: str = "",
    max_images: int = 12,
    max_width: int = 1440,
    quality: int = 85,
    assets_root: Path | None = None,
) -> list[dict]:
    folder = safe_asset_dir(record_id, assets_root=assets_root)
    output = []
    for source in image_sources:
        if len(output) >= max_images:
            break
        try:
            src_str = str(source).strip()
            low = src_str.lower()
            if low.startswith(("https://", "http://")):
                if not _is_safe_remote_url(src_str):
                    continue
                headers = {"User-Agent": "Mozilla/5.0"}
                host = urlsplit(src_str).hostname or ""
                ref = _referer_for(host, referer)
                if ref:
                    headers["Referer"] = ref
                with urlopen(Request(src_str, headers=headers), timeout=20) as response:
                    data = response.read(_MAX_REMOTE_IMAGE_BYTES + 1)
                if len(data) > _MAX_REMOTE_IMAGE_BYTES:
                    continue
                img_input = io.BytesIO(data)
            else:
                if "://" in src_str or low.startswith(("javascript:", "data:", "file:")):
                    continue
                local_path = Path(src_str)
                if not local_path.is_file():
                    continue
                img_input = local_path
            with Image.open(img_input) as image:
                index = len(output) + 1
                output.append(_save(image, folder, f"img_{index:02}", index, max_width, quality))
        except (ValueError, OSError, Image.DecompressionBombError):
            continue
    return output


def build_storyboard_grid(
    frame_items: list[dict],
    out_path: Path,
    *,
    cols: int = 3,
    cell_width: int = 480,
    quality: int = 82,
    max_frames: int = 6,
) -> dict | None:
    """生成带时间戳分镜图；默认兼容旧六格，流水线传 max_frames=9 启用 3×3。"""
    if cols <= 0 or cell_width <= 0:
        raise ValueError("cols and cell_width must be positive")

    selected = []
    for position, item in enumerate(frame_items or [], 1):
        if not isinstance(item, dict):
            continue
        raw_path = item.get("abs_path") or item.get("path") or item.get("local_path")
        if not raw_path:
            continue
        path = Path(raw_path)
        if not path.is_file():
            continue
        label = str(item.get("ts_label") or "").strip()
        if not label and item.get("ts") is not None:
            try:
                label = _label(float(item["ts"]))
            except (TypeError, ValueError, OverflowError):
                label = ""
        selected.append((path, label or f"#{item.get('index') or position}"))
        if len(selected) == max(1, min(9, int(max_frames))):
            break
    if not selected:
        return None

    cell_height = max(1, round(cell_width * 9 / 16))
    try:
        font = ImageFont.load_default(size=max(18, cell_width // 20))
    except TypeError:  # Pillow < 10.1
        font = ImageFont.load_default()

    decoded = []
    for path, label in selected:
        try:
            with Image.open(path) as source:
                image = ImageOps.exif_transpose(source).convert("RGB")
                contained = ImageOps.contain(image, (cell_width, cell_height), Image.Resampling.LANCZOS)
        except (OSError, ValueError, Image.DecompressionBombError):
            continue
        decoded.append((contained, label))
    if not decoded:
        return None

    actual_cols = min(cols, len(decoded))
    rows = math.ceil(len(decoded) / actual_cols)
    canvas = Image.new("RGB", (actual_cols * cell_width, rows * cell_height), (20, 22, 26))
    timestamps = []
    for index, (contained, label) in enumerate(decoded):
        x = (index % actual_cols) * cell_width
        y = (index // actual_cols) * cell_height
        cell = Image.new("RGB", (cell_width, cell_height), (12, 14, 18))
        cell.paste(contained, ((cell_width - contained.width) // 2, (cell_height - contained.height) // 2))
        draw = ImageDraw.Draw(cell)
        text_box = draw.textbbox((0, 0), label, font=font)
        label_w = text_box[2] - text_box[0] + 20
        label_h = text_box[3] - text_box[1] + 14
        draw.rounded_rectangle((8, 8, 8 + label_w, 8 + label_h), radius=5, fill=(0, 0, 0))
        draw.text((18, 13 - text_box[1]), label, font=font, fill=(255, 255, 255))
        canvas.paste(cell, (x, y))
        timestamps.append(label)

    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out_path, format="JPEG", quality=max(1, min(95, int(quality))), optimize=True)
    return {
        "path": str(out_path),
        "frames_count": len(timestamps),
        "timestamps": timestamps,
        "width": canvas.width,
        "height": canvas.height,
    }


def _embed(item: dict, prefix: str) -> str:
    label = f"[{item['ts_label']}] 关键画面" if "ts_label" in item else f"配图 {item['index']}"
    path = item["rel_vault_path"].removeprefix("assets/")
    return f"![{label}]({prefix.rstrip('/')}/{quote(path)})"


def build_rich_markdown_gallery(frames: list[dict], images: list[dict], *, relative_prefix: str = "../assets") -> str:
    return "\n\n".join(_embed(item, relative_prefix) for item in [*frames, *images])


def inject_frames_into_transcript_md(segments: list, frames: list[dict], *, relative_prefix: str = "../assets") -> str:
    entries = []
    for segment in segments:
        if not isinstance(segment, dict):
            segment = segment.to_dict()
        ts = float(segment["start"])
        entries.append((ts, f"[{_label(ts)}] {segment['text']}"))
    entries.extend((f["ts"], _embed(f, relative_prefix)) for f in frames)
    return "\n\n".join(text for _, text in sorted(entries, key=lambda entry: entry[0]))
