# -*- coding: utf-8 -*-
"""新手 30 秒零门槛体验闭环与预置示范卡单元测试（纯临时 SQLite，零污染真实 data/）。"""
import json
import sqlite3
import sys
import threading
import unittest
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = str(Path(__file__).resolve().parents[2])
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from khub import config, server
from khub.schema import Record
from khub.store import Store


class DemoOnboardingTests(unittest.TestCase):
    def setUp(self):
        self._tmp = TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.td = Path(self._tmp.name)

        self._saved_cfg = {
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
            "LOG_PATH": config.LOG_PATH,
            "LEGACY_MKB_DB": config.LEGACY_MKB_DB,
            "LEGACY_MKB_SETTINGS": config.LEGACY_MKB_SETTINGS,
            "LEGACY_DY_SETTINGS": config.LEGACY_DY_SETTINGS,
        }
        config.DATA_DIR = self.td
        config.DB_PATH = self.td / "khub.db"
        config.SETTINGS_PATH = self.td / "settings.json"
        config.MEDIA_DIR = self.td / "media"
        config.INBOX_DIR = self.td / "inbox"
        config.INBOX_DONE_DIR = self.td / "inbox" / "done"
        config.INBOX_FAILED_DIR = self.td / "inbox" / "failed"
        config.VAULT_DIR = self.td / "vault"
        config.VAULT_ASSETS_DIR = self.td / "vault" / "assets"
        config.DOCS_DIR = self.td / "vault" / "docs"
        config.TOPICS_DIR = self.td / "vault" / "topics"
        config.DELIVERABLES_DIR = self.td / "vault" / "deliverables"
        config.BACKUPS_DIR = self.td / "backups"
        config.LOG_PATH = self.td / "server.log"
        config.LEGACY_MKB_DB = self.td / "missing_legacy.db"
        config.LEGACY_MKB_SETTINGS = self.td / "missing_mkb.json"
        config.LEGACY_DY_SETTINGS = self.td / "missing_dy.json"
        config.ensure_dirs()

    def tearDown(self):
        server.close_all_stores()
        for k, v in self._saved_cfg.items():
            setattr(config, k, v)

    def test_empty_db_auto_seeds_three_demo_cards_with_steps_and_55_views(self):
        db_path = self.td / "empty_first_run.db"
        st = Store(db_path=db_path)
        try:
            self.assertEqual(st.demo_count(), 3)
            recs = st.list_records(limit=20)
            self.assertEqual(len(recs), 3)

            for rec in recs:
                self.assertIs(rec.extra.get("is_demo"), True)
                self.assertTrue(rec.one_liner.strip())
                self.assertTrue(rec.summary.strip())
                self.assertGreaterEqual(len(rec.key_points), 3)
                self.assertIn("5:5", rec.transcript)

                steps = st.list_action_steps(rec.record_id)
                self.assertGreaterEqual(len(steps), 3)
                # 验证落地步骤可直接勾选状态流转
                toggled = st.toggle_action_step(steps[0]["id"], True)
                self.assertEqual(toggled["status"], "done")

                delivs = st.list_deliverables(rec.record_id)
                self.assertGreaterEqual(len(delivs), 1)
                chats = st.list_discussions(rec.record_id)
                self.assertGreaterEqual(len(chats), 2)

            # 注入示范卡不向磁盘写入散落 Markdown 文件
            self.assertEqual(list(config.DOCS_DIR.glob("*.md")), [])
            self.assertEqual(list(config.DELIVERABLES_DIR.glob("*.md")), [])
        finally:
            st.con.close()

    def test_non_empty_db_does_not_inject_demo_cards(self):
        db_path = self.td / "existing_user.db"
        # 先准备一个已含真实用户数据的库
        st_init = Store(db_path=db_path, auto_migrate_legacy=False, seed_demo=False)
        try:
            user_rec = Record(
                record_id="user_real_001",
                platform="bilibili",
                title="用户已有真实收藏：SQLite WAL 性能调优",
                status="text",
                density_score=85,
                density_tier="high",
                one_liner="开启 WAL 后读写并发显著提升",
                transcript="真实用户历史笔记正文。",
            )
            st_init.upsert(user_rec, write_md=False)
        finally:
            st_init.con.close()

        # 以正常启动参数重新打开非空数据库，绝不误注入示范卡
        st_reopen = Store(db_path=db_path)
        try:
            self.assertEqual(st_reopen.demo_count(), 0)
            all_recs = st_reopen.list_records(limit=20)
            self.assertEqual(len(all_recs), 1)
            self.assertEqual(all_recs[0].record_id, "user_real_001")
        finally:
            st_reopen.con.close()

    def test_clear_demo_preserves_user_data_no_reseed_on_restart_and_restore_works(self):
        db_path = self.td / "lifecycle.db"
        st = Store(db_path=db_path)
        try:
            self.assertEqual(st.demo_count(), 3)
            # 混入一条真实用户记录与步骤
            real_rec = Record(
                record_id="user_note_keep",
                platform="wechat",
                title="真实用户收藏：本地优先软件设计原则",
                status="text",
                density_score=90,
                density_tier="high",
                category="AI 与工程",
                one_liner="数据归属用户本机是长期信任的基石",
                transcript="真实用户长文内容。",
            )
            st.upsert(real_rec, write_md=False)
            st.add_action_step("user_note_keep", "备份本地 SQLite 数据库")
            self.assertEqual(len(st.list_records(limit=20)), 4)

            # 1) clear_demo_records 仅清除示范卡及其步骤，完整保留真实用户数据
            cleared = st.clear_demo_records()
            self.assertEqual(cleared, 3)
            self.assertEqual(st.demo_count(), 0)
            remaining = st.list_records(limit=20)
            self.assertEqual([r.record_id for r in remaining], ["user_note_keep"])
            self.assertEqual(len(st.list_action_steps("user_note_keep")), 1)
            self.assertEqual(st.list_action_steps("demo-methodology"), [])

            # 即使随后用户删光所有真实记录使数据库再次变为空库，重启也不得自动复发示范卡
            st.delete_record("user_note_keep")
            self.assertEqual(st.list_records(limit=20), [])
        finally:
            st.con.close()

        # 2) 模拟进程重启重新打开空库：因存在 demo_cleared 标记，demo_count 仍为 0
        st_restart = Store(db_path=db_path)
        try:
            self.assertEqual(st_restart.demo_count(), 0)
            self.assertEqual(st_restart.list_records(limit=20), [])

            # 3) 用户主动按需调用 restore_demo_records：正常恢复 3 条示范卡与步骤，且幂等不重复
            restored = st_restart.restore_demo_records()
            self.assertEqual(restored, 3)
            self.assertEqual(st_restart.demo_count(), 3)
            self.assertEqual(len(st_restart.list_records(limit=20)), 3)
            steps_after = st_restart.list_action_steps("demo-methodology")
            self.assertEqual(len(steps_after), 3)

            # 再次调用 restore 保持幂等
            self.assertEqual(st_restart.restore_demo_records(), 3)
            self.assertEqual(len(st_restart.list_action_steps("demo-methodology")), 3)
        finally:
            st_restart.con.close()

    def test_legacy_mkb_migration_prevents_unwanted_demo_injection(self):
        # 模拟老版本升级用户：新库尚不存在，但存在包含历史记录的旧库 LEGACY_MKB_DB
        legacy_db = self.td / "legacy_mkb.db"
        con = sqlite3.connect(str(legacy_db))
        con.execute(
            "CREATE TABLE records ("
            "record_id TEXT PRIMARY KEY, platform TEXT, platform_id TEXT, source_url TEXT, "
            "title TEXT, author TEXT, duration_sec REAL, media_type TEXT, status TEXT, "
            "text_source TEXT, category TEXT, tags_json TEXT, summary TEXT, transcript TEXT, "
            "images_json TEXT, engine TEXT, source TEXT, extra_json TEXT, created_at TEXT, updated_at TEXT)"
        )
        con.execute(
            "INSERT INTO records(record_id, platform, title, status, summary, transcript) VALUES(?,?,?,?,?,?)",
            ("legacy_01", "bilibili", "旧库迁移记录", "text", "旧库已有摘要", "旧库完整转写正文内容足够长以通过启发式分级。"),
        )
        con.commit()
        con.close()

        config.LEGACY_MKB_DB = legacy_db
        st = Store()  # 默认连接临时 config.DB_PATH 并先跑旧库迁移
        try:
            self.assertEqual(st.demo_count(), 0)
            ids = [r.record_id for r in st.list_records(limit=10)]
            self.assertEqual(ids, ["legacy_01"])
        finally:
            st.con.close()

    def test_http_demo_endpoints_and_fast_onboarding_frontend_contract(self):
        httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.KHubHandler)
        base = f"http://127.0.0.1:{httpd.server_address[1]}"
        t = threading.Thread(target=httpd.serve_forever, daemon=True)
        t.start()
        try:
            def req(path: str, payload: dict | None = None) -> dict:
                data = json.dumps(payload).encode("utf-8") if payload is not None else None
                headers = {"Content-Type": "application/json"} if payload is not None else {}
                r = urllib.request.Request(
                    base + path,
                    data=data,
                    headers=headers,
                    method="POST" if payload is not None else "GET",
                )
                with urllib.request.urlopen(r, timeout=8) as resp:
                    self.assertEqual(resp.status, 200)
                    return json.loads(resp.read().decode("utf-8"))

            summ = req("/api/summary")
            self.assertEqual(summ["demo_count"], 3)

            brief = req("/api/briefing")
            self.assertEqual(brief["demo_count"], 3)
            self.assertEqual(len(brief["picks"]), 3)

            detail = req("/api/record?id=demo-methodology")
            self.assertTrue(detail["record"]["extra"]["is_demo"])
            self.assertEqual(len(detail["steps"]), 3)
            self.assertGreaterEqual(len(detail["deliverables"]), 1)

            cleared = req("/api/demo/clear", {})
            self.assertTrue(cleared["ok"])
            self.assertEqual(cleared["cleared"], 3)
            self.assertEqual(cleared["demo_count"], 0)
            self.assertEqual(req("/api/summary")["demo_count"], 0)

            restored = req("/api/demo/restore", {})
            self.assertTrue(restored["ok"])
            self.assertEqual(restored["demo_count"], 3)
            self.assertEqual(req("/api/summary")["demo_count"], 3)

            with urllib.request.urlopen(base + "/static/app.js", timeout=8) as js_resp:
                app_js = js_resp.read().decode("utf-8")
            self.assertNotIn("if (d.onboarding_done === false) openOnboarding()", app_js)
            self.assertIn("/api/demo/clear", app_js)
            self.assertIn("/api/demo/restore", app_js)
            self.assertIn("新手 30 秒体验", app_js)
            self.assertIn("feedSkeletonCards", app_js)
        finally:
            httpd.shutdown()
            httpd.server_close()
            server.close_all_stores()


if __name__ == "__main__":
    unittest.main()
