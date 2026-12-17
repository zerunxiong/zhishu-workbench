# -*- coding: utf-8 -*-
"""V2.2 方向 A：混合语义模糊检索引擎与 Flow Launcher 插件单元测试。"""
import json
import sqlite3
import subprocess
import sys
import unittest
from pathlib import Path

from khub.semantic_search import hybrid_search, index_records


class SemanticSearchTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.db.row_factory = sqlite3.Row
        self.db.execute(
            """CREATE TABLE records (
                record_id TEXT PRIMARY KEY,
                platform TEXT,
                title TEXT,
                author TEXT,
                category TEXT,
                one_liner TEXT,
                summary TEXT,
                key_points_json TEXT,
                tags_json TEXT,
                extra_json TEXT,
                density_score INTEGER,
                updated_at TEXT
            )"""
        )
        self.db.execute(
            "INSERT INTO records VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                "r1",
                "douyin",
                "低成本防风控刷视频方案",
                "博主A",
                "AI 与工程",
                "使用本地 Edge 持久会话与随机间隔防封号",
                "结合分镜拼图与精华热评做高密度脱水",
                '["静音 Edge 会话", "每日用量账本"]',
                '["防风控", "抖音"]',
                json.dumps({"user_intent": {"latest": "对照知枢巡航架构"}, "short_title": "防风控刷视频方案"}, ensure_ascii=False),
                90,
                "2026-12-17T10:00:00",
            ),
        )
        self.db.execute(
            "INSERT INTO records VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                "r2",
                "bilibili",
                "冬季重磅纯棉卫衣面料挑选指南",
                "穿搭博主B",
                "生活与健康",
                "420g 精梳棉不易起球且版型挺括",
                "对比纯棉与涤纶混纺的透气与垂感",
                '["精梳棉", "克重 420g"]',
                '["穿搭", "面料"]',
                json.dumps({"user_intent": {"latest": "下次买卫衣参考"}, "short_title": "纯棉卫衣挑选指南"}, ensure_ascii=False),
                85,
                "2026-12-17T09:00:00",
            ),
        )
        self.db.commit()

    def tearDown(self):
        self.db.close()

    def test_offline_fuzzy_without_model(self):
        res = hybrid_search(self.db, "防风控 刷视频")
        self.assertTrue(res)
        self.assertEqual(res[0]["record_id"], "r1")
        self.assertEqual(res[0]["match_mode"], "fuzzy")

    def test_platform_and_category_filters(self):
        res = hybrid_search(self.db, "卫衣 面料", platform="bilibili", category="生活与健康")
        self.assertEqual(len(res), 1)
        self.assertEqual(res[0]["record_id"], "r2")
        self.assertEqual(hybrid_search(self.db, "卫衣", platform="x"), [])

    def test_vector_hybrid_and_incremental_dedupe(self):
        calls = []

        def fake_post(url, payload, headers):
            calls.append(payload["input"])
            vecs = []
            for text in payload["input"]:
                if "棉" in text or "衣服" in text or "卫衣" in text:
                    vecs.append([0.0, 1.0, 0.0])
                else:
                    vecs.append([1.0, 0.0, 0.0])
            return {"data": [{"index": i, "embedding": v} for i, v in enumerate(vecs)]}

        cfg = {"api_key": "sk-test", "embedding_model": "mock-emb"}
        first = index_records(self.db, settings=cfg, http_post=fake_post)
        second = index_records(self.db, settings=cfg, http_post=fake_post)
        self.assertEqual(first["indexed"], 2)
        self.assertEqual(second["indexed"], 0)
        self.assertEqual(second["skipped"], 2)

        # 纯语义查询（无字面完全匹配，靠向量余弦 + RRF 召回 r2）
        res = hybrid_search(self.db, "买衣服看面料", settings=cfg, http_post=fake_post)
        self.assertEqual(res[0]["record_id"], "r2")
        self.assertEqual(res[0]["match_mode"], "hybrid")

    def test_flow_launcher_plugin_manifest(self):
        root = Path(__file__).resolve().parents[2]
        manifest = json.loads((root / "integrations/flow-launcher-zhishu/plugin.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest.get("ActionKeyword"), "zs")
        self.assertTrue((root / "integrations/flow-launcher-zhishu/main.py").is_file())


if __name__ == "__main__":
    unittest.main()
