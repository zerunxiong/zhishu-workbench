# -*- coding: utf-8 -*-
"""V2.1.5 Polish 2：自适应媒体、秘书意图与渠道/外链后端契约。"""
from __future__ import annotations

import json
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from contextlib import contextmanager
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

import cv2
import numpy as np
from PIL import Image

ROOT = str(Path(__file__).resolve().parents[2])
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from khub import channels, config, dehydrator, media_frames, server, workbench
from khub.schema import Record
from khub.store import Store


def fake_video_reader(frames):
    @contextmanager
    def reader(_path, _use_av):
        def read(ts):
            index = max(0, min(len(frames) - 1, int(round(ts))))
            return float(ts), frames[index].copy()

        yield float(len(frames)), read

    return reader


class AdaptiveFrameTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def test_static_talk_keeps_one_frame(self):
        frame = np.full((180, 320, 3), 70, np.uint8)
        with patch.object(media_frames, "_video_reader", fake_video_reader([frame] * 8)):
            items = media_frames.extract_video_keyframes(
                self.root / "talk.mp4", "talk", assets_root=self.root / "assets",
            )
        self.assertLessEqual(len(items), 2)
        self.assertEqual(len(items), 1)

    def test_rich_slides_select_five_to_nine_and_build_three_by_three(self):
        frames = []
        for index in range(9):
            image = np.full((240, 320, 3), (25 + index * 23) % 255, np.uint8)
            image[:] = (20 + index * 19, 45 + index * 11, 80 + index * 13)
            cv2.putText(image, f"SLIDE {index}", (18, 70 + index * 8), 0, 0.8, (250, 250, 250), 2)
            cv2.rectangle(image, (15 + index * 8, 110), (180 + index * 5, 210), (250, 220, 30), 3)
            frames.append(image)
        assets = self.root / "assets"
        with patch.object(media_frames, "_video_reader", fake_video_reader(frames)):
            items = media_frames.extract_video_keyframes(
                self.root / "slides.mp4", "slides", assets_root=assets,
            )
        self.assertGreaterEqual(len(items), 5)
        self.assertLessEqual(len(items), 9)
        board = media_frames.build_storyboard_grid(
            items, assets / "slides" / "storyboard.jpg", cell_width=160, max_frames=9,
        )
        self.assertEqual(board["frames_count"], len(items))
        self.assertEqual(board["width"], 480)
        self.assertEqual(board["height"], 3 * 90)
        self.assertEqual(len(board["timestamps"]), len(items))
        with Image.open(board["path"]) as image:
            self.assertEqual(image.size, (480, 270))


