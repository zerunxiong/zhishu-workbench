import json
import sys
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image

ROOT = str(Path(__file__).resolve().parents[2])
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from khub import config, server


class V2IntegrationTests(unittest.TestCase):
    def setUp(self):
        self._tmp = TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        td = Path(self._tmp.name)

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
            "LEGACY_MKB_DB": config.LEGACY_MKB_DB,
            "LEGACY_MKB_SETTINGS": config.LEGACY_MKB_SETTINGS,
            "LEGACY_DY_SETTINGS": config.LEGACY_DY_SETTINGS,
        }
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

        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.KHubHandler)
        self.base = f"http://127.0.0.1:{self.httpd.server_address[1]}"
        self._thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self._thread.start()

    def tearDown(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        server.close_all_stores()
        for k, v in self._saved_cfg.items():
            setattr(config, k, v)

    def _req(self, path, data=None):
        body = json.dumps(data, ensure_ascii=False).encode("utf-8") if data is not None else None
        headers = {"Content-Type": "application/json"} if data is not None else {}
        req = urllib.request.Request(self.base + path, data=body, headers=headers, method="POST" if data is not None else "GET")
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                return r.status, json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as err:
            return err.code, json.loads(err.read().decode("utf-8"))

    def test_v2_end_to_end_http_api(self):
        # 1) V1 ping works
        code, ping = self._req("/api/ping")
        self.assertEqual(code, 200)
        self.assertTrue(ping["ok"])

        # 2) Assets endpoint serves valid image & blocks traversal
        asset_dir = config.VAULT_DIR / "assets" / "rec_demo"
        asset_dir.mkdir(parents=True, exist_ok=True)
        Image.new("RGB", (20, 20), "red").save(asset_dir / "frame_01_00m01s.jpg")
        with urllib.request.urlopen(self.base + "/api/assets/rec_demo/frame_01_00m01s.jpg", timeout=5) as r:
            self.assertEqual(r.status, 200)
            self.assertEqual(r.headers.get("Content-Type"), "image/jpeg")
            self.assertTrue(len(r.read()) > 10)
        code, _ = self._req("/api/assets/%2e%2e/khub.db")
        self.assertEqual(code, 404)

        # 3) Taxonomy + Settings Schema + Secret protection
        code, schema = self._req("/api/settings/schema")
        self.assertEqual(code, 200)
        self.assertEqual(len(schema["schema"]), 6)

        code, bad_set = self._req("/api/settings", {"ai_routing": {"low_max": 90, "high_min": 40}})
        self.assertEqual(code, 400)
        self.assertIn("low_max", bad_set["error"])

        code, ok_set = self._req("/api/settings", {"llm_api_key": "sk-keep", "ui_preferences": {"theme_preset": "scheme_e"}})
        self.assertEqual(code, 200)
        self.assertNotIn("sk-keep", json.dumps(ok_set))

        code, bundle = self._req("/api/settings/export", {"include_secrets": False})
        self.assertEqual(code, 200)
        self.assertNotIn("sk-keep", json.dumps(bundle))
        code, imp = self._req("/api/settings/import", bundle)
        self.assertEqual(code, 200)
        self.assertEqual(config.load_settings()["llm_api_key"], "sk-keep")

        # 4) Taxonomy backfill & codex-vocab guard via HTTP
        st = server.get_store()
        st.con.execute(
            "INSERT INTO records(record_id,platform,title,summary,transcript,source,category) VALUES(?,?,?,?,?,?,?)",
            ("r_py", "bilibili", "Python FastAPI 教程", "", "API 架构与测试", "bilibili_favorites", ""),
        )
        st.con.execute(
            "INSERT INTO records(record_id,platform,title,source,category) VALUES(?,?,?,?,?)",
            ("r_vocab", "web", "ephemeral", "codex-vocab", ""),
        )
        st.con.commit()
        code, bf = self._req("/api/taxonomy/backfill", {"dry_run": False})
        self.assertEqual(code, 200)
        self.assertEqual(bf["updated"], 1)
        code, bad_cat = self._req("/api/record/category", {"record_id": "r_vocab", "category": "AI 与工程"})
        self.assertEqual(code, 400)
        code, tax_info = self._req("/api/taxonomy")
        self.assertEqual(code, 200)
        self.assertGreaterEqual(len(tax_info["categories"]), 6)

        # 5) Two-stage triage -> ingest local file cleanly
        local_md = Path(self._tmp.name) / "triage_note.md"
        local_md.write_text("# 分拣测试\n这是一个包含足够正文的本地技术实验记录，用来验证搬运分拣台端到端入库。", encoding="utf-8")
        self._req("/api/triage/containers/upsert", {"container_id": "douyin_dm:师兄", "platform": "douyin", "container_kind": "dm", "title": "师兄"})
        self._req("/api/triage/items/upsert", {"container_id": "douyin_dm:师兄", "items": [{"item_key": "it1", "title": "分拣测试", "source_url": str(local_md)}]})
        self._req("/api/triage/items/status", {"item_keys": ["it1"], "status": "selected"})
        code, ing = self._req("/api/triage/ingest", {"item_keys": ["it1"]})
        self.assertEqual(code, 200)
        self.assertEqual(len(ing["ok"]), 1)

        # 6) Secretary chat schedule + ICS export
        code, sched = self._req(
            "/api/secretary/parse_chat",
            {
                "mode": "wechat",
                "ref_date": "2026-12-07",
                "text": "老师 10:00：周天上午10:00开组会，地点302",
            },
        )
        self.assertEqual(code, 200)
        self.assertEqual(sched["schedule"]["events"][0]["start_at"], "2026-12-13T10:00:00")
        code, ics_res = self._req("/api/secretary/export_ics", {"events": sched["schedule"]["events"]})
        self.assertEqual(code, 200)
        self.assertIn("BEGIN:VCALENDAR", ics_res["ics"])


if __name__ == "__main__":
    unittest.main()
