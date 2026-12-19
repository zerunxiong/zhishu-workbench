# -*- coding: utf-8 -*-
"""核心处理流水线：
输入源 → 适配器抓取 → 字幕/ASR/OCR 转文字 → 信息密度脱水与体裁定制 → 高密自动进工作台 → 自动清理视频缓存。
"""
import re
import shutil
import time
from pathlib import Path

from . import adapters, asr, config, dehydrator, media_frames, taxonomy, vision
from .schema import Record, Segment, now_iso
from .store import Store

DONE_STATUS = ("text", "transcribed")
SKIP_STATUS = DONE_STATUS + ("no_content",)


def detect_bgm_lyrics_transcript(text: str) -> dict:
    """识别以 ♪/♫ 标记的背景音乐歌词，避免歌词被误当作知识正文。

    占比按非空行计算；任意一行只要含音符就计为一行歌词。返回值同时
    保留几个直观的统计字段，便于调用方记录判定依据与排查误报。
    """
    lines = [line.strip() for line in str(text or "").splitlines() if line.strip()]
    music_lines = [line for line in lines if "♪" in line or "♫" in line]
    total = len(lines)
    count = len(music_lines)
    ratio = (count / total) if total else 0.0
    detected = bool(total and (count >= 4 or ratio >= 0.25))
    if count >= 4:
        reason = f"含 ♪/♫ 的歌词行达到 {count} 行（阈值 4 行）"
    elif detected:
        reason = f"含 ♪/♫ 的歌词行占比 {ratio:.1%}（阈值 25%）"
    else:
        reason = "未达到背景音乐歌词判定阈值"
    return {
        "is_bgm_lyrics": detected,
        "detected": detected,
        "total_lines": total,
        "music_line_count": count,
        "music_note_lines": count,
        "music_line_ratio": round(ratio, 6),
        "ratio": round(ratio, 6),
        "reason": reason,
    }


def _visual_screen_text(visual: dict) -> str:
    """合并视觉模型与本地 OCR 的可审计画面文字，去除重复片段。"""
    parts = []
    for key in ("summary", "key_points", "steps", "conclusions", "ocr_texts"):
        value = (visual or {}).get(key)
        values = value if isinstance(value, list) else [value]
        for item in values:
            text = str(item or "").strip()
            if text and text not in parts:
                parts.append(text)
    return "\n".join(parts).strip()


def _mk_segments(items) -> list[Segment]:
    out = []
    for x in items or []:
        if isinstance(x, dict):
            out.append(Segment(float(x.get("start", 0)), float(x.get("end", 0)), str(x.get("text", ""))))
        elif isinstance(x, Segment):
            out.append(x)
    return out


def static_record_id(src: str) -> str | None:
    s = (src or "").strip()
    ad = adapters.pick(s)
    if ad is None:
        return None
    if ad.name == "douyin" and s.isdigit():
        return f"douyin_{s}"
    if ad.name == "bilibili":
        m = re.search(r"(BV[0-9A-Za-z]{10})", s)
        if m:
            return f"bilibili_{m.group(1)}"
    return None


_SHARED_URL_RE = re.compile(r"https?://[^\s\u3000-\u303f\uff00-\uffef<>\"'】）》\]]+")
_URL_TRAILING_PUNCT = ".,;:!?)）】」'\"》]"
_SHARE_COMMAND_RE = re.compile(
    r"(?:长按复制(?:此条)?(?:消息|口令|链接)?"
    r"|复制(?:(?:后)?打开(?:抖音|快手|小红书|哔哩哔哩|B站)?|此条消息|口令|链接)"
    r"|打开(?:抖音|快手|小红书|哔哩哔哩|B站)(?:看看|查看)?|点击(?:下方)?链接"
    r"|分享自(?:抖音|快手|小红书|哔哩哔哩|B站)|快来(?:看看|围观))",
    re.I,
)


