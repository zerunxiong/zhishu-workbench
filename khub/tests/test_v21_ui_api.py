# -*- coding: utf-8 -*-
"""V2.1 Wave 2 (Block D) 端到端 HTTP API 与前端静态资源集成单测。"""
import json
import sys
import threading
import unittest
import urllib.error
import urllib.parse
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = str(Path(__file__).resolve().parents[2])
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from khub import config, server
from khub.risk_guard import RiskGuard
from khub.schema import Record
from khub.store import Store


class V21UiApiTests(unittest.TestCase):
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
        config.DB_PATH = self.td / "khub_v21.db"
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

        # 预置隔离测试数据
        st = Store(db_path=config.DB_PATH, auto_migrate_legacy=False, seed_demo=False)
        try:
            r1 = Record(
                record_id="dy_v21_001",
                platform="douyin",
                platform_id="v21_001",
                source="douyin_dm",
                source_url="https://www.douyin.com/video/7000001",
                title="本地 RAG 知识库最小落地架构与避坑实操",
                author="硬核工程师老王",
                category="AI 与工程",
                status="text",
                density_score=89,
                density_tier="high",
                content_type="tutorial_method",
                one_liner="先跑通 SQLite FTS5 + 向量混合检索，再按真实查询瓶颈加 Reranker。",
                summary="详解本地部署 RAG 工作流的软件搭配与常见误区。",
                key_points=["优先用 SQLite 零运维底座", "切分长度控制在 500 字以内"],
                transcript="这是一段用于测试 V2.1 综合蒸馏与用户画像的高密度工程实操逐字稿。",
                created_at="2026-12-17T08:30:00",
                updated_at="2026-12-17T08:30:00",
                extra={
                    "sub_channel": "douyin_dm",
                    "dm_contact": "架构师老李",
                    "published_at": "2026-12-17T08:30:00",
                    "collected_at": "2026-12-17T08:30:00",
                    "user_intent": {"latest": "周末实操本地部署", "events": [{"text": "周末实操本地部署"}]},
                    "note": {
                        "steps": ["准备 SQLite FTS5 索引", "接入本地嵌入模型并做评测"],
                        "tools": [{"name": "SQLite FTS5", "use": "本地轻量全文检索引擎"}],
                    },
                    "comments_threads": [
                        {
                            "author": "实测网友A",
                            "text": "实测中文短词检索建议加 trigram，否则 2 字词容易漏召回。",
                            "likes": 128,
                            "replies": [{"author": "硬核工程师老王", "text": "补充很准，确实需要配合 LIKE 回退。"}],
                        }
                    ],
                },
            )
            r2 = Record(
                record_id="bili_v21_002",
                platform="bilibili",
                platform_id="BV1v21test",
                source="bilibili_favorites",
                source_url="https://www.bilibili.com/video/BV1v21test",
                title="开源本地知识管理工具横向评测与选型",
                author="硬核工程师老王",
                category="AI 与工程",
                status="text",
                density_score=84,
                density_tier="high",
                content_type="tool_project",
                one_liner="把原始 Markdown 留在本地磁盘，才能避免平台锁定。",
                summary="对比三款开源本地知识库的同步与检索能力。",
                key_points=["纯文本 Markdown 长期可读", "优先选支持 SQLite 本地索引的工具"],
                transcript="对比本地知识库工具链，强调数据主权与零云端依赖。",
                created_at="2026-12-17T09:15:00",
                updated_at="2026-12-17T09:15:00",
                extra={
                    "collected_at": "2026-12-17T09:15:00",
                    "note": {
                        "steps": ["导出 Markdown 双向备份"],
                        "tools": [{"name": "Obsidian", "use": "本地双链笔记前端"}],
                    },
                },
            )
            r3 = Record(
                record_id="dy_v21_noise_003",
                platform="douyin",
                platform_id="v21_noise_003",
                source="douyin_like",
                title="震惊！3分钟学会暴富标题党带货视频",
                author="营销号小张",
                category="商业与财经",
                status="text",
                density_score=18,
                density_tier="low",
                noise_reason="标题党带货软广",
                one_liner="纯营销推广无实质干货。",
                created_at="2026-12-17T10:00:00",
                updated_at="2026-12-17T10:00:00",
                extra={"sub_channel": "douyin_like", "collected_at": "2026-12-17T10:00:00"},
            )
            st.upsert(r1, write_md=False)
            st.upsert(r2, write_md=False)
            st.upsert(r3, write_md=False)
            sid = st.add_action_step("dy_v21_001", "跑通 SQLite 混合检索脚本")
            st.toggle_action_step(sid, True)
            st.save_checkpoint(
                "douyin:collection",
                cursor="cur_page_3",
                oldest_ts=1700000000.0,
                scanned_count=60,
                added_count=18,
                skipped_count=42,
                status="ok",
            )
        finally:
            st.con.close()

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

    def _req_json(self, path: str, payload: dict | None = None) -> tuple[int, dict]:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8") if payload is not None else None
        headers = {"Content-Type": "application/json"} if payload is not None else {}
        req = urllib.request.Request(
            self.base + path,
            data=data,
            headers=headers,
            method="POST" if payload is not None else "GET",
        )
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as he:
            return he.code, json.loads(he.read().decode("utf-8"))

    def _req_text(self, path: str) -> tuple[int, str, str]:
        with urllib.request.urlopen(self.base + path, timeout=10) as resp:
            return resp.status, resp.headers.get("Content-Type", ""), resp.read().decode("utf-8")

    def test_01_static_assets_and_v21_frontend_wiring(self):
        code, ctype, html = self._req_text("/")
        self.assertEqual(code, 200)
        self.assertIn("text/html", ctype)
        self.assertIn("知枢工作台", html)
        self.assertNotIn("脱水 · 思辨 · 落地", html)
        for asset in (
            "/static/tour.css",
            "/static/v21_views.css",
            "/static/brand_icons.js",
            "/static/tour.js",
            "/static/v21_views.js",
            "/static/app.js",
        ):
            self.assertIn(asset, html)
            acode, _, body = self._req_text(asset)
            self.assertEqual(acode, 200, f"{asset} should return 200")
            self.assertGreater(len(body), 200)

        self.assertIn('data-view="distill"', html)
        self.assertIn('data-view="portrait"', html)
        self.assertIn('id="ov-headline"', html)
        self.assertIn('id="ov-partition"', html)

        _, _, app_js = self._req_text("/static/app.js")
        for hook in (
            "platformLogoSvg",
            "categoryIconSvg",
            "renderHeadlineFrontPage",
            "renderPlatformPartitionBar",
            "renderSectorAuthorDistiller",
            "renderUserPortraitPanel",
            "renderAutonomyPolicyCard",
            "ZhishuTour.startDefault",
            "/api/records/block",
            "/api/records/blocked",
            "/api/records/unblock",
            "/api/distill/blueprint",
            "/api/profile",
            "/api/risk/status",
            "/api/risk/resume",
            "/api/cruise/briefing",
        ):
            self.assertIn(hook, app_js, f"app.js should wire {hook}")

    def test_02_blocklist_and_recycle_bin_roundtrip(self):
        code, res = self._req_json("/api/records/block", {"record_id": "dy_v21_noise_003", "reason": "标题党带货"})
        self.assertEqual(code, 200)
        self.assertTrue(res["ok"])

        code, blocked = self._req_json("/api/records/blocked")
        self.assertEqual(code, 200)
        self.assertEqual(blocked["count"], 1)
        self.assertEqual(blocked["items"][0]["record_id"], "dy_v21_noise_003")
        self.assertEqual(blocked["items"][0]["reason"], "标题党带货")

        # 记录已从主列表移除
        code, recs = self._req_json("/api/records?limit=50")
        self.assertEqual(code, 200)
        ids = [r["record_id"] for r in recs["items"]]
        self.assertNotIn("dy_v21_noise_003", ids)
        self.assertIn("dy_v21_001", ids)

        # 回收站恢复
        code, unres = self._req_json("/api/records/unblock", {"record_id": "dy_v21_noise_003"})
        self.assertEqual(code, 200)
        self.assertTrue(unres["ok"])

        code, blocked_after = self._req_json("/api/records/blocked")
        self.assertEqual(code, 200)
        self.assertEqual(blocked_after["items"], [])

        # 缺少 record_id 应返回 400
        code, err = self._req_json("/api/records/block", {})
        self.assertEqual(code, 400)
        self.assertFalse(err["ok"])

    def test_03_authors_and_cross_video_distill_blueprint(self):
        qs_cat = urllib.parse.quote("AI 与工程")
        code, auth = self._req_json(f"/api/authors?category={qs_cat}&with_records=1")
        self.assertEqual(code, 200)
        self.assertGreaterEqual(auth["count"], 2)
        names = {a["author"] for a in auth["items"]}
        self.assertIn("硬核工程师老王", names)
        self.assertTrue(all("records" in a and len(a["records"]) >= 1 for a in auth["items"]))

        code, dy_auth = self._req_json(f"/api/authors?platform=douyin&category={qs_cat}")
        self.assertEqual(code, 200)
        self.assertEqual(dy_auth["count"], 1)
        self.assertEqual(dy_auth["items"][0]["platform"], "douyin")

        code, bp = self._req_json(
            "/api/distill/blueprint",
            {
                "record_ids": ["dy_v21_001", "bili_v21_002"],
                "scope_label": "AI 与工程 · 硬核工程师老王",
                "user_goal": "周末搭起一套本地离线知识库",
            },
        )
        self.assertEqual(code, 200)
        self.assertTrue(bp["ok"])
        self.assertTrue(bp["id"])
        self.assertIn("skill_markdown", bp)
        self.assertTrue(bp["skill_markdown"].startswith("---\n"))
        self.assertIn("name:", bp["skill_markdown"])
        self.assertIn("周末搭起一套本地离线知识库", bp["skill_markdown"])
        self.assertEqual(len(bp["result"]["citations"]), 2)

        # 落库可查
        code, bps = self._req_json("/api/blueprints")
        self.assertEqual(code, 200)
        self.assertGreaterEqual(bps["count"], 1)
        self.assertEqual(bps["items"][0]["id"], bp["id"])

        # 无匹配记录返回 400
        code, bad_bp = self._req_json("/api/distill/blueprint", {"author": "不存在的博主_xyz"})
        self.assertEqual(code, 400)
        self.assertFalse(bad_bp["ok"])

    def test_04_user_profile_and_cache_behavior(self):
        code, p1 = self._req_json("/api/profile?refresh=1&use_llm=0")
        self.assertEqual(code, 200)
        self.assertTrue(p1["ok"])
        self.assertFalse(p1["cached"])
        self.assertGreaterEqual(p1["sample_size"], 3)
        self.assertIn("identity_facets", p1)
        self.assertIn("topic_spectrum", p1)
        self.assertIn("trusted_authors", p1)
        self.assertIn("intent_and_action", p1)
        self.assertIn("noise_aversion", p1)
        self.assertIn("algo_steering_profile", p1)
        self.assertIn("markdown_portrait", p1)

        # 二次读取命中缓存
        code, p2 = self._req_json("/api/profile")
        self.assertEqual(code, 200)
        self.assertTrue(p2["cached"])
        self.assertEqual(p2["generated_at"], p1["generated_at"])

    def test_05_risk_status_circuit_breaker_resume_and_autonomy_settings(self):
        st = Store(db_path=config.DB_PATH, auto_migrate_legacy=False, seed_demo=False)
        try:
            RiskGuard(st).trigger_circuit_breaker("captcha_challenge")
        finally:
            st.con.close()

        code, r1 = self._req_json("/api/risk/status")
        self.assertEqual(code, 200)
        self.assertTrue(r1["ok"])
        self.assertTrue(r1["paused"])
        self.assertEqual(r1["reason"], "captcha_challenge")
        self.assertEqual(len(r1["checkpoints"]), 1)
        self.assertEqual(r1["checkpoints"][0]["scope_key"], "douyin:collection")
        self.assertEqual(r1["checkpoints"][0]["scanned_count"], 60)

        code, res = self._req_json("/api/risk/resume", {})
        self.assertEqual(code, 200)
        self.assertTrue(res["ok"])
        self.assertFalse(res["paused"])

        code, r2 = self._req_json("/api/risk/status")
        self.assertEqual(code, 200)
        self.assertFalse(r2["paused"])

        # V2.1 自主权策略通过 /api/settings 校验落库
        code, s_res = self._req_json(
            "/api/settings",
            {
                "collection_policy": {"mode": "recent_days", "recent_days": 14},
                "multimodal": {"vision_upload_enabled": True},
                "comments_policy": {"enabled": True},
                "cruise_policy": {"enabled": True, "daily_minutes": 10, "daily_max_items": 8, "read_only": True},
            },
        )
        self.assertEqual(code, 200)
        self.assertTrue(s_res["ok"])
        self.assertEqual(s_res["settings"]["collection_policy"]["mode"], "recent_days")
        self.assertEqual(s_res["settings"]["collection_policy"]["recent_days"], 14)
        self.assertTrue(s_res["settings"]["cruise_policy"]["read_only"])

    def test_06_cruise_daily_briefing_zero_cost(self):
        code, brief = self._req_json("/api/cruise/briefing?date=2026-12-17")
        self.assertEqual(code, 200)
        self.assertTrue(brief["ok"])
        self.assertEqual(brief["date"], "2026-12-17")
        self.assertIn("今日高维信息秘书简报", brief["markdown"])
        self.assertIn("零额外大模型调用", brief["markdown"])
        self.assertIn("本地 RAG 知识库最小落地架构与避坑实操", brief["markdown"])
        self.assertIn("实测网友A", brief["markdown"])


if __name__ == "__main__":
    unittest.main()