class EditorialAndSecretaryTests(unittest.TestCase):
    def test_title_cleaning_raw_caption_and_tldr_are_persisted(self):
        raw = "Python 自动化入门 #效率工具 #Python @程序员小王 记得点赞关注"
        clean = dehydrator.clean_editorial_title(raw)
        self.assertNotIn("#", clean)
        self.assertNotIn("@", clean)
        self.assertNotIn("点赞", clean)
        self.assertLessEqual(len(clean), 26)

        rec = Record(
            record_id="douyin_title", platform="douyin", title=raw, status="text",
            transcript="这是一条足够长的教程正文，先准备 Python 环境，再运行一个最小自动化脚本。",
        )
        result = dehydrator._apply_heuristic(rec)
        self.assertEqual(result.extra["raw_caption"], raw)
        self.assertEqual(result.extra["short_title"], clean)
        self.assertNotIn("#", result.title)
        self.assertTrue(result.extra["tldr_one_liner"])
        rd = result.to_dict()
        self.assertEqual(rd["raw_caption"], raw)
        self.assertEqual(rd["short_title"], clean)

    def test_cinema_opensource_tutorial_capsules_and_auto_web_decision(self):
        cinema = Record(record_id="c", platform="douyin", title="电影剪辑里的人性、构图与 BGM")
        opensource = Record(record_id="o", platform="bilibili", title="GitHub 热榜开源项目实测")
        tutorial = Record(record_id="t", platform="zhihu", title="Windows 安装部署手把手教程")
        self.assertEqual(workbench.build_secretary_suggestions(cinema)[0]["label"], "讲透了哪个人性道理？")
        self.assertEqual(workbench.build_secretary_suggestions(opensource)[0]["label"], "结合我的画像适不适合我？")
        self.assertEqual(workbench.build_secretary_suggestions(tutorial)[0]["label"], "给我今天 10 分钟可执行最小清单")
        for rec in (cinema, opensource, tutorial):
            suggestions = workbench.build_secretary_suggestions(rec)
            self.assertGreaterEqual(len(suggestions), 3)
            self.assertLessEqual(len(suggestions), 4)
            self.assertTrue(all({"id", "label", "prompt", "auto_web"} <= set(x) for x in suggestions))
        self.assertTrue(workbench.should_use_web("这个项目最新版本价格是多少？"))
        self.assertTrue(workbench.should_use_web("GitHub 官网怎么装"))
        self.assertFalse(workbench.should_use_web("帮我拆解这段故事的剪辑节奏"))

    def test_discussion_auto_web_and_profile_summary(self):
        with tempfile.TemporaryDirectory() as td:
            store = Store(Path(td) / "discussion.db", auto_migrate_legacy=False, seed_demo=False)
            try:
                store.upsert(Record(
                    record_id="opensource_1", platform="bilibili", title="开源知识库项目",
                    status="text", transcript="介绍一个开源知识库项目的安装和使用。",
                ), write_md=False)
                profile = {
                    "identity_facets": [{"label": "AI 编程实践者", "summary": "偏好本地部署"}],
                    "topic_spectrum": {"categories": [{"category": "AI 编程"}]},
                    "intent_and_action": {"intent_themes": [{"theme": "实操落地与搭建"}]},
                }
                captured = {}

                def fake_chat(_cfg, messages, **_kwargs):
                    captured["system"] = messages[0]["content"]
                    return "已核查。", 1

                with patch.object(workbench.config, "llm_runtime_cfg", return_value={"api_key": "sk-test"}), \
                     patch.object(workbench, "search_web_evidence", return_value=[{
                         "title": "官方仓库", "url": "https://github.com/example/project", "snippet": "最新安装说明",
                     }]) as search, \
                     patch.object(workbench._llm, "chat", side_effect=fake_chat), \
                     patch("khub.user_profile.load_cached_user_profile", return_value=profile):
                    result = workbench.discuss_record(store, "opensource_1", "GitHub 最新版本怎么装？")
                self.assertTrue(result["used_web"])
                self.assertTrue(result["auto_web"])
                search.assert_called_once()
                self.assertIn("AI 编程实践者", captured["system"])
                self.assertIn("实操落地与搭建", captured["system"])
            finally:
                store.con.close()


class PolishHttpApiTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.td = Path(self.tmp.name)
        names = (
            "DATA_DIR", "DB_PATH", "SETTINGS_PATH", "MEDIA_DIR", "INBOX_DIR", "INBOX_DONE_DIR",
            "INBOX_FAILED_DIR", "VAULT_DIR", "VAULT_ASSETS_DIR", "DOCS_DIR", "TOPICS_DIR",
            "DELIVERABLES_DIR", "BACKUPS_DIR", "LOG_PATH", "BILI_BROWSER_DIR", "SOCIAL_BROWSER_DIR",
            "X_BROWSER_DIR", "FB_BROWSER_DIR", "ZHIHU_BROWSER_DIR", "LEGACY_MKB_DB",
            "LEGACY_MKB_SETTINGS", "LEGACY_DY_SETTINGS",
        )
        self.saved = {name: getattr(config, name) for name in names}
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
        config.BILI_BROWSER_DIR = self.td / "browser_bili"
        config.SOCIAL_BROWSER_DIR = self.td / "browser_xhs"
        config.X_BROWSER_DIR = self.td / "browser_x"
        config.FB_BROWSER_DIR = self.td / "browser_fb"
        config.ZHIHU_BROWSER_DIR = self.td / "browser_zhihu"
        config.LEGACY_MKB_DB = self.td / "missing.db"
        config.LEGACY_MKB_SETTINGS = self.td / "missing-mkb.json"
        config.LEGACY_DY_SETTINGS = self.td / "missing-dy.json"
        config.ensure_dirs()
        channels._DM_CONVERSATION_CACHE.update(items=[], loaded_at=0.0)

        raw = "开源项目安装教程 #GitHub @老张 记得关注"
        rec = dehydrator._apply_heuristic(Record(
            record_id="bilibili_polish", platform="bilibili", title=raw, status="text",
            transcript="这是一个开源项目的 Windows 安装教程，先下载仓库，再运行最小示例。",
        ))
        store = Store(config.DB_PATH, auto_migrate_legacy=False, seed_demo=False)
        store.upsert(rec, write_md=False)
        store.con.close()

        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.KHubHandler)
        self.base = f"http://127.0.0.1:{self.httpd.server_address[1]}"
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()
        wewe_patch = patch.object(server, "_check_wewe_rss", return_value=False)
        wewe_patch.start()
        self.addCleanup(wewe_patch.stop)

    def tearDown(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        self.thread.join(timeout=2)
        server.close_all_stores()
        for key, value in self.saved.items():
            setattr(config, key, value)

    def request(self, path, payload=None):
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8") if payload is not None else None
        req = urllib.request.Request(
            self.base + path, data=data, headers={"Content-Type": "application/json"} if data else {},
            method="POST" if payload is not None else "GET",
        )
        try:
            with urllib.request.urlopen(req, timeout=10) as response:
                return response.status, json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            return exc.code, json.loads(exc.read().decode("utf-8"))

    def test_open_external_strict_http_whitelist(self):
        with patch.object(server.webbrowser, "open", return_value=True) as opener:
            code, result = self.request("/api/open_external", {"url": "https://github.com/zerunxiong/zhishu-workbench"})
            self.assertEqual(code, 200)
            self.assertTrue(result["ok"])
            opener.assert_called_once_with("https://github.com/zerunxiong/zhishu-workbench")
            for bad in ("file:///C:/Windows/System32/drivers/etc/hosts", "javascript:alert(1)", "https://example.com\n calc.exe"):
                code, result = self.request("/api/open_external", {"url": bad})
                self.assertEqual(code, 400)
                self.assertFalse(result["ok"])
            self.assertEqual(opener.call_count, 1)

    def test_dm_rules_roundtrip_and_graceful_fallback(self):
        code, saved = self.request("/api/channels/dm_rules", {"rules": {"朋友甲": "auto", "营销号": "ignore"}})
        self.assertEqual(code, 200)
        self.assertEqual(saved["dm_whitelist"], ["朋友甲"])
        self.assertIn("wechat_session_rules", saved)
        persisted = json.loads(config.SETTINGS_PATH.read_text(encoding="utf-8"))
        self.assertEqual(persisted["platform_rules"]["douyin"]["dm_rules"]["营销号"], "ignore")

        conversations = [{"index": 0, "title": "朋友甲"}, {"index": 1, "title": "朋友乙"}]
        with patch.object(server.social_login, "list_douyin_dm_conversations", return_value=conversations) as listing:
            code, result = self.request("/api/channels/dm_conversations?refresh=1")
        self.assertEqual(code, 200)
        listing.assert_called_once()
        by_title = {item["title"]: item for item in result["items"]}
        self.assertEqual(by_title["朋友甲"]["rule"], "auto")
        self.assertEqual(by_title["朋友乙"]["rule"], "manual")
        self.assertEqual(by_title["营销号"]["rule"], "ignore")

        with patch.object(server.social_login, "list_douyin_dm_conversations", side_effect=RuntimeError("not logged in")):
            code, fallback = self.request("/api/channels/dm_conversations?refresh=1")
        self.assertEqual(code, 200)
        self.assertTrue(fallback["degraded"])
        self.assertIn("朋友甲", {item["title"] for item in fallback["items"]})
        code, invalid = self.request("/api/channels/dm_rules", {"rules": {"朋友甲": "sometimes"}})
        self.assertEqual(code, 400)

    def test_six_platform_status_and_record_detail_contract(self):
        cookie_db = config.X_BROWSER_DIR / "Default" / "Network" / "Cookies"
        cookie_db.parent.mkdir(parents=True, exist_ok=True)
        cookie_db.write_bytes(b"test-cookie-store")
        code, result = self.request("/api/channels")
        self.assertEqual(code, 200)
        expected = {"douyin", "bilibili", "xiaohongshu", "zhihu", "x", "facebook"}
        self.assertEqual(set(result["platform_status"]), expected)
        for status in result["platform_status"].values():
            self.assertIn(status["state"], {"connected", "expired", "disconnected"})
            self.assertIsInstance(status["logged_in"], bool)
            self.assertTrue(status["label"])
        # 仅存在空浏览器 Cookies 文件不应误判为已连接，需经显式登录态或健康检查确认
        self.assertEqual(result["platform_status"]["x"]["state"], "disconnected")
        self.assertEqual(result["platform_status"]["douyin"]["state"], "disconnected")
        server.get_store().update_channel_health("x", "ok", "X 登录成功")
        code, result2 = self.request("/api/channels")
        self.assertEqual(code, 200)
        self.assertEqual(result2["platform_status"]["x"]["state"], "connected")

        for endpoint in ("/api/record?id=bilibili_polish", "/api/workbench/detail?id=bilibili_polish"):
            code, detail = self.request(endpoint)
            self.assertEqual(code, 200)
            for key in ("short_title", "raw_caption", "tldr_one_liner", "secretary_suggestions"):
                self.assertIn(key, detail)
                self.assertIn(key, detail["record"])
            self.assertIn("#GitHub", detail["raw_caption"])
            self.assertNotIn("#", detail["short_title"])
            self.assertEqual(detail["record"]["content_genre"], "opensource")
            self.assertEqual(len(detail["secretary_suggestions"]), 3)

    def test_douyin_unavailable_does_not_trip_risk_and_is_remembered(self):
        from khub import channels, pipeline
        from khub.vendor import douyin as vdy
        from khub.adapters import douyin as dy_ad
        from khub.adapters.base import FetchResult

        unavail_err = vdy.DouyinUnavailableError("作品 111000111 已删除，已跳过")
        captcha_err = vdy.DouyinCaptchaError("检测到抖音页面弹出真实安全验证")
        self.assertIsNone(channels._risk_event(exc=unavail_err, platform="douyin_dm"))
        self.assertIsNotNone(channels._risk_event(exc=captcha_err, platform="douyin_dm"))

        st = server.get_store()
        st.set_meta("dm_index:测试联系人", json.dumps([
            {"aweme_id": "111000111", "title": "已删作品"},
            {"aweme_id": "222000222", "title": "正常作品"},
        ], ensure_ascii=False))

        fetched_ids = []
        done_ids = set()

        def fake_fetch(self_ad, aid, log=print, interactive=False):
            fetched_ids.append(aid)
            if aid == "111000111":
                raise vdy.DouyinUnavailableError("作品 111000111 不可访问（作品不见了），已跳过")
            done_ids.add(aid)
            return FetchResult(
                platform="douyin", platform_id=aid, source_url=f"https://www.douyin.com/video/{aid}",
                title="正常视频", text="这是一段完整有效的实操步骤文案", extra={},
            )

        fake_rec = Record(record_id="douyin_222000222", platform="douyin", platform_id="222000222",
                          title="正常视频", status="done")
        with patch.object(dy_ad, "fetch_dm_share_items", return_value=[]), \
             patch.object(channels.time, "sleep", lambda *a: None), \
             patch.object(dy_ad.DouyinAdapter, "fetch", fake_fetch), \
             patch.object(pipeline, "process_fetch_result", return_value=fake_rec), \
             patch.object(pipeline, "would_skip", side_effect=lambda aid, store=None: aid in done_ids):
            res1 = channels.sync_douyin_dm(st, limit=20, title_hint="测试联系人", drip=True, log=lambda *a: None)
            self.assertEqual(res1["state"], "ok")
            self.assertEqual(res1["new"], 1)
            self.assertEqual(res1["unavailable"], 1)
            self.assertIn("111000111", channels._load_unavailable_douyin_ids(st))

            # 第二轮不应再对已标记失效的 111000111 发起 fetch
            fetched_ids.clear()
            res2 = channels.sync_douyin_dm(st, limit=20, title_hint="测试联系人", drip=True, log=lambda *a: None)
            self.assertEqual(res2["state"], "ok")
            self.assertEqual(fetched_ids, [])




if __name__ == "__main__":
    unittest.main()
