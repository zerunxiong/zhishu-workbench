# -*- coding: utf-8 -*-
"""V2.2 跨平台算法透明化与反向飞轮审计引擎（严格只读，零自动互动）。

核心原则：
1. 仅做本地观测记录与统计审计，绝不模拟点赞、评论、关注、收藏或发私信。
2. 对比「各平台实际推送/曝光给我的主题分布（algo_observations + 近期收藏/剔除）」
   与「我的真实目标画像（user_profile.algo_steering_profile）」。
3. 输出可解释的平台健康度（干货率 vs 噪音率）、信息茧房/低质泛滥告警、0–100 偏差度
   以及必须由用户确认执行的跨平台公开偏好调整建议，并持久化摘要至 meta['v22_algo_profile']。
"""
from __future__ import annotations

import json
import sqlite3
import time
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from typing import Any

from .schema import now_iso
from .store import _lock

ALGO_PROFILE_META_KEY = "v22_algo_profile"
AUDIT_SCHEMA_V = 1
VALID_ACTIONS = frozenset({"exposed", "skipped", "ingested", "blocked"})
_VOCAB_CATEGORY = "语言与词汇积累"
_NOISE_CATEGORIES = frozenset({"无干货/纯画面", "娱乐与休闲预览", "低质噪音"})

_PLATFORM_LABELS = {
    "bilibili": "B站",
    "douyin": "抖音",
    "wechat": "微信公众号",
    "zhihu": "知乎",
    "xiaohongshu": "小红书",
    "youtube": "YouTube",
    "x": "X (Twitter)",
    "twitter": "X (Twitter)",
    "facebook": "Facebook",
    "web": "网页文章",
    "local": "本地文档",
    "rss": "RSS 订阅",
    "unknown": "其他来源",
}

_ALGO_OBSERVATIONS_DDL = """
CREATE TABLE IF NOT EXISTS algo_observations (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  platform TEXT,
  topic TEXT,
  author TEXT,
  title TEXT,
  action TEXT,
  density_score INTEGER,
  reason TEXT,
  observed_at REAL
);
CREATE INDEX IF NOT EXISTS idx_algo_obs_time ON algo_observations(observed_at DESC);
CREATE INDEX IF NOT EXISTS idx_algo_obs_plat_act ON algo_observations(platform, action, observed_at DESC);
CREATE TABLE IF NOT EXISTS meta (
  k TEXT PRIMARY KEY,
  v TEXT
);
"""


def _get_con(store: Any) -> sqlite3.Connection:
    con = getattr(store, "con", store)
    if not isinstance(con, sqlite3.Connection):
        raise TypeError("store must be a khub.store.Store or sqlite3.Connection")
    return con


def _platform_label(platform: str) -> str:
    p = (platform or "unknown").strip().lower() or "unknown"
    return _PLATFORM_LABELS.get(p, p)


def _norm_platform(platform: str | None) -> str:
    return (str(platform or "").strip().lower()) or "unknown"


def _norm_text(value: Any) -> str:
    return str(value or "").strip()


def _safe_json_loads(raw: Any, default: Any) -> Any:
    if raw is None or raw == "":
        return default
    if isinstance(raw, type(default)):
        return raw
    try:
        parsed = json.loads(raw)
        return parsed if isinstance(parsed, type(default)) else default
    except Exception:
        return default


def _parse_dt(raw: str | None) -> datetime | None:
    s = (raw or "").strip()
    if not s:
        return None
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(s)
        if dt.tzinfo is not None:
            dt = dt.astimezone().replace(tzinfo=None)
        return dt
    except Exception:
        pass
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d"):
        try:
            return datetime.strptime(s[:19], fmt)
        except Exception:
            continue
    return None


def _table_exists(con: sqlite3.Connection, name: str) -> bool:
    row = con.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
    ).fetchone()
    return row is not None


def ensure_algo_tables(store: Any) -> None:
    """在 store.con 上幂等建表 algo_observations（及索引）。"""
    con = _get_con(store)
    with _lock:
        con.executescript(_ALGO_OBSERVATIONS_DDL)
        con.commit()


def record_observation(
    store: Any,
    *,
    platform: str,
    topic: str = "",
    author: str = "",
    title: str = "",
    action: str = "exposed",
    density_score: int = 0,
    reason: str = "",
    observed_at: float | None = None,
) -> int:
    """写入一条跨平台只读曝光/筛选观测记录，返回自增行 ID。

    仅接受只读观测动作：exposed | skipped | ingested | blocked。
    """
    act = (action or "exposed").strip().lower()
    if act not in VALID_ACTIONS:
        raise ValueError(
            f"Unsupported observation action {action!r}; allowed read-only actions: {sorted(VALID_ACTIONS)}"
        )
    plat = _norm_platform(platform)
    score = max(0, min(100, int(density_score or 0)))
    ts = float(observed_at) if observed_at is not None else time.time()

    ensure_algo_tables(store)
    con = _get_con(store)
    with _lock:
        cur = con.execute(
            "INSERT INTO algo_observations"
            "(platform, topic, author, title, action, density_score, reason, observed_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                plat,
                _norm_text(topic)[:120],
                _norm_text(author)[:120],
                _norm_text(title)[:300],
                act,
                score,
                _norm_text(reason)[:300],
                ts,
            ),
        )
        con.commit()
        return int(cur.lastrowid)


