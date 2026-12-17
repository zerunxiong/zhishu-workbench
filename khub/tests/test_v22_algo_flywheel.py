# -*- coding: utf-8 -*-
"""V2.2 Stream 3：跨平台算法透明化/反向飞轮审计引擎 + 纯美学无文案剪辑原片永久留存单元测试。"""
import json
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = str(Path(__file__).resolve().parents[2])
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from khub import algo_flywheel, config, pipeline
from khub.adapters.base import FetchResult
from khub.schema import Record
from khub.store import Store


class NoSpeech(Exception):
    pass


class AlgoFlywheelTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.store = Store(db_path=self.root / "flywheel.db", auto_migrate_legacy=False)
        self.addCleanup(self.store.con.close)

    def test_record_observation_read_only_and_window(self):
        algo_flywheel.ensure_algo_tables(self.store)
        algo_flywheel.ensure_algo_tables(self.store)  # 幂等建表

        id1 = algo_flywheel.record_observation(
            self.store,
            platform="DouYin",
            topic="搞笑段子",
            author="水军号A",
            title="震惊！一分钟笑到肚子疼",
            action="skipped",
            density_score=10,
            reason="无干货纯娱乐",
        )
        id2 = algo_flywheel.record_observation(
            self.store,
            platform="bilibili",
            topic="AI编程",
            author="硬核UP主",
            title="手把手拆解混合检索源码",
            action="ingested",
            density_score=88,
            reason="高密干货",
        )
        # 45 天前的旧记录不应落入默认 30 天窗口
        old_ts = time.time() - 45 * 86400
        algo_flywheel.record_observation(
            self.store,
            platform="douyin",
            topic="陈旧话题",
            title="45天前曝光",
            action="exposed",
            density_score=20,
            observed_at=old_ts,
        )

        self.assertGreater(id1, 0)
        self.assertGreater(id2, id1)

        recent = algo_flywheel.list_observations(self.store, days=30)
        self.assertEqual(len(recent), 2)
        self.assertEqual({r["platform"] for r in recent}, {"douyin", "bilibili"})

        # 严格只读约束：禁止记录/模拟任何互动写操作
        for forbidden in ("like", "comment", "follow", "dm"):
            with self.assertRaises(ValueError):
                algo_flywheel.record_observation(
                    self.store,
                    platform="douyin",
                    topic="测试",
                    action=forbidden,
                )

    def test_audit_drift_alerts_steering_and_persistence(self):
        target_profile = {
            "algo_steering_profile": {
                "boost_topics": [
                    {"topic": "AI编程", "weight": 0.9, "keywords": ["Agent", "RAG", "源码"]},
                    {"topic": "效率工具", "weight": 0.7, "keywords": ["开源", "工作流"]},
                ],
                "boost_authors": [
                    {"author": "硬核极客", "platform": "douyin", "category": "AI编程", "weight": 0.9},
                    {"author": "架构师老王", "platform": "bilibili", "category": "AI编程", "weight": 0.85},
                ],
                "suppress_signals": {
                    "platforms": ["douyin"],
                    "keywords": ["带货", "标题党", "搞笑段子"],
                    "patterns": ["营销带货与软广"],
                    "authors": [{"author": "水军带货号", "platform": "douyin"}],
                    "categories": ["无干货/纯画面"],
                },
            }
        }

        # 抖音被低质噪音与带货淹没（6 条噪音 + 1 条正向）
        for i in range(4):
            algo_flywheel.record_observation(
                self.store,
                platform="douyin",
                topic="搞笑段子",
                author="水军带货号",
                title=f"震惊标题党带货段子 #{i}",
                action="skipped" if i % 2 == 0 else "exposed",
                density_score=12,
                reason="标题党带货",
            )
        algo_flywheel.record_observation(
            self.store,
            platform="douyin",
            topic="直播带货",
            author="水军带货号",
            title="9块9清仓带货广告",
            action="blocked",
            density_score=5,
            reason="营销带货与软广",
        )
        algo_flywheel.record_observation(
            self.store,
            platform="douyin",
            topic="AI编程",
            author="硬核极客",
            title="Agent 本地工作流架构拆解",
            action="ingested",
            density_score=86,
            reason="高密干货",
        )

        # B站高干货、低噪音（4 条全部命中目标画像）
        for i in range(4):
            algo_flywheel.record_observation(
                self.store,
                platform="bilibili",
                topic="AI编程" if i < 3 else "效率工具",
                author="架构师老王",
                title=f"开源 RAG 源码剖析第 {i + 1} 期",
                action="ingested",
                density_score=88,
                reason="硬核实操",
            )

        report = algo_flywheel.audit_algorithm_drift(
            self.store, user_profile=target_profile, days=30
        )

        self.assertTrue(report["read_only"])
        self.assertGreaterEqual(report["drift_score"], 35)
        self.assertLessEqual(report["drift_score"], 100)

        # 验证平台健康度：B站干货率高，抖音噪音率高
        dy = report["platform_health"]["douyin"]
        bl = report["platform_health"]["bilibili"]
        self.assertGreater(dy["noise_rate"], 0.7)
        self.assertLess(dy["quality_rate"], 0.3)
        self.assertGreater(bl["quality_rate"], 0.9)
        self.assertEqual(bl["noise_rate"], 0.0)

        # 验证信息茧房 / 低质泛滥 / 屏蔽回流告警
        alert_kinds = {a["kind"] for a in report["bubble_alerts"]}
        self.assertIn("low_quality_flood", alert_kinds)
        self.assertIn("noise_bubble", alert_kinds)
        self.assertIn("suppressed_intrusion", alert_kinds)

        # 验证跨平台可确认反向引导建议
        action_types = {a["action_type"] for a in report["steering_actions"]}
        self.assertIn("search_and_watch", action_types)
        self.assertIn("mark_not_interested", action_types)
        self.assertIn("whitelist_cruise_priority", action_types)
        for act in report["steering_actions"]:
            self.assertTrue(act["requires_user_confirmation"])
            self.assertFalse(act["automation_allowed"])

        search_act = next(a for a in report["steering_actions"] if a["action_type"] == "search_and_watch")
        self.assertEqual(search_act["platform"], "douyin")
        self.assertIn("硬核极客", search_act["authors"])

        priority_act = next(a for a in report["steering_actions"] if a["action_type"] == "whitelist_cruise_priority")
        self.assertIn("bilibili", priority_act["recommended_platforms"])
        self.assertIn("douyin", priority_act["deprioritize_platforms"])

        # 验证已持久化至 store.meta['v22_algo_profile']
        row = self.store.con.execute(
            "SELECT v FROM meta WHERE k='v22_algo_profile'"
        ).fetchone()
        self.assertIsNotNone(row)
        persisted = json.loads(row["v"])
        self.assertEqual(persisted["drift_score"], report["drift_score"])
        self.assertIn("douyin", persisted["platform_health"])
        self.assertEqual(algo_flywheel.load_algo_profile(self.store)["drift_score"], report["drift_score"])

    def test_aligned_feed_has_low_drift_and_auto_profile(self):
        # 在主库写入高密馆藏与一条手动拉黑，测试 user_profile=None 自动构建路径
        for i in range(3):
            self.store.upsert(
                Record(
                    record_id=f"bilibili_aligned_{i}",
                    platform="bilibili",
                    platform_id=f"aligned_{i}",
                    title=f"AI编程与开源工具深度实战 {i}",
                    author="信任博主X",
                    status="text",
                    density_score=90,
                    density_tier="high",
                    category="AI编程",
                    tags=["AI编程", "开源工具"],
                    transcript="深入讲解 RAG 架构与工程实践细节。" * 10,
                ),
                write_md=False,
            )
            algo_flywheel.record_observation(
                self.store,
                platform="bilibili",
                topic="AI编程",
                author="信任博主X",
                title=f"AI编程与开源工具深度实战 {i}",
                action="ingested",
                density_score=90,
            )

        report = algo_flywheel.audit_algorithm_drift(self.store, user_profile=None, days=30)
        self.assertLess(report["drift_score"], 20)
        self.assertEqual(report["drift_level"], "low")
        self.assertEqual(report["bubble_alerts"], [])
        self.assertEqual(report["platform_health"]["bilibili"]["quality_rate"], 1.0)
        self.assertEqual(report["platform_health"]["bilibili"]["noise_rate"], 0.0)


class KeepOriginalVideoTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.media_dir = self.root / "media"
        self.vault_dir = self.root / "vault"
        self.assets_dir = self.vault_dir / "assets"
        self.docs_dir = self.root / "docs"
        self.media_dir.mkdir(parents=True, exist_ok=True)
        self.store = Store(db_path=self.root / "video_keep.db", auto_migrate_legacy=False)
        self.addCleanup(self.store.con.close)
        self.settings = {
            "auto_dehydrate": False,
            "auto_workbench": False,
            "auto_clean_media": True,
            "keep_media_days": 0,
            "media_frames": {"enabled": False},
            "multimodal": {"vision_upload_enabled": False},
        }

    def test_should_keep_original_video_rules(self):
        # 1) 显式标记 keep_original_video=True，即使长文案也保留
        r_manual = Record(
            record_id="bili_manual",
            platform="bilibili",
            title="长文教程但用户手动要求保留原片",
            media_type="video",
            transcript="这是一段很长的教程文案内容。" * 20,
            extra={"keep_original_video": True},
        )
        self.assertTrue(pipeline.should_keep_original_video(r_manual))

        # 2) genre == "cinema" 且无文案 / 极短文案 (< 60 字)
        r_cinema = Record(
            record_id="dy_cinema",
            platform="douyin",
            title="深夜霓虹雨夜慢镜头",
            media_type="video",
            transcript="氛围感拉满。",
            extra={"content_genre": "cinema"},
        )
        self.assertTrue(pipeline.should_keep_original_video(r_cinema))

        # 3) 标题/标签命中美学关键词（AMV / 混剪 / 踩点 / 风景 / 摄影 / 视觉 / BGM）且 < 60 字
        r_amv = Record(
            record_id="dy_amv",
            platform="douyin",
            title="赛博朋克高燃 AMV 踩点混剪",
            media_type="video",
            transcript="",
        )
        self.assertTrue(pipeline.should_keep_original_video(r_amv))

        r_tag = Record(
            record_id="dy_tag",
            platform="douyin",
            title="川西日照金山",
            tags=["风景", "摄影"],
            media_type="video",
            transcript="美哭了",
        )
        self.assertTrue(pipeline.should_keep_original_video(r_tag))

        # 4) 普通高字数视频 (>= 60 字)，即使标题含“剪辑”也不触发自动保留
        r_long_tutorial = Record(
            record_id="bili_long",
            platform="bilibili",
            title="达芬奇剪辑调色全流程详细教学",
            media_type="video",
            transcript="第一步打开节点面板，第二步设置色彩空间转换，第三步调整一级校色轮并保存预设模板，确保画面对比度自然柔和。" * 2,
            extra={"content_genre": "cinema"},
        )
        self.assertFalse(pipeline.should_keep_original_video(r_long_tutorial))

        # 5) 非视频类型默认不触发
        r_note = Record(
            record_id="xhs_note",
            platform="xiaohongshu",
            title="风景摄影构图合集",
            media_type="note",
            transcript="好看",
        )
        self.assertFalse(pipeline.should_keep_original_video(r_note))

    def test_aesthetic_video_persisted_and_protected_from_auto_clean(self):
        temp_video = self.media_dir / "aesthetic_clip.mp4"
        payload = b"FAKE_MP4_HEADER_AESTHETIC_CLIP_BYTES_1234567890"
        temp_video.write_bytes(payload)

        fr = FetchResult(
            platform="douyin",
            platform_id="amv001",
            title="冰岛极光延时摄影 BGM 踩点混剪",
            author="视觉旅拍",
            media_type="video",
            media_path=str(temp_video),
            text="",
        )

        with patch.object(config, "load_settings", return_value=dict(self.settings)), \
             patch.object(config, "VAULT_DIR", self.vault_dir), \
             patch.object(config, "VAULT_ASSETS_DIR", self.assets_dir), \
             patch.object(config, "DOCS_DIR", self.docs_dir), \
             patch.object(config, "MEDIA_DIR", self.media_dir), \
             patch.object(pipeline.asr, "transcribe_media", side_effect=NoSpeech("几乎没有说话")):
            rec = pipeline.process_fetch_result(fr, store=self.store, do_dehydrate=False, log=lambda _: None)

            permanent_video = self.assets_dir / rec.record_id / "video.mp4"
            self.assertTrue(rec.extra.get("keep_original_video"))
            self.assertEqual(rec.extra.get("video_asset_path"), f"assets/{rec.record_id}/video.mp4")
            self.assertTrue(permanent_video.is_file())
            self.assertEqual(permanent_video.read_bytes(), payload)

            # 临时 MEDIA_DIR 缓存应已清理，但永久留存原片安然无恙
            self.assertFalse(temp_video.exists())

            # 即使再次手动触发 cleanup_record_media（甚至 media_path 指向永久原片）与 purge_media_cache，也绝不误删
            rec.media_path = str(permanent_video)
            pipeline.cleanup_record_media(rec, log=lambda _: None)
            pipeline.purge_media_cache(keep_days=0)
            self.assertTrue(permanent_video.is_file())
            self.assertEqual(permanent_video.read_bytes(), payload)

        saved = self.store.get(rec.record_id)
        self.assertIsNotNone(saved)
        self.assertTrue(saved.extra.get("keep_original_video"))
        self.assertEqual(saved.extra.get("video_asset_path"), f"assets/{rec.record_id}/video.mp4")

    def test_regular_long_transcript_video_cleaned_without_vault_copy(self):
        temp_video = self.media_dir / "lecture.mp4"
        temp_video.write_bytes(b"FAKE_MP4_LECTURE_BYTES")
        long_text = (
            "本节课程系统讲解向量检索与全文检索的混合召回原理，包括倒排索引构建、"
            "BM25 相关性打分、余弦相似度计算、以及倒数排名融合 RRF 在工程落地中的参数调优方法。"
        )
        self.assertGreaterEqual(len(long_text), 60)

        fr = FetchResult(
            platform="bilibili",
            platform_id="BV1normal001",
            title="混合语义检索工程实战详解",
            author="工程课代表",
            media_type="video",
            media_path=str(temp_video),
            text=long_text,
        )

        with patch.object(config, "load_settings", return_value=dict(self.settings)), \
             patch.object(config, "VAULT_DIR", self.vault_dir), \
             patch.object(config, "VAULT_ASSETS_DIR", self.assets_dir), \
             patch.object(config, "DOCS_DIR", self.docs_dir), \
             patch.object(config, "MEDIA_DIR", self.media_dir):
            rec = pipeline.process_fetch_result(fr, store=self.store, do_dehydrate=False, log=lambda _: None)

        self.assertFalse(rec.extra.get("keep_original_video", False))
        self.assertNotIn("video_asset_path", rec.extra)
        self.assertFalse((self.assets_dir / rec.record_id / "video.mp4").exists())
        self.assertFalse(temp_video.exists())
        self.assertEqual(rec.media_path, "")


if __name__ == "__main__":
    unittest.main()
