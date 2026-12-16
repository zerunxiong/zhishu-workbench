# -*- coding: utf-8 -*-
"""V2.1 大规模性能压测（1,000 条）、/api/ping 毫秒响应回归、安全边界与 SQLite 备份完整性测试。

所有测试均在 TemporaryDirectory 中隔离运行，绝不触碰任何生产数据目录。
"""
import http.client
import json
import os
import sqlite3
import sys
import threading
import time
import unittest
import unittest.mock
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = str(Path(__file__).resolve().parents[2])
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from khub import config, server
from khub.schema import CONTENT_TYPES, Record
from khub.store import Store

PLATFORMS = ("douyin", "bilibili", "xiaohongshu", "zhihu", "x")
TIERS = ("high", "medium", "unrated", "low")
CONTENT_TYPE_KEYS = tuple(CONTENT_TYPES.keys())
WORKBENCH_STATES = ("none", "inbox", "active", "archived")
EMOJIS = ("🚀", "🔥", "🧠", "⚡", "📌", "🎯", "🛠️", "💡")
TOPIC_SNIPPETS = (
    ("架构拆解与数据流优化", "Architecture & Dataflow Pipeline", "AI与编程"),
    ("知识管理与第二大脑方法论", "Second Brain Knowledge Graph", "研究方法论"),
    ("跨端同步与低延迟工程实践", "Cross-Platform Sync Engineering", "效率工具"),
    ("认知升级与商业逻辑复盘", "Mental Models & Business Logic", "商业逻辑"),
    ("多模态视觉提取与关键帧脱水", "Multimodal Keyframe Extraction", "AI与编程"),
)

# 1x1 valid PNG bytes for verifying normal asset serving alongside traversal blocking
TINY_PNG = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
    b"\x08\x06\x00\x00\x00\x1f\x15\xc4\x89\x00\x00\x00\rIDATx\x9cc\xf8\xff"
    b"\xff?\x00\x05\xfe\x02\xfeA\xe2\x1b\x99\x00\x00\x00\x00IEND\xaeB`\x82"
)