def list_observations(
    store: Any,
    *,
    platform: str = "",
    action: str = "",
    days: int = 30,
    limit: int = 200,
) -> list[dict]:
    """按平台/动作/时间窗口查询本地曝光观测记录。"""
    ensure_algo_tables(store)
    con = _get_con(store)
    cutoff = time.time() - max(1, int(days)) * 86400
    where = ["observed_at >= ?"]
    params: list[Any] = [cutoff]
    if platform and platform.strip():
        where.append("platform = ?")
        params.append(_norm_platform(platform))
    if action and action.strip():
        where.append("action = ?")
        params.append(action.strip().lower())
    params.append(max(1, int(limit)))
    sql = (
        "SELECT id, platform, topic, author, title, action, density_score, reason, observed_at "
        f"FROM algo_observations WHERE {' AND '.join(where)} "
        "ORDER BY observed_at DESC, id DESC LIMIT ?"
    )
    with _lock:
        rows = con.execute(sql, params).fetchall()
    return [
        {
            "id": int(r["id"] if hasattr(r, "keys") else r[0]),
            "platform": str(r["platform"] if hasattr(r, "keys") else r[1]),
            "topic": str(r["topic"] if hasattr(r, "keys") else r[2]),
            "author": str(r["author"] if hasattr(r, "keys") else r[3]),
            "title": str(r["title"] if hasattr(r, "keys") else r[4]),
            "action": str(r["action"] if hasattr(r, "keys") else r[5]),
            "density_score": int((r["density_score"] if hasattr(r, "keys") else r[6]) or 0),
            "reason": str(r["reason"] if hasattr(r, "keys") else r[7]),
            "observed_at": float((r["observed_at"] if hasattr(r, "keys") else r[8]) or 0.0),
        }
        for r in rows
    ]


def load_algo_profile(store: Any) -> dict:
    """读取 store.meta 中持久化的最新 v22_algo_profile 审计摘要。"""
    con = _get_con(store)
    if not _table_exists(con, "meta"):
        return {}
    with _lock:
        row = con.execute(
            "SELECT v FROM meta WHERE k=?", (ALGO_PROFILE_META_KEY,)
        ).fetchone()
    if not row:
        return {}
    raw = row["v"] if hasattr(row, "keys") else row[0]
    return _safe_json_loads(raw, {})


def _normalize_steering_profile(user_profile: dict | None) -> dict:
    """兼容完整 user_profile、精简 algo_steering_profile 或自定义字典结构。"""
    raw = user_profile if isinstance(user_profile, dict) else {}
    steering = (
        raw.get("algo_steering_profile")
        if isinstance(raw.get("algo_steering_profile"), dict)
        else raw
    )

    boost_topics: list[dict] = []
    for item in steering.get("boost_topics") or []:
        if isinstance(item, str) and item.strip():
            boost_topics.append({
                "topic": item.strip(),
                "weight": 0.7,
                "keywords": [item.strip()],
            })
        elif isinstance(item, dict):
            name = _norm_text(item.get("topic") or item.get("name") or item.get("category"))
            if not name:
                continue
            weight = float(item.get("weight") or 0.7)
            kws = [str(k).strip() for k in (item.get("keywords") or []) if str(k).strip()]
            if name not in kws:
                kws = [name] + kws
            boost_topics.append({
                "topic": name,
                "weight": max(0.05, min(1.0, weight)),
                "keywords": kws[:8],
            })

    boost_authors: list[dict] = []
    for item in steering.get("boost_authors") or []:
        if isinstance(item, str) and item.strip():
            boost_authors.append({
                "author": item.strip(),
                "platform": "",
                "category": "",
                "weight": 0.7,
            })
        elif isinstance(item, dict):
            author = _norm_text(item.get("author") or item.get("name"))
            if not author:
                continue
            boost_authors.append({
                "author": author,
                "platform": _norm_text(item.get("platform")).lower(),
                "category": _norm_text(item.get("category")),
                "weight": max(0.1, min(1.0, float(item.get("weight") or 0.7))),
            })

    raw_sup = steering.get("suppress_signals")
    if isinstance(raw_sup, list):
        raw_sup = {"keywords": [str(x).strip() for x in raw_sup if str(x).strip()]}
    elif not isinstance(raw_sup, dict):
        raw_sup = {}

    sup_authors: list[dict] = []
    for item in raw_sup.get("authors") or []:
        if isinstance(item, str) and item.strip():
            sup_authors.append({"author": item.strip(), "platform": ""})
        elif isinstance(item, dict):
            author = _norm_text(item.get("author") or item.get("name"))
            if author:
                sup_authors.append({
                    "author": author,
                    "platform": _norm_text(item.get("platform")).lower(),
                })

    suppress_signals = {
        "platforms": [_norm_platform(p) for p in (raw_sup.get("platforms") or []) if str(p).strip()],
        "channels": [_norm_text(c) for c in (raw_sup.get("channels") or []) if str(c).strip()],
        "authors": sup_authors,
        "keywords": [_norm_text(k) for k in (raw_sup.get("keywords") or []) if str(k).strip()],
        "patterns": [_norm_text(p) for p in (raw_sup.get("patterns") or []) if str(p).strip()],
        "categories": [_norm_text(c) for c in (raw_sup.get("categories") or []) if str(c).strip()],
    }

    return {
        "boost_topics": boost_topics,
        "boost_authors": boost_authors,
        "suppress_signals": suppress_signals,
    }


