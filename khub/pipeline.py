# -*- coding: utf-8 -*-
"""核心处理流水线：
输入源 → 适配器抓取 → 字幕/ASR/OCR 转文字 → 信息密度脱水与体裁定制 → 高密自动进工作台 → 自动清理视频缓存。
"""
import re
import shutil
import time
from pathlib import Path

from . import adapters, asr, config, dehydrator
from .schema import Record, Segment
from .store import Store

DONE_STATUS = ("text", "transcribed")
SKIP_STATUS = DONE_STATUS + ("no_content",)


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


def would_skip(src: str, *, store: Store | None = None, force: bool = False) -> bool:
    if force:
        return False
    rid = static_record_id(src)
    if not rid:
        return False
    st = store or Store()
    old = st.get(rid, with_segments=False)
    return bool(old and old.status in SKIP_STATUS)


def cleanup_record_media(rec: Record, *, log=print):
    """转写或 OCR 成功后自动清理临时下载的大体积音视频，保护用户磁盘（绝不删用户本地原文件）。"""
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
            if p.is_file() and config.MEDIA_DIR in p.resolve().parents:
                p.unlink()
                rec.media_path = ""
        except Exception as e:
            log(f"[khub] 临时视频清理跳过：{e}")


def purge_media_cache(keep_days: int = 0) -> dict:
    """管家中心一键清理临时音视频缓存目录。"""
    if not config.MEDIA_DIR.exists():
        return {"deleted_files": 0, "freed_mb": 0.0}
    cutoff = time.time() - (keep_days * 86400)
    deleted = 0
    freed = 0
    for f in list(config.MEDIA_DIR.rglob("*")):
        if f.is_file():
            try:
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
               log=print) -> Record:
    st = store or Store()
    ad = adapters.pick(src)
    if ad is None:
        raise ValueError(f"暂无法识别该输入内容：{str(src)[:100]}")

    rid = static_record_id(src)
    if rid and not force:
        old = st.get(rid, with_segments=True)
        if old is not None and old.status in SKIP_STATUS:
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
        fr, store=st, do_dehydrate=do_dehydrate, force=force, source=source, log=log
    )


def process_fetch_result(fr, *, store: Store, do_dehydrate: bool | None = None,
                         force: bool = False, source: str = "sync", log=print) -> Record:
    s = config.load_settings()
    if do_dehydrate is None:
        do_dehydrate = bool(s.get("auto_dehydrate", True))

    record_id = f"{fr.platform}_{fr.platform_id}"
    old = store.get(record_id, with_segments=True)
    if old is not None and old.status in SKIP_STATUS and not force:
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
                store.upsert(rec, segs)
                return rec
    else:
        rec.status = "failed"
        rec.extra["error"] = "未能提取到可识别的音轨、字幕或图文内容"
        store.upsert(rec, segs)
        return rec

    rec.text_source = text_source or rec.status

    # 2) 执行信息密度脱水与分体裁智能动作生成
    if do_dehydrate:
        rec = dehydrator.dehydrate_record(rec, log=log)
    else:
        rec = dehydrator._apply_heuristic(rec)

    # 3) 转写/脱水成功后清理临时音视频缓存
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


def ingest_batch(raw_input_or_list, *, store: Store | None = None, do_dehydrate: bool | None = None,
                 force: bool = False, source: str = "manual", interactive: bool = False,
                 log=print) -> dict:
    st = store or Store()
    if isinstance(raw_input_or_list, str):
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
