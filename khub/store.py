# -*- coding: utf-8 -*-
"""持久化存储中心：SQLite + FTS5 trigram 中文检索 + 工作台状态/步骤/交付物 + 存量无损迁移。"""
import json
import re
import shutil
import sqlite3
import threading
import time
import uuid
from pathlib import Path

from . import config
from .schema import CONTENT_TYPES, Record, Segment, fmt_ts, now_iso

SCHEMA = """
CREATE TABLE IF NOT EXISTS records (
  record_id TEXT PRIMARY KEY,
  platform TEXT NOT NULL,
  platform_id TEXT,
  source_url TEXT,
  title TEXT,
  author TEXT,
  duration_sec REAL,
  media_type TEXT,
  status TEXT,
  text_source TEXT,
  density_score INTEGER DEFAULT 50,
  density_tier TEXT DEFAULT 'unrated',
  noise_reason TEXT DEFAULT '',
  content_type TEXT DEFAULT 'claim_opinion',
  horizon_dim TEXT DEFAULT 'depth',
  one_liner TEXT DEFAULT '',
  category TEXT,
  tags_json TEXT,
  summary TEXT,
  key_points_json TEXT,
  suggested_actions_json TEXT,
  workbench_state TEXT DEFAULT 'none',
  starred INTEGER DEFAULT 0,
  transcript TEXT,
  images_json TEXT,
  media_path TEXT,
  md_path TEXT,
  engine TEXT,
  source TEXT,
  extra_json TEXT,
  created_at TEXT,
  updated_at TEXT
);

CREATE INDEX IF NOT EXISTS idx_records_tier ON records(density_tier, updated_at DESC);
CREATE INDEX IF NOT EXISTS idx_records_wb ON records(workbench_state, updated_at DESC);
CREATE INDEX IF NOT EXISTS idx_records_plat ON records(platform, status);

CREATE TABLE IF NOT EXISTS segments (
  record_id TEXT NOT NULL,
  idx INTEGER NOT NULL,
  start REAL,
  end REAL,
  text TEXT,
  PRIMARY KEY (record_id, idx)
);

CREATE TABLE IF NOT EXISTS action_steps (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  record_id TEXT NOT NULL,
  title TEXT NOT NULL,
  detail TEXT DEFAULT '',
  status TEXT DEFAULT 'open',
  sort_order INTEGER DEFAULT 0,
  created_at TEXT,
  done_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_steps_rec ON action_steps(record_id, sort_order, id);

CREATE TABLE IF NOT EXISTS deliverables (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  record_id TEXT,
  action_kind TEXT NOT NULL,
  title TEXT NOT NULL,
  markdown TEXT NOT NULL,
  sources_json TEXT,
  md_path TEXT DEFAULT '',
  created_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_deliv_rec ON deliverables(record_id, id DESC);

CREATE TABLE IF NOT EXISTS discussions (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  record_id TEXT NOT NULL,
  role TEXT NOT NULL,
  content TEXT NOT NULL,
  created_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_disc_rec ON discussions(record_id, id ASC);

CREATE TABLE IF NOT EXISTS jobs (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  idem TEXT UNIQUE,
  kind TEXT NOT NULL,
  payload_json TEXT,
  status TEXT NOT NULL DEFAULT 'pending',
  attempts INTEGER NOT NULL DEFAULT 0,
  max_attempts INTEGER NOT NULL DEFAULT 2,
  error TEXT,
  result_json TEXT,
  created_at TEXT,
  started_at TEXT,
  finished_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_jobs_status ON jobs(status, id);

CREATE TABLE IF NOT EXISTS channel_health (
  channel TEXT PRIMARY KEY,
  state TEXT DEFAULT 'unknown',
  message TEXT DEFAULT '',
  last_run_at TEXT DEFAULT '',
  last_ok_at TEXT DEFAULT '',
  stats_json TEXT DEFAULT '{}'
);

CREATE TABLE IF NOT EXISTS meta (
  k TEXT PRIMARY KEY,
  v TEXT
);

CREATE TABLE IF NOT EXISTS ignored_records (
  record_id TEXT PRIMARY KEY,
  platform TEXT,
  title TEXT,
  author TEXT,
  reason TEXT,
  blocked_at REAL
);

CREATE TABLE IF NOT EXISTS practice_blueprints (
  id TEXT PRIMARY KEY,
  title TEXT,
  scope_json TEXT,
  record_ids_json TEXT,
  markdown TEXT,
  payload_json TEXT,
  created_at REAL
);
CREATE INDEX IF NOT EXISTS idx_blueprints_created ON practice_blueprints(created_at DESC);

CREATE TABLE IF NOT EXISTS sync_checkpoints (
  scope_key TEXT PRIMARY KEY,
  cursor TEXT,
  oldest_ts REAL,
  scanned_count INTEGER,
  added_count INTEGER,
  skipped_count INTEGER,
  status TEXT,
  pause_reason TEXT,
  updated_at REAL
);
CREATE INDEX IF NOT EXISTS idx_records_scope ON records(platform, category, author, updated_at DESC);

CREATE TABLE IF NOT EXISTS gtd_areas (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT NOT NULL UNIQUE,
  color TEXT DEFAULT '#2c5b6d',
  sort_order INTEGER DEFAULT 0,
  created_at TEXT
);

CREATE TABLE IF NOT EXISTS gtd_projects (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  title TEXT NOT NULL,
  outcome TEXT DEFAULT '',
  area_id INTEGER,
  mode TEXT DEFAULT 'sequential',
  status TEXT DEFAULT 'active',
  record_id TEXT DEFAULT '',
  created_at TEXT,
  updated_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_gtd_proj_status ON gtd_projects(status, area_id);

CREATE TABLE IF NOT EXISTS gtd_tasks (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  title TEXT NOT NULL,
  notes TEXT DEFAULT '',
  status TEXT NOT NULL DEFAULT 'inbox',
  project_id INTEGER,
  area_id INTEGER,
  record_id TEXT DEFAULT '',
  contexts_json TEXT DEFAULT '[]',
  tags_json TEXT DEFAULT '[]',
  priority TEXT DEFAULT 'normal',
  due_date TEXT DEFAULT '',
  waiting_for TEXT DEFAULT '',
  is_focused INTEGER DEFAULT 0,
  est_minutes INTEGER DEFAULT 15,
  sort_order INTEGER DEFAULT 0,
  created_at TEXT,
  updated_at TEXT,
  done_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_gtd_tasks_status ON gtd_tasks(status, project_id);

CREATE TABLE IF NOT EXISTS gtd_reviews (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  notes TEXT DEFAULT '',
  stats_json TEXT DEFAULT '{}',
  created_at TEXT
);

CREATE TABLE IF NOT EXISTS xianyu_watches (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  title TEXT NOT NULL,
  keyword TEXT DEFAULT '',
  source_url TEXT DEFAULT '',
  target_price REAL,
  current_price REAL,
  condition_req TEXT DEFAULT '',
  spec_notes TEXT DEFAULT '',
  status TEXT DEFAULT 'watching',
  match_reason TEXT DEFAULT '',
  record_id TEXT DEFAULT '',
  last_checked_at TEXT DEFAULT '',
  created_at TEXT,
  updated_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_xy_status ON xianyu_watches(status, updated_at DESC);

CREATE TABLE IF NOT EXISTS xianyu_snapshots (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  watch_id INTEGER NOT NULL,
  title TEXT DEFAULT '',
  price REAL,
  condition_text TEXT DEFAULT '',
  spec_text TEXT DEFAULT '',
  source_url TEXT DEFAULT '',
  matched INTEGER DEFAULT 0,
  match_reason TEXT DEFAULT '',
  observed_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_xys_watch ON xianyu_snapshots(watch_id, id DESC);
"""

RECORD_COLS = (
    "record_id,platform,platform_id,source_url,title,author,duration_sec,media_type,"
    "status,text_source,density_score,density_tier,noise_reason,content_type,horizon_dim,"
    "one_liner,category,tags_json,summary,key_points_json,suggested_actions_json,"
    "workbench_state,starred,transcript,images_json,media_path,md_path,engine,source,"
    "extra_json,created_at,updated_at"
)

_lock = threading.RLock()


