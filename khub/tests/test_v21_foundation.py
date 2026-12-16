# -*- coding: utf-8 -*-
"""V2.1 Block A foundation acceptance tests; all data lives in temporary directories."""
import json
import random
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = str(Path(__file__).resolve().parents[2])
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from khub import config
from khub.risk_guard import RiskGuard
from khub.schema import Record
from khub.settings_schema import (
    FOUNDATION_SETTINGS_SCHEMA,
    get_settings_schema_meta,
    merge_with_legacy_settings,
    validate_settings_patch,
)
from khub.store import Store


def record(rid: str, **kwargs) -> Record:
    values = dict(
        record_id=rid,
        platform="douyin",
        title=f"标题 {rid}",
        author="博主甲",
        category="AI 与工程",
        source="douyin_collection",
        status="text",
        transcript="用于 V2.1 统一底座测试的完整正文。",
    )
    values.update(kwargs)
    return Record(**values)


class V21FoundationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.store = Store(self.root / "foundation.db", auto_migrate_legacy=False, seed_demo=False)
        self.addCleanup(self._close_store)

    def _close_store(self):
        if getattr(self, "store", None) is not None:
            self.store.con.close()
            self.store = None

    def reopen_store(self):
        path = self.store.db_path
        self.store.con.close()
        self.store = Store(path, auto_migrate_legacy=False, seed_demo=False)

    def test_01_settings_defaults_legacy_merge_and_validation(self):
        old = {
            "llm_api_key": "already-configured",
            "channels": {"douyin_dm": False},
            "collection_policy": {"recent_days": 7},
            "cruise_policy": {"read_only": False},
        }
        merged = merge_with_legacy_settings(old)
        self.assertEqual(merged["collection_policy"]["mode"], "latest_n")
        self.assertEqual(merged["collection_policy"]["recent_days"], 7)
        self.assertEqual(merged["collection_policy"]["daily_index_limit"], 100)
        self.assertEqual(merged["collection_policy"]["daily_deep_limit"], 20)
        self.assertFalse(merged["channels"]["douyin_dm"])
        self.assertFalse(merged["multimodal"]["vision_upload_enabled"])
        self.assertEqual(merged["multimodal"]["storyboard_max_frames"], 6)
        self.assertEqual(merged["comments_policy"], {
            "enabled": True, "max_threads": 5, "max_replies_per_thread": 3, "min_quality_score": 40,
        })
        self.assertFalse(merged["cruise_policy"]["enabled"])
        self.assertEqual(merged["cruise_policy"]["whitelist_sources"], ["douyin_following", "bilibili_following"])
        self.assertTrue(merged["cruise_policy"]["read_only"])
        self.assertEqual(set(FOUNDATION_SETTINGS_SCHEMA), {
            "collection_policy", "multimodal", "comments_policy", "cruise_policy",
        })
        self.assertEqual(len(get_settings_schema_meta()), 6, "existing six-section UI remains compatible")

        clean, errors = validate_settings_patch({
            "collection_policy": {"mode": "recent_days", "recent_days": 0},
            "cruise_policy": {"read_only": False},
        })
        self.assertEqual(clean["collection_policy"]["recent_days"], 1)
        self.assertTrue(clean["cruise_policy"]["read_only"])
        self.assertTrue(any("recent_days" in error for error in errors))
        self.assertTrue(any("read_only" in error for error in errors))
        _, bad_mode = validate_settings_patch({"collection_policy": {"mode": "everything"}})
        self.assertTrue(bad_mode)

        old_paths = {
            key: getattr(config, key)
            for key in ("DATA_DIR", "SETTINGS_PATH", "LEGACY_MKB_SETTINGS", "LEGACY_DY_SETTINGS")
        }
        try:
            config.DATA_DIR = self.root / "settings"
            config.SETTINGS_PATH = config.DATA_DIR / "settings.json"
            config.LEGACY_MKB_SETTINGS = self.root / "missing-mkb.json"
            config.LEGACY_DY_SETTINGS = self.root / "missing-dy.json"
            config.DATA_DIR.mkdir(parents=True, exist_ok=True)
            config.SETTINGS_PATH.write_text(json.dumps(old, ensure_ascii=False), encoding="utf-8")
            loaded = config.load_settings()
            self.assertEqual(loaded["collection_policy"]["recent_days"], 7)
            self.assertEqual(loaded["collection_policy"]["daily_deep_limit"], 20)
            saved = config.save_settings({
                "cruise_policy": {"read_only": False},
                "multimodal": {"vision_upload_enabled": True},
            })
            self.assertTrue(saved["cruise_policy"]["read_only"])
            self.assertTrue(saved["multimodal"]["vision_upload_enabled"])
        finally:
            for key, value in old_paths.items():
                setattr(config, key, value)

    def test_02_permanent_blacklist_reingest_guard_and_unblock(self):
        rec = record("blocked-1")
        self.store.upsert(rec, write_md=False)
        self.assertTrue(self.store.block_record(rec.record_id, "not_useful"))
        self.assertTrue(self.store.is_blocked(rec.record_id))
        self.assertIsNone(self.store.get(rec.record_id))
        blocked = self.store.list_blocked()
        self.assertEqual(blocked[0]["title"], rec.title)
        self.assertEqual(blocked[0]["platform"], rec.platform)
        self.assertEqual(blocked[0]["author"], rec.author)
        self.assertEqual(blocked[0]["reason"], "not_useful")

        self.store.upsert(record(rec.record_id, title="重复同步"), write_md=False)
        self.assertIsNone(self.store.get(rec.record_id), "a later sync must never re-ingest a blocked ID")
        self.reopen_store()
        self.store.upsert(record(rec.record_id), write_md=False)
        self.assertIsNone(self.store.get(rec.record_id), "blacklist survives database restart")
        self.assertTrue(self.store.unblock_record(rec.record_id))
        self.assertFalse(self.store.is_blocked(rec.record_id))
        self.store.upsert(record(rec.record_id, title="允许恢复收录"), write_md=False)
        self.assertEqual(self.store.get(rec.record_id).title, "允许恢复收录")
        self.assertFalse(self.store.unblock_record("missing"))

    def test_03_repeated_share_appends_and_deduplicates_user_intent(self):
        self.store.upsert(record("intent-1", extra={"keep": "original"}), write_md=False)
        first = self.store.append_user_intent(
            "intent-1", "周末照着做", source="douyin_dm", msg_id="m1", ambiguous=True, ts=100.0,
        )
        self.store.append_user_intent(
            "intent-1", "周末照着做", source="douyin_dm", msg_id="m1", ambiguous=True, ts=101.0,
        )
        second = self.store.append_user_intent(
            "intent-1", "只提炼方法论", source="manual", msg_id="m2", ts=102.0,
        )
        self.assertEqual(len(first["events"]), 1)
        self.assertEqual(len(second["events"]), 2)
        self.assertEqual(second["latest"]["text"], "只提炼方法论")
        self.assertTrue(second["events"][0]["ambiguous"])
        rec = self.store.get("intent-1")
        self.assertEqual(rec.extra["keep"], "original")
        self.assertEqual(rec.extra["user_intent"], second)
        self.assertIsNone(self.store.append_user_intent("missing", "nothing"))

    def test_04_category_author_aggregation_and_precise_scope(self):
        self.store.upsert(record("a1", extra={"source_channel": "collection"}), write_md=False)
        self.store.upsert(record("a2", source="douyin_collection:默认收藏夹"), write_md=False)
        self.store.upsert(record("a3", author="博主乙", category="健身健康", source="douyin_like"), write_md=False)
        self.store.upsert(record("b1", platform="bilibili", author="UP主丙", source="bilibili_favorites"), write_md=False)

        authors = self.store.list_authors(platform="douyin", category="AI 与工程")
        self.assertEqual(authors, [{
            "author": "博主甲", "platform": "douyin", "category": "AI 与工程",
            "count": 2, "latest_ts": authors[0]["latest_ts"],
        }])
        self.assertTrue(authors[0]["latest_ts"])
        scoped = self.store.list_records_by_scope(
            platform="douyin", source_channel="douyin_collection", category="AI 与工程", author="博主甲",
        )
        self.assertEqual({item["record_id"] for item in scoped}, {"a1", "a2"})
        liked = self.store.list_records_by_scope(platform="douyin", source_channel="like", category="健身健康")
        self.assertEqual([item["record_id"] for item in liked], ["a3"])
        self.assertEqual(self.store.list_records_by_scope(author="UP主丙")[0]["platform"], "bilibili")

    def test_05_blueprint_storage_and_v22_extension_slot(self):
        saved = self.store.save_blueprint(
            "周末知识库实践",
            scope={"platform": "bilibili", "category": "AI 与工程"},
            record_ids=["b1", "b2"],
            markdown="# 实践步骤\n1. 建立目录",
            payload={"duration": 30},
            bid="blueprint-1",
        )
        self.assertEqual(saved["id"], "blueprint-1")
        self.assertEqual(saved["scope"]["category"], "AI 与工程")
        self.assertEqual(saved["record_ids"], ["b1", "b2"])
        self.assertEqual(saved["payload"], {"duration": 30})
        self.assertEqual(self.store.get_blueprint("blueprint-1")["markdown"], saved["markdown"])
        self.assertEqual(self.store.list_blueprints()[0]["title"], "周末知识库实践")
        self.assertIsNone(self.store.get_blueprint("missing"))
        slot = self.store.con.execute("SELECT v FROM meta WHERE k='v22_algo_profile'").fetchone()
        self.assertIsNotNone(slot)
        self.assertEqual(json.loads(slot["v"]), {})

    def test_06_sync_checkpoint_transaction_and_restart(self):
        saved = self.store.save_checkpoint(
            "douyin:collection:default", cursor="cursor-2", oldest_ts=1234.5,
            scanned_count=50, added_count=8, skipped_count=42, status="paused", pause_reason="daily_limit",
        )
        self.assertEqual(saved["cursor"], "cursor-2")
        self.reopen_store()
        loaded = self.store.get_checkpoint("douyin:collection:default")
        self.assertEqual(loaded["scanned_count"], 50)
        self.assertEqual(loaded["added_count"], 8)
        self.assertEqual(loaded["skipped_count"], 42)
        self.assertEqual(loaded["status"], "paused")
        self.assertEqual(loaded["pause_reason"], "daily_limit")
        self.assertTrue(self.store.reset_checkpoint("douyin:collection:default"))
        self.assertIsNone(self.store.get_checkpoint("douyin:collection:default"))
        self.assertFalse(self.store.reset_checkpoint("douyin:collection:default"))

    @staticmethod
    def risk_settings(index=2, deep=1):
        return {
            "collection_policy": {"daily_index_limit": index, "daily_deep_limit": deep},
            "cruise_policy": {"daily_minutes": 15, "daily_max_items": 10},
        }

    def test_07_risk_budget_ledger_day_rollover_and_human_delay(self):
        day = ["2026-01-01"]
        guard = RiskGuard(self.store, self.risk_settings(), rng=random.Random(7), today=lambda: day[0])
        self.assertEqual(guard.can_proceed(), (True, "ok"))
        guard.record_usage("index")
        guard.record_usage("vlm")
        guard.record_usage("cruise", minutes=2.5)
        self.assertTrue(guard.can_proceed("index")[0])
        guard.record_usage("index")
        self.assertFalse(guard.can_proceed("index")[0])
        self.assertIn("index_count", guard.can_proceed("index")[1])
        guard.record_usage("deep")
        self.assertFalse(guard.can_proceed("deep")[0])
        status = guard.status()
        self.assertEqual(status["used"]["index_count"], 2)
        self.assertEqual(status["used"]["deep_count"], 1)
        self.assertEqual(status["used"]["cruise_minutes"], 2.5)
        self.assertEqual(status["used"]["cruise_items"], 1)
        self.assertEqual(status["used"]["vlm_calls"], 1)
        self.assertEqual(status["remaining"]["index_count"], 0)
        self.assertIsNone(status["remaining"]["vlm_calls"])
        self.assertTrue(8 <= guard.human_delay_seconds(0) <= 20)
        self.assertTrue(120 <= guard.human_delay_seconds(10) <= 300)

        day[0] = "2026-01-02"
        self.assertEqual(guard.can_proceed(), (True, "ok"))
        self.assertEqual(guard.status()["used"]["index_count"], 0)
        self.assertEqual(guard.status()["date"], "2026-01-02")

    def test_08_circuit_breaker_restart_manual_clear_and_network_cooldown(self):
        now = [1000.0]
        guard = RiskGuard(self.store, self.risk_settings(), clock=lambda: now[0])
        guard.trigger_circuit_breaker("http_429")
        self.assertFalse(guard.can_proceed()[0])
        self.assertTrue(guard.status()["paused"])

        restarted = RiskGuard(self.store, self.risk_settings(), clock=lambda: now[0])
        self.assertTrue(restarted.status()["paused"], "manual breaker persists across restart")
        self.assertEqual(restarted.status()["reason"], "http_429")
        restarted.clear_circuit_breaker()
        self.assertTrue(restarted.can_proceed()[0])

        self.assertFalse(restarted.record_network_error("timeout"))
        restarted.record_success()
        self.assertFalse(restarted.record_network_error("timeout"))
        self.assertFalse(restarted.record_network_error("connection_reset"))
        self.assertTrue(restarted.record_network_error("timeout"))
        self.assertEqual(restarted.status()["cooldown_until"], 2800.0)
        self.assertFalse(restarted.can_proceed()[0])
        now[0] += 1799
        self.assertFalse(restarted.can_proceed()[0])
        now[0] += 1
        self.assertTrue(restarted.can_proceed()[0], "network-only cooldown resumes automatically after 30 minutes")
        self.assertFalse(restarted.status()["paused"])


if __name__ == "__main__":
    unittest.main()
