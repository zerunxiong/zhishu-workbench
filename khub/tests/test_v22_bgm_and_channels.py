# -*- coding: utf-8 -*-
"""V2.2.1：BGM 歌词隔离、视觉读屏、频道预览、剪贴板与 AI 连通测试。"""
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
from unittest.mock import patch

from PIL import Image

ROOT = str(Path(__file__).resolve().parents[2])
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from khub import config, dehydrator, pipeline, server, vision
from khub.adapters.base import FetchResult
from khub.schema import Record


_UNSET = object()


class V221BgmAndChannelsTests(unittest.TestCase):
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
        self._tmp = TemporaryDirectory(prefix="zhishu_v221_")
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
            "poll_minutes": 0,
            "channels": {"folder_watch": False},
            "cloud_mobile": {"clipboard_sync": {"enabled": False}},
        })
        server.close_all_stores()
        server._ipc_token = ""
        server._actual_lan_access = False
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

    def _request(self, method, path, body=_UNSET):
        data = None
        headers = {}
        if body is not _UNSET:
            data = json.dumps(body, ensure_ascii=False).encode("utf-8")
            headers["Content-Type"] = "application/json"
        request = urllib.request.Request(self.base + path, data=data, headers=headers, method=method)
        try:
            with self._opener.open(request, timeout=10) as response:
                return response.status, json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            return exc.code, json.loads(exc.read().decode("utf-8"))

    def test_bgm_lyrics_detection_thresholds(self):
        four_lines = "\n".join([
            "00:02 ♪ 突然发现站了好久 ♪",
            "00:05 ♫ 不知道要往哪走 ♫",
            "00:08 ♪ 还不想回家的我 ♪",
            "00:11 ♪ 再多人陪只会更寂寞 ♪",
        ])
        result = pipeline.detect_bgm_lyrics_transcript(four_lines)
        self.assertTrue(result["is_bgm_lyrics"])
        self.assertEqual(result["music_line_count"], 4)
        self.assertEqual(result["music_line_ratio"], 1.0)

        ratio_case = "普通旁白只有一句\n00:02 ♪ 一句歌词 ♪\n另一句普通旁白"
        self.assertTrue(pipeline.detect_bgm_lyrics_transcript(ratio_case)["is_bgm_lyrics"])
        self.assertFalse(pipeline.detect_bgm_lyrics_transcript(
            "第一行教程\n第二行教程\n第三行教程\n第四行只有一处 ♪\n第五行教程"
        )["is_bgm_lyrics"])
        self.assertFalse(pipeline.detect_bgm_lyrics_transcript("")["is_bgm_lyrics"])

    def test_bgm_forces_ocr_frames_and_real_dehydrate_context(self):
        image_paths = []
        frames = []
        for index in range(5):
            path = self.td / f"frame_{index}.jpg"
            Image.new("RGB", (320, 180), (30 + index * 20, 80, 130)).save(path)
            image_paths.append(path)
            frames.append({
                "index": index + 1,
                "abs_path": str(path),
                "rel_vault_path": f"assets/douyin_bgm/frame_{index}.jpg",
                "api_url": f"/api/assets/douyin_bgm/frame_{index}.jpg",
                "ts": float(index * 3),
                "ts_label": f"00:0{index * 3}",
            })
        video = self.td / "bgm.mp4"
        video.write_bytes(b"offline-test-video")
        lyrics = "\n".join([
            "00:02 ♪ 突然发现站了好久 ♪",
            "00:05 ♫ 不知道要往哪走 ♫",
            "00:08 ♪ 还不想回家的我 ♪",
            "00:11 ♪ 再多人陪只会更寂寞 ♪",
        ])
        fr = FetchResult(
            platform="douyin",
            platform_id="bgm",
            title="知识库实操",
            media_type="video",
            media_path=str(video),
            text=lyrics,
            extra={
                "raw_caption": "本地知识库教程：先建目录，再导入资料",
                "comments_threads": [{"text": "置顶热评：旧版本先升级再导入", "pinned": True}],
            },
        )
        store = server.get_store()
        settings = {
            "auto_dehydrate": True,
            "auto_workbench": False,
            "auto_clean_media": False,
            "media_frames": {"enabled": False},
            "multimodal": {"vision_upload_enabled": False},
            "llm_api_key": "",
            "llm_base_url": "http://127.0.0.1:18901/v1",
            "llm_model": "workbuddy/hy4flash",
        }
        frame_call = {}
        vision_call = {}
        prompt = {}

        def fake_frames(*args, **kwargs):
            frame_call.update(kwargs)
            return frames

        def fake_vision(*args, **kwargs):
            vision_call.update(kwargs)
            return {
                "ok": True,
                "provider": "local_ocr",
                "summary": "画面文字：先创建目录，再导入资料",
                "ocr_texts": ["创建目录", "导入资料"],
                "key_points": ["目录是检索基础"],
                "steps": ["创建目录", "导入资料"],
                "completeness": "partial_ocr",
            }

        def fake_chat(cfg, messages, **kwargs):
            prompt["model"] = cfg["model"]
            prompt["text"] = messages[1]["content"]
            return json.dumps({
                "density_score": 82,
                "density_tier": "high",
                "content_type": "tutorial_method",
                "tldr_one_liner": "按画面两步搭建本地知识库",
                "summary": "先创建目录，再导入资料。",
                "steps": ["创建目录", "导入资料"],
            }, ensure_ascii=False), 12

        with patch.object(config, "load_settings", return_value=settings), \
             patch.object(pipeline.media_frames, "extract_video_keyframes", side_effect=fake_frames), \
             patch.object(pipeline.vision, "analyze_storyboard", side_effect=fake_vision), \
             patch.object(dehydrator._llm, "chat", side_effect=fake_chat):
            rec = pipeline.process_fetch_result(fr, store=store, do_dehydrate=True, log=lambda _msg: None)

        self.assertTrue(rec.extra["transcript_is_bgm_lyrics"])
        self.assertEqual(rec.extra["bgm_lyrics_raw"], lyrics)
        self.assertEqual(rec.transcript, "")
        self.assertEqual(len(rec.extra["keyframes"]), 5)
        self.assertEqual(rec.extra["storyboard"]["frames_count"], 5)
        self.assertEqual(frame_call["min_frames"], 5)
        self.assertEqual(frame_call["max_frames"], 9)
        self.assertTrue(vision_call["force"])
        self.assertIn("先创建目录", rec.extra["visual_screen_text"])
        self.assertEqual(prompt["model"], "workbuddy/hy4flash")
        self.assertIn("本地知识库教程：先建目录", prompt["text"])
        self.assertIn("画面文字：先创建目录", prompt["text"])
        self.assertIn("旧版本先升级再导入", prompt["text"])
        self.assertNotIn("突然发现站了好久", prompt["text"])
        self.assertEqual(rec.extra["tldr_one_liner"], "按画面两步搭建本地知识库。")
        self.assertEqual(rec.extra["note"]["steps"], ["创建目录", "导入资料"])

    def test_channels_preview_fields_and_dm_conversations(self):
        st = server.get_store()
        st.upsert(Record(
            record_id="douyin_fav",
            platform="douyin",
            title="收藏教程",
            author="作者甲",
            source="douyin_collection",
            source_url="https://v.douyin.com/fav",
            density_score=88,
            one_liner="一句话教程",
            created_at="2026-12-20T10:00:00",
            extra={
                "source_channel": "douyin_collection",
                "tldr_one_liner": "真正的导读",
                "cover": "https://img.example/cover.jpg",
                "keyframes": [{"api_url": "/api/assets/douyin_fav/1.jpg"}],
            },
        ), write_md=False)
        st.upsert(Record(
            record_id="douyin_dm",
            platform="douyin",
            title="私信教程",
            source="douyin_dm",
            created_at="2026-12-20T11:00:00",
            extra={"source_channel": "douyin_dm"},
        ), write_md=False)
        st.set_read_state("douyin_fav", True)

        code, payload = self._request("GET", "/api/channels/preview?platform=douyin&sub=favorites&limit=24")
        self.assertEqual(code, 200, payload)
        self.assertEqual(payload["count"], 1)
        item = payload["items"][0]
        self.assertEqual(item["record_id"], "douyin_fav")
        self.assertEqual(item["tldr_one_liner"], "真正的导读")
        self.assertTrue(item["is_read"])
        self.assertEqual(item["density_score"], 88)
        self.assertEqual(item["cover"], "https://img.example/cover.jpg")
        self.assertEqual({
            "record_id", "title", "tldr_one_liner", "cover", "keyframes", "author",
            "density_score", "is_read", "source_url", "created_at",
        }, set(item))

        with patch.object(server.channels, "get_douyin_dm_conversations", return_value={
            "items": [{"title": "学习搭子", "rule": "auto"}],
        }):
            code, dm = self._request("GET", "/api/channels/preview?platform=douyin&sub=dm")
        self.assertEqual(code, 200, dm)
        self.assertEqual(dm["items"][0]["record_id"], "douyin_dm")
        self.assertEqual(dm["dm_conversations"], [{"title": "学习搭子", "rule": "auto"}])

    def test_clipboard_settings_and_direct_auto_ingest_filtering(self):
        code, initial = self._request("GET", "/api/clipboard/settings")
        self.assertEqual(code, 200, initial)
        self.assertFalse(initial["enabled"])
        self.assertTrue(initial["auto_ai_ingest"])
        self.assertEqual(initial["sources"], {"windows": False, "tiez": False, "sogou": False})

        code, saved = self._request("POST", "/api/clipboard/settings", {
            "enabled": True,
            "sources": {"windows": True},
        })
        self.assertEqual(code, 200, saved)
        self.assertTrue(saved["clipboard_sync"]["enabled"])
        self.assertTrue(saved["clipboard_sync"]["sources"]["windows"])
        on_disk = json.loads(config.SETTINGS_PATH.read_text(encoding="utf-8"))
        self.assertTrue(on_disk["clipboard_sync"]["sources"]["windows"])

        with patch.object(server.pipeline, "ingest_smart", return_value={
            "track": "media", "ok": [{"record_id": "bilibili_auto"}], "failed": [],
        }) as ingest:
            code, linked = self._request("POST", "/api/clipboard/auto_ingest", {
                "source": "windows",
                "text": "教程 https://www.bilibili.com/video/BV1AutoClip01",
            })
            self.assertEqual(code, 200, linked)
            self.assertEqual(linked["ingested"], 1)
            self.assertEqual(ingest.call_count, 1)

            code, ephemeral = self._request("POST", "/api/clipboard/auto_ingest", {
                "source": "windows", "text": "中午吃什么",
            })
            self.assertEqual(ephemeral["discarded_ephemeral"], 1)
            code, sensitive = self._request("POST", "/api/clipboard/auto_ingest", {
                "source": "windows", "text": "验证码：492817，请勿泄露",
            })
            self.assertEqual(sensitive["discarded_sensitive"], 1)
            code, disabled = self._request("POST", "/api/clipboard/auto_ingest", {
                "source": "tiez", "text": "https://www.bilibili.com/video/BV1Disabled01",
            })
            self.assertEqual(disabled["skipped_disabled"], 1)
            self.assertEqual(ingest.call_count, 1)
        self.assertEqual(server.get_triage_store().list_items(limit=20), [])

    def test_ai_test_connection_hy4_and_secret_redaction(self):
        calls = []

        def fake_post(url, headers, payload, timeout=8.0):
            calls.append((url, headers, payload))
            return {"choices": [{"message": {"content": "OK"}}]}

        with patch.object(server.vision, "_post", side_effect=fake_post):
            code, connected = self._request("POST", "/api/ai/test_connection", {
                "base_url": "http://127.0.0.1:18901/v1",
                "api_key": "",
                "model": "workbuddy/hy4std",
            })
        self.assertEqual(code, 200, connected)
        self.assertTrue(connected["ok"])
        self.assertEqual(connected["status"], 200)
        self.assertEqual(connected["model"], "workbuddy/hy4std")
        self.assertGreaterEqual(connected["latency_ms"], 0)
        self.assertEqual(calls[0][0], "http://127.0.0.1:18901/v1/chat/completions")
        self.assertEqual(calls[0][1], {})
        self.assertEqual(calls[0][2]["model"], "workbuddy/hy4std")

        secret = "sk-hy4-secret-that-must-not-leak"
        with patch.object(server.vision, "_post", side_effect=RuntimeError("gateway rejected " + secret)):
            code, failed = self._request("POST", "/api/ai/test_connection", {
                "base_url": "http://127.0.0.1:18901/v1",
                "api_key": secret,
                "model": "workbuddy/hy4flash-free",
            })
        self.assertEqual(code, 200, failed)
        self.assertFalse(failed["ok"])
        self.assertNotIn(secret, json.dumps(failed, ensure_ascii=False))
        self.assertNotIn("api_key", failed)
        self.assertEqual(vision.WORKBUDDY_HY4_MODELS, {
            "workbuddy/hy4flash", "workbuddy/hy4std", "workbuddy/hy4flash-free",
        })


if __name__ == "__main__":
    unittest.main()