def heuristic_classify(title: str, transcript: str, status: str, source: str = "") -> dict:
    """对尚未跑 LLM 脱水的历史记录做零成本瞬时体裁与初筛分级（后续可一键批跑深度 AI 脱水）。"""
    txt = f"{title or ''}\n{transcript or ''}"
    chars = len((transcript or "").strip())

    if status == "no_content" or chars < 12:
        return {
            "density_score": 8,
            "density_tier": "low",
            "noise_reason": "纯音乐、无对白或内容过短，无实质知识增量",
            "content_type": "claim_opinion",
            "horizon_dim": "breadth",
            "category": "无干货/纯画面",
        }

    # 识别英语词汇类（原库有 263 条 codex-vocab）
    if source == "codex-vocab" or re.search(r"\b[a-zA-Z]{4,}\b.*[a-zA-Z]{4,}", txt[:300]) and any(
        w in txt for w in ("词根", "词缀", "单词", "发音", "例句", "GRE", "雅思", "托福", "背单词", "词汇")
    ):
        return {
            "density_score": 62,
            "density_tier": "medium",
            "noise_reason": "",
            "content_type": "tutorial_method",
            "horizon_dim": "breadth",
            "category": "语言与词汇积累",
        }

    # 工具/开源项目识别
    if any(k in txt.lower() for k in ("github", "开源", "插件", "软件推荐", "神器", "部署", "安装", "api", "mcp", "claude", "cursor", "agent", "工具")):
        ctype = "tool_project"
    # 教程/方法实操识别
    elif any(k in txt for k in ("第一步", "第二步", "步骤", "教程", "实操", "怎么", "如何", "方法", "技巧", "公式", "模板", "训练", "动作")):
        ctype = "tutorial_method"
    # 跨界视野/历史商业心理
    elif any(k in txt for k in ("历史", "哲学", "心理", "社会", "经济", "宇宙", "物理", "文学", "审美", "电影", "商业模式", "人物")):
        ctype = "insight_cross"
    else:
        ctype = "claim_opinion"

    horizon = "breadth" if ctype == "insight_cross" else "depth"
    # 启发式初评：标记为 unrated（待 AI 精炼），但给一个合理的参考分
    score = min(78, max(38, 42 + min(30, chars // 250)))
    return {
        "density_score": score,
        "density_tier": "unrated",
        "noise_reason": "",
        "content_type": ctype,
        "horizon_dim": horizon,
        "category": "",
    }


class Store:
    def __init__(
        self,
        db_path: Path | str | None = None,
        auto_migrate_legacy: bool = True,
        seed_demo: bool | None = None,
    ):
        config.ensure_dirs()
        self.db_path = Path(db_path or config.DB_PATH)
        self.con = sqlite3.connect(str(self.db_path), timeout=30, check_same_thread=False)
        self.con.row_factory = sqlite3.Row
        with _lock:
            self.con.execute("PRAGMA journal_mode=WAL")
            self.con.executescript(SCHEMA)
            self._migrate_columns()
            self._init_fts()
            self._seed_gtd_defaults()
            self.con.commit()
            if auto_migrate_legacy and self.db_path == config.DB_PATH:
                self.import_legacy_mkb_if_needed()
                self._bridge_workbench_to_gtd_once()
            should_seed_demo = auto_migrate_legacy if seed_demo is None else bool(seed_demo)
            if should_seed_demo:
                self._seed_demo_records_if_needed()

    def _insert_demo_record(self, rec: Record):
        created_ts = rec.created_at or now_iso()
        self.upsert(rec, write_md=False)
        self.con.execute(
            "UPDATE records SET created_at=?, updated_at=? WHERE record_id=?",
            (created_ts, created_ts, rec.record_id),
        )

    def _seed_demo_companion_data(self, record_id: str):
        from .demo_seed import DEMO_DELIVERABLES, DEMO_DISCUSSIONS, DEMO_STEPS

        for idx, step in enumerate(DEMO_STEPS.get(record_id) or []):
            self.add_action_step(
                record_id,
                title=step["title"],
                detail=step.get("detail", ""),
                sort_order=idx,
            )
        deliv = DEMO_DELIVERABLES.get(record_id)
        if deliv and not self.con.execute(
            "SELECT 1 FROM deliverables WHERE record_id=? LIMIT 1", (record_id,)
        ).fetchone():
            self.con.execute(
                "INSERT INTO deliverables(record_id,action_kind,title,markdown,sources_json,md_path,created_at) "
                "VALUES(?,?,?,?,?,?,?)",
                (
                    record_id,
                    deliv["action_kind"],
                    deliv["title"],
                    deliv["markdown"],
                    json.dumps(deliv.get("sources") or [], ensure_ascii=False),
                    "",
                    now_iso(),
                ),
            )
        turns = DEMO_DISCUSSIONS.get(record_id) or []
        if turns and not self.con.execute(
            "SELECT 1 FROM discussions WHERE record_id=? LIMIT 1", (record_id,)
        ).fetchone():
            for role, content in turns:
                self.con.execute(
                    "INSERT INTO discussions(record_id,role,content,created_at) VALUES(?,?,?,?)",
                    (record_id, role, content, now_iso()),
                )

    def _seed_demo_records_if_needed(self):
        """仅当数据库首次完全为空且未显式清空过示范卡时，自动注入 3 条高质量中文示范卡。"""
        from .demo_seed import DEMO_META_KEY, demo_records

        with _lock:
            if self.con.execute("SELECT COUNT(*) FROM records").fetchone()[0] != 0:
                return
            if self.con.execute("SELECT 1 FROM meta WHERE k=?", (DEMO_META_KEY,)).fetchone():
                return
            for rec in demo_records():
                self._insert_demo_record(rec)
                self._seed_demo_companion_data(rec.record_id)
            self.con.commit()

    def demo_count(self) -> int:
        return int(
            self.con.execute(
                "SELECT COUNT(*) FROM records WHERE json_extract(extra_json, '$.is_demo') = 1"
            ).fetchone()[0]
        )

    def clear_demo_records(self) -> int:
        from .demo_seed import DEMO_META_KEY

        with _lock:
            ids = [
                r[0]
                for r in self.con.execute(
                    "SELECT record_id FROM records WHERE json_extract(extra_json, '$.is_demo') = 1"
                )
            ]
            for rid in ids:
                self.delete_record(rid)
            self.con.execute(
                "INSERT OR REPLACE INTO meta(k,v) VALUES(?,?)", (DEMO_META_KEY, now_iso())
            )
            self.con.commit()
            return len(ids)

    def restore_demo_records(self) -> int:
        from .demo_seed import DEMO_META_KEY, demo_records

        with _lock:
            self.con.execute("DELETE FROM meta WHERE k=?", (DEMO_META_KEY,))
            existing = {
                r[0]
                for r in self.con.execute(
                    "SELECT record_id FROM records WHERE json_extract(extra_json, '$.is_demo') = 1"
                )
            }
            for rec in demo_records():
                if rec.record_id not in existing:
                    self._insert_demo_record(rec)
                self._seed_demo_companion_data(rec.record_id)
            self.con.commit()
            return self.demo_count()

    def _migrate_columns(self):
        """幂等列迁移：增量补充 is_read 与 Mindwtr energy_level。"""
        cols = {r[1] for r in self.con.execute("PRAGMA table_info(records)")}
        if "is_read" not in cols:
            self.con.execute("ALTER TABLE records ADD COLUMN is_read INTEGER DEFAULT 0")
        gcols = {r[1] for r in self.con.execute("PRAGMA table_info(gtd_tasks)")}
        if gcols and "energy_level" not in gcols:
            self.con.execute("ALTER TABLE gtd_tasks ADD COLUMN energy_level TEXT DEFAULT 'medium'")
        # Reserved for the V2.2 algorithm profile; never overwrite a caller's value.
        self.con.execute("INSERT OR IGNORE INTO meta(k,v) VALUES('v22_algo_profile', '{}')")

    def _init_fts(self):
        row = self.con.execute(
            "SELECT sql FROM sqlite_master WHERE type='table' AND name='fts_records'"
        ).fetchone()
        if row:
            return
        if self._trigram_ok():
            self.con.execute(
                "CREATE VIRTUAL TABLE fts_records USING fts5("
                "record_id UNINDEXED, title, author, one_liner, summary, transcript, tags, tokenize='trigram')"
            )
        else:
            self.con.execute(
                "CREATE VIRTUAL TABLE fts_records USING fts5("
                "record_id UNINDEXED, title, author, one_liner, summary, transcript, tags)"
            )

    @staticmethod
    def _trigram_ok() -> bool:
        try:
            con = sqlite3.connect(":memory:")
            con.execute("CREATE VIRTUAL TABLE t USING fts5(x, tokenize='trigram')")
            con.execute("INSERT INTO t VALUES('测试一下中文子串分词')")
            ok = con.execute("SELECT count(*) FROM t WHERE t MATCH '\"试一下\"'").fetchone()[0] == 1
            con.close()
            return ok
        except Exception:
            return False

    # ---------------------------------------------------------- 无损导入旧库 397 条数据
    def import_legacy_mkb_if_needed(self) -> dict:
        with _lock:
            done = self.con.execute("SELECT v FROM meta WHERE k='legacy_mkb_imported'").fetchone()
            if done:
                return {"imported": 0, "already_done": True}
            if not config.LEGACY_MKB_DB.is_file():
                self.con.execute("INSERT OR REPLACE INTO meta(k,v) VALUES('legacy_mkb_imported', ?)", (now_iso(),))
                self.con.commit()
                return {"imported": 0, "reason": "no_legacy_db"}

            src = sqlite3.connect(str(config.LEGACY_MKB_DB))
            src.row_factory = sqlite3.Row
            imported = 0
            todos_imported = 0
            try:
                old_todos = {}
                try:
                    for tr in src.execute("SELECT * FROM todos"):
                        td = dict(tr)
                        if td.get("record_id"):
                            old_todos.setdefault(td["record_id"], []).append(td)
                except Exception:
                    pass

                for r in src.execute("SELECT * FROM records"):
                    d = dict(r)
                    rid = d["record_id"]
                    if self.get(rid):
                        continue
                    extra = json.loads(d.get("extra_json") or "{}")
                    note = extra.get("note") or {}
                    tags = json.loads(d.get("tags_json") or "[]")
                    summary = d.get("summary") or note.get("summary") or ""
                    points = note.get("points") or []
                    steps = note.get("steps") or []

                    h = heuristic_classify(
                        d.get("title") or "", d.get("transcript") or "",
                        d.get("status") or "", d.get("source") or ""
                    )

                    # 如果旧记录已经有 AI 摘要，升级为已脱水状态
                    if summary:
                        tier = "high" if note.get("relevant", True) else "medium"
                        score = 82 if tier == "high" else 58
                        one_liner = (note.get("title") or summary.split("。")[0])[:60]
                    else:
                        tier = h["density_tier"]
                        score = h["density_score"]
                        one_liner = ""

                    wb_state = "inbox" if (rid in old_todos or tier == "high") else "none"
                    ctype = h["content_type"]
                    default_acts = [
                        {"kind": a["kind"], "label": a["label"], "prompt": a["desc"]}
                        for a in CONTENT_TYPES[ctype]["default_actions"]
                    ]

                    segs = []
                    try:
                        for sr in src.execute(
                            "SELECT start, end, text FROM segments WHERE record_id=? ORDER BY idx", (rid,)
                        ):
                            segs.append(Segment(float(sr["start"] or 0), float(sr["end"] or 0), str(sr["text"] or "")))
                    except Exception:
                        pass

                    rec = Record(
                        record_id=rid,
                        platform=d.get("platform") or "unknown",
                        platform_id=d.get("platform_id") or "",
                        source_url=d.get("source_url") or "",
                        title=d.get("title") or rid,
                        author=d.get("author") or "",
                        duration_sec=d.get("duration_sec"),
                        media_type=d.get("media_type") or "video",
                        status=d.get("status") or "transcribed",
                        text_source=d.get("text_source") or "",
                        density_score=score,
                        density_tier=tier,
                        noise_reason=h["noise_reason"],
                        content_type=ctype,
                        horizon_dim=h["horizon_dim"],
                        one_liner=one_liner,
                        category=d.get("category") or h["category"],
                        tags=tags,
                        summary=summary,
                        key_points=points,
                        suggested_actions=default_acts,
                        workbench_state=wb_state,
                        starred=rid in old_todos,
                        transcript=d.get("transcript") or "",
                        segments=segs,
                        images=json.loads(d.get("images_json") or "[]"),
                        media_path="",  # 不引用旧目录 4.1GB 原视频，保持新库清爽独立
                        engine=d.get("engine") or "",
                        source=d.get("source") or "legacy_import",
                        extra=extra,
                        created_at=d.get("created_at") or now_iso(),
                        updated_at=d.get("updated_at") or now_iso(),
                    )
                    self.upsert(rec, write_md=True)
                    imported += 1

                    # 导入原 todos 及已有 steps
                    for td in old_todos.get(rid, []):
                        st_status = "done" if td.get("status") == "done" else "open"
                        self.add_action_step(
                            rid,
                            title=td.get("title") or rec.title,
                            detail=td.get("reason") or "从原知识库待办无损导入",
                            status=st_status,
                        )
                        todos_imported += 1
                    for idx_s, step_txt in enumerate(steps):
                        self.add_action_step(rid, title=str(step_txt), sort_order=idx_s + 1)

                self.con.execute(
                    "INSERT OR REPLACE INTO meta(k,v) VALUES('legacy_mkb_imported', ?)",
                    (json.dumps({"at": now_iso(), "records": imported, "todos": todos_imported}),),
                )
                self.con.commit()
            finally:
                src.close()
            return {"imported": imported, "todos": todos_imported}

    # ---------------------------------------------------------- Record CRUD
    def upsert(self, rec: Record, segments: list[Segment] | None = None, write_md: bool = True) -> Record:
        with _lock:
            if self.con.execute(
                "SELECT 1 FROM ignored_records WHERE record_id=?", (rec.record_id,)
            ).fetchone():
                return rec
        if segments is not None:
            rec.segments = segments
        rec.updated_at = now_iso()
        if write_md:
            rec.md_path = str(self._write_markdown_file(rec))
        with _lock:
            if self.con.execute(
                "SELECT 1 FROM ignored_records WHERE record_id=?", (rec.record_id,)
            ).fetchone():
                return rec
            self.con.execute(
                f"INSERT OR REPLACE INTO records({RECORD_COLS}) "
                "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    rec.record_id, rec.platform, rec.platform_id, rec.source_url,
                    rec.title, rec.author, rec.duration_sec, rec.media_type,
                    rec.status, rec.text_source, int(rec.density_score or 0),
                    rec.density_tier or "unrated", rec.noise_reason or "",
                    rec.content_type or "claim_opinion", rec.horizon_dim or "depth",
                    rec.one_liner or "", rec.category or "",
                    json.dumps(rec.tags or [], ensure_ascii=False),
                    rec.summary or "",
                    json.dumps(rec.key_points or [], ensure_ascii=False),
                    json.dumps(rec.suggested_actions or [], ensure_ascii=False),
                    rec.workbench_state or "none",
                    1 if rec.starred else 0,
                    rec.transcript or "",
                    json.dumps(rec.images or [], ensure_ascii=False),
                    rec.media_path or "",
                    rec.md_path or "",
                    rec.engine or "",
                    rec.source or "",
                    json.dumps(rec.extra or {}, ensure_ascii=False),
                    rec.created_at or now_iso(),
                    rec.updated_at,
                ),
            )
            self.con.execute("DELETE FROM segments WHERE record_id=?", (rec.record_id,))
            if rec.segments:
                self.con.executemany(
                    "INSERT INTO segments(record_id,idx,start,end,text) VALUES(?,?,?,?,?)",
                    [(rec.record_id, i, s.start, s.end, s.text) for i, s in enumerate(rec.segments)],
                )
            self.con.execute("DELETE FROM fts_records WHERE record_id=?", (rec.record_id,))
            self.con.execute(
                "INSERT INTO fts_records(record_id,title,author,one_liner,summary,transcript,tags) "
                "VALUES(?,?,?,?,?,?,?)",
                (
                    rec.record_id,
                    rec.title or "",
                    rec.author or "",
                    rec.one_liner or "",
                    rec.summary or "",
                    rec.transcript or "",
                    " ".join(rec.tags or []),
                ),
            )
            self.con.commit()
        return rec

    def _write_markdown_file(self, rec: Record) -> Path:
        config.ensure_dirs()
        safe_id = re.sub(r"[^\w\-]+", "_", rec.record_id)[:80]
        path = config.DOCS_DIR / f"{safe_id}.md"
        tmeta = CONTENT_TYPES.get(rec.content_type) or CONTENT_TYPES["claim_opinion"]
        lines = [
            "---",
            f"record_id: {rec.record_id}",
            f"platform: {rec.platform}",
            f"source_url: {rec.source_url}",
            f"author: {rec.author}",
            f"density_score: {rec.density_score}",
            f"density_tier: {rec.density_tier}",
            f"content_type: {tmeta['label']}",
            f"horizon_dim: {rec.horizon_dim}",
            f"category: {rec.category}",
            f"tags: [{', '.join(rec.tags or [])}]",
            f"created_at: {rec.created_at}",
            f"updated_at: {rec.updated_at}",
            "---",
            "",
            f"# {rec.title or rec.record_id}",
            "",
        ]
        if rec.one_liner:
            lines += [f"> **一句话脱水**：{rec.one_liner}", ""]
        if rec.noise_reason and rec.density_tier == "low":
            lines += [f"> ⚠️ **低密度折叠原因**：{rec.noise_reason}", ""]
        keyframes = (rec.extra or {}).get("keyframes") or []
        vault_images = (rec.extra or {}).get("vault_images") or []
        if keyframes or vault_images:
            from . import media_frames

            gallery = media_frames.build_rich_markdown_gallery(keyframes, vault_images, relative_prefix="../assets")
            if gallery:
                lines += ["## 关键画面与配图", "", gallery, ""]
        if rec.summary:
            lines += ["## 精华摘要", "", rec.summary, ""]
        if rec.key_points:
            lines += ["## 核心要点", ""] + [f"- {pt}" for pt in rec.key_points] + [""]
        note = (rec.extra or {}).get("note") or {}
        if note.get("tools"):
            lines += ["## 提及工具与项目", ""] + [
                f"- **{t.get('name', '')}**：{t.get('use', '')}" for t in note["tools"]
            ] + [""]
        if note.get("concepts"):
            lines += ["## 关键概念拆解", ""] + [
                f"- **{c.get('term', '')}**：{c.get('explain', '')}" for c in note["concepts"]
            ] + [""]
        if rec.transcript:
            lines += ["## 原文 / 时间戳字稿", ""]
            if rec.segments and keyframes:
                from . import media_frames

                lines += [media_frames.inject_frames_into_transcript_md(rec.segments, keyframes, relative_prefix="../assets"), ""]
            elif rec.segments:
                lines += [f"- `[{fmt_ts(s.start)}]` {s.text}" for s in rec.segments]
            else:
                lines += [rec.transcript]
            lines.append("")
        path.write_text("\n".join(lines), encoding="utf-8")
        return path

    def _row_to_record(self, r: sqlite3.Row, with_segments: bool = False) -> Record:
        d = dict(r)
        rec = Record(
            record_id=d["record_id"],
            platform=d["platform"],
            platform_id=d["platform_id"] or "",
            source_url=d["source_url"] or "",
            title=d["title"] or "",
            author=d["author"] or "",
            duration_sec=d["duration_sec"],
            media_type=d["media_type"] or "video",
            status=d["status"] or "",
            text_source=d["text_source"] or "",
            density_score=int(d.get("density_score") or 0),
            density_tier=d.get("density_tier") or "unrated",
            noise_reason=d.get("noise_reason") or "",
            content_type=d.get("content_type") or "claim_opinion",
            horizon_dim=d.get("horizon_dim") or "depth",
            one_liner=d.get("one_liner") or "",
            category=d.get("category") or "",
            tags=json.loads(d.get("tags_json") or "[]"),
            summary=d.get("summary") or "",
            key_points=json.loads(d.get("key_points_json") or "[]"),
            suggested_actions=json.loads(d.get("suggested_actions_json") or "[]"),
            workbench_state=d.get("workbench_state") or "none",
            starred=bool(d.get("starred")),
            transcript=d.get("transcript") or "",
            images=json.loads(d.get("images_json") or "[]"),
            media_path=d.get("media_path") or "",
            md_path=d.get("md_path") or "",
            engine=d.get("engine") or "",
            source=d.get("source") or "",
            extra=json.loads(d.get("extra_json") or "{}"),
            created_at=d.get("created_at") or "",
            updated_at=d.get("updated_at") or "",
        )
        if with_segments:
            rec.segments = [
                Segment(sr["start"], sr["end"], sr["text"])
                for sr in self.con.execute(
                    "SELECT start, end, text FROM segments WHERE record_id=? ORDER BY idx",
                    (rec.record_id,),
                )
            ]
        rec.extra["_is_read"] = bool(d.get("is_read"))
        return rec

    def get(self, record_id: str, with_segments: bool = True) -> Record | None:
        r = self.con.execute("SELECT * FROM records WHERE record_id=?", (record_id,)).fetchone()
        return self._row_to_record(r, with_segments=with_segments) if r else None

    # ---------------------------------------------------------- V2.1 永久剔除 / 来源索引
    def block_record(self, record_id: str, reason: str = "user_dismissed") -> bool:
        """永久剔除一条记录；后续 upsert 会在写文件和写库前拒绝复录。"""
        rid = (record_id or "").strip()
        if not rid:
            return False
        with _lock, self.con:
            row = self.con.execute(
                "SELECT platform,title,author FROM records WHERE record_id=?", (rid,)
            ).fetchone()
            self.con.execute(
                "INSERT OR IGNORE INTO ignored_records(record_id,platform,title,author,reason,blocked_at) "
                "VALUES(?,?,?,?,?,?)",
                (
                    rid,
                    row["platform"] if row else "",
                    row["title"] if row else "",
                    row["author"] if row else "",
                    reason or "user_dismissed",
                    time.time(),
                ),
            )
            for table in ("records", "segments", "fts_records"):
                self.con.execute(f"DELETE FROM {table} WHERE record_id=?", (rid,))
        return True

    def is_blocked(self, record_id: str) -> bool:
        if not record_id:
            return False
        return self.con.execute(
            "SELECT 1 FROM ignored_records WHERE record_id=?", (record_id,)
        ).fetchone() is not None

    def list_blocked(self, limit: int = 100) -> list[dict]:
        return [
            dict(row)
            for row in self.con.execute(
                "SELECT * FROM ignored_records ORDER BY blocked_at DESC LIMIT ?", (max(0, int(limit)),)
            )
        ]

    def unblock_record(self, record_id: str) -> bool:
        with _lock, self.con:
            cur = self.con.execute("DELETE FROM ignored_records WHERE record_id=?", (record_id,))
        return cur.rowcount > 0

    def append_user_intent(
        self,
        record_id: str,
        text: str,
        *,
        source: str = "manual",
        msg_id: str = "",
        ambiguous: bool = False,
        ts: float | None = None,
    ) -> dict | None:
        """追加重复分享携带的用户意图，同一 text + msg_id 只保留一次。"""
        with _lock, self.con:
            row = self.con.execute(
                "SELECT extra_json FROM records WHERE record_id=?", (record_id,)
            ).fetchone()
            if not row:
                return None
            try:
                extra = json.loads(row["extra_json"] or "{}")
            except (TypeError, ValueError):
                extra = {}
            old = extra.get("user_intent") or {}
            if isinstance(old, dict):
                events = old.get("events") if isinstance(old.get("events"), list) else []
                latest = old.get("latest")
            else:
                events, latest = [], old
            event = {
                "text": text or "",
                "source": source or "manual",
                "msg_id": msg_id or "",
                "ambiguous": bool(ambiguous),
                "ts": float(time.time() if ts is None else ts),
            }
            duplicate = any(
                isinstance(item, dict)
                and item.get("text", "") == event["text"]
                and item.get("msg_id", "") == event["msg_id"]
                for item in events
            )
            if not duplicate:
                events.append(event)
                latest = event["text"]
            elif isinstance(latest, dict):
                latest = latest.get("text", "")
            intent = {"latest": latest or "", "events": events}
            extra["user_intent"] = intent
            self.con.execute(
                "UPDATE records SET extra_json=?, updated_at=? WHERE record_id=?",
                (json.dumps(extra, ensure_ascii=False), now_iso(), record_id),
            )
            return json.loads(json.dumps(intent, ensure_ascii=False))

    def list_authors(self, platform: str = "", category: str = "", limit: int = 100) -> list[dict]:
        sql = (
            "SELECT COALESCE(author, '') AS author, COALESCE(platform, '') AS platform, "
            "COALESCE(category, '') AS category, COUNT(*) AS count, "
            "COALESCE(MAX(updated_at), MAX(created_at), '') AS latest_ts FROM records WHERE 1=1"
        )
        args: list = []
        if platform:
            sql += " AND platform=?"
            args.append(platform)
        if category:
            sql += " AND category=?"
            args.append(category)
        sql += " GROUP BY author, platform, category ORDER BY count DESC, latest_ts DESC, author ASC LIMIT ?"
        args.append(max(0, int(limit)))
        return [dict(row) for row in self.con.execute(sql, args)]

    def list_records_by_scope(
        self,
        platform: str = "",
        source_channel: str = "",
        category: str = "",
        author: str = "",
        limit: int = 100,
    ) -> list[dict]:
        sql = "SELECT * FROM records WHERE 1=1"
        args: list = []
        if platform:
            sql += " AND platform=?"
            args.append(platform)
        if category:
            sql += " AND category=?"
            args.append(category)
        if author:
            sql += " AND author=?"
            args.append(author)
        if source_channel:
            candidates = {source_channel}
            prefix = f"{platform}_" if platform else ""
            if prefix and source_channel.startswith(prefix):
                candidates.add(source_channel[len(prefix):])
            elif prefix:
                candidates.add(prefix + source_channel)
            clauses = []
            for candidate in sorted(candidates):
                clauses.append(
                    "(source=? OR instr(source, ? || ':')=1 "
                    "OR json_extract(extra_json, '$.source_channel')=? "
                    "OR instr(json_extract(extra_json, '$.source_channel'), ? || ':')=1)"
                )
                args.extend([candidate, candidate, candidate, candidate])
            sql += " AND (" + " OR ".join(clauses) + ")"
        sql += " ORDER BY updated_at DESC LIMIT ?"
        args.append(max(0, int(limit)))
        out = []
        for row in self.con.execute(sql, args):
            rec = self._row_to_record(row, False)
            item = rec.to_dict(include_transcript=False)
            item["source_channel"] = rec.extra.get("source_channel") or rec.source
            out.append(item)
        return out

    @staticmethod
    def _blueprint_dict(row: sqlite3.Row | None) -> dict | None:
        if not row:
            return None
        item = dict(row)
        for column, key, fallback in (
            ("scope_json", "scope", {}),
            ("record_ids_json", "record_ids", []),
            ("payload_json", "payload", {}),
        ):
            try:
                item[key] = json.loads(item.pop(column) or json.dumps(fallback))
            except (TypeError, ValueError):
                item.pop(column, None)
                item[key] = fallback
        return item

    def save_blueprint(
        self,
        title: str,
        scope: dict | None = None,
        record_ids: list[str] | None = None,
        markdown: str = "",
        payload: dict | None = None,
        bid: str | None = None,
    ) -> dict:
        blueprint_id = bid or uuid.uuid4().hex
        with _lock, self.con:
            self.con.execute(
                "INSERT OR REPLACE INTO practice_blueprints"
                "(id,title,scope_json,record_ids_json,markdown,payload_json,created_at) VALUES(?,?,?,?,?,?,?)",
                (
                    blueprint_id,
                    title or "",
                    json.dumps(scope or {}, ensure_ascii=False),
                    json.dumps(record_ids or [], ensure_ascii=False),
                    markdown or "",
                    json.dumps(payload or {}, ensure_ascii=False),
                    time.time(),
                ),
            )
        return self.get_blueprint(blueprint_id)

    def list_blueprints(self, limit: int = 30) -> list[dict]:
        rows = self.con.execute(
            "SELECT * FROM practice_blueprints ORDER BY created_at DESC LIMIT ?", (max(0, int(limit)),)
        ).fetchall()
        return [self._blueprint_dict(row) for row in rows]

    def get_blueprint(self, bid: str) -> dict | None:
        return self._blueprint_dict(
            self.con.execute("SELECT * FROM practice_blueprints WHERE id=?", (bid,)).fetchone()
        )

    def get_checkpoint(self, scope_key: str) -> dict | None:
        row = self.con.execute(
            "SELECT * FROM sync_checkpoints WHERE scope_key=?", (scope_key,)
        ).fetchone()
        return dict(row) if row else None

    def save_checkpoint(
        self,
        scope_key: str,
        cursor: str = "",
        oldest_ts: float = 0.0,
        scanned_count: int = 0,
        added_count: int = 0,
        skipped_count: int = 0,
        status: str = "ok",
        pause_reason: str = "",
        updated_at: float | None = None,
    ) -> dict:
        if not scope_key:
            raise ValueError("scope_key is required")
        values = (
            scope_key,
            cursor or "",
            float(oldest_ts or 0.0),
            int(scanned_count),
            int(added_count),
            int(skipped_count),
            status or "ok",
            pause_reason or "",
            float(time.time() if updated_at is None else updated_at),
        )
        with _lock, self.con:
            self.con.execute(
                "INSERT OR REPLACE INTO sync_checkpoints"
                "(scope_key,cursor,oldest_ts,scanned_count,added_count,skipped_count,status,pause_reason,updated_at) "
                "VALUES(?,?,?,?,?,?,?,?,?)",
                values,
            )
        return self.get_checkpoint(scope_key)

    def reset_checkpoint(self, scope_key: str) -> bool:
        with _lock, self.con:
            cur = self.con.execute("DELETE FROM sync_checkpoints WHERE scope_key=?", (scope_key,))
        return cur.rowcount > 0

    def delete_record(self, record_id: str) -> bool:
        rec = self.get(record_id, with_segments=False)
        if not rec:
            return False
        with _lock:
            for tbl in ("records", "segments", "fts_records", "action_steps", "discussions", "deliverables"):
                self.con.execute(f"DELETE FROM {tbl} WHERE record_id=?", (record_id,))
            self.con.commit()
        if rec.md_path and Path(rec.md_path).is_file():
            try:
                Path(rec.md_path).unlink()
            except Exception:
                pass
        return True

    def list_records(
        self,
        *,
        tier: str | None = None,
        platform: str | None = None,
        source: str | None = None,
        content_type: str | None = None,
        horizon_dim: str | None = None,
        workbench_state: str | None = None,
        category: str | None = None,
        tag: str | None = None,
        q: str | None = None,
        starred_only: bool = False,
        exclude_low: bool = False,
        vocab_mode: str = "exclude",  # exclude | only | all
        unread_only: bool = False,
        limit: int = 120,
        offset: int = 0,
    ) -> list[Record]:
        vocab_sql = "(source = 'codex-vocab' OR category = '语言与词汇积累')"
        if q and q.strip():
            hits = self.search(q.strip(), limit=limit)
            ids = [h["record_id"] for h in hits]
            if not ids:
                return []
            placeholders = ",".join("?" for _ in ids)
            rows = self.con.execute(
                f"SELECT * FROM records WHERE record_id IN ({placeholders})", ids
            ).fetchall()
            by_id = {r["record_id"]: self._row_to_record(r, False) for r in rows}
            out = [by_id[i] for i in ids if i in by_id]
        else:
            sql = "SELECT * FROM records WHERE 1=1"
            args: list = []
            if vocab_mode == "exclude":
                sql += f" AND NOT {vocab_sql}"
            elif vocab_mode == "only":
                sql += f" AND {vocab_sql}"
            if unread_only:
                sql += " AND COALESCE(is_read, 0) = 0"
            if tier and tier != "all":
                sql += " AND density_tier=?"
                args.append(tier)
            if exclude_low:
                sql += " AND density_tier != 'low'"
            if platform and platform != "all":
                sql += " AND platform=?"
                args.append(platform)
            if source and source != "all":
                sql += " AND source=?"
                args.append(source)
            if content_type and content_type != "all":
                sql += " AND content_type=?"
                args.append(content_type)
            if horizon_dim and horizon_dim != "all":
                sql += " AND horizon_dim=?"
                args.append(horizon_dim)
            if workbench_state and workbench_state != "all":
                if workbench_state == "open_wb":
                    sql += " AND workbench_state IN ('inbox', 'active')"
                else:
                    sql += " AND workbench_state=?"
                    args.append(workbench_state)
            if category:
                sql += " AND category=?"
                args.append(category)
            if starred_only:
                sql += " AND starred=1"
            if tag:
                sql += " AND tags_json LIKE ?"
                args.append(f'%"{tag}"%')
            sql += " ORDER BY CASE WHEN density_tier='high' THEN 0 WHEN density_tier='medium' THEN 1 WHEN density_tier='unrated' THEN 2 ELSE 3 END, updated_at DESC LIMIT ? OFFSET ?"
            args.extend([limit, offset])
            out = [self._row_to_record(r, False) for r in self.con.execute(sql, args)]
        return out

    def search(self, q: str, limit: int = 40) -> list[dict]:
        q = (q or "").strip()
        if not q:
            return []
        out = []
        if len(q) >= 3:
            try:
                mq = '"' + q.replace('"', '""') + '"'
                rows = self.con.execute(
                    "SELECT record_id, snippet(fts_records, 5, '【', '】', '…', 20) sn, rank "
                    "FROM fts_records WHERE fts_records MATCH ? ORDER BY rank LIMIT ?",
                    (mq, limit),
                ).fetchall()
                out = [{"record_id": r["record_id"], "snippet": r["sn"], "mode": "fts"} for r in rows]
            except sqlite3.OperationalError:
                out = []
        if not out:
            like = f"%{q}%"
            rows = self.con.execute(
                "SELECT record_id, title, summary, transcript FROM records "
                "WHERE title LIKE ? OR one_liner LIKE ? OR summary LIKE ? OR transcript LIKE ? OR tags_json LIKE ? "
                "ORDER BY density_score DESC, updated_at DESC LIMIT ?",
                (like, like, like, like, like, limit),
            ).fetchall()
            for r in rows:
                t = r["summary"] or r["transcript"] or r["title"] or ""
                idx = t.lower().find(q.lower())
                sn = t[max(0, idx - 30): idx + 70] if idx >= 0 else t[:100]
                out.append({"record_id": r["record_id"], "snippet": sn, "mode": "like"})
        return out

    def set_workbench_state(self, record_id: str, state: str, starred: bool | None = None) -> bool:
        with _lock:
            if starred is None:
                cur = self.con.execute(
                    "UPDATE records SET workbench_state=?, updated_at=? WHERE record_id=?",
                    (state, now_iso(), record_id),
                )
            else:
                cur = self.con.execute(
                    "UPDATE records SET workbench_state=?, starred=?, updated_at=? WHERE record_id=?",
                    (state, 1 if starred else 0, now_iso(), record_id),
                )
            self.con.commit()
            return cur.rowcount > 0

    def update_record_category(
        self,
        record_id: str,
        category: str,
        subcategory: str = "",
        *,
        allow_vocab: bool = False,
    ) -> bool:
        from .taxonomy import update_record_category as _tax_update

        return _tax_update(self, record_id, category, subcategory, allow_vocab=allow_vocab)

    def category_counts(self) -> dict[str, int]:
        rows = self.con.execute(
            "SELECT COALESCE(NULLIF(TRIM(category), ''), '未分类') AS cat, COUNT(*) AS c "
            "FROM records WHERE NOT (source='codex-vocab' OR category='语言与词汇积累') GROUP BY cat"
        ).fetchall()
        return {r["cat"]: r["c"] for r in rows}

    def set_read_state(self, record_id: str, is_read: bool = True) -> bool:
        with _lock:
            cur = self.con.execute(
                "UPDATE records SET is_read=?, updated_at=? WHERE record_id=?",
                (1 if is_read else 0, now_iso(), record_id),
            )
            self.con.commit()
            return cur.rowcount > 0

    def rescue_from_noise(self, record_id: str) -> bool:
        """将低密度折叠条里的误杀条目捞回精选（提升为 medium 并移出噪音区）。"""
        with _lock:
            cur = self.con.execute(
                "UPDATE records SET density_tier='medium', density_score=MAX(density_score, 55), "
                "noise_reason='', is_read=0, updated_at=? WHERE record_id=?",
                (now_iso(), record_id),
            )
            self.con.commit()
            return cur.rowcount > 0

    def record_step_counts(self) -> dict[str, dict]:
        """批量查询每条记录的步骤完成进度与交付成果数，供看板进度条使用。"""
        out: dict[str, dict] = {}
        for r in self.con.execute(
            "SELECT record_id, COUNT(*) AS total, SUM(CASE WHEN status='done' THEN 1 ELSE 0 END) AS done "
            "FROM action_steps GROUP BY record_id"
        ):
            out[r["record_id"]] = {"steps_total": r["total"], "steps_done": r["done"] or 0, "deliverables": 0}
        for r in self.con.execute(
            "SELECT record_id, COUNT(*) AS c FROM deliverables WHERE record_id IS NOT NULL GROUP BY record_id"
        ):
            out.setdefault(r["record_id"], {"steps_total": 0, "steps_done": 0, "deliverables": 0})["deliverables"] = r["c"]
        return out

    def toggle_star(self, record_id: str) -> bool:
        with _lock:
            row = self.con.execute("SELECT starred FROM records WHERE record_id=?", (record_id,)).fetchone()
            if not row:
                return False
            nv = 0 if row["starred"] else 1
            self.con.execute(
                "UPDATE records SET starred=?, updated_at=? WHERE record_id=?",
                (nv, now_iso(), record_id),
            )
            self.con.commit()
            return bool(nv)

    # ---------------------------------------------------------- 工作台行动步骤 / 交付成果 / 讨论
    def add_action_step(self, record_id: str, title: str, detail: str = "",
                        status: str = "open", sort_order: int = 0) -> int:
        title = (title or "").strip()
        if not title:
            return 0
        with _lock:
            dup = self.con.execute(
                "SELECT id FROM action_steps WHERE record_id=? AND title=? LIMIT 1",
                (record_id, title),
            ).fetchone()
            if dup:
                return dup["id"]
            cur = self.con.execute(
                "INSERT INTO action_steps(record_id,title,detail,status,sort_order,created_at,done_at) "
                "VALUES(?,?,?,?,?,?,?)",
                (record_id, title, detail or "", status, sort_order, now_iso(),
                 now_iso() if status == "done" else None),
            )
            self.con.commit()
            return cur.lastrowid

    def list_action_steps(self, record_id: str | None = None, status: str | None = None) -> list[dict]:
        sql = (
            "SELECT s.*, r.title AS record_title, r.platform AS platform "
            "FROM action_steps s LEFT JOIN records r ON s.record_id = r.record_id WHERE 1=1"
        )
        args = []
        if record_id:
            sql += " AND s.record_id=?"
            args.append(record_id)
        if status and status != "all":
            sql += " AND s.status=?"
            args.append(status)
        sql += " ORDER BY CASE WHEN s.status='open' THEN 0 ELSE 1 END, s.sort_order ASC, s.id ASC"
        return [dict(r) for r in self.con.execute(sql, args)]

    def toggle_action_step(self, step_id: int, done: bool | None = None) -> dict | None:
        with _lock:
            row = self.con.execute("SELECT * FROM action_steps WHERE id=?", (int(step_id),)).fetchone()
            if not row:
                return None
            new_done = (row["status"] != "done") if done is None else bool(done)
            st = "done" if new_done else "open"
            self.con.execute(
                "UPDATE action_steps SET status=?, done_at=? WHERE id=?",
                (st, now_iso() if new_done else None, int(step_id)),
            )
            self.con.commit()
            return dict(self.con.execute("SELECT * FROM action_steps WHERE id=?", (int(step_id),)).fetchone())

    def delete_action_step(self, step_id: int) -> bool:
        with _lock:
            cur = self.con.execute("DELETE FROM action_steps WHERE id=?", (int(step_id),))
            self.con.commit()
            return cur.rowcount > 0

    def save_deliverable(self, record_id: str | None, action_kind: str, title: str,
                         markdown: str, sources: list | None = None) -> dict:
        config.ensure_dirs()
        ts = now_iso().replace(":", "").replace("-", "")
        safe_title = re.sub(r"[^\w\u4e00-\u9fff\-]+", "_", title)[:40]
        subdir = config.TOPICS_DIR if action_kind == "synthesize" else config.DELIVERABLES_DIR
        md_file = subdir / f"{ts}_{safe_title}.md"
        header = [
            "---",
            f"title: {title}",
            f"action_kind: {action_kind}",
            f"record_id: {record_id or 'multi'}",
            f"created_at: {now_iso()}",
            "---",
            "",
            f"# {title}",
            "",
            markdown,
        ]
        md_file.write_text("\n".join(header), encoding="utf-8")
        with _lock:
            cur = self.con.execute(
                "INSERT INTO deliverables(record_id,action_kind,title,markdown,sources_json,md_path,created_at) "
                "VALUES(?,?,?,?,?,?,?)",
                (
                    record_id,
                    action_kind,
                    title,
                    markdown,
                    json.dumps(sources or [], ensure_ascii=False),
                    str(md_file),
                    now_iso(),
                ),
            )
            self.con.commit()
            did = cur.lastrowid
            return self.get_deliverable(did)

    def get_deliverable(self, did: int) -> dict | None:
        r = self.con.execute("SELECT * FROM deliverables WHERE id=?", (int(did),)).fetchone()
        if not r:
            return None
        d = dict(r)
        d["sources"] = json.loads(d.pop("sources_json") or "[]")
        return d

    def list_deliverables(self, record_id: str | None = None, limit: int = 50) -> list[dict]:
        if record_id:
            rows = self.con.execute(
                "SELECT * FROM deliverables WHERE record_id=? ORDER BY id DESC LIMIT ?",
                (record_id, limit),
            ).fetchall()
        else:
            rows = self.con.execute(
                "SELECT * FROM deliverables ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["sources"] = json.loads(d.pop("sources_json") or "[]")
            out.append(d)
        return out

    def add_discussion(self, record_id: str, role: str, content: str) -> dict:
        with _lock:
            cur = self.con.execute(
                "INSERT INTO discussions(record_id,role,content,created_at) VALUES(?,?,?,?)",
                (record_id, role, content, now_iso()),
            )
            self.con.commit()
            r = self.con.execute("SELECT * FROM discussions WHERE id=?", (cur.lastrowid,)).fetchone()
            return dict(r)

    def list_discussions(self, record_id: str, limit: int = 60) -> list[dict]:
        return [
            dict(r)
            for r in self.con.execute(
                "SELECT * FROM discussions WHERE record_id=? ORDER BY id ASC LIMIT ?",
                (record_id, limit),
            )
        ]

    # ---------------------------------------------------------- 通用键值元数据与渠道健康面板
    def get_meta(self, key: str, default: str = "") -> str:
        with _lock:
            row = self.con.execute("SELECT v FROM meta WHERE k=?", (str(key),)).fetchone()
            return str(row[0]) if row and row[0] is not None else default

    def set_meta(self, key: str, value: str) -> None:
        with _lock:
            self.con.execute("INSERT OR REPLACE INTO meta(k,v) VALUES(?,?)", (str(key), str(value)))
            self.con.commit()

    def update_channel_health(self, channel: str, state: str, message: str = "", stats: dict | None = None):
        now = now_iso()
        with _lock:
            old = self.con.execute(
                "SELECT last_ok_at FROM channel_health WHERE channel=?", (channel,)
            ).fetchone()
            last_ok = now if state == "ok" else (old["last_ok_at"] if old else "")
            self.con.execute(
                "INSERT OR REPLACE INTO channel_health(channel,state,message,last_run_at,last_ok_at,stats_json) "
                "VALUES(?,?,?,?,?,?)",
                (channel, state, message, now, last_ok, json.dumps(stats or {}, ensure_ascii=False)),
            )
            self.con.commit()

    set_channel_health = update_channel_health

    def list_channel_health(self) -> dict[str, dict]:
        out = {}
        for r in self.con.execute("SELECT * FROM channel_health"):
            d = dict(r)
            d["stats"] = json.loads(d.pop("stats_json") or "{}")
            out[d["channel"]] = d
        return out

    def dashboard_stats(self) -> dict:
        tiers = {
            r["density_tier"]: r["c"]
            for r in self.con.execute("SELECT density_tier, COUNT(*) c FROM records GROUP BY density_tier")
        }
        plats = {
            r["platform"]: r["c"]
            for r in self.con.execute("SELECT platform, COUNT(*) c FROM records GROUP BY platform")
        }
        ctypes = {
            r["content_type"]: r["c"]
            for r in self.con.execute("SELECT content_type, COUNT(*) c FROM records GROUP BY content_type")
        }
        wb = {
            r["workbench_state"]: r["c"]
            for r in self.con.execute("SELECT workbench_state, COUNT(*) c FROM records GROUP BY workbench_state")
        }
        steps_open = self.con.execute("SELECT COUNT(*) c FROM action_steps WHERE status='open'").fetchone()["c"]
        steps_done = self.con.execute("SELECT COUNT(*) c FROM action_steps WHERE status='done'").fetchone()["c"]
        deliv_cnt = self.con.execute("SELECT COUNT(*) c FROM deliverables").fetchone()["c"]
        total = sum(tiers.values())
        vocab_cnt = self.con.execute(
            "SELECT COUNT(*) c FROM records WHERE source='codex-vocab' OR category='语言与词汇积累'"
        ).fetchone()["c"]
        unrated_main = self.con.execute(
            "SELECT COUNT(*) c FROM records WHERE density_tier='unrated' "
            "AND NOT (source='codex-vocab' OR category='语言与词汇积累')"
        ).fetchone()["c"]
        low_main = self.con.execute(
            "SELECT COUNT(*) c FROM records WHERE density_tier='low' "
            "AND NOT (source='codex-vocab' OR category='语言与词汇积累')"
        ).fetchone()["c"]

        media_bytes = sum(
            f.stat().st_size for f in config.MEDIA_DIR.rglob("*") if f.is_file()
        ) if config.MEDIA_DIR.exists() else 0
        vault_bytes = sum(
            f.stat().st_size for f in config.VAULT_DIR.rglob("*") if f.is_file()
        ) if config.VAULT_DIR.exists() else 0

        return {
            "total_records": total,
            "main_records": max(0, total - vocab_cnt),
            "vocab_records": vocab_cnt,
            "unrated_main": unrated_main,
            "low_main": low_main,
            "tiers": tiers,
            "platforms": plats,
            "content_types": ctypes,
            "workbench": wb,
            "workbench_open": wb.get("inbox", 0) + wb.get("active", 0),
            "steps_open": steps_open,
            "steps_done": steps_done,
            "deliverables_count": deliv_cnt,
            "jobs": self.job_stats(),
            "media_mb": round(media_bytes / (1024 * 1024), 2),
            "vault_mb": round(vault_bytes / (1024 * 1024), 2),
        }

    # ---------------------------------------------------------- SQLite 任务队列
    def enqueue(self, kind: str, payload: dict | None = None, idem: str | None = None,
                max_attempts: int = 2) -> tuple[int, bool]:
        pj = json.dumps(payload, ensure_ascii=False) if payload is not None else None
        with _lock:
            if idem:
                row = self.con.execute("SELECT id, status FROM jobs WHERE idem=?", (idem,)).fetchone()
                if row:
                    if row["status"] in ("pending", "running"):
                        return row["id"], True
                    self.con.execute(
                        "UPDATE jobs SET kind=?,payload_json=?,status='pending',attempts=0,"
                        "max_attempts=?,error=NULL,result_json=NULL,created_at=?,"
                        "started_at=NULL,finished_at=NULL WHERE id=?",
                        (kind, pj, max_attempts, now_iso(), row["id"]),
                    )
                    self.con.commit()
                    return row["id"], False
            cur = self.con.execute(
                "INSERT INTO jobs(idem,kind,payload_json,status,attempts,max_attempts,created_at) "
                "VALUES(?,?,?,'pending',0,?,?)",
                (idem, kind, pj, max_attempts, now_iso()),
            )
            self.con.commit()
            return cur.lastrowid, False

    def has_pending_manual_jobs(self) -> bool:
        with _lock:
            row = self.con.execute(
                "SELECT 1 FROM jobs WHERE status='pending' AND COALESCE(idem,'') NOT LIKE 'auto-%' LIMIT 1"
            ).fetchone()
            return bool(row)

    def claim_job(self) -> dict | None:
        with _lock:
            row = self.con.execute(
                "UPDATE jobs SET status='running', attempts=attempts+1, started_at=? "
                "WHERE id=("
                "  SELECT id FROM jobs WHERE status='pending' "
                "  ORDER BY CASE "
                "    WHEN kind='ingest' THEN 0 "
                "    WHEN COALESCE(idem,'') LIKE 'auto-%' THEN 2 "
                "    ELSE 1 END, id ASC LIMIT 1"
                ") RETURNING *",
                (now_iso(),),
            ).fetchone()
            self.con.commit()
            return dict(row) if row else None

    def finish_job(self, job_id: int, status: str = "done", result=None, error: str | None = None):
        with _lock:
            self.con.execute(
                "UPDATE jobs SET status=?, result_json=?, error=?, finished_at=? WHERE id=?",
                (
                    status,
                    json.dumps(result, ensure_ascii=False) if result is not None else None,
                    error,
                    now_iso(),
                    int(job_id),
                ),
            )
            self.con.commit()

    def fail_job(self, job_id: int, error: str):
        with _lock:
            row = self.con.execute(
                "SELECT attempts, max_attempts FROM jobs WHERE id=?", (int(job_id),)
            ).fetchone()
            if row and row["attempts"] < row["max_attempts"]:
                self.con.execute(
                    "UPDATE jobs SET status='pending', error=? WHERE id=?",
                    (str(error)[:500], int(job_id)),
                )
            else:
                self.con.execute(
                    "UPDATE jobs SET status='failed', error=?, finished_at=? WHERE id=?",
                    (str(error)[:500], now_iso(), int(job_id)),
                )
            self.con.commit()

    def recover_stale_jobs(self) -> int:
        with _lock:
            cur = self.con.execute("UPDATE jobs SET status='pending' WHERE status='running'")
            self.con.commit()
            return cur.rowcount

    def retry_failed_jobs(self, job_id: int | None = None) -> int:
        with _lock:
            if job_id is not None:
                cur = self.con.execute(
                    "UPDATE jobs SET status='pending', attempts=0, error=NULL WHERE id=? AND status='failed'",
                    (int(job_id),),
                )
            else:
                cur = self.con.execute(
                    "UPDATE jobs SET status='pending', attempts=0, error=NULL WHERE status='failed'"
                )
            self.con.commit()
            return cur.rowcount

    def job_stats(self) -> dict:
        return {
            r["status"]: r["c"]
            for r in self.con.execute("SELECT status, COUNT(*) c FROM jobs GROUP BY status")
        }

    def list_jobs(self, status: str | None = None, limit: int = 30) -> list[dict]:
        sql = "SELECT * FROM jobs"
        args = []
        if status and status != "all":
            sql += " WHERE status=?"
            args.append(status)
        sql += " ORDER BY id DESC LIMIT ?"
        args.append(limit)
        out = []
        for r in self.con.execute(sql, args):
            d = dict(r)
            try:
                d["payload"] = json.loads(d.pop("payload_json") or "null")
            except Exception:
                d["payload"] = None
            try:
                d["result"] = json.loads(d.pop("result_json") or "null")
            except Exception:
                d["result"] = None
            out.append(d)
        return out

    def create_backup(self) -> str:
        config.ensure_dirs()
        ts = now_iso().replace(":", "").replace("-", "")
        dest = config.BACKUPS_DIR / f"khub_backup_{ts}.db"
        with _lock:
            bcon = sqlite3.connect(str(dest))
            self.con.backup(bcon)
            bcon.close()
        # 顺带导出 jsonl 明文快照
        jsonl = config.BACKUPS_DIR / f"khub_records_{ts}.jsonl"
        rows = [
            json.dumps(self._row_to_record(r, False).to_dict(include_transcript=False), ensure_ascii=False)
            for r in self.con.execute("SELECT * FROM records ORDER BY updated_at DESC")
        ]
        jsonl.write_text("\n".join(rows) + "\n", encoding="utf-8")
        return str(dest)

    # ---------------------------------------------------------- Mindwtr GTD 信息处理引擎
    def _seed_gtd_defaults(self):
        from .gtd import DEFAULT_AREAS
        cnt = self.con.execute("SELECT COUNT(*) c FROM gtd_areas").fetchone()["c"]
        if cnt == 0:
            for idx, a in enumerate(DEFAULT_AREAS, 1):
                self.con.execute(
                    "INSERT OR IGNORE INTO gtd_areas(name,color,sort_order,created_at) VALUES(?,?,?,?)",
                    (a["name"], a["color"], idx, now_iso()),
                )

    def _bridge_workbench_to_gtd_once(self):
        done = self.con.execute("SELECT v FROM meta WHERE k='gtd_bridged_v1'").fetchone()
        if done:
            return
        rows = self.con.execute(
            "SELECT record_id, title, one_liner, summary, platform FROM records "
            "WHERE workbench_state IN ('inbox', 'active') AND NOT (source='codex-vocab' OR category='语言与词汇积累') "
            "ORDER BY updated_at DESC LIMIT 20"
        ).fetchall()
        for r in rows:
            exists = self.con.execute(
                "SELECT id FROM gtd_tasks WHERE record_id=? LIMIT 1", (r["record_id"],)
            ).fetchone()
            if not exists:
                self.con.execute(
                    "INSERT INTO gtd_tasks(title,notes,status,record_id,contexts_json,tags_json,priority,created_at,updated_at) "
                    "VALUES(?,?,?,?,?,?,?,?,?)",
                    (
                        r["title"] or r["record_id"],
                        r["one_liner"] or (r["summary"] or "")[:180],
                        "inbox",
                        r["record_id"],
                        json.dumps(["@电脑"], ensure_ascii=False),
                        json.dumps([r["platform"]], ensure_ascii=False),
                        "normal",
                        now_iso(),
                        now_iso(),
                    ),
                )
        self.con.execute("INSERT OR REPLACE INTO meta(k,v) VALUES('gtd_bridged_v1', ?)", (now_iso(),))
        self.con.commit()

    def _row_to_gtd_task(self, r: sqlite3.Row) -> dict:
        d = dict(r)
        d["contexts"] = json.loads(d.pop("contexts_json") or "[]")
        d["tags"] = json.loads(d.pop("tags_json") or "[]")
        d["is_focused"] = bool(d.get("is_focused"))
        return d

    def list_gtd_areas(self) -> list[dict]:
        return [dict(r) for r in self.con.execute("SELECT * FROM gtd_areas ORDER BY sort_order ASC, id ASC")]

    def add_gtd_area(self, name: str, color: str = "#2c5b6d") -> dict:
        name = (name or "").strip()
        if not name:
            raise ValueError("专注领域名称不能为空")
        with _lock:
            self.con.execute(
                "INSERT OR IGNORE INTO gtd_areas(name,color,created_at) VALUES(?,?,?)",
                (name, color or "#2c5b6d", now_iso()),
            )
            self.con.commit()
            row = self.con.execute("SELECT * FROM gtd_areas WHERE name=?", (name,)).fetchone()
            return dict(row)

    def list_gtd_projects(self, status: str | None = None) -> list[dict]:
        sql = "SELECT p.*, a.name AS area_name, a.color AS area_color FROM gtd_projects p LEFT JOIN gtd_areas a ON p.area_id=a.id WHERE 1=1"
        args = []
        if status and status != "all":
            sql += " AND p.status=?"
            args.append(status)
        sql += " ORDER BY CASE WHEN p.status='active' THEN 0 ELSE 1 END, p.updated_at DESC, p.id DESC"
        rows = [dict(r) for r in self.con.execute(sql, args)]
        for p in rows:
            c = self.con.execute(
                "SELECT COUNT(*) AS total, SUM(CASE WHEN status='done' THEN 1 ELSE 0 END) AS done, "
                "SUM(CASE WHEN status='next' THEN 1 ELSE 0 END) AS next_cnt "
                "FROM gtd_tasks WHERE project_id=? AND status != 'trash'",
                (p["id"],),
            ).fetchone()
            p["tasks_total"] = c["total"] or 0
            p["tasks_done"] = c["done"] or 0
            p["tasks_next"] = c["next_cnt"] or 0
        return rows

    def create_gtd_project(self, title: str, *, outcome: str = "", area_id: int | None = None,
                           mode: str = "sequential", record_id: str = "") -> dict:
        title = (title or "").strip()
        if not title:
            raise ValueError("项目名称不能为空")
        if mode not in ("sequential", "parallel"):
            mode = "sequential"
        now = now_iso()
        with _lock:
            cur = self.con.execute(
                "INSERT INTO gtd_projects(title,outcome,area_id,mode,status,record_id,created_at,updated_at) "
                "VALUES(?,?,?,?,'active',?,?,?)",
                (title, outcome or "", area_id, mode, record_id or "", now, now),
            )
            self.con.commit()
            pid = cur.lastrowid
        return next(p for p in self.list_gtd_projects("all") if p["id"] == pid)

    def update_gtd_project(self, project_id: int, patch: dict) -> dict | None:
        allowed = {"title", "outcome", "area_id", "mode", "status"}
        sets, args = [], []
        for k, v in patch.items():
            if k in allowed:
                sets.append(f"{k}=?")
                args.append(v)
        if not sets:
            return None
        sets.append("updated_at=?")
        args.append(now_iso())
        args.append(int(project_id))
        with _lock:
            self.con.execute(f"UPDATE gtd_projects SET {', '.join(sets)} WHERE id=?", args)
            self.con.commit()
        return next((p for p in self.list_gtd_projects("all") if p["id"] == int(project_id)), None)

    def list_gtd_tasks(self, *, status: str | None = None, project_id: int | None = None,
                       limit: int = 300) -> list[dict]:
        sql = (
            "SELECT t.*, r.title AS record_title, r.platform AS record_platform, r.density_score AS record_score "
            "FROM gtd_tasks t LEFT JOIN records r ON t.record_id=r.record_id WHERE 1=1"
        )
        args = []
        if status and status != "all":
            sql += " AND t.status=?"
            args.append(status)
        else:
            sql += " AND t.status != 'trash'"
        if project_id is not None:
            sql += " AND t.project_id=?"
            args.append(int(project_id))
        sql += " ORDER BY t.sort_order ASC, t.id DESC LIMIT ?"
        args.append(limit)
        return [self._row_to_gtd_task(r) for r in self.con.execute(sql, args)]

    def create_gtd_task(self, title: str, *, notes: str = "", status: str = "inbox",
                        project_id: int | None = None, area_id: int | None = None,
                        record_id: str = "", contexts: list[str] | None = None,
                        tags: list[str] | None = None, priority: str = "medium",
                        energy_level: str = "medium",
                        due_date: str = "", waiting_for: str = "", is_focused: bool = False,
                        est_minutes: int = 15, sort_order: int = 0) -> dict:
        from .gtd import GTD_STATUSES
        title = (title or "").strip()
        if not title:
            raise ValueError("任务标题不能为空")
        if status not in GTD_STATUSES:
            status = "inbox"
        now = now_iso()
        with _lock:
            cur = self.con.execute(
                "INSERT INTO gtd_tasks(title,notes,status,project_id,area_id,record_id,contexts_json,tags_json,"
                "priority,energy_level,due_date,waiting_for,is_focused,est_minutes,sort_order,created_at,updated_at,done_at) "
                "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    title, notes or "", status, project_id, area_id, record_id or "",
                    json.dumps(contexts or [], ensure_ascii=False),
                    json.dumps(tags or [], ensure_ascii=False),
                    priority or "medium", energy_level or "medium", due_date or "", waiting_for or "",
                    1 if is_focused else 0, int(est_minutes or 15), int(sort_order or 0),
                    now, now, now if status == "done" else None,
                ),
            )
            self.con.commit()
            tid = cur.lastrowid
        row = self.con.execute(
            "SELECT t.*, r.title AS record_title, r.platform AS record_platform, r.density_score AS record_score "
            "FROM gtd_tasks t LEFT JOIN records r ON t.record_id=r.record_id WHERE t.id=?",
            (tid,),
        ).fetchone()
        return self._row_to_gtd_task(row)

    def update_gtd_task(self, task_id: int, patch: dict) -> dict | None:
        sets, args = [], []
        scalar = {"title", "notes", "status", "project_id", "area_id", "record_id",
                  "priority", "energy_level", "due_date", "waiting_for", "est_minutes", "sort_order"}
        for k, v in patch.items():
            if k in scalar:
                sets.append(f"{k}=?")
                args.append(v)
            elif k == "contexts":
                sets.append("contexts_json=?")
                args.append(json.dumps(v or [], ensure_ascii=False))
            elif k == "tags":
                sets.append("tags_json=?")
                args.append(json.dumps(v or [], ensure_ascii=False))
            elif k == "is_focused":
                sets.append("is_focused=?")
                args.append(1 if v else 0)
        if not sets:
            return None
        if patch.get("status") == "done":
            sets.append("done_at=?")
            args.append(now_iso())
        elif "status" in patch and patch.get("status") != "done":
            sets.append("done_at=NULL")
        sets.append("updated_at=?")
        args.append(now_iso())
        args.append(int(task_id))
        with _lock:
            self.con.execute(f"UPDATE gtd_tasks SET {', '.join(sets)} WHERE id=?", args)
            self.con.commit()
        row = self.con.execute(
            "SELECT t.*, r.title AS record_title, r.platform AS record_platform, r.density_score AS record_score "
            "FROM gtd_tasks t LEFT JOIN records r ON t.record_id=r.record_id WHERE t.id=?",
            (int(task_id),),
        ).fetchone()
        return self._row_to_gtd_task(row) if row else None

    def delete_gtd_task(self, task_id: int) -> bool:
        with _lock:
            cur = self.con.execute("DELETE FROM gtd_tasks WHERE id=?", (int(task_id),))
            self.con.commit()
            return cur.rowcount > 0

    def _build_rich_task_notes(self, rec: Record) -> str:
        """为 GTD 待办生成完整、不截断的上下文说明（摘要 + 全部要点 + 提及工具 + 步骤 + 原链接）。"""
        parts = []
        if rec.summary:
            parts.append(f"【核心摘要】{rec.summary}")
        elif rec.one_liner:
            parts.append(f"【核心结论】{rec.one_liner}")
        if rec.key_points:
            parts.append("【关键要点】\n" + "\n".join(f"· {p}" for p in rec.key_points))
        note = (rec.extra or {}).get("note") or {}
        tools = note.get("tools") or []
        if tools:
            parts.append("【涉及工具/网站】\n" + "\n".join(f"· {t.get('name', '')}：{t.get('use', '')}" for t in tools if isinstance(t, dict)))
        steps = note.get("steps") or []
        if steps:
            parts.append("【参考步骤】\n" + "\n".join(f"{i}. {s}" for i, s in enumerate(steps, 1)))
        if not parts and rec.transcript:
            parts.append(rec.transcript[:450])
        if rec.source_url:
            parts.append(f"原出处：{rec.source_url}")
        return "\n\n".join(parts)

    def send_record_to_gtd_inbox(self, record_id: str) -> dict:
        rec = self.get(record_id, with_segments=False)
        if not rec:
            raise ValueError(f"记录不存在：{record_id}")
        rich_notes = self._build_rich_task_notes(rec)
        existing = self.con.execute(
            "SELECT id FROM gtd_tasks WHERE record_id=? AND status NOT IN ('done','trash') LIMIT 1",
            (record_id,),
        ).fetchone()
        if existing:
            self.update_gtd_task(existing["id"], {"notes": rich_notes})
            row = self.con.execute(
                "SELECT t.*, r.title AS record_title, r.platform AS record_platform, r.density_score AS record_score "
                "FROM gtd_tasks t LEFT JOIN records r ON t.record_id=r.record_id WHERE t.id=?",
                (existing["id"],),
            ).fetchone()
            return self._row_to_gtd_task(row)
        clean_t = re.sub(r"[#@]\S+", "", rec.title or rec.record_id).strip()
        if len(clean_t) > 36:
            clean_t = clean_t[:36] + "…"
        return self.create_gtd_task(
            title=clean_t or rec.record_id,
            notes=rich_notes,
            status="inbox",
            record_id=rec.record_id,
            contexts=["@电脑"],
            tags=[rec.platform] + (rec.tags[:2] if rec.tags else []),
        )

    def push_record_steps_to_gtd_project(self, record_id: str, mode: str = "sequential") -> dict:
        """把 5:5 工作台里 AI 拆解出的 SOP 步骤一键转化为 Mindwtr GTD 串行/并行项目！"""
        rec = self.get(record_id, with_segments=False)
        if not rec:
            raise ValueError(f"记录不存在：{record_id}")
        steps = self.list_action_steps(record_id)
        proj = self.create_gtd_project(
            title=rec.title[:40] or rec.record_id,
            outcome=rec.one_liner or "将知识转化为落地实践成果",
            mode=mode,
            record_id=record_id,
        )
        created = []
        if steps:
            for idx, st in enumerate(steps, 1):
                t = self.create_gtd_task(
                    title=st["title"],
                    notes=st.get("detail") or "",
                    status="done" if st["status"] == "done" else "next",
                    project_id=proj["id"],
                    record_id=record_id,
                    contexts=["@电脑"],
                    sort_order=idx,
                )
                created.append(t)
        else:
            t = self.create_gtd_task(
                title=f"拆解并实践：{rec.title[:30]}",
                status="next",
                project_id=proj["id"],
                record_id=record_id,
                contexts=["@电脑"],
                sort_order=1,
            )
            created.append(t)
        return {"project": proj, "tasks_created": len(created)}

    def save_gtd_review(self, notes: str = "") -> dict:
        ov = self.gtd_overview()
        with _lock:
            cur = self.con.execute(
                "INSERT INTO gtd_reviews(notes,stats_json,created_at) VALUES(?,?,?)",
                (notes or "", json.dumps(ov["counts"], ensure_ascii=False), now_iso()),
            )
            self.con.commit()
            rid = cur.lastrowid
        r = self.con.execute("SELECT * FROM gtd_reviews WHERE id=?", (rid,)).fetchone()
        d = dict(r)
        d["stats"] = json.loads(d.pop("stats_json") or "{}")
        return d

    def gtd_overview(self, context_filter: str = "", area_id: int | None = None,
                     energy_filter: str = "") -> dict:
        from .gtd import DEFAULT_CONTEXTS, compute_focus_tasks
        areas = self.list_gtd_areas()
        projects = self.list_gtd_projects("all")
        proj_map = {p["id"]: p for p in projects}
        all_tasks = self.list_gtd_tasks(status="all", limit=500)

        inbox = [t for t in all_tasks if t["status"] == "inbox"]
        focus = compute_focus_tasks(
            all_tasks, proj_map,
            context_filter=context_filter, area_id=area_id, energy_filter=energy_filter,
        )
        waiting = [t for t in all_tasks if t["status"] == "waiting"]
        someday = [t for t in all_tasks if t["status"] == "someday"]
        done_recent = [t for t in all_tasks if t["status"] == "done"][:25]

        # 巡检无下一步行动的活跃项目（Mindwtr 周回顾核心提醒！）
        stalled_projects = [p for p in projects if p["status"] == "active" and p["tasks_next"] == 0]

        used_ctxs = set(DEFAULT_CONTEXTS)
        for t in all_tasks:
            for c in t.get("contexts") or []:
                used_ctxs.add(c)

        last_rev = self.con.execute("SELECT * FROM gtd_reviews ORDER BY id DESC LIMIT 1").fetchone()
        return {
            "areas": areas,
            "projects": projects,
            "stalled_projects": stalled_projects,
            "contexts": sorted(used_ctxs),
            "inbox": inbox,
            "focus": focus,
            "waiting": waiting,
            "someday": someday,
            "done_recent": done_recent,
            "last_review": dict(last_rev) if last_rev else None,
            "counts": {
                "inbox": len(inbox),
                "focus": len(focus),
                "waiting": len(waiting),
                "someday": len(someday),
                "projects_active": sum(1 for p in projects if p["status"] == "active"),
                "stalled_projects": len(stalled_projects),
                "done": len(done_recent),
            },
        }

    # ---------------------------------------------------------- 闲鱼监控与挂牌快照
    def list_xianyu_watches(self, status: str | None = None) -> list[dict]:
        sql = "SELECT * FROM xianyu_watches WHERE 1=1"
        args = []
        if status and status != "all":
            sql += " AND status=?"
            args.append(status)
        sql += " ORDER BY CASE WHEN status='matched' THEN 0 WHEN status='watching' THEN 1 ELSE 2 END, updated_at DESC"
        rows = [dict(r) for r in self.con.execute(sql, args)]
        for w in rows:
            snaps = [
                dict(s)
                for s in self.con.execute(
                    "SELECT * FROM xianyu_snapshots WHERE watch_id=? ORDER BY id DESC LIMIT 10",
                    (w["id"],),
                )
            ]
            w["snapshots"] = snaps
        return rows

    def create_xianyu_watch(
        self,
        title: str,
        *,
        keyword: str = "",
        source_url: str = "",
        target_price: float | None = None,
        current_price: float | None = None,
        condition_req: str = "",
        spec_notes: str = "",
        record_id: str = "",
    ) -> dict:
        now = now_iso()
        with _lock:
            cur = self.con.execute(
                "INSERT INTO xianyu_watches(title,keyword,source_url,target_price,current_price,"
                "condition_req,spec_notes,status,record_id,last_checked_at,created_at,updated_at) "
                "VALUES(?,?,?,?,?,?,?,'watching',?,?,?,?)",
                (
                    title.strip(), keyword or title.strip(), source_url or "",
                    target_price, current_price, condition_req or "", spec_notes or "",
                    record_id or "", now, now, now,
                ),
            )
            self.con.commit()
            wid = cur.lastrowid
        return next(w for w in self.list_xianyu_watches("all") if w["id"] == wid)

    def update_xianyu_watch(self, watch_id: int, patch: dict) -> dict | None:
        allowed = {"title", "keyword", "source_url", "target_price", "current_price",
                   "condition_req", "spec_notes", "status", "match_reason"}
        sets, args = [], []
        for k, v in patch.items():
            if k in allowed:
                sets.append(f"{k}=?")
                args.append(v)
        if not sets:
            return None
        sets.append("updated_at=?")
        args.append(now_iso())
        args.append(int(watch_id))
        with _lock:
            self.con.execute(f"UPDATE xianyu_watches SET {', '.join(sets)} WHERE id=?", args)
            self.con.commit()
        return next((w for w in self.list_xianyu_watches("all") if w["id"] == int(watch_id)), None)

    def delete_xianyu_watch(self, watch_id: int) -> bool:
        with _lock:
            self.con.execute("DELETE FROM xianyu_snapshots WHERE watch_id=?", (int(watch_id),))
            cur = self.con.execute("DELETE FROM xianyu_watches WHERE id=?", (int(watch_id),))
            self.con.commit()
            return cur.rowcount > 0

    def add_xianyu_snapshot(
        self,
        watch_id: int,
        *,
        title: str = "",
        price: float | None = None,
        condition_text: str = "",
        spec_text: str = "",
        source_url: str = "",
    ) -> dict:
        from .xianyu import evaluate_watch_match
        w = next((x for x in self.list_xianyu_watches("all") if x["id"] == int(watch_id)), None)
        if not w:
            raise ValueError(f"闲鱼监控项不存在：{watch_id}")

        text_blob = f"{title} {condition_text} {spec_text}"
        matched, reason = evaluate_watch_match(w, price, text_blob)
        now = now_iso()

        with _lock:
            self.con.execute(
                "INSERT INTO xianyu_snapshots(watch_id,title,price,condition_text,spec_text,source_url,matched,match_reason,observed_at) "
                "VALUES(?,?,?,?,?,?,?,?,?)",
                (
                    int(watch_id), title or w["title"], price, condition_text or "",
                    spec_text or "", source_url or w.get("source_url") or "",
                    1 if matched else 0, reason, now,
                ),
            )
            new_status = "matched" if matched else (w["status"] if w["status"] == "closed" else "watching")
            self.con.execute(
                "UPDATE xianyu_watches SET current_price=COALESCE(?, current_price), status=?, match_reason=?, "
                "last_checked_at=?, updated_at=? WHERE id=?",
                (price, new_status, reason if matched else w.get("match_reason", ""), now, now, int(watch_id)),
            )
            self.con.commit()

        # 命中条件时自动写入一条高优 Mindwtr GTD 提醒任务！
        if matched:
            self.create_gtd_task(
                title=f"闲鱼好价命中：{w['title']}（¥{price:g}）" if price is not None else f"闲鱼条件命中：{w['title']}",
                notes=f"{reason}\n原链接：{source_url or w.get('source_url') or '见闲鱼监控面板'}",
                status="next",
                record_id=w.get("record_id") or "",
                contexts=["@手机"],
                tags=["闲鱼监控"],
                priority="high",
                energy_level="low",
                is_focused=True,
                est_minutes=5,
            )
        return next(x for x in self.list_xianyu_watches("all") if x["id"] == int(watch_id))