def _term_hits_text(term: str, text_low: str, topic_low: str) -> bool:
    t = term.strip().casefold()
    if not t:
        return False
    if t in text_low:
        return True
    if topic_low and len(topic_low) >= 2 and topic_low in t:
        return True
    return False


def _grade_platform(quality_rate: float, noise_rate: float, avg_density: float) -> str:
    if quality_rate >= 0.65 and noise_rate <= 0.15 and avg_density >= 70:
        return "S"
    if quality_rate >= 0.50 and noise_rate <= 0.30 and avg_density >= 58:
        return "A"
    if quality_rate >= 0.30 and noise_rate <= 0.45:
        return "B"
    if noise_rate <= 0.65:
        return "C"
    return "D"


def _load_audit_samples(store: Any, days: int) -> tuple[list[dict], dict]:
    """合并 algo_observations、近期收藏 records 与近期剔除 ignored_records。"""
    con = _get_con(store)
    window_days = max(1, int(days))
    cutoff_ts = time.time() - window_days * 86400
    cutoff_dt = datetime.now() - timedelta(days=window_days)

    samples: list[dict] = []
    seen_ingested: set[tuple[str, str]] = set()
    seen_blocked: set[tuple[str, str]] = set()
    counts = {"observations": 0, "records": 0, "ignored": 0}

    # 1) 显式曝光观测记录
    with _lock:
        obs_rows = con.execute(
            "SELECT id, platform, topic, author, title, action, density_score, reason, observed_at "
            "FROM algo_observations WHERE observed_at >= ? ORDER BY observed_at DESC",
            (cutoff_ts,),
        ).fetchall()
    for r in obs_rows:
        plat = _norm_platform(r["platform"] if hasattr(r, "keys") else r[1])
        topic = _norm_text(r["topic"] if hasattr(r, "keys") else r[2]) or "未标注主题"
        author = _norm_text(r["author"] if hasattr(r, "keys") else r[3])
        title = _norm_text(r["title"] if hasattr(r, "keys") else r[4])
        action = _norm_text(r["action"] if hasattr(r, "keys") else r[5]).lower() or "exposed"
        score = int((r["density_score"] if hasattr(r, "keys") else r[6]) or 0)
        reason = _norm_text(r["reason"] if hasattr(r, "keys") else r[7])
        obs_at = float((r["observed_at"] if hasattr(r, "keys") else r[8]) or 0.0)
        samples.append({
            "source_kind": "observation",
            "platform": plat,
            "topic": topic,
            "author": author,
            "title": title,
            "action": action,
            "density_score": score,
            "density_tier": "",
            "reason": reason,
            "tags": [],
            "observed_at": obs_at,
        })
        counts["observations"] += 1
        key = (plat, title.casefold())
        if title:
            if action == "ingested":
                seen_ingested.add(key)
            elif action == "blocked":
                seen_blocked.add(key)

    # 2) 近期馆藏记录（自动隔离词汇库与示范卡，避免重复计数）
    if _table_exists(con, "records"):
        with _lock:
            rec_rows = con.execute(
                "SELECT platform, category, author, title, density_score, density_tier, "
                "noise_reason, tags_json, source, extra_json, created_at, updated_at FROM records"
            ).fetchall()
        for r in rec_rows:
            d = dict(r)
            raw_cat = _norm_text(d.get("category"))
            src = _norm_text(d.get("source"))
            if src == "codex-vocab" or raw_cat == _VOCAB_CATEGORY:
                continue
            extra = _safe_json_loads(d.get("extra_json"), {})
            if extra.get("is_demo"):
                continue
            dt = _parse_dt(d.get("created_at")) or _parse_dt(d.get("updated_at"))
            if dt is not None and dt < cutoff_dt:
                continue
            plat = _norm_platform(d.get("platform"))
            title = _norm_text(d.get("title"))
            if title and (plat, title.casefold()) in seen_ingested:
                continue
            tags = [str(t).strip() for t in _safe_json_loads(d.get("tags_json"), []) if str(t).strip()]
            topic = raw_cat or (tags[0] if tags else "未分类")
            samples.append({
                "source_kind": "record",
                "platform": plat,
                "topic": topic,
                "author": _norm_text(d.get("author")),
                "title": title,
                "action": "ingested",
                "density_score": int(d.get("density_score") or 0),
                "density_tier": _norm_text(d.get("density_tier")).lower(),
                "reason": _norm_text(d.get("noise_reason")),
                "tags": tags,
                "observed_at": dt.timestamp() if dt else time.time(),
            })
            counts["records"] += 1

    # 3) 近期手动剔除/拉黑记录
    if _table_exists(con, "ignored_records"):
        with _lock:
            ig_rows = con.execute("SELECT * FROM ignored_records").fetchall()
        for r in ig_rows:
            d = dict(r)
            blocked_at = d.get("blocked_at")
            if isinstance(blocked_at, (int, float)) and blocked_at > 0 and blocked_at < cutoff_ts:
                continue
            plat = _norm_platform(d.get("platform"))
            title = _norm_text(d.get("title"))
            if title and (plat, title.casefold()) in seen_blocked:
                continue
            reason = _norm_text(d.get("reason"))
            topic = _norm_text(d.get("category")) or (reason[:24] if reason else "已剔除低质内容")
            samples.append({
                "source_kind": "ignored",
                "platform": plat,
                "topic": topic,
                "author": _norm_text(d.get("author")),
                "title": title,
                "action": "blocked",
                "density_score": 0,
                "density_tier": "low",
                "reason": reason or "user_dismissed",
                "tags": [],
                "observed_at": float(blocked_at) if isinstance(blocked_at, (int, float)) and blocked_at > 0 else time.time(),
            })
            counts["ignored"] += 1

    return samples, counts


