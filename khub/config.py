# -*- coding: utf-8 -*-
"""全局路径、运行环境与配置中心（通过环境变量可选继承旧版配置）。"""
import json
import os
import random
import re
import sys
import threading
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.environ.get("KHUB_DATA_DIR") or (ROOT_DIR / "data"))

DB_PATH = DATA_DIR / "khub.db"
SETTINGS_PATH = DATA_DIR / "settings.json"
MEDIA_DIR = DATA_DIR / "media"
INBOX_DIR = DATA_DIR / "inbox"
INBOX_DONE_DIR = INBOX_DIR / "done"
INBOX_FAILED_DIR = INBOX_DIR / "failed"
VAULT_DIR = DATA_DIR / "vault"
VAULT_ASSETS_DIR = VAULT_DIR / "assets"
DOCS_DIR = VAULT_DIR / "docs"
TOPICS_DIR = VAULT_DIR / "topics"
DELIVERABLES_DIR = VAULT_DIR / "deliverables"
BACKUPS_DIR = DATA_DIR / "backups"
BILI_BROWSER_DIR = DATA_DIR / "browser_bili"
SOCIAL_BROWSER_DIR = DATA_DIR / "browser_xhs"
X_BROWSER_DIR = DATA_DIR / "browser_x"
FB_BROWSER_DIR = DATA_DIR / "browser_fb"
ZHIHU_BROWSER_DIR = DATA_DIR / "browser_zhihu"
APP_WINDOW_DIR = DATA_DIR / "app_window"
LOG_PATH = DATA_DIR / "server.log"

# Legacy imports are opt-in; portable installs must never depend on a developer's paths.
DOUYIN_APP = Path(os.environ.get("MKB_DOUYIN_APP") or (ROOT_DIR / "legacy-douyin"))
LEGACY_MKB_WORKSPACE = Path(
    os.environ.get("MKB_LEGACY_WORKSPACE") or (ROOT_DIR / "legacy-mkb")
)
LEGACY_MKB_DB = LEGACY_MKB_WORKSPACE / "kb" / "kb.db"
LEGACY_MKB_SETTINGS = LEGACY_MKB_WORKSPACE / "kb" / "settings.json"
LEGACY_DY_SETTINGS = DOUYIN_APP / "data" / "settings.json"

RUNTIME_PYTHON = Path(os.environ.get("ZHISHU_PYTHON") or sys.executable)
if not RUNTIME_PYTHON.is_file():
    RUNTIME_PYTHON = Path(sys.executable)

DEFAULT_SETTINGS = {
    "port": 18790,
    "onboarding_done": False,            # 首次启动显示新人扫码登录引导页
    "lan_access": False,                 # 商业桌面默认仅回环监听
    "poll_minutes": 30,                  # 后台自动拉取收藏夹间隔（0=仅手动）
    "whisper_model": "medium",           # faster-whisper 本地模型尺寸
    "max_minutes": 35,                   # 单条音视频最大转写分钟数
    "use_subtitles": True,               # 平台原生字幕优先
    "auto_dehydrate": True,              # 入库即执行 AI 脱水与体裁识别（彻底修复旧版 notes=False 断层）
    "auto_workbench": True,              # 高密度内容（≥70分）自动进入落地工作台
    "breadth_mode": True,                # 开启跨界视野保留（高密跨领域内容不因偏离主业被误杀）
    "auto_clean_media": True,            # 转写/OCR 完成后立即清理原视频音频缓存，防止磁盘膨胀
    "keep_media_days": 0,                # 0=转写成功即删原片；>0 保留最近 N 天
    "focus_topics": "AI 与大模型应用 / 研究方法论 / 效率工具与开源项目 / 科技商业逻辑 / 金融理财 / 健身健康",
    "llm_provider": "openai_compat",
    "llm_base_url": "",
    "llm_model": "",
    "llm_api_key": "",
    "bilibili_cookie": "",
    "xiaohongshu_cookie": "",
    "zhihu_cookie": "",
    "youtube_cookiefile": "",
    "telemetry_enabled": False,
    "telemetry_endpoint": "",
    "adapter_update_url": "https://github.com/zerunxiong/zhishu-workbench/releases/download/adapters-latest/adapters-manifest.json",
    "channels": {
        "douyin_collection": True,
        "douyin_like": False,
        "douyin_dm": True,
        "douyin_dm_title": "无意",
        "douyin_limit": 20,
        "bilibili_toview": True,
        "bilibili_favorites": True,
        "bilibili_limit": 40,
        "rss_enabled": True,
        "rss_feeds": ["http://127.0.0.1:4000/feeds/all.rss"],
        "rss_limit": 20,
        "youtube_watchlater": False,
        "folder_watch": True,
    },
    # V2.1 用户自主决定权：采集范围、隐私能力与每日预算均由用户控制。
    "collection_policy": {
        "mode": "latest_n",
        "recent_days": 30,
        "daily_index_limit": 100,
        "daily_deep_limit": 20,
    },
    "multimodal": {
        "vision_upload_enabled": False,
        "vision_model": "",
        "storyboard_max_frames": 6,
    },
    "comments_policy": {
        "enabled": True,
        "max_threads": 5,
        "max_replies_per_thread": 3,
        "min_quality_score": 40,
    },
    "cruise_policy": {
        "enabled": False,
        "daily_minutes": 15,
        "daily_max_items": 10,
        "whitelist_sources": ["douyin_following", "bilibili_following"],
        "read_only": True,
    },
}

