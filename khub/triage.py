# -*- coding: utf-8 -*-
"""SQLite staging area for two-stage content triage and explicit ingest choices."""
from __future__ import annotations

import itertools
import json
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime, timezone

from . import config

_STATUSES = {"pending", "selected", "ingested", "ignored"}
_FIELDS = "title author preview_text cover_url source_url published_at media_type duration_sec".split()
_SP_SEQ = itertools.count(1)
_SOURCE_ALIAS = {
    "bilibili_fav": "bilibili_favorites",
    "bilibili_favorites": "bilibili_favorites",
    "bilibili_toview": "bilibili_toview",
    "douyin_dm": "douyin_dm",
    "douyin_collection": "douyin_collection",
    "douyin_like": "douyin_like",
    "x_bookmarks": "x_bookmarks",
    "fb_saved": "facebook_saved",
    "facebook_saved": "facebook_saved",
    "youtube_rss": "youtube_rss",
    "youtube_playlist": "youtube_playlist",
    "xhs_fav": "xiaohongshu_favorites",
    "zhihu_fav": "zhihu_favorites",
    "email": "email_imap",
    "feishu_group": "feishu_group",
}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class TriageStore:
    def __init__(self, db_path=None, connection: sqlite3.Connection | None = None):
        if isinstance(db_path, sqlite3.Connection):
            connection = db_path
        self._owns = connection is None
        self._lock = threading.RLock()
        if self._owns and db_path is None:
            config.DATA_DIR.mkdir(parents=True, exist_ok=True)
            db_path = config.DATA_DIR / "triage.sqlite3"
        self.conn = connection or sqlite3.connect(db_path, timeout=30, check_same_thread=False)
        if self._owns and str(db_path) != ":memory:":
            try:
                self.conn.execute("PRAGMA journal_mode=WAL")
                self.conn.execute("PRAGMA synchronous=NORMAL")
            except sqlite3.OperationalError:
                pass
        with self._transaction():
            self.conn.execute(
                """CREATE TABLE IF NOT EXISTS triage_containers(
                container_id TEXT PRIMARY KEY, platform TEXT, container_kind TEXT, title TEXT,
                subtitle TEXT, item_count INTEGER, meta_json TEXT, updated_at TEXT)"""
            )
            self.conn.execute(
                """CREATE TABLE IF NOT EXISTS triage_items(
                item_key TEXT PRIMARY KEY, container_id TEXT, platform TEXT, title TEXT,
                author TEXT, preview_text TEXT, cover_url TEXT, source_url TEXT, published_at TEXT,
                media_type TEXT, duration_sec REAL, status TEXT DEFAULT 'pending',
                record_id TEXT DEFAULT '', raw_meta_json TEXT, created_at TEXT, updated_at TEXT)"""
            )
            self.conn.execute("CREATE INDEX IF NOT EXISTS triage_by_container ON triage_items(container_id,status)")

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        self.close()

    @contextmanager
    def _transaction(self):
        with self._lock:
            sp = f"triage_sp_{next(_SP_SEQ)}"
            self.conn.execute(f"SAVEPOINT {sp}")
            try:
                yield
            except BaseException:
                self.conn.execute(f"ROLLBACK TO {sp}")
                self.conn.execute(f"RELEASE {sp}")
                raise
            else:
                self.conn.execute(f"RELEASE {sp}")
                if not self.conn.in_transaction:
                    return
                if self._owns:
                    self.conn.commit()

    def close(self):
        if self._owns and getattr(self, "conn", None) is not None:
            try:
                self.conn.close()
            finally:
                self.conn = None

    def _rows(self, sql: str, args=()) -> list[dict]:
        with self._lock:
            cursor = self.conn.execute(sql, args)
            names = [col[0] for col in cursor.description]
            return [dict(zip(names, row)) for row in cursor]

    def upsert_container(
        self,
        container_id: str,
        platform: str,
        container_kind: str,
        title: str,
        subtitle: str = "",
        item_count: int = 0,
        meta: dict | None = None,
    ):
        with self._transaction():
            self.conn.execute(
                """INSERT INTO triage_containers VALUES(?,?,?,?,?,?,?,?)
                ON CONFLICT(container_id) DO UPDATE SET platform=excluded.platform,
                container_kind=excluded.container_kind,title=excluded.title,subtitle=excluded.subtitle,
                item_count=excluded.item_count,meta_json=excluded.meta_json,updated_at=excluded.updated_at""",
                (
                    container_id,
                    platform,
                    container_kind,
                    title,
                    subtitle,
                    int(item_count),
                    json.dumps(meta or {}, ensure_ascii=False),
                    _now(),
                ),
            )

    def get_container(self, container_id: str) -> dict | None:
        rows = self._rows("SELECT * FROM triage_containers WHERE container_id=?", (container_id,))
        return rows[0] if rows else None

    def list_containers(self, platform: str | None = None, container_kind: str | None = None) -> list[dict]:
        return self._rows(
            """SELECT * FROM triage_containers WHERE (? IS NULL OR platform=?)
            AND (? IS NULL OR container_kind=?) ORDER BY title,container_id""",
            (platform, platform, container_kind, container_kind),
        )

    def delete_container(self, container_id: str) -> bool:
        with self._transaction():
            self.conn.execute("DELETE FROM triage_items WHERE container_id=?", (container_id,))
            cur = self.conn.execute("DELETE FROM triage_containers WHERE container_id=?", (container_id,))
            return cur.rowcount > 0

    def upsert_items(self, container_id: str, items: list[dict]):
        now = _now()
        with self._transaction():
            parent = self.conn.execute(
                "SELECT platform FROM triage_containers WHERE container_id=?", (container_id,)
            ).fetchone()
            if parent is None:
                raise KeyError(container_id)
            fields = _FIELDS + ["raw_meta_json", "updated_at"]
            updates = ",".join(f"{k}=excluded.{k}" for k in fields)
            sql = (
                f"INSERT INTO triage_items(item_key,container_id,platform,created_at,{','.join(fields)}) "
                f"VALUES({','.join('?' for _ in range(4 + len(fields)))}) "
                f"ON CONFLICT(item_key) DO UPDATE SET {updates} WHERE container_id=excluded.container_id"
            )
            for item in items:
                key = item.get("item_key") or f"{container_id}:{item['source_url']}"
                values = [item.get(k, None if k == "duration_sec" else "") for k in _FIELDS]
                raw = item.get("raw_meta_json") or json.dumps(item.get("raw_meta", {}), ensure_ascii=False)
                if not self.conn.execute(sql, (key, container_id, parent[0], now, *values, raw, now)).rowcount:
                    raise ValueError(f"item_key belongs to another container: {key}")

    def list_items(
        self,
        container_id: str | None = None,
        status: str | None = None,
        limit: int = 100,
    ) -> list[dict]:
        return self._rows(
            """SELECT * FROM triage_items WHERE (? IS NULL OR container_id=?)
            AND (? IS NULL OR status=?) ORDER BY created_at DESC,rowid LIMIT ?""",
            (container_id, container_id, status, status, max(0, int(limit))),
        )

    def mark_items_status(self, item_keys: list[str], status: str, record_id: str = ""):
        if status not in _STATUSES:
            raise ValueError(status)
        now = _now()
        with self._transaction():
            self.conn.executemany(
                "UPDATE triage_items SET status=?,record_id=?,updated_at=? WHERE item_key=?",
                [(status, record_id, now, k) for k in item_keys],
            )

    def summary_counts(self) -> dict:
        containers = self.conn.execute("SELECT COUNT(*) FROM triage_containers").fetchone()[0]
        rows = self._rows("SELECT status, COUNT(*) AS cnt FROM triage_items GROUP BY status")
        by_status = {r["status"]: r["cnt"] for r in rows}
        return {"containers": containers, "by_status": by_status, "total_items": sum(by_status.values())}

    def export_selected_for_ingest(self, item_keys: list[str]) -> list[dict]:
        rows = []
        with self._transaction():
            for key in dict.fromkeys(item_keys):
                for row in self._rows(
                    """SELECT i.*,c.title AS container_title, c.container_kind AS container_kind
                    FROM triage_items i JOIN triage_containers c USING(container_id)
                    WHERE item_key=? AND status='selected'""",
                    (key,),
                ):
                    raw_src = row["container_id"].partition(":")[0]
                    row["source"] = _SOURCE_ALIAS.get(raw_src, raw_src)
                    row["source_sub"] = row["container_title"]
                    row["idempotency_key"] = f"triage:{row['item_key']}"
                    rows.append(row)
        return rows

    def ingest_selected(self, item_keys: list[str], ingest_fn) -> dict:
        """Execute ingest per selected item with partial-failure isolation."""
        exported = self.export_selected_for_ingest(item_keys)
        ok = []
        failed = []
        for item in exported:
            key = item["item_key"]
            try:
                res = ingest_fn(item)
                rid = res.get("record_id", "") if isinstance(res, dict) else getattr(res, "record_id", "")
                self.mark_items_status([key], "ingested", record_id=str(rid or ""))
                ok.append({"item_key": key, "record_id": str(rid or ""), "title": item.get("title", "")})
            except Exception as exc:
                err = f"{type(exc).__name__}: {exc}"
                try:
                    raw = json.loads(item.get("raw_meta_json") or "{}")
                    if not isinstance(raw, dict):
                        raw = {}
                except Exception:
                    raw = {}
                raw["last_error"] = err
                with self._transaction():
                    self.conn.execute(
                        "UPDATE triage_items SET raw_meta_json=?, updated_at=? WHERE item_key=?",
                        (json.dumps(raw, ensure_ascii=False), _now(), key),
                    )
                failed.append({"item_key": key, "title": item.get("title", ""), "error": err})
        return {"ok": ok, "failed": failed}
