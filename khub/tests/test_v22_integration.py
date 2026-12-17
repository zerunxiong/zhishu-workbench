# -*- coding: utf-8 -*-
"""V2.2 Wave 2：四大核心 REST API 的端到端 HTTP 集成测试。"""
from __future__ import annotations

import json
import sys
import threading
import unittest
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = str(Path(__file__).resolve().parents[2])
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from khub import config, server


_UNSET = object()
_DEFAULT_TOKEN = object()


class V22IntegrationTests(unittest.TestCase):
    TOKEN = "v22-integration-token-" + "a1b2c3d4" * 6
    CONFIG_KEYS = (
        "DATA_DIR", "DB_PATH", "SETTINGS_PATH", "MEDIA_DIR",
        "INBOX_DIR", "INBOX_DONE_DIR", "INBOX_FAILED_DIR",
        "VAULT_DIR", "VAULT_ASSETS_DIR", "DOCS_DIR", "TOPICS_DIR",
        "DELIVERABLES_DIR", "BACKUPS_DIR", "BILI_BROWSER_DIR",
        "SOCIAL_BROWSER_DIR", "X_BROWSER_DIR", "FB_BROWSER_DIR",
        "ZHIHU_BROWSER_DIR", "APP_WINDOW_DIR", "LOG_PATH",
        "LEGACY_MKB_DB", "LEGACY_MKB_SETTINGS", "LEGACY_DY_SETTINGS",
    )

    def setUp(self):
        self._tmp = TemporaryDirectory(prefix="zhishu_v22_http_")
        self.td = Path(self._tmp.name)
        self._saved_cfg = {key: getattr(config, key) for key in self.CONFIG_KEYS}
        self._saved_auth = (server._ipc_token, server._actual_lan_access)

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
        config.BILI_BROWSER_DIR = self.td / "browser_bili"
        config.SOCIAL_BROWSER_DIR = self.td / "browser_xhs"
        config.X_BROWSER_DIR = self.td / "browser_x"
        config.FB_BROWSER_DIR = self.td / "browser_fb"
        config.ZHIHU_BROWSER_DIR = self.td / "browser_zhihu"
        config.APP_WINDOW_DIR = self.td / "app_window"
        config.LOG_PATH = self.td / "server.log"
        config.LEGACY_MKB_DB = self.td / "missing_legacy.db"
        config.LEGACY_MKB_SETTINGS = self.td / "missing_mkb.json"
        config.LEGACY_DY_SETTINGS = self.td / "missing_dy.json"
        config.ensure_dirs()
        config.save_settings({
            "onboarding_done": True,
            "lan_access": False,
            "poll_minutes": 0,
            "channels": {"folder_watch": False},
            "cloud_mobile": {"clipboard_sync": {"enabled": False}},
        })

        server.close_all_stores()
        server._ipc_token = self.TOKEN
        server._actual_lan_access = False
        # 防止 Store 的首次启动示范卡影响精确的计数与检索断言。
        server.get_store().clear_demo_records()

        self.httpd = server.FastThreadingHTTPServer(("127.0.0.1", 0), server.KHubHandler)
        self.base = f"http://127.0.0.1:{self.httpd.server_address[1]}"
        self._thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self._thread.start()
        self._opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    def tearDown(self):
        try:
            self.httpd.shutdown()
            self.httpd.server_close()
            self._thread.join(timeout=3)
        finally:
            server.close_all_stores()
            server._ipc_token, server._actual_lan_access = self._saved_auth
            for key, value in self._saved_cfg.items():
                setattr(config, key, value)
            self._tmp.cleanup()

    def _request(self, method, path, body=_UNSET, token=_DEFAULT_TOKEN, *, raw=False):
        headers = {}
        data = None
        if token is _DEFAULT_TOKEN:
            headers["X-Zhishu-Token"] = self.TOKEN
        elif token is not None:
            headers["X-Zhishu-Token"] = token
        if body is not _UNSET:
            data = json.dumps(body, ensure_ascii=False).encode("utf-8")
            headers["Content-Type"] = "application/json"
        req = urllib.request.Request(self.base + path, data=data, headers=headers, method=method)
        try:
            with self._opener.open(req, timeout=10) as response:
                status = response.status
                payload = response.read()
                response_headers = response.headers
        except urllib.error.HTTPError as exc:
            status = exc.code
            payload = exc.read()
            response_headers = exc.headers
        if raw:
            return status, response_headers, payload
        try:
            parsed = json.loads(payload.decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            parsed = {"raw": payload.decode("utf-8", errors="replace")}
        return status, parsed

    def _get(self, path, **kwargs):
        return self._request("GET", path, **kwargs)

    def _post(self, path, body, **kwargs):
        return self._request("POST", path, body=body, **kwargs)

    def test_semantic_search_and_reindex_http(self):
        st = server.get_store()
        rows = (
            (
                "r_search", "bilibili", "混合语义检索架构实战", "工程课代表", "AI与工程",
                "全文检索与向量召回通过 RRF 融合", "拆解混合搜索架构",
                '["倒排索引"]', '["语义搜索"]', "{}", 92, "2026-12-17T10:00:00",
            ),
            (
                "r_other", "douyin", "冬季纯棉卫衣选购", "穿搭博主", "生活与健康",
                "420g 重磅纯棉", "面料与版型", "[]", '["穿搭"]', "{}", 85,
                "2026-12-17T09:00:00",
            ),
        )
        st.con.executemany(
            "INSERT INTO records(record_id,platform,title,author,category,one_liner,summary,"
            "key_points_json,tags_json,extra_json,density_score,updated_at) "
            "VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
            rows,
        )
        st.con.commit()

        code, indexed = self._post("/api/search/reindex", {"limit": 100})
        self.assertEqual(code, 200, indexed)
        self.assertTrue(indexed["ok"])
        self.assertEqual(indexed["scanned"], 2)
        self.assertEqual(indexed["indexed"], 0)  # 无 Embedding Key 时仍提供离线模糊检索
        self.assertEqual(indexed["skipped"], 0)

        query = urllib.parse.urlencode({
            "q": "混合检索 架构", "platform": "bilibili", "category": "AI与工程", "limit": 20,
        })
        code, found = self._get("/api/search?" + query)
        self.assertEqual(code, 200, found)
        self.assertTrue(found["ok"])
        self.assertEqual(found["query"], "混合检索 架构")
        self.assertEqual(found["count"], 1)
        self.assertEqual(found["items"][0]["record_id"], "r_search")
        self.assertEqual(found["items"][0]["match_mode"], "fuzzy")

        code, empty = self._get("/api/search?q=" + urllib.parse.quote("混合检索") + "&platform=x")
        self.assertEqual(code, 200, empty)
        self.assertEqual(empty["items"], [])
        self.assertEqual(empty["count"], 0)

    def test_im_import_and_chat_rules_http(self):
        code, initial = self._get("/api/im/rules")
        self.assertEqual(code, 200, initial)
        self.assertEqual(initial, {"ok": True, "items": []})

        code, saved = self._post("/api/im/rules", {
            "chat_id": "room_v22@chatroom", "chat_name": "V2.2 通知群",
            "chat_type": "group", "rule": "auto",
        })
        self.assertEqual(code, 200, saved)
        self.assertEqual(saved, {"ok": True})
        code, rules = self._get("/api/im/rules")
        self.assertEqual(code, 200, rules)
        self.assertEqual(len(rules["items"]), 1)
        self.assertEqual(rules["items"][0]["rule"], "auto")

        code, imported = self._post("/api/im/import", {
            "format": "weflow_json",
            "auto_create_gtd": True,
            "content": {
                "chat_id": "room_v22@chatroom",
                "chat_name": "V2.2 通知群",
                "chat_type": "group",
                "messages": [{
                    "senderName": "班长", "formattedTime": "2026-12-06 14:00:00",
                    "text": "【报名提醒】请于12月11日18:00前提交报名表。",
                }],
            },
        })
        self.assertEqual(code, 200, imported)
        self.assertTrue(imported["ok"])
        self.assertEqual(imported["processed"], 1)
        self.assertEqual(imported["skipped_dupes"], 0)
        self.assertEqual(len(imported["created_todos"]), 1)

        code, text_imported = self._post("/api/im/import", {
            "format": "text", "chat_name": "文件传输助手", "chat_type": "self",
            "source": "wechat_export", "content": (
                "我 2026-12-06 15:00:00\n[链接] 混合检索架构长文\n"
                "https://mp.weixin.qq.com/s/v22_integration"
            ),
        })
        self.assertEqual(code, 200, text_imported)
        self.assertEqual(text_imported["processed"], 1)
        self.assertEqual(len(text_imported["mp_articles"]), 1)
        self.assertEqual(
            text_imported["mp_articles"][0]["url"],
            "https://mp.weixin.qq.com/s/v22_integration",
        )

    def test_algo_observation_and_audit_http(self):
        code, observed = self._post("/api/algo/observe", {
            "platform": "douyin", "topic": "标题党", "author": "测试账号",
            "title": "低密曝光样本", "action": "skipped", "density_score": 12,
            "reason": "无干货",
        })
        self.assertEqual(code, 200, observed)
        self.assertTrue(observed["ok"])
        self.assertGreater(observed["id"], 0)

        code, audit = self._get("/api/algo/audit?days=30")
        self.assertEqual(code, 200, audit)
        self.assertTrue(audit["ok"])
        self.assertTrue(audit["read_only"])
        self.assertEqual(audit["window_days"], 30)
        self.assertEqual(audit["source_counts"]["observations"], 1)
        self.assertEqual(audit["platform_health"]["douyin"]["total_samples"], 1)
        self.assertIn("drift_score", audit)

        code, rejected = self._post("/api/algo/observe", {
            "platform": "douyin", "action": "like",
        })
        self.assertEqual(code, 400, rejected)
        self.assertFalse(rejected["ok"])

    def test_life_domains_entries_guide_and_evaluation_http(self):
        code, domains = self._get("/api/life/domains")
        self.assertEqual(code, 200, domains)
        self.assertTrue(domains["ok"])
        by_domain = {item["domain"]: item for item in domains["domains"]}
        self.assertTrue({"wardrobe", "fitness", "meal_prep", "gear"} <= set(by_domain))
        self.assertEqual(by_domain["wardrobe"]["entry_count"], 0)

        code, imported = self._post("/api/life/entries", {
            "domain": "wardrobe",
            "items": [
                {
                    "order_id": "v22-bad", "platform": "淘宝", "title": "夏季涤纶通勤 T 恤",
                    "attributes": {"材质": "涤纶 35%"}, "verdict": "avoid", "notes": "夏天闷热",
                },
                {
                    "order_id": "v22-good", "platform": "京东", "title": "重磅纯棉居家服",
                    "attributes": {"材质": "重磅纯棉", "克重": "420g"},
                    "verdict": "love", "notes": "透气舒服",
                },
            ],
        })
        self.assertEqual(code, 200, imported)
        self.assertEqual(imported["imported"], 2)
        self.assertEqual(imported["failed"], 0)

        # 单条 item 形式与批量 items 形式走同一引擎。
        code, single = self._post("/api/life/entries", {
            "domain": "gear", "item": {"title": "机械键盘", "price": 399, "verdict": "ok"},
        })
        self.assertEqual(code, 200, single)
        self.assertEqual(single["imported"], 1)

        code, built = self._post("/api/life/guide/build", {
            "domain": "wardrobe", "user_goal": "夏季通勤不闷热",
        })
        self.assertEqual(code, 200, built)
        self.assertTrue(built["ok"])
        guide = built["guide"]
        self.assertEqual(guide["domain"], "wardrobe")
        self.assertEqual(guide["entry_count"], 2)
        self.assertEqual(guide["user_goal"], "夏季通勤不闷热")
        self.assertIn("涤纶", {item["term"] for item in guide["black_list"]})
        self.assertIn("重磅纯棉", {item["term"] for item in guide["red_list"]})

        code, fetched = self._get("/api/life/guide?domain=wardrobe")
        self.assertEqual(code, 200, fetched)
        self.assertEqual(fetched["domain"], "wardrobe")
        self.assertEqual(len(fetched["entries"]), 2)
        self.assertEqual(fetched["guide"]["title"], guide["title"])

        code, domains_after = self._get("/api/life/domains")
        self.assertEqual(code, 200, domains_after)
        counts = {item["domain"]: item["entry_count"] for item in domains_after["domains"]}
        self.assertEqual(counts["wardrobe"], 2)
        self.assertEqual(counts["gear"], 1)

        code, verdict = self._post("/api/life/evaluate", {
            "domain": "wardrobe",
            "candidate": {
                "title": "新款夏季通勤 T 恤", "price": 139,
                "attributes": {"材质": "棉 65%，涤纶 35%"},
                "url": "https://example.test/v22-item",
            },
        })
        self.assertEqual(code, 200, verdict)
        self.assertTrue(verdict["ok"])
        self.assertEqual(verdict["verdict"], "avoid")
        self.assertTrue(any("涤纶" in risk for risk in verdict["matched_risks"]))

    def test_vault_mp4_mime_and_traversal_guard(self):
        video = config.VAULT_ASSETS_DIR / "rec_v22" / "video.mp4"
        video.parent.mkdir(parents=True, exist_ok=True)
        payload = b"\x00\x00\x00\x18ftypmp42V22_INTEGRATION_VIDEO"
        video.write_bytes(payload)

        code, headers, body = self._get("/vault/assets/rec_v22/video.mp4", raw=True)
        self.assertEqual(code, 200)
        self.assertEqual(headers.get_content_type(), "video/mp4")
        self.assertEqual(body, payload)

        code, _, body = self._get("/vault/%2e%2e/khub.db", raw=True)
        self.assertIn(code, (403, 404))
        self.assertNotIn(b"SQLite format 3", body)

        code, headers, css_body = self._get("/static/v22_views.css", raw=True)
        self.assertEqual(code, 200)
        self.assertEqual(headers.get_content_type(), "text/css")
        self.assertGreater(len(css_body), 100)

        code, headers, js_body = self._get("/static/v22_views.js", raw=True)
        self.assertEqual(code, 200)
        self.assertEqual(headers.get_content_type(), "application/javascript")
        self.assertIn(b"ZhishuV22", js_body)

    def test_loopback_and_lan_authentication_for_v22_routes(self):
        # 回环桌面模式：V2.2 GET/POST 均强制校验 X-Zhishu-Token。
        code, _ = self._get("/api/search?q=test", token=None)
        self.assertEqual(code, 403)
        code, _ = self._post("/api/search/reindex", {}, token="wrong-token")
        self.assertEqual(code, 403)
        code, domains = self._get("/api/life/domains")
        self.assertEqual(code, 200, domains)

        server._actual_lan_access = True
        try:
            # LAN 模式允许普通 API 免 IPC Token，但敏感 shutdown 仍受保护。
            code, domains = self._get("/api/life/domains", token=None)
            self.assertEqual(code, 200, domains)
            self.assertTrue(domains["ok"])
            code, observed = self._post("/api/algo/observe", {
                "platform": "bilibili", "topic": "AI编程", "action": "exposed",
            }, token=None)
            self.assertEqual(code, 200, observed)
            self.assertGreater(observed["id"], 0)
            code, _ = self._post("/api/shutdown", {}, token=None)
            self.assertEqual(code, 403)
            code, _ = self._post("/api/shutdown", {}, token="forged-lan-token")
            self.assertEqual(code, 403)
        finally:
            server._actual_lan_access = False


if __name__ == "__main__":
    unittest.main()