def _classify_sample(sample: dict, steering: dict) -> dict:
    """判定单条观测样本与目标画像的对齐关系（正向/噪音/干货）。"""
    topic = sample["topic"]
    topic_low = topic.casefold()
    author_low = sample["author"].casefold()
    plat = sample["platform"]
    action = sample["action"]
    score = int(sample["density_score"] or 0)
    tier = sample.get("density_tier") or ""
    blob = " ".join([
        topic,
        sample["title"],
        sample["reason"],
        " ".join(sample.get("tags") or []),
    ]).casefold()

    matched_boost_topic = ""
    for bt in steering["boost_topics"]:
        if _term_hits_text(bt["topic"], blob, topic_low) or any(
            _term_hits_text(kw, blob, topic_low) for kw in bt.get("keywords") or []
        ):
            matched_boost_topic = bt["topic"]
            break

    matched_boost_author = False
    if author_low:
        for ba in steering["boost_authors"]:
            ba_name = ba["author"].casefold()
            ba_plat = ba.get("platform") or ""
            if ba_name == author_low and (not ba_plat or ba_plat == plat):
                matched_boost_author = True
                break

    sup = steering["suppress_signals"]
    matched_suppress_terms: list[str] = []
    for term in sup["keywords"] + sup["patterns"] + sup["categories"]:
        if _term_hits_text(term, blob, topic_low):
            matched_suppress_terms.append(term)
    matched_suppress_author = False
    if author_low:
        for sa in sup["authors"]:
            sa_name = sa["author"].casefold()
            sa_plat = sa.get("platform") or ""
            if sa_name == author_low and (not sa_plat or sa_plat == plat):
                matched_suppress_author = True
                break

    is_boost = bool(matched_boost_topic or matched_boost_author)
    is_suppress = bool(
        matched_suppress_terms
        or matched_suppress_author
        or topic in _NOISE_CATEGORIES
    )

    # 干货判定：非拉黑且高密度（>=70）或已入库且密度>=60（或人工入库命中目标且非噪音）
    is_quality = False
    if action != "blocked" and not is_suppress:
        if score >= 70 or tier == "high":
            is_quality = True
        elif action == "ingested" and (score >= 60 or (score == 0 and is_boost)):
            is_quality = True

    # 噪音判定：拉黑、命中屏蔽信号、低密度(<35)、或未命中目标而被跳过且非高密
    is_noise = False
    if action == "blocked" or is_suppress or tier == "low":
        is_noise = True
    elif action == "skipped" and (score < 45 or not is_boost):
        is_noise = True
    elif action == "exposed" and score < 35 and not is_boost:
        is_noise = True
    elif action == "ingested" and 0 < score < 35:
        is_noise = True

    if is_noise:
        is_quality = False

    return {
        "is_boost": is_boost,
        "matched_boost_topic": matched_boost_topic,
        "matched_boost_author": matched_boost_author,
        "is_suppress": is_suppress,
        "matched_suppress_terms": matched_suppress_terms,
        "is_quality": is_quality,
        "is_noise": is_noise,
    }