def extract_urls_and_intent(raw: str) -> tuple[list[str], str]:
    """分离链接与用户手写附言，去掉平台自动附加的分享口令。"""
    raw = (raw or "").strip()
    urls = []
    for match in _SHARED_URL_RE.finditer(raw):
        url = match.group(0).rstrip(_URL_TRAILING_PUNCT)
        if url and url not in urls:
            urls.append(url)
    if not urls:
        return [], ""

    fragments = []
    for fragment in _SHARED_URL_RE.sub("\n", raw).splitlines():
        text = fragment.strip()
        if not text:
            continue
        if re.search(r"看看\s*【[^】]*】|【[^】]*】.*(?:作品|视频|图文)", text):
            text = re.sub(r"看看\s*【[^】]*】|【[^】]*】.*?(?:作品|视频|图文)", "", text)
        text = _SHARE_COMMAND_RE.sub("", text)
        text = re.sub(r"^\s*\d+(?:\.\d+)?\s*(?=复制|$)", "", text)
        text = re.sub(r"^(?:抖音|快手|小红书|哔哩哔哩|B站)(?:分享|口令)?$", "", text, flags=re.I)
        text = text.strip(" \t，,。；;：:-—~！!【】[]")
        if text and not re.fullmatch(r"[\d.]+", text):
            fragments.append(text)
    return urls, "\n".join(dict.fromkeys(fragments)).strip()


def _merge_user_intent(rec: Record, intent: str) -> Record:
    intent = (intent or "").strip()
    if not intent:
        return rec
    previous = rec.extra.get("user_intent") or {}
    if isinstance(previous, str):
        previous = {"latest": previous, "history": [previous] if previous else []}
    history = []
    for item in previous.get("history") or []:
        if isinstance(item, dict) and item.get("text"):
            history.append({"text": str(item["text"]), "at": str(item.get("at") or "")})
        elif isinstance(item, str) and item.strip():
            history.append({"text": item.strip(), "at": ""})
    if not history and previous.get("latest"):
        history.append({"text": str(previous["latest"]), "at": ""})
    if not any(item["text"] == intent for item in history):
        history.append({"text": intent, "at": now_iso()})
    rec.extra["user_intent"] = {"latest": intent, "history": history[-30:]}
    return rec


def _append_user_intent(store: Store, record_id: str, intent: str) -> Record | None:
    """重复分享也必须留下新附言；优先使用存储层日后提供的专用合并接口。"""
    if not (intent or "").strip():
        return store.get(record_id, with_segments=True)
    if hasattr(store, "append_user_intent"):
        result = store.append_user_intent(record_id, intent.strip())
        if isinstance(result, Record):
            return result
        return store.get(record_id, with_segments=True)
    old = store.get(record_id, with_segments=True)
    if old is None:
        return None
    _merge_user_intent(old, intent)
    store.upsert(old, write_md=False)
    return old


def _is_blocked(store: Store, record_id: str) -> bool:
    return bool(hasattr(store, "is_blocked") and store.is_blocked(record_id))


def _incoming_user_intent(fr, explicit: str = "") -> str:
    if explicit.strip():
        return explicit.strip()
    value = (fr.extra or {}).get("user_intent") or ""
    if isinstance(value, dict):
        value = value.get("latest") or ""
    return str(value).strip()


def _blocked_record(store: Store, record_id: str, src: str = "", fr=None) -> Record:
    old = store.get(record_id, with_segments=True)
    if old is not None:
        old.extra["blocked"] = True
        return old
    return Record(
        record_id=record_id,
        platform=getattr(fr, "platform", "") or (adapters.pick(src).name if adapters.pick(src) else "unknown"),
        platform_id=str(getattr(fr, "platform_id", "") or ""),
        source_url=getattr(fr, "source_url", "") or src,
        title=getattr(fr, "title", "") or record_id,
        media_type=getattr(fr, "media_type", "video") or "video",
        status="no_content",
        density_tier="low",
        density_score=0,
        noise_reason="已加入永久黑名单，跳过收录",
        extra={"blocked": True},
    )


def would_skip(src: str, *, store: Store | None = None, force: bool = False) -> bool:
    if force:
        return False
    rid = static_record_id(src)
    if not rid:
        return False
    st = store or Store()
    if _is_blocked(st, rid):
        return True
    old = st.get(rid, with_segments=False)
    return bool(old and old.status in SKIP_STATUS)


_AESTHETIC_VIDEO_KEYWORDS = ("剪辑", "混剪", "amv", "风景", "摄影", "视觉", "踩点", "bgm")
_AESTHETIC_TRANSCRIPT_MAX_CHARS = 60


def _vault_assets_root() -> Path:
    """解析永久素材根目录，同时兼容单测覆写 VAULT_ASSETS_DIR 或 VAULT_DIR。"""
    default_assets = config.DATA_DIR / "vault" / "assets"
    assets_dir = getattr(config, "VAULT_ASSETS_DIR", None)
    if assets_dir is not None and Path(assets_dir) != default_assets:
        return Path(assets_dir)
    if getattr(config, "VAULT_DIR", None) is not None:
        return Path(config.VAULT_DIR) / "assets"
    return Path(assets_dir or default_assets)


