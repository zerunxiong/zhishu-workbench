# -*- coding: utf-8 -*-
import json
import sqlite3
import sys
import threading
import time
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

ROOT = str(Path(__file__).resolve().parents[2])
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from khub import clipboard_sync, config, server
from khub.triage import TriageStore


def _make_tiez_db(path: Path, rows: list[tuple]):
    con = sqlite3.connect(path)
    con.execute(
        """CREATE TABLE clipboard_history (
            id INTEGER PRIMARY KEY,
            content_type TEXT NOT NULL,
            content TEXT NOT NULL,
            source_app TEXT NOT NULL,
            timestamp INTEGER NOT NULL,
            preview TEXT NOT NULL DEFAULT ''
        )"""
    )
    con.executemany(
        "INSERT INTO clipboard_history(id, content_type, content, source_app, timestamp, preview) VALUES(?,?,?,?,?,?)",
        rows,
    )
    con.commit()
    con.close()


class ClipboardSyncTests(unittest.TestCase):
    def test_privacy_shield_blocks_sensitive_items(self):
        secrets = [
            "您的验证码为 492817，5分钟内有效",
            "839201",
            "sk-proj-abc1234567890abcdef123456",
            "ghp_1234567890abcdef1234567890abcdef",
            "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.abc123def456",
            "password: MySuperSecretValue99",
            "11010519900307123X",
        ]
        for s in secrets:
            cls = clipboard_sync.classify_clipboard_item(s, source_app="SogouCloud.exe")
            self.assertEqual(cls["decision"], "blocked_sensitive", f"Failed to block: {cls}")
            self.assertIsNone(cls["triage_status"])
            self.assertTrue(cls["is_sogou_sync"])

    def test_intent_classifier_distinguishes_knowledge_and_ephemeral(self):
        bili = clipboard_sync.classify_clipboard_item(
            "快看这个架构视频 https://www.bilibili.com/video/BV1AppleCraft01", source_app="SogouCloud.exe"
        )
        self.assertEqual(bili["decision"], "knowledge_link")
        self.assertEqual(bili["platform"], "bilibili")
        self.assertEqual(bili["triage_status"], "pending")
        self.assertTrue(bili["is_sogou_sync"])

        dy = clipboard_sync.classify_clipboard_item("7.42 复制打开抖音，看看【技术精选】作品", source_app="Weixin.exe")
        self.assertEqual(dy["decision"], "knowledge_link")
        self.assertEqual(dy["platform"], "douyin")

        sched = clipboard_sync.classify_clipboard_item(
            "通知：周三下午 15:00 在 302 会议室开会汇报项目进度，请勿迟到", source_app="SogouCloud.exe"
        )
        self.assertEqual(sched["decision"], "schedule_notice")
        self.assertEqual(sched["triage_status"], "pending")

        long_note = (
            "今天整理了本地优先软件设计的核心经验：所有用户数据先落盘到单文件 SQLite，开启 WAL 模式保证读写不互相阻塞。"
            "跨端同步时尽量复用已有免付费基础设施，敏感凭据只在端侧解密，绝不明文落入中继日志。"
            "长篇研究内容需要保持 65 到 72 字符的舒适阅读行宽。"
        )
        note_cls = clipboard_sync.classify_clipboard_item(long_note)
        self.assertEqual(note_cls["decision"], "knowledge_note")
        self.assertEqual(note_cls["triage_status"], "pending")

        for ephem in [
            ("好", "text"),
            ("明天吃什么", "text"),
            (r"C:\Users\xzr\Documents\notes.txt", "text"),
            ("git status --short", "text"),
            ("http://127.0.0.1:18790/#/overview", "url"),
            ("const x = 42;", "code"),
        ]:
            res = clipboard_sync.classify_clipboard_item(ephem[0], content_type=ephem[1])
            self.assertEqual(res["decision"], "ephemeral_copy", ephem)
            self.assertEqual(res["triage_status"], "ignored")

        ignored = clipboard_sync.classify_clipboard_item(
            "https://internal.example.org/docs/guide", ignored_domains=["example.org"]
        )
        self.assertEqual(ignored["decision"], "ephemeral_copy")

    def test_tiez_sqlite_sync_sogou_only_watermark_and_dedupe(self):
        with TemporaryDirectory() as tmp:
            td = Path(tmp)
            tiez_db = td / "tiez.db"
            now_ms = int(time.time() * 1000)
            _make_tiez_db(
                tiez_db,
                [
                    (1, "url", "https://github.com/torvalds/linux", "SogouCloud.exe", now_ms - 5000, ""),
                    (2, "text", "验证码：987123 请勿泄露", "SogouCloud.exe", now_ms - 4000, ""),
                    (3, "text", "待会儿楼下拿快递", "SogouCloud.exe", now_ms - 3000, ""),
                    (4, "url", "https://zhuanlan.zhihu.com/p/123456", "chrome.exe", now_ms - 2000, ""),
                ],
            )
            triage_store = TriageStore(td / "triage.sqlite3")
            try:
                adapter = clipboard_sync.TieZClipboardAdapter(tiez_db)
                stats_db = adapter.get_stats()
                self.assertTrue(stats_db["exists"])
                self.assertEqual(stats_db["total_count"], 4)
                self.assertEqual(stats_db["sogou_count"], 3)

                res1 = clipboard_sync.sync_clipboard_to_triage(
                    triage_store,
                    {},
                    sogou_only=True,
                    include_windows=False,
                    tiez_adapter=adapter,
                )
                self.assertEqual(res1["scanned"], 3)
                self.assertEqual(res1["sogou_synced"], 3)
                self.assertEqual(res1["blocked_sensitive"], 1)
                self.assertEqual(res1["inserted_pending"], 1)
                self.assertEqual(res1["inserted_ignored"], 1)

                # Sensitive text must NEVER appear in triage DB
                all_items = triage_store.list_items(limit=50)
                joined = json.dumps(all_items, ensure_ascii=False)
                self.assertNotIn("987123", joined)
                self.assertEqual(len(all_items), 2)

                # Deduplication when re-running without watermark advance
                res_dup = clipboard_sync.sync_clipboard_to_triage(
                    triage_store,
                    {},
                    sogou_only=True,
                    include_windows=False,
                    tiez_adapter=adapter,
                )
                self.assertEqual(res_dup["inserted_pending"], 0)
                self.assertEqual(res_dup["skipped_duplicate"], 2)

                # Include all TieZ sources with watermark
                res2 = clipboard_sync.sync_clipboard_to_triage(
                    triage_store,
                    {"clipboard_last_tiez_ts_ms": now_ms - 2500},
                    sogou_only=False,
                    include_windows=False,
                    tiez_adapter=adapter,
                )
                self.assertEqual(res2["scanned"], 1)
                self.assertEqual(res2["inserted_pending"], 1)
            finally:
                triage_store.close()

    def test_http_clipboard_endpoints(self):
        with TemporaryDirectory() as tmp:
            td = Path(tmp)
            tiez_db = td / "tiez_http.db"
            now_ms = int(time.time() * 1000)
            _make_tiez_db(
                tiez_db,
                [
                    (1, "url", "https://mp.weixin.qq.com/s/test_clip_01", "SogouCloud.exe", now_ms - 1000, ""),
                    (2, "text", "sk-live-secret9999999999999999", "chrome.exe", now_ms - 500, ""),
                ],
            )
            saved = {k: getattr(config, k) for k in dir(config) if k.isupper()}
            config.DATA_DIR = td
            config.DB_PATH = td / "khub.db"
            config.SETTINGS_PATH = td / "settings.json"
            config.MEDIA_DIR = td / "media"
            config.INBOX_DIR = td / "inbox"
            config.INBOX_DONE_DIR = td / "inbox" / "done"
            config.INBOX_FAILED_DIR = td / "inbox" / "failed"
            config.VAULT_DIR = td / "vault"
            config.VAULT_ASSETS_DIR = td / "vault" / "assets"
            config.DOCS_DIR = td / "vault" / "docs"
            config.TOPICS_DIR = td / "vault" / "topics"
            config.DELIVERABLES_DIR = td / "vault" / "deliverables"
            config.BACKUPS_DIR = td / "backups"
            config.LEGACY_MKB_DB = td / "missing_legacy.db"
            config.LEGACY_MKB_SETTINGS = td / "missing_mkb.json"
            config.LEGACY_DY_SETTINGS = td / "missing_dy.json"
            config.ensure_dirs()
            config.save_settings({"cloud_mobile": {"clipboard_sync": {"tiez_db_path": str(tiez_db), "read_windows_clipboard": False}}})

            httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.KHubHandler)
            base = f"http://127.0.0.1:{httpd.server_address[1]}"
            t = threading.Thread(target=httpd.serve_forever, daemon=True)
            t.start()
            try:
                def call(path, data=None):
                    req = urllib.request.Request(
                        base + path,
                        data=json.dumps(data, ensure_ascii=False).encode("utf-8") if data is not None else None,
                        headers={"Content-Type": "application/json"} if data is not None else {},
                        method="POST" if data is not None else "GET",
                    )
                    with urllib.request.urlopen(req, timeout=10) as r:
                        return r.status, json.loads(r.read().decode("utf-8"))

                code, st_info = call("/api/clipboard/status")
                self.assertEqual(code, 200)
                self.assertTrue(st_info["tiez"]["exists"])
                self.assertEqual(st_info["tiez"]["total_count"], 2)

                code, cls_res = call("/api/clipboard/classify", {"text": "https://x.com/karpathy/status/123456", "source_app": "SogouCloud.exe"})
                self.assertEqual(code, 200)
                self.assertEqual(cls_res["decision"], "knowledge_link")
                self.assertEqual(cls_res["platform"], "x")

                code, sync_res = call("/api/clipboard/sync", {"lookback_hours": 24, "include_windows": False})
                self.assertEqual(code, 200)
                self.assertEqual(sync_res["inserted_pending"], 1)
                self.assertEqual(sync_res["blocked_sensitive"], 1)
            finally:
                httpd.shutdown()
                httpd.server_close()
                server.close_all_stores()
                for k, v in saved.items():
                    setattr(config, k, v)


if __name__ == "__main__":
    unittest.main()