class V21SecurityAndScaleTests(unittest.TestCase):
    TOTAL_RECORDS = 1000
    PER_PLATFORM = 200
    PING_BUDGET_MS = 150.0
    QUERY_BUDGET_MS = 500.0

    @classmethod
    def setUpClass(cls):
        cls._tmp = TemporaryDirectory(prefix="zhishu_v21_scale_")
        cls.td = Path(cls._tmp.name)

        cls._saved_cfg = {
            "DATA_DIR": config.DATA_DIR,
            "DB_PATH": config.DB_PATH,
            "SETTINGS_PATH": config.SETTINGS_PATH,
            "MEDIA_DIR": config.MEDIA_DIR,
            "INBOX_DIR": config.INBOX_DIR,
            "INBOX_DONE_DIR": config.INBOX_DONE_DIR,
            "INBOX_FAILED_DIR": config.INBOX_FAILED_DIR,
            "VAULT_DIR": config.VAULT_DIR,
            "VAULT_ASSETS_DIR": config.VAULT_ASSETS_DIR,
            "DOCS_DIR": config.DOCS_DIR,
            "TOPICS_DIR": config.TOPICS_DIR,
            "DELIVERABLES_DIR": config.DELIVERABLES_DIR,
            "BACKUPS_DIR": config.BACKUPS_DIR,
            "BILI_BROWSER_DIR": config.BILI_BROWSER_DIR,
            "SOCIAL_BROWSER_DIR": config.SOCIAL_BROWSER_DIR,
            "X_BROWSER_DIR": config.X_BROWSER_DIR,
            "FB_BROWSER_DIR": config.FB_BROWSER_DIR,
            "ZHIHU_BROWSER_DIR": config.ZHIHU_BROWSER_DIR,
            "APP_WINDOW_DIR": config.APP_WINDOW_DIR,
            "LOG_PATH": config.LOG_PATH,
            "LEGACY_MKB_DB": config.LEGACY_MKB_DB,
            "LEGACY_MKB_SETTINGS": config.LEGACY_MKB_SETTINGS,
            "LEGACY_DY_SETTINGS": config.LEGACY_DY_SETTINGS,
        }
        config.DATA_DIR = cls.td
        config.DB_PATH = cls.td / "khub.db"
        config.SETTINGS_PATH = cls.td / "settings.json"
        config.MEDIA_DIR = cls.td / "media"
        config.INBOX_DIR = cls.td / "inbox"
        config.INBOX_DONE_DIR = cls.td / "inbox" / "done"
        config.INBOX_FAILED_DIR = cls.td / "inbox" / "failed"
        config.VAULT_DIR = cls.td / "vault"
        config.VAULT_ASSETS_DIR = cls.td / "vault" / "assets"
        config.DOCS_DIR = cls.td / "vault" / "docs"
        config.TOPICS_DIR = cls.td / "vault" / "topics"
        config.DELIVERABLES_DIR = cls.td / "vault" / "deliverables"
        config.BACKUPS_DIR = cls.td / "backups"
        config.BILI_BROWSER_DIR = cls.td / "browser_bili"
        config.SOCIAL_BROWSER_DIR = cls.td / "browser_xhs"
        config.X_BROWSER_DIR = cls.td / "browser_x"
        config.FB_BROWSER_DIR = cls.td / "browser_fb"
        config.ZHIHU_BROWSER_DIR = cls.td / "browser_zhihu"
        config.APP_WINDOW_DIR = cls.td / "app_window"
        config.LOG_PATH = cls.td / "server.log"
        config.LEGACY_MKB_DB = cls.td / "missing_legacy.db"
        config.LEGACY_MKB_SETTINGS = cls.td / "missing_mkb.json"
        config.LEGACY_DY_SETTINGS = cls.td / "missing_dy.json"
        config.ensure_dirs()

        cls._saved_env = {
            "KHUB_DATA_DIR": os.environ.get("KHUB_DATA_DIR"),
            "ZHISHU_IPC_TOKEN": os.environ.get("ZHISHU_IPC_TOKEN"),
            "ZHISHU_HANDSHAKE_FILE": os.environ.get("ZHISHU_HANDSHAKE_FILE"),
        }
        os.environ["KHUB_DATA_DIR"] = str(cls.td)

        cls._saved_srv = (
            server._actual_port,
            server._actual_lan_access,
            server._httpd,
            server._ipc_token,
            server._handshake_file,
        )

        # Populate 1,000 cross-platform bilingual + Emoji records in isolated SQLite DB
        cls.store = Store(db_path=config.DB_PATH, auto_migrate_legacy=False, seed_demo=False)
        cls._seed_1000_records(cls.store)

        # Seed one valid vault asset to confirm legitimate asset serving works
        valid_asset_dir = config.VAULT_ASSETS_DIR / "valid_rec"
        valid_asset_dir.mkdir(parents=True, exist_ok=True)
        (valid_asset_dir / "frame_01.png").write_bytes(TINY_PNG)

        # Save server settings: loopback only, no background polling, no clipboard auto-tick noise
        config.save_settings({
            "lan_access": False,
            "poll_minutes": 0,
            "channels": {"folder_watch": False},
            "cloud_mobile": {"clipboard_sync": {"enabled": False}},
        })

        # Launch real temporary HTTP server against the 1,000-record database
        cls.ipc_token = "v21_sec_token_" + ("a9b8c7d6e5f4" * 4)
        cls.hs_path = cls.td / "zhishu_v21_handshake.json"
        os.environ["ZHISHU_IPC_TOKEN"] = cls.ipc_token
        os.environ["ZHISHU_HANDSHAKE_FILE"] = str(cls.hs_path)

        cls._exit_patcher = unittest.mock.patch(
            "os._exit", side_effect=AssertionError("os._exit must never be called")
        )
        cls._exit_patcher.start()

        cls._srv_thread = threading.Thread(
            target=server.run_server,
            kwargs={"port": 0, "open_window": False},
            daemon=True,
        )
        cls._srv_thread.start()
        cls.handshake = cls._wait_handshake(cls.hs_path)
        cls.port = int(cls.handshake["port"])

    @classmethod
    def tearDownClass(cls):
        try:
            if getattr(cls, "port", 0) > 0:
                try:
                    cls._raw_http(
                        "POST",
                        "/api/shutdown",
                        headers={
                            "X-Zhishu-Token": cls.ipc_token,
                            "Content-Type": "application/json",
                        },
                        body=b"{}",
                    )
                except Exception:
                    pass
            if getattr(cls, "_srv_thread", None) is not None:
                cls._srv_thread.join(timeout=5.0)
        finally:
            if server._httpd is not None:
                try:
                    server._httpd.shutdown()
                except Exception:
                    pass
                try:
                    server._httpd.server_close()
                except Exception:
                    pass
            server._stop_event.set()
            server._wake.set()
            server.close_all_stores()
            if getattr(cls, "store", None) is not None:
                try:
                    cls.store.con.close()
                except Exception:
                    pass
            if getattr(cls, "_exit_patcher", None) is not None:
                cls._exit_patcher.stop()

            for k, val in cls._saved_env.items():
                if val is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = val

            (
                server._actual_port,
                server._actual_lan_access,
                server._httpd,
                server._ipc_token,
                server._handshake_file,
            ) = cls._saved_srv
            server._stop_event.clear()

            for k, v in cls._saved_cfg.items():
                setattr(config, k, v)

            cls._tmp.cleanup()

    @classmethod
    def _seed_1000_records(cls, st: Store):
        """Insert 1,000 records across 5 platforms with Chinese, English, and Emoji."""
        t0 = time.perf_counter()
        # Use a single transaction around bulk SQL inserts via Store schema + FTS
        # while verifying Store.upsert() on sample records first for full path coverage.
        direct_upsert_count = 20
        batch_records = []
        batch_fts = []

        for i in range(cls.TOTAL_RECORDS):
            plat = PLATFORMS[i % len(PLATFORMS)]
            tier = TIERS[i % len(TIERS)]
            ctype = CONTENT_TYPE_KEYS[i % len(CONTENT_TYPE_KEYS)]
            wb = WORKBENCH_STATES[i % len(WORKBENCH_STATES)]
            emoji = EMOJIS[i % len(EMOJIS)]
            zh_topic, en_topic, category = TOPIC_SNIPPETS[i % len(TOPIC_SNIPPETS)]

            rid = f"{plat}_v21_{i:04d}"
            extra_needle = ""
            if i == 42:
                extra_needle = " 量子记忆拓扑引擎"
            elif i == 512:
                extra_needle = " HyperGraphVectorIndex"
            elif i == 987:
                extra_needle = " 🛸星际知识图谱Alpha999"

            title = f"{emoji} [{plat.upper()}] {zh_topic} / {en_topic} #{i:04d}{extra_needle}"
            author = f"创作者_{plat}_{i % 37} ✨"
            one_liner = f"{emoji} 核心结论#{i:04d}：{zh_topic}提升工程效率 {60 + (i % 40)}%"
            summary = (
                f"第 {i:04d} 条跨平台实测样本（{plat}）：结合 {en_topic} 与 {zh_topic}，"
                f"验证中英混排和 Emoji {emoji} 持久化检索无损性。{extra_needle}"
            )
            transcript = (
                f"[{plat}] Segment #{i:04d}: 今天聊聊 {zh_topic} ({en_topic}) {emoji}，"
                f"关键工程指标包括延迟控制、本地 SQLite FTS5 检索与备份完整性。{extra_needle}"
            )
            tags = [plat, category, f"batch_{i // 100}", f"{emoji}V21"]
            score = {"high": 88, "medium": 64, "unrated": 50, "low": 12}[tier]
            ts = f"2026-12-{(i % 28) + 1:02d}T{(i % 24):02d}:{(i % 60):02d}:00"

            rec = Record(
                record_id=rid,
                platform=plat,
                platform_id=f"pid_{i:04d}",
                source_url=f"https://example.invalid/{plat}/item/{i:04d}",
                title=title,
                author=author,
                duration_sec=float(30 + (i % 600)),
                media_type="video" if plat in ("douyin", "bilibili") else "article",
                status="text",
                text_source="subtitle",
                density_score=score,
                density_tier=tier,
                noise_reason="低密度样本" if tier == "low" else "",
                content_type=ctype,
                horizon_dim="breadth" if i % 3 == 0 else "depth",
                one_liner=one_liner,
                category=category,
                tags=tags,
                summary=summary,
                key_points=[f"要点A-{i:04d}: {zh_topic}", f"PointB-{i:04d}: {en_topic} {emoji}"],
                suggested_actions=[{"kind": "verify", "label": "核查验证", "prompt": "核查核心结论"}],
                workbench_state=wb,
                starred=(i % 10 == 0),
                transcript=transcript,
                engine="v21_scale_bench",
                source="scale_test",
                extra={"seq": i, "emoji": emoji, "lang": "zh-en"},
                created_at=ts,
                updated_at=ts,
            )

            if i < direct_upsert_count:
                st.upsert(rec, write_md=False)
            else:
                batch_records.append((
                    rec.record_id, rec.platform, rec.platform_id, rec.source_url,
                    rec.title, rec.author, rec.duration_sec, rec.media_type,
                    rec.status, rec.text_source, int(rec.density_score),
                    rec.density_tier, rec.noise_reason, rec.content_type, rec.horizon_dim,
                    rec.one_liner, rec.category, json.dumps(rec.tags, ensure_ascii=False),
                    rec.summary, json.dumps(rec.key_points, ensure_ascii=False),
                    json.dumps(rec.suggested_actions, ensure_ascii=False),
                    rec.workbench_state, 1 if rec.starred else 0,
                    rec.transcript, "[]", "", "", rec.engine, rec.source,
                    json.dumps(rec.extra, ensure_ascii=False),
                    rec.created_at, rec.updated_at,
                ))
                batch_fts.append((
                    rec.record_id, rec.title, rec.author, rec.one_liner,
                    rec.summary, rec.transcript, " ".join(rec.tags),
                ))

        from khub.store import RECORD_COLS
        placeholders = ",".join("?" for _ in range(32))
        st.con.executemany(
            f"INSERT OR REPLACE INTO records({RECORD_COLS}) VALUES({placeholders})",
            batch_records,
        )
        st.con.executemany(
            "INSERT INTO fts_records(record_id,title,author,one_liner,summary,transcript,tags) "
            "VALUES(?,?,?,?,?,?,?)",
            batch_fts,
        )
        st.con.commit()
        cls.seed_elapsed_ms = (time.perf_counter() - t0) * 1000.0

    @classmethod
    def _wait_handshake(cls, hs_path: Path, timeout: float = 8.0) -> dict:
        deadline = time.time() + timeout
        while time.time() < deadline:
            if hs_path.is_file():
                raw = hs_path.read_text(encoding="utf-8")
                if raw.strip():
                    return json.loads(raw)
            time.sleep(0.02)
        raise AssertionError(f"Timed out waiting for handshake file {hs_path}")

    @classmethod
    def _raw_http(
        cls,
        method: str,
        raw_path: str,
        headers: dict | None = None,
        body: bytes | None = None,
    ) -> tuple[int, bytes]:
        """Send an HTTP request with exact verbatim raw_path (no client-side dot normalization)."""
        conn = http.client.HTTPConnection("127.0.0.1", cls.port, timeout=5)
        try:
            conn.request(method, raw_path, body=body, headers=headers or {})
            resp = conn.getresponse()
            data = resp.read()
            return resp.status, data
        finally:
            conn.close()

    # ---------------------------------------------------------- 1. 1,000 条大库压测
    def test_01_thousand_records_scale_stats_list_and_search(self):
        self.assertTrue(
            str(config.DB_PATH.resolve()).startswith(str(self.td.resolve())),
            "DB_PATH must stay isolated inside TemporaryDirectory",
        )

        # 1) dashboard_stats() speed & exact totals
        t0 = time.perf_counter()
        stats = self.store.dashboard_stats()
        stats_ms = (time.perf_counter() - t0) * 1000.0

        self.assertEqual(stats["total_records"], self.TOTAL_RECORDS)
        self.assertEqual(stats["main_records"], self.TOTAL_RECORDS)
        for plat in PLATFORMS:
            self.assertEqual(
                stats["platforms"].get(plat),
                self.PER_PLATFORM,
                f"Platform {plat} expected {self.PER_PLATFORM} records",
            )
        self.assertEqual(sum(stats["tiers"].values()), self.TOTAL_RECORDS)
        self.assertLess(
            stats_ms,
            self.QUERY_BUDGET_MS,
            f"dashboard_stats() took {stats_ms:.2f}ms (budget < {self.QUERY_BUDGET_MS}ms)",
        )

        # 2) list_records() page latency & full zero-loss scan
        t0 = time.perf_counter()
        page = self.store.list_records(limit=100, vocab_mode="all")
        page_ms = (time.perf_counter() - t0) * 1000.0
        self.assertEqual(len(page), 100)
        self.assertLess(
            page_ms,
            self.QUERY_BUDGET_MS,
            f"list_records(limit=100) took {page_ms:.2f}ms (budget < {self.QUERY_BUDGET_MS}ms)",
        )

        all_recs = self.store.list_records(limit=1500, vocab_mode="all")
        self.assertEqual(len(all_recs), self.TOTAL_RECORDS)
        self.assertEqual(len({r.record_id for r in all_recs}), self.TOTAL_RECORDS)

        for plat in PLATFORMS:
            plat_recs = self.store.list_records(platform=plat, limit=500, vocab_mode="all")
            self.assertEqual(len(plat_recs), self.PER_PLATFORM)

        # 3) Keyword search: Chinese trigram, English, Bilingual+Emoji, and multi-hit
        search_cases = [
            ("量子记忆拓扑引擎", "xiaohongshu_v21_0042", 1),
            ("HyperGraphVectorIndex", "xiaohongshu_v21_0512", 1),
            ("🛸星际知识图谱Alpha999", "xiaohongshu_v21_0987", 1),
        ]
        for query, expected_id, expected_count in search_cases:
            t0 = time.perf_counter()
            hits = self.store.search(query, limit=20)
            search_ms = (time.perf_counter() - t0) * 1000.0
            self.assertEqual(len(hits), expected_count, f"Unexpected hits for {query}: {hits}")
            self.assertEqual(hits[0]["record_id"], expected_id)
            self.assertLess(
                search_ms,
                self.QUERY_BUDGET_MS,
                f"search({query!r}) took {search_ms:.2f}ms (budget < {self.QUERY_BUDGET_MS}ms)",
            )

            listed = self.store.list_records(q=query, limit=20, vocab_mode="all")
            self.assertEqual([r.record_id for r in listed], [expected_id])

        t0 = time.perf_counter()
        broad_hits = self.store.search("架构拆解与数据流优化", limit=50)
        broad_ms = (time.perf_counter() - t0) * 1000.0
        self.assertEqual(len(broad_hits), 50)
        self.assertLess(broad_ms, self.QUERY_BUDGET_MS)

        # 4) UTF-8 round-trip integrity on bilingual + Emoji boundary records
        rec_emoji = self.store.get("xiaohongshu_v21_0987", with_segments=False)
        self.assertIsNotNone(rec_emoji)
        self.assertIn("🛸星际知识图谱Alpha999", rec_emoji.title)
        self.assertIn("✨", rec_emoji.author)
        self.assertEqual(rec_emoji.extra.get("seq"), 987)

    # ---------------------------------------------------------- 2. /api/ping 毫秒级响应回归
    def test_02_api_ping_millisecond_regression_with_1000_records(self):
        # Confirm handshake and that the live HTTP server sees all 1,000 records
        self.assertEqual(self.handshake["app"], "zhishu")
        self.assertEqual(self.handshake["protocol"], 1)
        self.assertEqual(self.handshake["pid"], os.getpid())
        self.assertGreater(self.port, 0)

        code, raw = self._raw_http(
            "GET",
            "/api/summary",
            headers={"X-Zhishu-Token": self.ipc_token},
        )
        self.assertEqual(code, 200)
        summary = json.loads(raw.decode("utf-8"))
        self.assertEqual(summary["stats"]["total_records"], self.TOTAL_RECORDS)

        # Measure 5 sequential /api/ping calls on the 1,000-record server
        latencies_ms = []
        for _ in range(5):
            t0 = time.perf_counter()
            status, body = self._raw_http(
                "GET",
                "/api/ping",
                headers={"X-Zhishu-Token": self.ipc_token},
            )
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            latencies_ms.append(elapsed_ms)

            self.assertEqual(status, 200)
            payload = json.loads(body.decode("utf-8"))
            self.assertIs(payload["ok"], True)
            self.assertEqual(payload["app"], "zhishu")
            self.assertEqual(payload["protocol"], 1)
            self.assertEqual(payload["pid"], os.getpid())
            self.assertEqual(payload["port"], self.port)
            self.assertIs(payload["lan_access"], False)

        max_ms = max(latencies_ms)
        self.assertLess(
            max_ms,
            self.PING_BUDGET_MS,
            f"/api/ping max latency {max_ms:.2f}ms exceeded {self.PING_BUDGET_MS}ms (all={latencies_ms})",
        )

    # ---------------------------------------------------------- 3. 安全边界验证
    def test_03_security_path_traversal_and_ipc_token(self):
        # A) ZHISHU_IPC_TOKEN enforcement: missing/wrong token -> 403, valid token -> 200
        for method, path, body in (
            ("GET", "/api/ping", None),
            ("GET", "/api/summary", None),
            ("GET", "/api/records?limit=5", None),
            ("POST", "/api/shutdown", b"{}"),
        ):
            status_missing, _ = self._raw_http(method, path, headers={}, body=body)
            self.assertEqual(status_missing, 403, f"{method} {path} without token must be 403")

            status_wrong, _ = self._raw_http(
                method,
                path,
                headers={"X-Zhishu-Token": "invalid-forged-token"},
                body=body,
            )
            self.assertEqual(status_wrong, 403, f"{method} {path} with wrong token must be 403")

        valid_headers = {"X-Zhishu-Token": self.ipc_token}
        for path in ("/api/ping", "/api/summary", "/api/records?limit=5"):
            status_ok, _ = self._raw_http("GET", path, headers=valid_headers)
            self.assertEqual(status_ok, 200, f"GET {path} with valid token must be 200")

        # B) Legitimate asset route works with valid token
        asset_code, asset_bytes = self._raw_http(
            "GET", "/api/assets/valid_rec/frame_01.png", headers=valid_headers
        )
        self.assertEqual(asset_code, 200)
        self.assertEqual(asset_bytes, TINY_PNG)

        # C) Path traversal probes across /vault, /static, and /api/assets must return 403/404
        traversal_paths = (
            "/vault/../../khub.db",
            "/vault/..%2f..%2fkhub.db",
            "/vault/%2e%2e/%2e%2e/khub.db",
            "/static/../config.py",
            "/static/%2e%2e/config.py",
            "/static/..%2fconfig.py",
            "/api/assets/../../khub.db",
            "/api/assets/valid_rec/../../khub.db",
            "/api/assets/%2e%2e/%2e%2e/khub.db",
            "/api/assets/valid_rec/..%2f..%2fkhub.db",
        )
        for bad_path in traversal_paths:
            code, payload = self._raw_http("GET", bad_path, headers=valid_headers)
            self.assertIn(
                code,
                (403, 404),
                f"Traversal path {bad_path} returned unexpected HTTP {code}",
            )
            self.assertNotIn(b"SQLite format 3", payload)
            self.assertNotIn(b"DEFAULT_SETTINGS", payload)

        # D) /api/open_local refuses paths outside ROOT_DIR
        outside_path = str(Path(self.td).resolve())
        open_code, _ = self._raw_http(
            "POST",
            "/api/open_local",
            headers={**valid_headers, "Content-Type": "application/json"},
            body=json.dumps({"path": outside_path}).encode("utf-8"),
        )
        self.assertEqual(open_code, 403)

    # ---------------------------------------------------------- 4. SQLite 备份与完整性验证
    def test_04_sqlite_backup_and_integrity_check(self):
        backup_str = self.store.create_backup()
        backup_path = Path(backup_str)

        self.assertTrue(backup_path.is_file(), f"Backup file not created: {backup_path}")
        self.assertTrue(
            str(backup_path.resolve()).startswith(str(config.BACKUPS_DIR.resolve())),
            "Backup file must be written inside isolated temp BACKUPS_DIR",
        )
        self.assertGreater(backup_path.stat().st_size, 0)

        bcon = sqlite3.connect(str(backup_path))
        try:
            integrity_rows = [r[0] for r in bcon.execute("PRAGMA integrity_check").fetchall()]
            self.assertEqual(integrity_rows, ["ok"], f"Backup integrity_check failed: {integrity_rows}")

            backup_total = bcon.execute("SELECT COUNT(*) FROM records").fetchone()[0]
            source_total = self.store.con.execute("SELECT COUNT(*) FROM records").fetchone()[0]
            self.assertEqual(backup_total, self.TOTAL_RECORDS)
            self.assertEqual(backup_total, source_total)

            backup_plats = dict(
                bcon.execute("SELECT platform, COUNT(*) FROM records GROUP BY platform").fetchall()
            )
            source_plats = dict(
                self.store.con.execute("SELECT platform, COUNT(*) FROM records GROUP BY platform").fetchall()
            )
            self.assertEqual(backup_plats, source_plats)

            row = bcon.execute(
                "SELECT title, author FROM records WHERE record_id=?",
                ("xiaohongshu_v21_0987",),
            ).fetchone()
            self.assertIsNotNone(row)
            self.assertIn("🛸星际知识图谱Alpha999", row[0])
            self.assertIn("✨", row[1])
        finally:
            bcon.close()

        # Verify companion JSONL snapshot also contains all 1,000 valid JSON records
        jsonl_files = sorted(config.BACKUPS_DIR.glob("khub_records_*.jsonl"))
        self.assertTrue(jsonl_files, "Expected companion JSONL backup file")
        lines = [ln for ln in jsonl_files[-1].read_text(encoding="utf-8").splitlines() if ln.strip()]
        self.assertEqual(len(lines), self.TOTAL_RECORDS)
        sample_obj = json.loads(lines[0])
        self.assertIn("record_id", sample_obj)


if __name__ == "__main__":
    unittest.main()