def should_keep_original_video(rec: Record, fr=None) -> bool:
    """判定是否应将原视频永久留存至 vault/assets/<record_id>/video.mp4。

    当以下任一条件成立时返回 True：
    1. rec.extra.get("keep_original_video")（或 fr.extra）显式为 True；
    2. media_type == "video" 且属于美学/剪辑类（genre == "cinema" 或标题/标签含
       剪辑/混剪/AMV/风景/摄影/视觉/踩点/BGM）且文字稿极短（< 60 字）。
    """
    extra = rec.extra if isinstance(getattr(rec, "extra", None), dict) else {}
    fr_extra = getattr(fr, "extra", None) if fr is not None else None
    fr_extra = fr_extra if isinstance(fr_extra, dict) else {}

    ai_route = extra.get("ai_route") if isinstance(extra.get("ai_route"), dict) else {}
    if isinstance(ai_route.get("keep_original_video"), bool):
        return ai_route["keep_original_video"]

    if extra.get("keep_original_video") is True or fr_extra.get("keep_original_video") is True:
        return True

    media_type = str(
        getattr(rec, "media_type", "") or (getattr(fr, "media_type", "") if fr is not None else "")
    ).strip().lower()
    if media_type != "video":
        return False

    transcript = str(getattr(rec, "transcript", "") or "").strip()
    if not transcript and fr is not None:
        transcript = str(getattr(fr, "text", "") or "").strip()
    if len(transcript) >= _AESTHETIC_TRANSCRIPT_MAX_CHARS:
        return False

    genre = str(
        extra.get("content_genre")
        or extra.get("genre")
        or fr_extra.get("content_genre")
        or fr_extra.get("genre")
        or ""
    ).strip().lower()
    if genre == "cinema":
        return True

    tags: list[str] = []
    for src_tags in (getattr(rec, "tags", None), extra.get("tags"), fr_extra.get("tags")):
        if isinstance(src_tags, (list, tuple, set)):
            tags.extend(str(t) for t in src_tags if t)
    haystack = " ".join([
        str(getattr(rec, "title", "") or ""),
        str(extra.get("raw_title") or ""),
        str(extra.get("raw_caption") or ""),
        str(getattr(fr, "title", "") or "") if fr is not None else "",
        " ".join(tags),
    ]).casefold()
    return any(kw in haystack for kw in _AESTHETIC_VIDEO_KEYWORDS)


def _persist_original_video_if_needed(rec: Record, fr=None, *, log=print) -> bool:
    """满足永久留存条件且原视频存在时，复制到 vault/assets/<record_id>/video.mp4。"""
    if not should_keep_original_video(rec, fr):
        return False
    media_path = str(
        getattr(rec, "media_path", "") or (getattr(fr, "media_path", "") if fr is not None else "")
    ).strip()
    if not media_path:
        return False
    src = Path(media_path)
    if not src.is_file():
        return False
    try:
        assets_root = _vault_assets_root()
        folder = media_frames.safe_asset_dir(rec.record_id, assets_root=assets_root)
        folder.mkdir(parents=True, exist_ok=True)
        dst = folder / "video.mp4"
        if not dst.exists():
            shutil.copy2(src, dst)
        rec.extra["keep_original_video"] = True
        rec.extra["video_asset_path"] = f"assets/{folder.name}/video.mp4"
        return True
    except Exception as exc:
        log(f"[khub] 永久留存原视频跳过：{exc}")
        return False


def cleanup_record_media(rec: Record, *, log=print):
    """转写或 OCR 成功后自动清理临时下载的大体积音视频，保护用户磁盘（绝不删用户本地原文件与永久留存视频）。"""
    if (rec.extra or {}).get("local_file"):
        return
    s = config.load_settings()
    if not s.get("auto_clean_media", True):
        return
    keep_days = int(s.get("keep_media_days") or 0)
    if keep_days > 0:
        return  # 交给定期按天数清理任务处理

    if rec.media_path:
        p = Path(rec.media_path)
        try:
            resolved = p.resolve()
            assets_root = _vault_assets_root().resolve()
            media_root = Path(config.MEDIA_DIR).resolve()
            if assets_root in resolved.parents or resolved == assets_root:
                return
            if p.is_file() and media_root in resolved.parents:
                p.unlink()
                rec.media_path = ""
        except Exception as e:
            log(f"[khub] 临时视频清理跳过：{e}")


