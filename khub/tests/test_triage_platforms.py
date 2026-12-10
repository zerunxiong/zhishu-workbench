import ast
import sqlite3
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = str(Path(__file__).resolve().parents[2])
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from khub.adapters.facebook import FacebookAdapter, fetch_fb_saved_preview
from khub.adapters.social_login import (
    fetch_bilibili_folder_preview,
    fetch_douyin_dm_preview,
    fetch_xhs_favorites_preview,
    fetch_zhihu_favorites_preview,
    list_bilibili_fav_folders,
    sync_douyin_like_preview,
)
from khub.adapters.x_twitter import XTwitterAdapter, fetch_x_bookmarks_preview
from khub.adapters.youtube_enhanced import chapter_target_timestamps, extract_chapters, fetch_channel_rss
from khub.triage import TriageStore


class TriagePlatformTests(unittest.TestCase):
    def test_no_blocking_input_in_adapters(self):
        adapters_dir = Path(ROOT) / "khub" / "adapters"
        for py_file in adapters_dir.glob("*.py"):
            tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
            for node in ast.walk(tree):
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "input":
                    self.fail(f"Blocking input() found in {py_file.name}:{node.lineno}")

    def test_triage_lifecycle_and_partial_failure(self):
        conn = sqlite3.connect(":memory:")
        self.addCleanup(conn.close)
        s = TriageStore(connection=conn)
        s.upsert_container("douyin_dm:师兄", "douyin", "dm", "师兄", item_count=2)
        s.upsert_items(
            "douyin_dm:师兄",
            [
                {"item_key": "a", "title": "好内容", "source_url": "https://example.com/1"},
                {"item_key": "b", "title": "坏链接", "source_url": "https://example.com/bad"},
            ],
        )
        s.mark_items_status(["a", "b"], "selected")
        exported = s.export_selected_for_ingest(["a", "b"])
        self.assertEqual(exported[0]["source_sub"], "师兄")
        self.assertEqual(exported[0]["source"], "douyin_dm")
        self.assertEqual(exported[0]["idempotency_key"], "triage:a")

        def ingest_fn(item):
            if item["item_key"] == "b":
                raise RuntimeError("network timeout")
            return {"record_id": "rec_a"}

        res = s.ingest_selected(["a", "b"], ingest_fn)
        self.assertEqual(len(res["ok"]), 1)
        self.assertEqual(len(res["failed"]), 1)
        self.assertEqual(s.list_items(status="ingested")[0]["record_id"], "rec_a")
        self.assertEqual(s.list_items(status="selected")[0]["item_key"], "b")
        self.assertIn("network timeout", s.list_items(status="selected")[0]["raw_meta_json"])

    def test_x_twitter_match_i_web_and_thread(self):
        ad = XTwitterAdapter()
        self.assertTrue(ad.match("https://x.com/i/web/status/12345"))
        self.assertTrue(ad.match("https://twitter.com/alice/status/999"))
        self.assertEqual(ad._parse_status_target("https://x.com/i/web/status/12345"), ("i", "12345"))

        tweet_payload = {
            "tweet": {
                "id": "102",
                "text": "第二条Thread核心总结",
                "author": {"name": "Alice", "screen_name": "alice"},
                "replying_to_status": "101",
                "replying_to": "alice",
                "media": {"photos": [{"url": "https://pbs.twimg.com/media/p2.jpg"}]},
                "author_reply": {
                    "id": "103",
                    "text": "第三条实操代码链接",
                    "author": {"name": "Alice", "screen_name": "alice"},
                },
            }
        }
        root_payload = {
            "tweet": {
                "id": "101",
                "text": "第一条开篇Thread",
                "author": {"name": "Alice", "screen_name": "alice"},
                "media": {"photos": [{"url": "https://pbs.twimg.com/media/p1.jpg"}]},
            }
        }
        with patch("khub.adapters.x_twitter._open_json", side_effect=[tweet_payload, root_payload]):
            fr = ad.fetch("https://x.com/i/web/status/102")
        self.assertEqual(fr.platform, "x")
        self.assertEqual(fr.extra["thread_count"], 3)
        self.assertIn("第一条开篇Thread", fr.text)
        self.assertIn("第二条Thread核心总结", fr.text)
        self.assertIn("第三条实操代码链接", fr.text)
        self.assertEqual(len(fr.images), 2)

        bms = fetch_x_bookmarks_preview(raw_items=[{"id": "1", "text": "Agent paper", "author": "alice"}])
        self.assertEqual(bms[0]["platform"], "x")

    def test_facebook_opengraph_fallback_and_saved_preview(self):
        ad = FacebookAdapter()
        self.assertTrue(ad.match("https://fb.watch/a"))
        html = '<meta property="og:title" content="AI Architecture Note"/><meta property="og:description" content="Detailed post text"/><meta property="og:image" content="https://img.example.com/1.jpg"/>'
        with patch("khub.adapters.facebook._fetch_html", return_value=html), patch.dict("sys.modules", {"yt_dlp": None}):
            fr = ad.fetch("https://www.facebook.com/posts/123456789")
        self.assertEqual(fr.platform, "facebook")
        self.assertEqual(fr.title, "AI Architecture Note")
        self.assertEqual(fr.images, ["https://img.example.com/1.jpg"])
        saved = fetch_fb_saved_preview(raw_items=[{"id": "fb1", "title": "Saved Item", "url": "https://fb.com/1"}])
        self.assertEqual(saved[0]["platform"], "facebook")

    def test_social_preview_facades(self):
        # Multi-sender Douyin DM protobuf works in preview mode (does NOT raise on friend shares)
        pb = b'"share_id":"111_1" "itemId":"7300000000000000001" "share_id":"222_2" "itemId":"7300000000000000002"'
        dm = fetch_douyin_dm_preview("师兄", raw_pb=pb)
        self.assertEqual(len(dm), 2)
        self.assertEqual(dm[0]["platform"], "douyin")

        # Bilibili folders & folder items filter invalid attr&1 items cleanly
        folders = list_bilibili_fav_folders({"data": {"list": [{"id": 1, "title": "研究", "media_count": 2}]}})
        self.assertEqual(folders[0]["media_id"], 1)
        items = fetch_bilibili_folder_preview(
            1,
            "研究",
            data={
                "data": {
                    "medias": [
                        {"bvid": "BV1valid00001", "title": "干货视频", "attr": 0, "upper": {"name": "UP"}, "duration": 120},
                        {"bvid": "BV1dead000002", "title": "已失效视频", "attr": 1, "upper": {"name": "UP"}},
                    ]
                }
            },
        )
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["raw_meta"]["container_title"], "研究")

        self.assertEqual(len(sync_douyin_like_preview(raw_items=[{"aweme_id": "123", "title": "Liked"}])), 1)
        self.assertEqual(len(fetch_xhs_favorites_preview(raw_items=[{"id": "x1", "title": "笔记"}])), 1)
        self.assertEqual(len(fetch_zhihu_favorites_preview(raw_items=[{"id": "z1", "title": "专栏"}])), 1)

    def test_youtube_chapters_and_rss(self):
        ch = extract_chapters({"chapters": [{"start_time": 0, "end_time": 10, "title": "A"}, {"start_time": 20, "end_time": 40, "title": "B"}]})
        self.assertEqual(chapter_target_timestamps(ch), [5, 30])
        xml = b'<feed xmlns="http://www.w3.org/2005/Atom"><entry><videoId>v1</videoId><title>T</title><author><name>A</name></author></entry></feed>'
        with patch("khub.adapters.youtube_enhanced.urlopen") as u:
            u.return_value.__enter__.return_value.read.return_value = xml
            self.assertEqual(fetch_channel_rss("UC" + "a" * 22)[0]["title"], "T")


if __name__ == "__main__":
    unittest.main()
