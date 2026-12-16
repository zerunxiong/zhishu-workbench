import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image

ROOT = str(Path(__file__).resolve().parents[2])
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from khub import config, dehydrator, distiller, media_frames, pipeline, vision
from khub.adapters.base import FetchResult
from khub.schema import Record, Segment
from khub.store import Store


class NoSpeech(Exception):
    pass


class V21MultimodalTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.image = self.root / "frame.jpg"
        Image.new("RGB", (320, 180), (35, 90, 150)).save(self.image)
        self.settings = {
            "auto_dehydrate": False,
            "auto_workbench": False,
            "auto_clean_media": False,
            "media_frames": {"enabled": True, "max_frames": 6},
            "multimodal": {"vision_upload_enabled": False},
        }

    def _store(self, name="test.db"):
        store = Store(db_path=self.root / name, auto_migrate_legacy=False)
        self.addCleanup(store.con.close)
        return store

    def _process(self, fr, store, **kwargs):
        with patch.object(config, "load_settings", return_value=dict(self.settings)), \
             patch.object(config, "VAULT_DIR", self.root / "vault"), \
             patch.object(config, "DOCS_DIR", self.root / "docs"), \
             patch.object(config, "MEDIA_DIR", self.root / "media"):
            return pipeline.process_fetch_result(fr, store=store, log=lambda _: None, **kwargs)

    def test_storyboard_grid_two_by_three_with_timestamps(self):
        items = []
        for index in range(6):
            path = self.root / f"frame_{index}.jpg"
            Image.new("RGB", (640, 360), (index * 35, 50, 100)).save(path)
            items.append({"abs_path": str(path), "ts": index * 12})
        # 第七张不应进入拼图；损坏项应被跳过且其余图片紧凑重排。
        items.append({"abs_path": str(self.image), "ts_label": "01:40"})
        board = media_frames.build_storyboard_grid(items, self.root / "board.jpg", cell_width=300)
        self.assertEqual(board["frames_count"], 6)
        self.assertEqual(board["timestamps"], ["00:00", "00:12", "00:24", "00:36", "00:48", "01:00"])
        self.assertEqual((board["width"], board["height"]), (900, 338))
        with Image.open(board["path"]) as image:
            self.assertEqual(image.format, "JPEG")
            self.assertEqual(image.size, (900, 338))

        damaged = self.root / "damaged.jpg"
        damaged.write_bytes(b"not an image")
        compact = media_frames.build_storyboard_grid(
            [items[0], {"abs_path": str(damaged), "ts_label": "00:12"}, items[1]],
            self.root / "compact.jpg",
            cell_width=200,
        )
        self.assertEqual(compact["frames_count"], 2)
        self.assertEqual((compact["width"], compact["height"]), (400, 112))
        self.assertIsNone(media_frames.build_storyboard_grid([], self.root / "empty.jpg"))

    def test_vision_mock_single_upload_and_intent_prompt(self):
        calls = []

        def fake_post(url, headers, payload, timeout=90):
            calls.append((url, headers, payload, timeout))
            return {"choices": [{"message": {"content": json.dumps({
                "summary": "PPT 展示本地知识库的三步搭建流程",
                "key_points": ["先建目录", "再导入资料"],
                "steps": ["创建目录", "导入资料", "检索验证"],
            }, ensure_ascii=False)}}]}

        settings = {
            "llm_api_key": "sk-test",
            "llm_base_url": "https://vision.example/v1",
            "llm_model": "qwen-vl-test",
            "multimodal": {"vision_upload_enabled": True},
        }
        result = vision.analyze_storyboard(
            self.image,
            title="知识库教程",
            user_intent="周末照着搭一套",
            settings=settings,
            http_post=fake_post,
        )
        self.assertTrue(result["ok"])
        self.assertEqual(result["provider"], "openai_compatible_vision")
        self.assertEqual(len(calls), 1)
        url, headers, payload, _ = calls[0]
        self.assertEqual(url, "https://vision.example/v1/chat/completions")
        self.assertEqual(headers["Authorization"], "Bearer sk-test")
        content = payload["messages"][0]["content"]
        self.assertTrue(content[1]["image_url"]["url"].startswith("data:image/jpeg;base64,"))
        self.assertIn("周末照着搭一套", content[0]["text"])

    def test_vision_ocr_fallback_and_incomplete_marker(self):
        enabled = {
            "llm_api_key": "sk-test",
            "llm_base_url": "https://vision.example/v1",
            "llm_model": "text-only",
            "multimodal": {"vision_upload_enabled": True},
        }
        with patch.object(vision.asr, "ocr_image", return_value="画面文字：先配置目录，再导入") as ocr:
            result = vision.analyze_storyboard(
                self.image,
                settings=enabled,
                ocr_fallback_paths=[self.image],
                http_post=lambda *args, **kwargs: (_ for _ in ()).throw(RuntimeError("image_url unsupported")),
            )
        self.assertTrue(result["ok"])
        self.assertEqual(result["provider"], "local_ocr")
        self.assertIn("先配置目录", result["summary"])
        self.assertIn("image_url unsupported", result["vision_error"])
        ocr.assert_called_once()

        with patch.object(vision.asr, "ocr_image", return_value=""):
            incomplete = vision.analyze_storyboard(
                self.image,
                settings=self.settings,
                ocr_fallback_paths=[self.image],
                http_post=lambda *args, **kwargs: self.fail("未显式开启时绝不能上传"),
            )
        self.assertEqual(incomplete, {
            "ok": False,
            "provider": "incomplete",
            "summary": "",
            "completeness": "partial_no_vision",
            "key_points": [],
            "steps": [],
            "ocr_texts": [],
        })

    def test_silent_visual_video_builds_board_before_dehydrate(self):
        store = self._store()
        silent_video = self.root / "silent.mp4"
        silent_video.write_bytes(b"test media placeholder")
        frame = {
            "index": 1,
            "abs_path": str(self.image),
            "rel_vault_path": "assets/douyin_silent/frame.jpg",
            "api_url": "/api/assets/douyin_silent/frame.jpg",
            "ts": 12.0,
            "ts_label": "00:12",
        }
        fr = FetchResult(
            platform="douyin",
            platform_id="silent",
            title="无口播 PPT 教程",
            media_type="video",
            media_path=str(silent_video),
        )
        seen = {}
        original_heuristic = dehydrator._apply_heuristic

        def check_order(rec):
            seen["board_at_dehydrate"] = bool((rec.extra.get("storyboard") or {}).get("path"))
            return original_heuristic(rec)

        with patch.object(pipeline.asr, "transcribe_media", side_effect=NoSpeech("没有语音")), \
             patch.object(pipeline.media_frames, "extract_video_keyframes", return_value=[frame]), \
             patch.object(pipeline.vision, "analyze_storyboard", return_value={
                 "ok": False, "provider": "incomplete", "summary": "",
                 "completeness": "partial_no_vision",
             }) as analyze, \
             patch.object(pipeline.dehydrator, "_apply_heuristic", side_effect=check_order):
            rec = self._process(fr, store, do_dehydrate=False)

        self.assertTrue(seen["board_at_dehydrate"])
        analyze.assert_called_once()
        self.assertEqual(rec.status, "text")
        self.assertNotEqual(rec.density_tier, "low")
        self.assertEqual(rec.extra["evidence"]["completeness"], "partial_no_vision")
        self.assertTrue(Path(rec.extra["storyboard"]["path"]).is_file())
        self.assertEqual(store.get(rec.record_id).status, "text")

    def test_share_intent_extraction_and_duplicate_share_merge(self):
        urls, intent = pipeline.extract_urls_and_intent(
            "7.25 复制打开抖音，看看【测试作品】https://v.douyin.com/iYabc123/ "
            "长按复制此条消息\n我想周末照着做，重点看软件搭配"
        )
        self.assertEqual(urls, ["https://v.douyin.com/iYabc123/"])
        self.assertEqual(intent, "我想周末照着做，重点看软件搭配")

        store = self._store("intent.db")
        rid = "bilibili_BV1test00001"
        store.upsert(Record(
            record_id=rid,
            platform="bilibili",
            platform_id="BV1test00001",
            title="已有教程",
            status="text",
            density_tier="medium",
            transcript="已有正文",
            segments=[Segment(0, 2, "已有正文")],
        ), write_md=False)
        url = "https://www.bilibili.com/video/BV1test00001"
        pipeline.ingest_batch(url + " 第一次：关注安装步骤", store=store, do_dehydrate=False)
        pipeline.ingest_batch(url + " 第二次：补充硬件预算", store=store, do_dehydrate=False)
        saved = store.get(rid)
        self.assertEqual(saved.extra["user_intent"]["latest"], "第二次：补充硬件预算")
        self.assertEqual(
            [item["text"] for item in (saved.extra["user_intent"].get("events") or saved.extra["user_intent"].get("history") or [])],
            ["第一次：关注安装步骤", "第二次：补充硬件预算"],
        )
        self.assertEqual(len(saved.segments), 1)

    def test_permanent_blacklist_skips_without_fetch(self):
        store = self._store("blocked.db")
        rid = "bilibili_BV1test00001"
        store.upsert(Record(record_id=rid, platform="bilibili", status="no_content"), write_md=False)
        store.is_blocked = lambda record_id: record_id == rid
        src = "https://www.bilibili.com/video/BV1test00001"
        self.assertTrue(pipeline.would_skip(src, store=store))
        self.assertFalse(pipeline.would_skip(src, store=store, force=True))
        with patch("khub.adapters.bilibili.BilibiliAdapter.fetch") as fetch:
            rec = pipeline.ingest_one(src, store=store, do_dehydrate=False)
        fetch.assert_not_called()
        self.assertTrue(rec.extra["blocked"])

    def test_dehydrate_prompt_injects_intent_storyboard_and_comment_threads(self):
        rec = Record(
            record_id="douyin_context",
            platform="douyin",
            title="家庭知识库实践",
            author="测试作者",
            status="text",
            transcript="这是一条足够长的正文，用来验证脱水提示词里的多模态证据和用户真实分享目的。",
            extra={
                "user_intent": {"latest": "我只想周末搭好并控制预算"},
                "storyboard": {"vision_summary": "分镜显示 PPT 目录和实际导入操作"},
                "comments_threads": [{
                    "text": "高赞质疑：自动同步可能覆盖旧笔记",
                    "replies": [{"text": "楼主回复：先做备份再试"}],
                }],
            },
        )
        captured = {}
        response = json.dumps({
            "density_score": 80,
            "density_tier": "high",
            "content_type": "tutorial_method",
            "summary": "测试摘要",
            "key_points": ["测试要点"],
            "steps": ["先备份"],
        }, ensure_ascii=False)

        def fake_chat(cfg, messages, **kwargs):
            captured["prompt"] = messages[1]["content"]
            return response, 10

        with patch.object(config, "load_settings", return_value={
            "llm_api_key": "sk-test", "llm_base_url": "https://llm.example/v1", "llm_model": "test"
        }), patch.object(dehydrator._llm, "chat", side_effect=fake_chat):
            result = dehydrator.dehydrate_record(rec, log=lambda _: None)
        prompt = captured["prompt"]
        self.assertIn("【用户的分享目的】", prompt)
        self.assertIn("我只想周末搭好并控制预算", prompt)
        self.assertIn("【画面分镜理解】", prompt)
        self.assertIn("分镜显示 PPT 目录和实际导入操作", prompt)
        self.assertIn("【精选高赞热评与楼中楼】", prompt)
        self.assertIn("自动同步可能覆盖旧笔记", prompt)
        self.assertIn("先做备份再试", prompt)
        self.assertEqual(result.density_tier, "high")

    def test_cross_video_practice_blueprint_offline_and_llm(self):
        records = [
            {
                "record_id": "bilibili_BV1test00001",
                "title": "本地知识库搭建",
                "author": "UP 甲",
                "summary": "先统一目录，再导入资料",
                "key_points": ["目录规范是检索质量前提"],
                "extra": {
                    "note": {
                        "steps": ["建立目录", "导入样本"],
                        "tools": [{"name": "Obsidian", "use": "管理本地 Markdown"}],
                    },
                    "storyboard": {"vision_summary": "画面演示批量导入", "timestamps": ["00:05", "00:20"]},
                    "comments_threads": [{"text": "大量 PDF 导入较慢"}],
                    "user_intent": {"latest": "周末完成最小试跑"},
                },
            },
            {
                "record_id": "douyin_123",
                "title": "知识库自动同步",
                "author": "博主乙",
                "key_points": ["同步前必须备份"],
                "extra": {
                    "note": {"steps": ["建立目录", "配置同步"], "tools": [{"name": "Syncthing", "use": "点对点同步"}]},
                    "comments_threads": [{"text": "冲突时会重复文件", "replies": [{"text": "先小目录测试"}]}],
                },
            },
        ]
        local = distiller.distill_practice_blueprint(
            records,
            scope_label="知识库博主合集",
            user_goal="搭一套可维护的私人知识库",
            settings={},
        )
        for key in (
            "executive_summary", "action_plan", "software_stack", "hardware_setup",
            "build_vs_buy", "decision_rules", "evidence_ledger", "residue_and_boundaries",
            "copywriting_recipe", "citations", "markdown",
        ):
            self.assertIn(key, local)
        self.assertEqual(local["provider"], "local_structured")
        self.assertEqual({tool["name"] for tool in local["software_stack"]}, {"Obsidian", "Syncthing"})
        self.assertIn("零新增硬件", local["hardware_setup"]["zero_hardware_alternative"])
        self.assertTrue(local["build_vs_buy"]["build_when_necessary"])
        self.assertTrue(local["build_vs_buy"]["minimum_viable_architecture"])
        self.assertEqual(len(local["citations"]), 2)
        self.assertIn("大量 PDF 导入较慢", local["markdown"])
        self.assertIn("先小目录测试", local["markdown"])
        self.assertTrue(local["decision_rules"])
        self.assertTrue(any(
            entry["record_id"] == "bilibili_BV1test00001" and "00:05" in entry["timestamps"]
            for entry in local["evidence_ledger"]
        ))
        self.assertTrue(any(
            entry["source_type"] == "comment_thread" and "大量 PDF" in entry["evidence"]
            for entry in local["evidence_ledger"]
        ))
        self.assertTrue(any(
            entry["item"] == "建立目录" for entry in local["residue_and_boundaries"]["deduplicated"]
        ))
        self.assertTrue(local["residue_and_boundaries"]["failure_conditions"])
        self.assertIsNone(local["copywriting_recipe"])
        self.assertIn("## 7. 核心判断准则", local["markdown"])
        self.assertIn("## 8. 可回查证据账本", local["markdown"])
        self.assertIn("## 9. 淘汰项与适用边界", local["markdown"])

        skill = distiller.export_skill_markdown(local)
        self.assertTrue(skill.startswith("---\nname: distilled-practice\ndescription: "))
        self.assertIn("## Decision rules", skill)
        self.assertIn("## Evidence protocol", skill)
        self.assertIn("## Residue and stop conditions", skill)
        self.assertIn("建立目录", skill)
        self.assertIn("bilibili_BV1test00001", skill)

        def fake_post(url, headers, payload, timeout=120):
            fake_post.calls += 1
            return {"choices": [{"message": {"content": json.dumps({
                "executive_summary": "LLM 综合路线：先备份，再小样本验证同步",
                "action_plan": [{"phase": "试跑", "steps": ["备份并导入样本"], "acceptance": "可恢复"}],
                "software_stack": [{"name": "Syncthing", "use": "同步"}],
                "hardware_setup": {"recommendations": ["复用现有电脑"], "zero_hardware_alternative": "无需新硬件"},
                "build_vs_buy": {
                    "buy_or_reuse": ["使用 Syncthing"],
                    "build_when_necessary": ["冲突规则不足时再开发"],
                    "minimum_viable_architecture": ["适配器 + 审核界面"],
                },
                "decision_rules": [{
                    "when": "配置同步前", "choose": "先备份并小样本试跑", "avoid": "直接全量同步",
                    "evidence_record_ids": ["douyin_123", "fake_should_not_pass"],
                }],
                "evidence_ledger": [{
                    "conclusion": "同步前必须备份", "record_id": "douyin_123",
                    "timestamps": ["99:59"], "source_type": "key_point", "evidence": "同步前必须备份",
                }, {
                    "conclusion": "编造结论", "record_id": "douyin_123", "evidence": "原文不存在的证据",
                }],
                "residue_and_boundaries": {
                    "failure_conditions": ["样本冲突不可恢复时停止"],
                },
                "copywriting_recipe": None,
                "citations": [{"record_id": "fake_should_not_pass"}],
            }, ensure_ascii=False)}}]}
        fake_post.calls = 0

        enhanced = distiller.distill_practice_blueprint(
            records,
            scope_label="知识库博主合集",
            settings={"llm_api_key": "sk-test", "llm_base_url": "https://llm.example/v1", "llm_model": "test"},
            http_post=fake_post,
        )
        self.assertEqual(fake_post.calls, 1)
        self.assertEqual(enhanced["provider"], "openai_compatible")
        self.assertIn("先备份", enhanced["executive_summary"])
        self.assertEqual([c["record_id"] for c in enhanced["citations"]], ["bilibili_BV1test00001", "douyin_123"])
        self.assertEqual(enhanced["decision_rules"][0]["evidence_record_ids"], ["douyin_123"])
        self.assertEqual(enhanced["evidence_ledger"][0]["record_id"], "douyin_123")
        self.assertEqual(enhanced["evidence_ledger"][0]["timestamps"], [])
        self.assertEqual(len(enhanced["evidence_ledger"]), 1)
        self.assertEqual(enhanced["residue_and_boundaries"]["failure_conditions"], ["样本冲突不可恢复时停止"])

    def test_copywriting_recipe_is_opt_in_by_content(self):
        result = distiller.distill_practice_blueprint(
            [{
                "record_id": "douyin_copy",
                "title": "爆款短视频文案拆解",
                "author": "文案博主",
                "key_points": ["黄金三秒先展示结果反差"],
                "steps": ["Hook 抛痛点", "演示案例", "给出行动"],
                "extra": {},
            }],
            scope_label="文案表达",
            settings={},
        )
        recipe = result["copywriting_recipe"]
        self.assertIsNotNone(recipe)
        self.assertIn("黄金三秒", recipe["hook"][0])
        self.assertEqual(recipe["structure"][0], "Hook 抛痛点")
        self.assertTrue(recipe["expression_rhythm"])
        self.assertIn("## 10. 文案 Hook / 结构 / 表达节奏", result["markdown"])
        self.assertIn("## Optional copywriting recipe", distiller.export_skill_markdown(result))


if __name__ == "__main__":
    unittest.main()