def purge_media_cache(keep_days: int = 0) -> dict:
    """管家中心一键清理临时音视频缓存目录（绝不触碰 vault/assets 永久留存视频）。"""
    if not config.MEDIA_DIR.exists():
        return {"deleted_files": 0, "freed_mb": 0.0}
    assets_root = _vault_assets_root().resolve()
    cutoff = time.time() - (keep_days * 86400)
    deleted = 0
    freed = 0
    for f in list(config.MEDIA_DIR.rglob("*")):
        if f.is_file():
            try:
                resolved = f.resolve()
                if assets_root in resolved.parents or resolved == assets_root:
                    continue
                if keep_days <= 0 or f.stat().st_mtime < cutoff:
                    sz = f.stat().st_size
                    f.unlink()
                    deleted += 1
                    freed += sz
            except Exception:
                continue
    # 清理空子目录
    for d in sorted(config.MEDIA_DIR.rglob("*"), reverse=True):
        if d.is_dir():
            try:
                d.rmdir()
            except Exception:
                pass
    return {"deleted_files": deleted, "freed_mb": round(freed / (1024 * 1024), 2)}


def ingest_one(src: str, *, store: Store | None = None, do_dehydrate: bool | None = None,
               force: bool = False, source: str = "manual", interactive: bool = False,
               log=print, user_intent: str = "") -> Record:
    st = store or Store()
    ad = adapters.pick(src)
    if ad is None:
        raise ValueError(f"暂无法识别该输入内容：{str(src)[:100]}")

    rid = static_record_id(src)
    if rid and not force and _is_blocked(st, rid):
        return _blocked_record(st, rid, src)
    if rid and not force:
        old = st.get(rid, with_segments=True)
        if old is not None and old.status in SKIP_STATUS:
            old = _append_user_intent(st, rid, user_intent) or old
            # 如果旧记录还没做过 AI 脱水且本次要求脱水，顺手补齐！
            if (do_dehydrate is not False) and old.density_tier == "unrated" and old.transcript:
                old = dehydrator.dehydrate_record(old, log=log)
                _post_dehydrate_hooks(st, old)
                st.upsert(old)
            return old

    if ad.name == "douyin":
        fr = ad.fetch(src, log=log, interactive=interactive)
    else:
        fr = ad.fetch(src, log=log)
    return process_fetch_result(
        fr, store=st, do_dehydrate=do_dehydrate, force=force, source=source, log=log,
        user_intent=user_intent,
    )