def audit_algorithm_drift(
    store: Any,
    *,
    user_profile: dict | None = None,
    days: int = 30,
) -> dict:
    """审计各平台实际推送分布 vs 用户真实目标画像，生成可解释反向引导建议。

    严格只读：绝不触发任何平台互动写入。最新审计摘要持久化至 meta['v22_algo_profile']。
    """
    ensure_algo_tables(store)
    window_days = max(1, int(days))

    if user_profile is None:
        try:
            from . import user_profile as up_mod

            if hasattr(store, "con") and _table_exists(store.con, "records"):
                user_profile = up_mod.build_user_profile(store, recent_days=window_days)
            else:
                user_profile = {}
        except Exception:
            user_profile = {}

    steering = _normalize_steering_profile(user_profile)
    samples, source_counts = _load_audit_samples(store, window_days)

    total = len(samples)
    by_plat: dict[str, list[tuple[dict, dict]]] = defaultdict(list)
    actual_topic_counts: Counter = Counter()
    actual_topic_scores: dict[str, list[int]] = defaultdict(list)
    actual_topic_flags: dict[str, dict[str, int]] = defaultdict(lambda: {"boost": 0, "suppress": 0, "noise": 0})
    plat_noise_topics: dict[str, Counter] = defaultdict(Counter)
    plat_suppress_terms: dict[str, Counter] = defaultdict(Counter)
    plat_suppress_authors: dict[str, Counter] = defaultdict(Counter)

    total_boost = 0
    total_suppress = 0
    total_quality = 0
    total_noise = 0
    matched_boost_topic_counts: Counter = Counter()

    for sample in samples:
        cls = _classify_sample(sample, steering)
        plat = sample["platform"]
        topic = sample["topic"]
        by_plat[plat].append((sample, cls))
        actual_topic_counts[topic] += 1
        actual_topic_scores[topic].append(int(sample["density_score"] or 0))
        if cls["is_boost"]:
            total_boost += 1
            actual_topic_flags[topic]["boost"] += 1
            if cls["matched_boost_topic"]:
                matched_boost_topic_counts[cls["matched_boost_topic"]] += 1
        if cls["is_suppress"]:
            total_suppress += 1
            actual_topic_flags[topic]["suppress"] += 1
            for term in cls["matched_suppress_terms"]:
                plat_suppress_terms[plat][term] += 1
            if sample["author"]:
                plat_suppress_authors[plat][sample["author"]] += 1
        if cls["is_quality"]:
            total_quality += 1
        if cls["is_noise"]:
            total_noise += 1
            actual_topic_flags[topic]["noise"] += 1
            if topic not in ("未标注主题", "未分类"):
                plat_noise_topics[plat][topic] += 1

    # 1) 各平台健康度：干货率 vs 噪音率
    platform_health: dict[str, dict] = {}
    for plat, items in sorted(by_plat.items(), key=lambda kv: (-len(kv[1]), kv[0])):
        cnt = len(items)
        q_cnt = sum(1 for _, c in items if c["is_quality"])
        n_cnt = sum(1 for _, c in items if c["is_noise"])
        b_cnt = sum(1 for _, c in items if c["is_boost"])
        sup_cnt = sum(1 for _, c in items if c["is_suppress"])
        act_counts = Counter(s["action"] for s, _ in items)
        avg_d = round(sum(int(s["density_score"] or 0) for s, _ in items) / cnt, 1) if cnt else 0.0
        q_rate = round(q_cnt / cnt, 4) if cnt else 0.0
        n_rate = round(n_cnt / cnt, 4) if cnt else 0.0
        align_rate = round(b_cnt / cnt, 4) if cnt else 0.0
        grade = _grade_platform(q_rate, n_rate, avg_d)

        p_topics = Counter(s["topic"] for s, _ in items)
        top_topics = [
            {"topic": t, "count": int(tc), "share": round(tc / cnt, 4)}
            for t, tc in p_topics.most_common(5)
        ]

        if grade in ("S", "A"):
            verdict = f"信噪比优秀（干货率 {round(q_rate * 100)}% vs 噪音率 {round(n_rate * 100)}%），适合作为主力巡航源"
        elif grade == "B":
            verdict = f"表现中性（干货率 {round(q_rate * 100)}% vs 噪音率 {round(n_rate * 100)}%），建议结合白名单定向收看"
        else:
            verdict = f"噪音偏高（干货率 {round(q_rate * 100)}% vs 噪音率 {round(n_rate * 100)}%），建议减少推荐流暴露并反向校准"

        platform_health[plat] = {
            "platform": plat,
            "platform_label": _platform_label(plat),
            "total_samples": cnt,
            "exposed_count": int(act_counts.get("exposed", 0)),
            "skipped_count": int(act_counts.get("skipped", 0)),
            "ingested_count": int(act_counts.get("ingested", 0)),
            "blocked_count": int(act_counts.get("blocked", 0)),
            "quality_count": q_cnt,
            "noise_count": n_cnt,
            "suppressed_hit_count": sup_cnt,
            "quality_rate": q_rate,
            "noise_rate": n_rate,
            "target_alignment_rate": align_rate,
            "avg_density": avg_d,
            "grade": grade,
            "top_topics": top_topics,
            "verdict": verdict,
        }

    # 2) 实际主题分布 vs 目标主题画像对比
    actual_distribution = []
    for topic, cnt in actual_topic_counts.most_common(12):
        scores = actual_topic_scores[topic]
        flags = actual_topic_flags[topic]
        actual_distribution.append({
            "topic": topic,
            "count": int(cnt),
            "share": round(cnt / total, 4) if total else 0.0,
            "avg_density": round(sum(scores) / len(scores), 1) if scores else 0.0,
            "is_boost": flags["boost"] > 0,
            "is_suppress": flags["suppress"] > 0 or flags["noise"] >= max(1, cnt // 2 + cnt % 2),
        })

    target_weight_sum = sum(bt["weight"] for bt in steering["boost_topics"])
    target_distribution = []
    for bt in steering["boost_topics"]:
        t_share = round(bt["weight"] / target_weight_sum, 4) if target_weight_sum > 0 else 0.0
        a_cnt = int(matched_boost_topic_counts.get(bt["topic"], 0))
        a_share = round(a_cnt / total, 4) if total else 0.0
        target_distribution.append({
            "topic": bt["topic"],
            "weight": round(bt["weight"], 3),
            "target_share": t_share,
            "actual_count": a_cnt,
            "actual_share": a_share,
            "gap": round(t_share - a_share, 4),
        })

    # 3) 信息茧房与低质泛滥告警
    bubble_alerts: list[dict] = []

    for plat, ph in platform_health.items():
        if ph["total_samples"] >= 3 and (ph["noise_rate"] >= 0.50 or ph["avg_density"] < 35):
            bubble_alerts.append({
                "severity": "high" if ph["noise_rate"] >= 0.65 else "medium",
                "kind": "low_quality_flood",
                "platform": plat,
                "platform_label": ph["platform_label"],
                "topic": ph["top_topics"][0]["topic"] if ph["top_topics"] else "",
                "title": f"{ph['platform_label']}低质噪音泛滥告警",
                "detail": (
                    f"近 {window_days} 天在{ph['platform_label']}观测到 {ph['total_samples']} 条样本，"
                    f"噪音率高达 {round(ph['noise_rate'] * 100)}%（干货率仅 {round(ph['quality_rate'] * 100)}%），"
                    f"推荐流已被低密内容占领。"
                ),
                "evidence": {
                    "total_samples": ph["total_samples"],
                    "noise_rate": ph["noise_rate"],
                    "quality_rate": ph["quality_rate"],
                    "avg_density": ph["avg_density"],
                },
            })

        if ph["total_samples"] >= 3 and ph["top_topics"]:
            top_t = ph["top_topics"][0]
            t_name = top_t["topic"]
            is_noisy_top = plat_noise_topics[plat].get(t_name, 0) >= max(2, int(top_t["count"] * 0.5))
            if top_t["count"] >= 3 and top_t["share"] >= 0.45 and is_noisy_top:
                bubble_alerts.append({
                    "severity": "high" if top_t["share"] >= 0.60 else "medium",
                    "kind": "noise_bubble",
                    "platform": plat,
                    "platform_label": ph["platform_label"],
                    "topic": t_name,
                    "title": f"{ph['platform_label']}陷入「{t_name}」噪音茧房",
                    "detail": (
                        f"非目标低质主题「{t_name}」占{ph['platform_label']}曝光的 "
                        f"{round(top_t['share'] * 100)}%（{top_t['count']}/{ph['total_samples']} 条），"
                        "算法正在循环强化短期刺激内容。"
                    ),
                    "evidence": {
                        "topic": t_name,
                        "count": top_t["count"],
                        "share": top_t["share"],
                    },
                })

        if ph["suppressed_hit_count"] >= 2 or (
            ph["total_samples"] >= 3 and ph["suppressed_hit_count"] / ph["total_samples"] >= 0.25
        ):
            top_sup = [k for k, _ in plat_suppress_terms[plat].most_common(4)]
            bubble_alerts.append({
                "severity": "high" if ph["suppressed_hit_count"] >= 3 else "medium",
                "kind": "suppressed_intrusion",
                "platform": plat,
                "platform_label": ph["platform_label"],
                "topic": top_sup[0] if top_sup else "",
                "title": f"{ph['platform_label']}仍在回流已排斥内容",
                "detail": (
                    f"{ph['platform_label']}近 {window_days} 天仍有 {ph['suppressed_hit_count']} 条推送命中你的负向屏蔽信号"
                    + (f"（{'、'.join(top_sup)}）" if top_sup else "")
                    + "。"
                ),
                "evidence": {
                    "suppressed_hit_count": ph["suppressed_hit_count"],
                    "matched_terms": top_sup,
                },
            })

    if total >= 5 and actual_distribution:
        top_global = actual_distribution[0]
        if top_global["share"] >= 0.75 and len(actual_distribution) <= 2:
            bubble_alerts.append({
                "severity": "medium",
                "kind": "topic_monoculture",
                "platform": "all",
                "platform_label": "跨平台汇总",
                "topic": top_global["topic"],
                "title": f"跨平台内容过度单一：「{top_global['topic']}」占比 {round(top_global['share'] * 100)}%",
                "detail": "曝光主题过于集中在单一板块，建议适当补充横向跨界视野或主动搜索第二目标方向。",
                "evidence": {
                    "topic": top_global["topic"],
                    "share": top_global["share"],
                    "unique_topics": len(actual_distribution),
                },
            })

    has_targets = bool(steering["boost_topics"] or steering["boost_authors"])
    overall_align = (total_boost / total) if total else 0.0
    if has_targets and total >= 4 and overall_align < 0.25:
        missing_topics = [t["topic"] for t in target_distribution if t["actual_count"] == 0][:4]
        bubble_alerts.append({
            "severity": "high",
            "kind": "target_starvation",
            "platform": "all",
            "platform_label": "跨平台汇总",
            "topic": missing_topics[0] if missing_topics else "",
            "title": "目标兴趣供给严重不足（算法供给偏航）",
            "detail": (
                f"近 {window_days} 天仅 {round(overall_align * 100)}% 的曝光命中你的真实目标画像"
                + (f"，缺失方向：{'、'.join(missing_topics)}" if missing_topics else "")
                + "。"
            ),
            "evidence": {
                "target_alignment_rate": round(overall_align, 4),
                "missing_topics": missing_topics,
            },
        })

    # 4) 0–100 偏差度计算（drift_score）
    if total == 0:
        drift_score = 0
    else:
        noise_ratio = total_noise / total
        suppress_ratio = total_suppress / total
        off_target_ratio = 1.0 - overall_align

        if steering["boost_topics"]:
            # 目标主题分布 vs 实际匹配分布的 L1 偏差（0..1）
            matched_shares = {t["topic"]: t["actual_share"] for t in target_distribution}
            target_shares = {t["topic"]: t["target_share"] for t in target_distribution}
            unmatched_share = max(0.0, 1.0 - sum(matched_shares.values()))
            l1 = 0.5 * (
                sum(abs(matched_shares[t] - target_shares[t]) for t in target_shares)
                + unmatched_share
            )
            alignment_component = 50.0 * min(1.0, 0.55 * off_target_ratio + 0.45 * l1)
            noise_component = 35.0 * min(1.0, 0.70 * noise_ratio + 0.30 * suppress_ratio)
        elif has_targets:
            alignment_component = 45.0 * off_target_ratio
            noise_component = 40.0 * min(1.0, 0.70 * noise_ratio + 0.30 * suppress_ratio)
        else:
            alignment_component = 0.0
            noise_component = 80.0 * min(1.0, 0.75 * noise_ratio + 0.25 * suppress_ratio)

        bubble_penalty = 0.0
        if any(a["kind"] in ("noise_bubble", "low_quality_flood") for a in bubble_alerts):
            bubble_penalty += 10.0
        if any(a["kind"] in ("suppressed_intrusion", "target_starvation") for a in bubble_alerts):
            bubble_penalty += 5.0
        bubble_penalty = min(15.0, bubble_penalty)

        drift_score = int(round(max(0.0, min(100.0, alignment_component + noise_component + bubble_penalty))))

    drift_level = "low" if drift_score < 30 else ("medium" if drift_score < 60 else "high")

    # 5) 用户可确认执行的跨平台公开偏好调整建议（严格只读、不自动互动）
    steering_actions: list[dict] = []
    boost_keywords: list[str] = []
    for bt in steering["boost_topics"]:
        for kw in [bt["topic"]] + list(bt.get("keywords") or []):
            if kw and kw not in boost_keywords:
                boost_keywords.append(kw)
    boost_keywords = boost_keywords[:8]

    # 5a) 正向主动搜索/完播建议（针对偏移最严重的平台，或全局目标）
    drifted_platforms = [
        ph for ph in platform_health.values()
        if ph["noise_rate"] >= 0.35 or ph["target_alignment_rate"] < 0.45
    ]
    drifted_platforms.sort(key=lambda x: (-x["noise_rate"], x["target_alignment_rate"], -x["total_samples"]))

    if boost_keywords or steering["boost_authors"]:
        target_plats = drifted_platforms[:2] or list(platform_health.values())[:1]
        if not target_plats:
            # 尚无曝光观测但已有目标画像时，给出通用正向引导清单
            authors_txt = [a["author"] for a in steering["boost_authors"][:4]]
            steering_actions.append({
                "id": "steer_search_all",
                "action_type": "search_and_watch",
                "platform": "all",
                "platform_label": "跨平台",
                "priority": "medium",
                "title": "主动搜索并完播核心目标关键词与信任博主",
                "detail": (
                    f"建议在常用平台主动搜索并完整观看「{'、'.join(boost_keywords[:5])}」"
                    + (f"，优先关注/常看信任博主：{'、'.join(authors_txt)}" if authors_txt else "")
                    + "（由你本人手动操作，知枢不代做任何互动）。"
                ),
                "keywords": boost_keywords[:5],
                "authors": authors_txt,
                "requires_user_confirmation": True,
                "automation_allowed": False,
            })
        else:
            for ph in target_plats:
                plat = ph["platform"]
                plat_authors = [
                    a["author"] for a in steering["boost_authors"]
                    if not a["platform"] or a["platform"] == plat
                ][:4]
                if not plat_authors:
                    plat_authors = [a["author"] for a in steering["boost_authors"][:3]]
                underfed = [t["topic"] for t in target_distribution if t["gap"] > 0.05][:4]
                use_kws = underfed or boost_keywords[:4]
                steering_actions.append({
                    "id": f"steer_search_{plat}",
                    "action_type": "search_and_watch",
                    "platform": plat,
                    "platform_label": ph["platform_label"],
                    "priority": "high" if ph["noise_rate"] >= 0.50 else "medium",
                    "title": f"在{ph['platform_label']}主动搜索/完播正向关键词与信任博主",
                    "detail": (
                        f"在{ph['platform_label']}手动搜索并完整观看正向关键词「{'、'.join(use_kws)}」"
                        + (f"，定向回看信任博主「{'、'.join(plat_authors)}」" if plat_authors else "")
                        + "，用真实完播信号反向拉回推荐画像（需你本人确认执行）。"
                    ),
                    "keywords": use_kws,
                    "authors": plat_authors,
                    "requires_user_confirmation": True,
                    "automation_allowed": False,
                })

    # 5b) 对高频噪音主题/屏蔽词点「不感兴趣」建议
    for ph in drifted_platforms[:3]:
        plat = ph["platform"]
        noisy_topics = [t for t, _ in plat_noise_topics[plat].most_common(4)]
        sup_terms = [t for t, _ in plat_suppress_terms[plat].most_common(4)]
        sup_auths = [a for a, _ in plat_suppress_authors[plat].most_common(3)]
        if not noisy_topics and not sup_terms:
            sup_terms = list(steering["suppress_signals"]["keywords"][:4])
        if noisy_topics or sup_terms or sup_auths:
            display_noise = list(dict.fromkeys(noisy_topics + sup_terms))[:5]
            steering_actions.append({
                "id": f"steer_suppress_{plat}",
                "action_type": "mark_not_interested",
                "platform": plat,
                "platform_label": ph["platform_label"],
                "priority": "high" if ph["noise_rate"] >= 0.50 else "medium",
                "title": f"在{ph['platform_label']}对高频噪音主题手动点「不感兴趣」",
                "detail": (
                    f"在{ph['platform_label']}刷到「{'、'.join(display_noise)}」类低密内容时，"
                    "立即快速划走并手动点击「不感兴趣 / 减少此类推荐」"
                    + (f"，对高频噪音号「{'、'.join(sup_auths)}」减少停留" if sup_auths else "")
                    + "（仅由你本人点击，知枢严格只读）。"
                ),
                "topics": noisy_topics,
                "keywords": sup_terms,
                "authors": sup_auths,
                "requires_user_confirmation": True,
                "automation_allowed": False,
            })

    # 5c) 本地只读白名单巡航优先级建议
    ranked_plats = sorted(
        platform_health.values(),
        key=lambda x: (-x["quality_rate"], x["noise_rate"], -x["avg_density"]),
    )
    recommended_plats = [
        p["platform"] for p in ranked_plats if p["grade"] in ("S", "A", "B") and p["quality_rate"] >= p["noise_rate"]
    ]
    deprioritize_plats = [
        p["platform"] for p in ranked_plats if p["grade"] in ("C", "D") or p["noise_rate"] >= 0.50
    ]
    if recommended_plats or deprioritize_plats or steering["boost_authors"]:
        rec_labels = [_platform_label(p) for p in recommended_plats]
        dep_labels = [_platform_label(p) for p in deprioritize_plats]
        trusted_names = [a["author"] for a in steering["boost_authors"][:5]]
        parts = []
        if rec_labels:
            parts.append(f"提高高信噪比平台（{'、'.join(rec_labels)}）的白名单巡航优先级")
        if dep_labels:
            parts.append(f"收紧高噪平台（{'、'.join(dep_labels)}）每日只读预算，仅看关注白名单")
        if trusted_names:
            parts.append(f"重点跟踪信任博主：{'、'.join(trusted_names)}")
        steering_actions.append({
            "id": "steer_whitelist_priority",
            "action_type": "whitelist_cruise_priority",
            "platform": recommended_plats[0] if recommended_plats else "all",
            "platform_label": _platform_label(recommended_plats[0]) if recommended_plats else "跨平台",
            "priority": "high" if deprioritize_plats else "medium",
            "title": "白名单巡航优先级与每日预算分配建议",
            "detail": "；".join(parts) + "（调整本地只读 cruise_policy 前需你确认）。",
            "recommended_platforms": recommended_plats,
            "deprioritize_platforms": deprioritize_plats,
            "trusted_authors": trusted_names,
            "requires_user_confirmation": True,
            "automation_allowed": False,
        })

    best_platform = ranked_plats[0]["platform"] if ranked_plats else ""
    noisiest_platform = ""
    if ranked_plats:
        worst = max(ranked_plats, key=lambda x: (x["noise_rate"], -x["avg_density"]))
        if worst["noise_rate"] > 0:
            noisiest_platform = worst["platform"]

    result = {
        "schema_v": AUDIT_SCHEMA_V,
        "generated_at": now_iso(),
        "window_days": window_days,
        "read_only": True,
        "sample_size": total,
        "source_counts": source_counts,
        "drift_score": drift_score,
        "drift_level": drift_level,
        "platform_health": platform_health,
        "topic_comparison": {
            "actual_distribution": actual_distribution,
            "target_distribution": target_distribution,
        },
        "bubble_alerts": bubble_alerts,
        "steering_actions": steering_actions,
        "summary": {
            "sample_size": total,
            "drift_score": drift_score,
            "drift_level": drift_level,
            "overall_quality_rate": round(total_quality / total, 4) if total else 0.0,
            "overall_noise_rate": round(total_noise / total, 4) if total else 0.0,
            "overall_target_alignment_rate": round(overall_align, 4) if total else 0.0,
            "best_platform": best_platform,
            "noisiest_platform": noisiest_platform,
            "alerts_count": len(bubble_alerts),
            "actions_count": len(steering_actions),
            "read_only": True,
        },
    }

    # 持久化最新审计摘要至 store.meta['v22_algo_profile']
    persisted_summary = {
        "schema_v": AUDIT_SCHEMA_V,
        "generated_at": result["generated_at"],
        "window_days": window_days,
        "read_only": True,
        "sample_size": total,
        "drift_score": drift_score,
        "drift_level": drift_level,
        "platform_health": platform_health,
        "bubble_alerts": bubble_alerts,
        "steering_actions": steering_actions,
        "summary": result["summary"],
    }
    con = _get_con(store)
    with _lock:
        con.execute(
            "INSERT OR REPLACE INTO meta(k, v) VALUES(?, ?)",
            (ALGO_PROFILE_META_KEY, json.dumps(persisted_summary, ensure_ascii=False)),
        )
        con.commit()

    return result
