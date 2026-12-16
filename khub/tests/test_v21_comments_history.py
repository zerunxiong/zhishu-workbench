# -*- coding: utf-8 -*-
"""V2.1 Block C：评论、自选历史范围、来源元数据与只读巡航离线验收。"""
import unittest
import urllib.error
from datetime import datetime, timezone

from khub import channels
from khub.adapters import douyin
from khub.comment_filter import score_comment, select_comment_threads
from khub.cruise import CruiseSession, decide_watch_action, generate_daily_briefing_markdown
from khub.vendor import bili


class CommentFilterTests(unittest.TestCase):
    def test_spam_hot_comments_are_rejected_even_with_100k_likes(self):
        spam_texts = [
            "哈哈哈哈哈", "666666", "求BGM", "第一！", "已三连", "蹲", "绝了",
            "破防了", "@小明 @小红", "🤣🤣👍", "！！！？？？", "说的好",
        ]
        for text in spam_texts:
            with self.subTest(text=text):
                score, _ = score_comment({"text": text, "likes": 100000})
                self.assertEqual(score, 0)
        raw = [{"id": str(i), "text": t, "likes": 100000} for i, t in enumerate(spam_texts)]
        self.assertEqual(select_comment_threads(raw, min_score=1), [])

    def test_dense_threads_keep_author_followups_and_rebuttals(self):
        raw = [
            {
                "id": "main", "author": "方法派", "likes": 8,
                "text": "这个知识库教程的步骤很完整，但本地部署前应该先确认 Python 版本和磁盘成本。",
                "replies": [
                    {"id": "water", "text": "666", "likes": 99999},
                    {
                        "id": "author", "author": "UP主", "is_author": True, "likes": 2,
                        "text": "作者补充：实测 Windows 旧版本会报错，先升级到最新版再执行第二步。",
                    },
                    {
                        "id": "counter", "author": "实测者", "likes": 1,
                        "text": "但是我在旧电脑上踩坑了，替代方案是使用 Docker，虽然成本高一点但步骤更稳定。",
                    },
                ],
            },
            {"id": "hot", "text": "哈哈", "likes": 100000},
        ]
        threads = select_comment_threads(raw, max_threads=5, max_replies=3)
        self.assertEqual(len(threads), 1)
        self.assertEqual(threads[0]["id"], "main")
        self.assertEqual([r["id"] for r in threads[0]["replies"]], ["author", "counter"])
        self.assertTrue(threads[0]["replies"][0]["is_author"])
        self.assertEqual(
            set(threads[0]),
            {"id", "author", "is_author", "is_author_pinned", "likes", "text", "score", "reasons", "replies"},
        )

    def test_comment_request_stops_once_on_risk(self):
        calls = []
        events = []

        def too_many(_url):
            calls.append(_url)
            raise urllib.error.HTTPError(_url, 429, "Too Many Requests", {}, None)

        result = bili.fetch_comment_threads_once(123, request_json=too_many, on_risk=events.append, log=lambda _m: None)
        self.assertEqual(result, [])
        self.assertEqual(len(calls), 1)
        self.assertEqual(events[0]["status"], 429)


class CollectionHistoryTests(unittest.TestCase):
    def test_douyin_list_parser_preserves_publish_time(self):
        parsed = douyin.dy.parse_aweme({"aweme_id": "123456789012345", "create_time": 1767225600})
        self.assertEqual(parsed["create_time"], 1767225600)
        self.assertTrue(douyin._iso_timestamp(parsed["create_time"]))

    def test_recent_days_stops_at_exact_date_boundary(self):
        now = datetime(2026, 1, 31, 12, tzinfo=timezone.utc).timestamp()
        calls = []

        def fetch(cursor):
            calls.append(cursor)
            return {
                "items": [
                    {"id": "new", "published_at": "2026-01-25T00:00:00+00:00"},
                    {"id": "old", "published_at": "2026-01-23T23:59:59+00:00"},
                    {"id": "unread", "published_at": "2020-01-01T00:00:00+00:00"},
                ],
                "next_cursor": "page-2", "has_more": True,
            }

        result = channels.paginate_collection(
            fetch, policy={"mode": "recent_days", "recent_days": 7}, now_ts=now,
        )
        self.assertEqual([i["id"] for i in result["items"]], ["new"])
        self.assertEqual(result["state"], "cutoff_reached")
        self.assertEqual(calls, [None])
        expected_cutoff = now - 7 * 86400
        self.assertEqual(channels.collection_cutoff_ts({"mode": "recent_days", "recent_days": 7}, now_ts=now), expected_cutoff)

    def test_full_history_resumes_cursor_and_saves_on_risk(self):
        class CheckpointStore:
            def __init__(self):
                self.saved = {}
                self.writes = []

            def get_checkpoint(self, channel):
                return self.saved.get(channel)

            def save_checkpoint(self, channel, cursor):
                self.saved[channel] = cursor
                self.writes.append((channel, cursor))

        store = CheckpointStore()
        calls = []

        def first_run(cursor):
            calls.append(cursor)
            if cursor is None:
                return {"items": [{"id": "1"}], "next_cursor": "2", "has_more": True}
            raise RuntimeError("HTTP 429，请完成验证码")

        result = channels.paginate_collection(
            first_run, policy={"mode": "full_history"}, store=store, channel="douyin_collection",
        )
        self.assertEqual(result["state"], "risk_stopped")
        self.assertEqual(calls, [None, "2"])
        self.assertEqual(store.saved["douyin_collection"], "2")
        self.assertEqual(store.writes[-1], ("douyin_collection", "2"))

        resumed_calls = []

        def resumed(cursor):
            resumed_calls.append(cursor)
            return {"items": [{"id": "2"}], "next_cursor": None, "has_more": False}

        done = channels.paginate_collection(
            resumed, policy={"mode": "full_history"}, store=store, channel="douyin_collection",
        )
        self.assertEqual(resumed_calls, ["2"])
        self.assertEqual([i["id"] for i in done["items"]], ["2"])
        self.assertEqual(done["state"], "complete")

    def test_full_history_deep_read_budget_is_separate_and_bounded(self):
        items = [{"id": str(i)} for i in range(20)]
        self.assertEqual(
            channels.apply_deep_read_budget(items, policy={"mode": "full_history"}),
            items[:10],
        )
        self.assertEqual(
            channels.apply_deep_read_budget(items, policy={"mode": "full_history", "daily_max_items": 2}),
            items[:2],
        )
        self.assertEqual(channels.apply_deep_read_budget(items, policy={"mode": "latest_n"}), items)

    def test_dm_sender_note_and_source_timestamps_survive_detail(self):
        pb = (
            '{"conversation_title":"学习搭子","text":"重点看 02:15 的踩坑部分",'
            '"itemId":"123456789012345","create_time":1767225600}'
        ).encode("utf-8")
        items = douyin.extract_dm_share_items(pb, collected_at="2026-01-31T08:00:00+00:00")
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["dm_sender"], "学习搭子")
        self.assertEqual(items[0]["dm_note"], "重点看 02:15 的踩坑部分")
        self.assertEqual(items[0]["source_channel"], "douyin_dm")
        detail = dict(items[0])
        detail.update({"title": "测试图文", "desc": "一份足够长的图文正文，用于离线验证私信元数据保留。", "is_note": True})
        fr = douyin.DouyinAdapter().from_detail(detail)
        self.assertEqual(fr.extra["source_channel"], "douyin_dm")
        self.assertEqual(fr.extra["dm_sender"], "学习搭子")
        self.assertEqual(fr.extra["dm_note"], "重点看 02:15 的踩坑部分")
        self.assertEqual(fr.extra["collected_at"], "2026-01-31T08:00:00+00:00")
        self.assertTrue(fr.extra["published_at"])