def process_fetch_result(fr, *, store: Store, do_dehydrate: bool | None = None,
                         force: bool = False, source: str = "sync", log=print,
                         user_intent: str = "") -> Record:
    s = config.load_settings()
    if do_dehydrate is None:
        do_dehydrate = bool(s.get("auto_dehydrate", True))

    record_id = f"{fr.platform}_{fr.platform_id}"
    if not force and _is_blocked(store, record_id):
        return _blocked_record(store, record_id, fr=fr)
    old = store.get(record_id, with_segments=True)
    if old is not None and old.status in SKIP_STATUS and not force:
        old = _append_user_intent(store, record_id, _incoming_user_intent(fr, user_intent)) or old
        if do_dehydrate and old.density_tier == "unrated" and old.transcript:
            old = dehydrator.dehydrate_record(old, log=log)
            _post_dehydrate_hooks(store, old)
            store.upsert(old)
        return old

    rec = Record(
        record_id=record_id,
        platform=fr.platform,
        platform_id=str(fr.platform_id),
        source_url=fr.source_url,
        title=fr.title or record_id,
        author=fr.author or "",
        duration_sec=fr.duration_sec,
        media_type=fr.media_type,
        images=list(fr.images or []),
        media_path=fr.media_path or "",
        extra=dict(fr.extra or {}),
        source=source or (old.source if old else "sync"),
    )
    if old is not None:
        rec.created_at = old.created_at
        rec.starred = old.starred
        rec.workbench_state = old.workbench_state
        if (old.extra or {}).get("user_intent"):
            previous_intent = old.extra["user_intent"]
            rec.extra["user_intent"] = (
                dict(previous_intent) if isinstance(previous_intent, dict)
                else {"latest": str(previous_intent), "history": []}
            )
    _merge_user_intent(rec, _incoming_user_intent(fr, user_intent))

    segs: list[Segment] = []
    text_source = fr.extra.get("text_source") or ""

    # 1) 字幕或网页/图文正文优先（若图文同时带图，把图片 OCR 拼到正文后面，绝不漏掉图片里的干货！）
    ocr_parts = []
    if fr.images:
        for i, img_p in enumerate(fr.images, 1):
            t = asr.ocr_image(img_p)
            if t and len(t.strip()) >= 4:
                ocr_parts.append(f"【图{i}文字】{t.strip()}")

    if fr.text and len(fr.text.strip()) >= 15:
        combined = fr.text.strip()
        if ocr_parts:
            combined = combined + "\n\n" + "\n".join(ocr_parts)
            text_source = f"{text_source}+ocr" if text_source else "ocr"
        rec.transcript = combined
        segs = _mk_segments(fr.segments)
        rec.status = "text"
    elif ocr_parts:
        rec.transcript = "\n".join(ocr_parts)
        text_source = "ocr"
        rec.status = "text"
    elif fr.media_path:
        try:
            log(f"[khub] 本地语音转写：{Path(fr.media_path).name}")
            tr = asr.transcribe_media(fr.media_path, log=log)
            rec.transcript = (tr.get("text") or "").strip()
            segs = _mk_segments(tr.get("segments"))
            rec.engine = tr.get("engine") or "faster-whisper"
            rec.duration_sec = rec.duration_sec or tr.get("duration")
            text_source = "asr"
            rec.status = "transcribed"
        except Exception as e:
            if type(e).__name__ == "NoSpeech" or "几乎没有说话" in str(e):
                rec.status = "no_content"
                rec.extra["error"] = "纯音乐或无语音对白，已自动折叠"
            else:
                rec.status = "failed"
                rec.extra["error"] = f"{type(e).__name__}: {e}"
    else:
        rec.status = "failed"
        rec.extra["error"] = "未能提取到可识别的音轨、字幕或图文内容"

    rec.text_source = text_source or rec.status

    # BGM 歌词只能作为原始证据留存，绝不能充当正文骗过“正文充足”判断。
    bgm_detection = detect_bgm_lyrics_transcript(rec.transcript)
    is_bgm_lyrics = bool(bgm_detection["is_bgm_lyrics"])
    if is_bgm_lyrics:
        rec.extra["transcript_is_bgm_lyrics"] = True
        rec.extra["bgm_lyrics_raw"] = rec.transcript
        rec.extra["bgm_lyrics_detection"] = bgm_detection
        rec.extra.setdefault(
            "raw_caption",
            str((fr.extra or {}).get("raw_caption") or (fr.extra or {}).get("raw_title") or fr.title or ""),
        )
        rec.transcript = ""
        segs = []
        rec.status = "no_content"
        rec.text_source = "bgm_lyrics_quarantined"
        rec.noise_reason = ""

    # 2) 先抽帧/存图并拼分镜，再脱水：画面证据绝不能晚于内容判断。
    assets_root = _vault_assets_root()
    mf_cfg = s.get("media_frames") or {}
    if (is_bgm_lyrics or mf_cfg.get("enabled", True)) and rec.media_type == "video" and rec.media_path:
        mp = Path(rec.media_path)
        if mp.is_file():
            try:
                chapters = (rec.extra or {}).get("chapters") or []
                anchors = [float(c["start"]) for c in chapters if isinstance(c, dict) and "start" in c]
                if not anchors and segs:
                    step_n = max(1, len(segs) // 5)
                    anchors = [float(segs[i].start) for i in range(0, len(segs), step_n)]
                adaptive = True if is_bgm_lyrics else bool(mf_cfg.get("adaptive", True))
                frame_limit = (
                    9 if is_bgm_lyrics else int(mf_cfg.get("adaptive_max_frames") or 9)
                    if adaptive else int(mf_cfg.get("max_frames") or 5)
                )
                min_frames = 5 if is_bgm_lyrics else int(mf_cfg.get("min_frames") or 1)
                frames = media_frames.extract_video_keyframes(
                    mp,
                    rec.record_id,
                    adaptive=adaptive,
                    min_frames=min_frames,
                    max_frames=frame_limit,
                    target_timestamps=anchors or None,
                    min_interval_sec=float(mf_cfg.get("min_interval_sec") or 3.0),
                    dedupe_hamming=int(mf_cfg.get("dedupe_hamming", 10)),
                    prefer_slides_over_faces=True if is_bgm_lyrics else bool(mf_cfg.get("prefer_slides_over_faces", True)),
                    quality=int(mf_cfg.get("image_quality") or 82),
                    assets_root=assets_root,
                )
                if frames:
                    rec.extra["keyframes"] = frames
            except Exception as exc:
                log(f"[khub] 关键帧抽取跳过：{exc}")

    if fr.images:
        try:
            ref_map = {
                "wechat": "https://mp.weixin.qq.com/",
                "xiaohongshu": "https://www.xiaohongshu.com/",
                "zhihu": "https://www.zhihu.com/",
                "bilibili": "https://www.bilibili.com/",
                "douyin": "https://www.douyin.com/",
            }
            persisted = media_frames.persist_record_images(
                list(fr.images),
                rec.record_id,
                referer=ref_map.get(rec.platform, ""),
                max_images=36,
                max_width=1800,
                quality=int(mf_cfg.get("image_quality") or 88),
                assets_root=assets_root,
            )
            if persisted:
                rec.extra["vault_images"] = persisted
        except Exception as exc:
            log(f"[khub] 富媒体图片持久化跳过：{exc}")

    storyboard_items = [*(rec.extra.get("keyframes") or []), *(rec.extra.get("vault_images") or [])]
    if storyboard_items:
        try:
            storyboard_path = media_frames.safe_asset_dir(rec.record_id, assets_root=assets_root) / "storyboard.jpg"
            board = media_frames.build_storyboard_grid(
                storyboard_items,
                storyboard_path,
                quality=int(mf_cfg.get("image_quality") or 82),
                max_frames=9,
            )
            if board:
                rec.extra["storyboard"] = board
        except Exception as exc:
            log(f"[khub] 分镜拼图跳过：{exc}")

    board = rec.extra.get("storyboard") or {}
    if board.get("path") and (is_bgm_lyrics or len((rec.transcript or "").strip()) < 40):
        fallback_paths = [
            Path(item["abs_path"]) for item in storyboard_items
            if isinstance(item, dict) and item.get("abs_path")
        ][:6]
        latest_intent = (rec.extra.get("user_intent") or {}).get("latest", "")
        visual = vision.analyze_storyboard(
            Path(board["path"]),
            title=rec.title,
            user_intent=latest_intent,
            settings=s,
            ocr_fallback_paths=fallback_paths,
            force=is_bgm_lyrics,
        )
        board["vision_summary"] = str(visual.get("summary") or "")
        board["vision"] = visual
        rec.extra["storyboard"] = board
        screen_text = _visual_screen_text(visual)
        if is_bgm_lyrics or screen_text:
            rec.extra["visual_screen_text"] = screen_text
        evidence = dict(rec.extra.get("evidence") or {})
        evidence["completeness"] = visual.get("completeness") or "partial_no_vision"
        rec.extra["evidence"] = evidence
        previously_unusable = rec.status in ("failed", "no_content")
        if visual.get("ok"):
            base_source = "" if previously_unusable else rec.text_source
            rec.text_source = f"{base_source}+vision" if base_source else "vision"
        elif previously_unusable:
            rec.text_source = "storyboard_pending"
        if previously_unusable:
            rec.status = "text"
            rec.extra.pop("error", None)
        rec.noise_reason = ""

    if rec.status == "failed" and not board:
        _persist_original_video_if_needed(rec, fr=fr, log=log)
        store.upsert(rec, segs)
        return rec

    # 3) 执行信息密度脱水与分体裁智能动作生成（附言/分镜/热评均已就位）。
    if do_dehydrate:
        rec = dehydrator.dehydrate_record(rec, log=log)
    else:
        rec = dehydrator._apply_heuristic(rec)

    # 2.8) 补充受控基础分类与精确来源面包屑（严格保护 codex-vocab）
    if rec.source != "codex-vocab":
        if not (rec.category or "").strip():
            tax_res = taxonomy.classify_record_taxonomy(
                rec.title,
                rec.summary,
                rec.transcript,
                rec.platform,
                rec.source,
                rules=s,
            )
            if tax_res.get("category"):
                rec.category = tax_res["category"]
            rec.extra["category_id"] = tax_res.get("category_id", "")
            rec.extra["subcategory"] = tax_res.get("subcategory", "")
            rec.extra["is_entertainment"] = bool(tax_res.get("is_entertainment"))
    rec.extra["source_breadcrumb"] = taxonomy.format_source_breadcrumb(
        rec.platform,
        rec.source,
        {"author": rec.author, "container_name": (rec.extra or {}).get("container_name", "")},
    )

    # 2.85) 入库前先让 AI 审片路由，再决定是否留原片及前端排版模式
    try:
        dehydrator.ai_inspect_and_route(rec)
    except Exception:
        pass

    # 2.9) 纯美学/无文案剪辑或显式标记视频永久留存原片（先持久化到 vault/assets，再清理 MEDIA_DIR 临时缓存）
    _persist_original_video_if_needed(rec, fr=fr, log=log)

    # 3) 转写/脱水成功后清理临时音视频缓存（绝不删永久留存的 vault/assets/<rid>/video.mp4）
    if rec.status in SKIP_STATUS:
        cleanup_record_media(rec, log=log)

    store.upsert(rec, segs)
    _post_dehydrate_hooks(store, rec)
    return rec


def _post_dehydrate_hooks(store: Store, rec: Record):
    s = config.load_settings()
    # 高密度内容自动推入工作台待处理区
    if s.get("auto_workbench", True) and rec.density_tier == "high" and rec.workbench_state == "none":
        rec.workbench_state = "inbox"
        store.set_workbench_state(rec.record_id, "inbox")

    # 如果脱水提炼出了步骤且该记录进了工作台，自动预填行动步骤
    note = (rec.extra or {}).get("note") or {}
    steps = note.get("steps") or []
    if rec.workbench_state in ("inbox", "active") and steps:
        for idx, st_txt in enumerate(steps[:8], 1):
            store.add_action_step(rec.record_id, title=st_txt, sort_order=idx)


def ingest_smart(raw_input: str, *, store: Store | None = None, do_dehydrate: bool | None = None,
                 force: bool = False, source: str = "manual", interactive: bool = False,
                 log=print) -> dict:
    """统一三轨智能收件入口（手机/网页/剪贴板共用同一投递口，各自保留原出处）：
    1) 闲鱼链接或预算条件 → 创建闲鱼监控项 + 挂牌快照 + 条件命中提醒
    2) 群通知/日程纯文本 → 区分开售/截止/活动/提醒 + 原文依据 → GTD 待办草稿
    3) 视频/图文/公众号/网页/本地文件 → 转写/字幕 + 脱水 + 周末照着做
    """
    import hashlib
    from . import notice, xianyu

    st = store or Store()
    raw = (raw_input or "").strip()
    if not raw:
        return {"track": "empty", "ok": [], "failed": []}

    # 轨道 1：闲鱼链接或购买预算条件
    if xianyu.is_xianyu_input(raw):
        parsed = xianyu.parse_xianyu_input(raw)
        snap = xianyu.fetch_xianyu_snapshot(parsed["source_url"]) if parsed["source_url"] else {}
        title = snap.get("title") or parsed["title"]
        obs_price = snap.get("price") if snap.get("price") is not None else parsed["current_price"]
        cond_txt = snap.get("condition_text") or parsed["condition_req"]
        final_url = snap.get("source_url") or parsed["source_url"]

        pid = hashlib.sha1((final_url or raw).encode("utf-8")).hexdigest()[:16]
        rec = Record(
            record_id=f"xianyu_{pid}",
            platform="xianyu",
            platform_id=pid,
            source_url=final_url,
            title=title,
            author="闲鱼挂牌监控",
            media_type="note",
            status="text",
            text_source="xianyu_watch",
            density_score=80,
            density_tier="high",
            content_type="tool_project",
            horizon_dim="depth",
            one_liner=(
                f"预算 ≤ ¥{parsed['target_price']:g}" if parsed["target_price"] else "闲鱼持续观察中"
            ) + (f" · 当前 ¥{obs_price:g}" if obs_price is not None else "") + (f" · {cond_txt}" if cond_txt else ""),
            category="闲鱼好物监控",
            tags=["闲鱼监控"],
            summary=snap.get("fetch_note") or raw,
            transcript=raw,
            source=source,
            extra={"xianyu": parsed, "snapshot": snap},
        )
        st.upsert(rec)
        watch = st.create_xianyu_watch(
            title=title,
            keyword=parsed["keyword"],
            source_url=final_url,
            target_price=parsed["target_price"],
            current_price=obs_price,
            condition_req=parsed["condition_req"],
            spec_notes=snap.get("fetch_note") or "",
            record_id=rec.record_id,
        )
        if obs_price is not None or final_url:
            watch = st.add_xianyu_snapshot(
                watch["id"],
                title=title,
                price=obs_price,
                condition_text=cond_txt,
                spec_text=raw[:200],
                source_url=final_url,
            )
        return {"track": "xianyu", "ok": [rec.to_dict(include_transcript=False)], "watch": watch, "failed": []}

    # 轨道 2：无 URL 的群通知 / DDL 日程纯文本
    srcs = adapters.extract_sources(raw)
    has_known_source = any(adapters.pick(s) is not None for s in srcs)
    if not has_known_source and notice.looks_like_notice(raw):
        parsed = notice.parse_notice(raw)
        pid = hashlib.sha1(raw.encode("utf-8")).hexdigest()[:16]
        rec = Record(
            record_id=f"notice_{pid}",
            platform="notice",
            platform_id=pid,
            source_url="",
            title=parsed["title"],
            author="群通知 / 日程提取",
            media_type="note",
            status="text",
            text_source="notice_text",
            density_score=85,
            density_tier="high",
            content_type="tutorial_method",
            horizon_dim="depth",
            one_liner=parsed["one_liner"],
            category="通知与截止日程",
            tags=["群通知", "DDL"],
            summary=f"原文依据：{parsed['primary_evidence']}",
            key_points=[
                f"[{d['kind_label']}] {d['date']}{' ' + d['time'] if d['time'] else ''} —— 依据：「{d['evidence_quote']}」"
                for d in parsed["typed_dates"]
            ],
            workbench_state="inbox",
            transcript=raw,
            source=source,
            extra={"notice": parsed},
        )
        st.upsert(rec)
        # 自动生成带原文依据与准确 deadline（绝不混用演出/活动时间）的 GTD 待办草稿！
        notes_lines = [f"原文依据：{parsed['primary_evidence']}"]
        for td in parsed["typed_dates"]:
            notes_lines.append(f"- [{td['kind_label']}] {td['date']} {td['time']}（{td['raw_expr']}）")
        if parsed["location"]:
            notes_lines.append(f"- 地点：{parsed['location']}")
        gtd_task = st.create_gtd_task(
            title=parsed["title"],
            notes="\n".join(notes_lines),
            status="inbox",
            record_id=rec.record_id,
            contexts=["@电脑"],
            tags=["群通知"],
            priority="high" if parsed["deadline_date"] else "medium",
            due_date=parsed["primary_due_date"],
            est_minutes=15,
        )
        return {"track": "notice", "ok": [rec.to_dict(include_transcript=False)], "notice": parsed, "gtd_task": gtd_task, "failed": []}

    # 轨道 3：常规多平台视频/图文/文章/本地文件
    res = ingest_batch(
        raw, store=st, do_dehydrate=do_dehydrate, force=force,
        source=source, interactive=interactive, log=log,
    )
    res["track"] = "media"
    return res


def ingest_batch(raw_input_or_list, *, store: Store | None = None, do_dehydrate: bool | None = None,
                 force: bool = False, source: str = "manual", interactive: bool = False,
                 log=print) -> dict:
    st = store or Store()
    user_intent = ""
    if isinstance(raw_input_or_list, str):
        sources, user_intent = extract_urls_and_intent(raw_input_or_list)
        if not sources:
            sources = adapters.extract_sources(raw_input_or_list)
    else:
        sources = []
        for item in raw_input_or_list:
            sources.extend(adapters.extract_sources(str(item)))

    ok, failed = [], []
    for s in sources:
        try:
            rec = ingest_one(
                s, store=st, do_dehydrate=do_dehydrate, force=force,
                source=source, interactive=interactive, log=log,
                user_intent=user_intent,
            )
            if rec.status == "failed":
                failed.append({"source": s, "record_id": rec.record_id, "error": rec.extra.get("error")})
            else:
                ok.append(rec.to_dict(include_transcript=False))
        except Exception as e:
            failed.append({"source": s, "error": f"{type(e).__name__}: {e}"})
    return {"ok": ok, "failed": failed, "total": len(sources)}


def backfill_dehydrate(store: Store | None = None, limit: int = 15, log=print) -> dict:
    """对存量尚未经过大模型精炼（density_tier='unrated'，自动跳过英语词汇子库）的记录按批补做脱水评分与体裁分类。"""
    st = store or Store()
    rows = st.list_records(tier="unrated", vocab_mode="exclude", limit=limit)
    done = 0
    errors = []
    for r in rows:
        full = st.get(r.record_id, with_segments=True)
        if not full or not full.transcript:
            continue
        full = dehydrator.dehydrate_record(full, log=log)
        if full.extra.get("dehydrate_error"):
            errors.append({"record_id": full.record_id, "error": full.extra["dehydrate_error"]})
            break  # 遇到欠费/Key错误立即停批，不浪费时间
        st.upsert(full)
        _post_dehydrate_hooks(st, full)
        done += 1
    remaining = st.con.execute(
        "SELECT COUNT(*) c FROM records WHERE density_tier='unrated' "
        "AND NOT (source='codex-vocab' OR category='语言与词汇积累')"
    ).fetchone()["c"]
    return {"processed": done, "remaining_unrated": remaining, "errors": errors}