_cfg_lock = threading.Lock()


def ensure_dirs():
    for d in (
        DATA_DIR, MEDIA_DIR, INBOX_DIR, INBOX_DONE_DIR, INBOX_FAILED_DIR,
        VAULT_DIR, VAULT_ASSETS_DIR, DOCS_DIR, TOPICS_DIR, DELIVERABLES_DIR, BACKUPS_DIR,
        BILI_BROWSER_DIR, SOCIAL_BROWSER_DIR, X_BROWSER_DIR, FB_BROWSER_DIR, ZHIHU_BROWSER_DIR, APP_WINDOW_DIR,
    ):
        d.mkdir(parents=True, exist_ok=True)


def _bootstrap_from_legacy(s: dict) -> dict:
    """从 MKB_DOUYIN_APP / MKB_LEGACY_WORKSPACE 指定的旧版目录继承配置。"""
    changed = False
    if LEGACY_DY_SETTINGS.is_file():
        try:
            dy = json.loads(LEGACY_DY_SETTINGS.read_text(encoding="utf-8"))
            if not s.get("llm_api_key") and dy.get("api_key"):
                s["llm_api_key"] = dy.get("api_key", "")
                s["llm_base_url"] = dy.get("base_url", "")
                s["llm_model"] = dy.get("model", "")
                s["llm_provider"] = "anthropic" if dy.get("provider") == "anthropic" else "openai_compat"
                changed = True
            if dy.get("focus_topic") and s.get("focus_topics") == DEFAULT_SETTINGS["focus_topics"]:
                s["focus_topics"] = dy["focus_topic"]
                changed = True
        except Exception:
            pass
    if LEGACY_MKB_SETTINGS.is_file():
        try:
            mk = json.loads(LEGACY_MKB_SETTINGS.read_text(encoding="utf-8"))
            if not s.get("bilibili_cookie") and mk.get("bilibili_cookie"):
                s["bilibili_cookie"] = mk["bilibili_cookie"]
                changed = True
            if not s.get("youtube_cookiefile") and mk.get("youtube_cookiefile"):
                s["youtube_cookiefile"] = mk["youtube_cookiefile"]
                changed = True
            ib = mk.get("inbox") or {}
            if ib.get("rss_feeds"):
                s["channels"]["rss_feeds"] = ib["rss_feeds"]
                changed = True
            if ib.get("douyin_dm_title"):
                s["channels"]["douyin_dm_title"] = ib["douyin_dm_title"]
                changed = True
        except Exception:
            pass
    if changed:
        SETTINGS_PATH.write_text(json.dumps(s, ensure_ascii=False, indent=2), encoding="utf-8")
    return s


def load_settings() -> dict:
    from .settings_schema import merge_with_legacy_settings

    ensure_dirs()
    with _cfg_lock:
        s = json.loads(json.dumps(DEFAULT_SETTINGS))
        first_time = not SETTINGS_PATH.is_file()
        if not first_time:
            try:
                saved = json.loads(SETTINGS_PATH.read_text(encoding="utf-8"))
                ch = {**DEFAULT_SETTINGS["channels"], **(saved.get("channels") or {})}
                s.update(saved)
                s["channels"] = ch
            except Exception:
                pass
        if first_time or not s.get("llm_api_key"):
            s = _bootstrap_from_legacy(s)
        if first_time and not SETTINGS_PATH.is_file():
            SETTINGS_PATH.write_text(json.dumps(s, ensure_ascii=False, indent=2), encoding="utf-8")
        return merge_with_legacy_settings(s)


def save_settings(patch: dict) -> dict:
    from .settings_schema import _merge

    ensure_dirs()
    s = load_settings()
    with _cfg_lock:
        s = _merge(s, patch or {})
        if not isinstance(s.get("cruise_policy"), dict):
            s["cruise_policy"] = json.loads(json.dumps(DEFAULT_SETTINGS["cruise_policy"]))
        s["cruise_policy"]["read_only"] = True
        SETTINGS_PATH.write_text(json.dumps(s, ensure_ascii=False, indent=2), encoding="utf-8")
    return s


def llm_runtime_cfg(settings: dict | None = None) -> dict:
    s = settings or load_settings()
    return {
        "kind": "anthropic" if s.get("llm_provider") == "anthropic" else "openai",
        "base_url": (s.get("llm_base_url") or "").strip(),
        "model": (s.get("llm_model") or "").strip(),
        "api_key": (s.get("llm_api_key") or "").strip(),
    }


def pick_bilibili_cookie() -> str:
    raw = (load_settings().get("bilibili_cookie") or "").strip()
    if not raw:
        return ""
    cands = []
    for chunk in raw.splitlines():
        chunk = chunk.strip()
        if not chunk:
            continue
        if chunk.count("SESSDATA=") > 1 and "|" in chunk:
            pieces = [p.strip() for p in chunk.split("|") if p.strip()]
            if all("SESSDATA=" in p for p in pieces):
                cands.extend(pieces)
                continue
        pieces = [p.strip() for p in chunk.split(",") if p.strip()]
        if len(pieces) > 1 and all(re.fullmatch(r"SESSDATA=[^,;\s]+", p) for p in pieces):
            cands.extend(pieces)
        else:
            cands.append(chunk)
    pool = [c for c in cands if "SESSDATA" in c] or cands
    return random.choice(pool) if pool else raw