class CruiseTests(unittest.TestCase):
    def test_cruise_daily_minutes_hard_stop(self):
        now = [0.0]
        session = CruiseSession(
            {
                "enabled": True, "read_only": True, "daily_minutes": 0.01,
                "daily_max_items": 10, "whitelist_sources": ["douyin_dm"],
            },
            clock=lambda: now[0],
        )
        now[0] = 1.0
        result = session.run(
            [{"id": "1", "source_channel": "douyin_dm", "title": "Python 实测"}],
            focus_topics=["Python"], high_value_keywords=["实测"],
        )
        self.assertEqual(result["items_seen"], 0)
        self.assertEqual(result["stop_reason"], "daily_minutes")

    def test_cruise_default_off_read_only_and_hard_item_budget(self):
        with self.assertRaises(ValueError):
            CruiseSession({})
        with self.assertRaises(ValueError):
            CruiseSession({"enabled": True, "read_only": False})
        session = CruiseSession({
            "enabled": True, "read_only": True, "daily_minutes": 15,
            "daily_max_items": 2, "whitelist_sources": ["douyin_dm"],
        })
        items = [
            {"id": "other", "source_channel": "bilibili_favorites", "title": "Python 实测教程"},
            {"id": "1", "source_channel": "douyin_dm", "title": "Python 本地部署实测与踩坑"},
            {"id": "2", "source_channel": "douyin_dm", "title": " unrelated "},
            {"id": "3", "source_channel": "douyin_dm", "title": "不应消费"},
        ]
        result = session.run(items, focus_topics=["Python"], high_value_keywords=["实测"])
        self.assertEqual(result["items_seen"], 2)
        self.assertEqual(result["stop_reason"], "daily_max_items")
        self.assertEqual(len(result["observations"]), 2)
        self.assertEqual(len(result["ingested"]), 1)
        self.assertEqual(decide_watch_action(items[2], ["Python"], ["实测"])["action"], "skip")

    def test_zero_cost_daily_briefing_markdown(self):
        records = [
            {
                "record_id": "douyin_1", "platform": "douyin", "title": "本地部署实测指南",
                "created_at": "2026-01-31T09:00:00", "density_score": 91,
                "one_liner": "先检查版本，再按步骤部署。",
                "suggested_actions": [{"label": "周末完成最小部署"}],
                "extra": {
                    "comment_threads": [{
                        "author": "读者", "text": "这个步骤讲得很完整，适合先做一次本地验证。",
                        "replies": [{"author": "实测者", "text": "实测旧版本会报错，但是替代方案成本更低。"}],
                    }],
                },
            },
            {
                "record_id": "old", "platform": "bilibili", "title": "昨日记录",
                "created_at": "2026-01-30T09:00:00", "density_score": 99,
            },
        ]
        md = generate_daily_briefing_markdown(records, date_str="2026-01-31")
        self.assertIn("# 今日高维信息秘书简报", md)
        self.assertIn("本地记录：1 条", md)
        self.assertIn("## 头号重点", md)
        self.assertIn("## 按平台分组摘要", md)
        self.assertIn("### douyin（1 条）", md)
        self.assertIn("## 精选热评反例", md)
        self.assertIn("实测旧版本会报错", md)
        self.assertIn("## 待执行动作", md)
        self.assertIn("周末完成最小部署", md)
        self.assertNotIn("昨日记录", md)


if __name__ == "__main__":
    unittest.main()
