# -*- coding: utf-8 -*-
"""V2.2 Stream 2：微信/QQ 本地只读群待办与公众号名片桥接单元测试。"""
from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

# 确保在独立工作树中优先导入当前工作树的 khub
_REPO_ROOT = str(Path(__file__).resolve().parents[2])
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

from khub import im_bridge
from khub.store import Store


class IMBridgeParserTests(unittest.TestCase):
    def test_parse_weflow_export_file_and_http_json(self):
        # 1) WeFlow 本地 HTTP JSON 响应格式（含 XML 公众号名片与 appmsg 公众号文章链接）
        http_resp = {
            "code": 0,
            "data": {
                "session": {
                    "talkerId": "filehelper",
                    "talkerName": "文件传输助手",
                },
                "messages": [
                    {
                        "isSend": 1,
                        "createTime": 1796544000000,  # 毫秒时间戳
                        "content": (
                            '<msg username="gh_3bf20588d735" nickname="机器之心" '
                            'sign="专业的人工智能媒体与产业服务平台" certflag="24" />'
                        ),
                    },
                    {
                        "isSend": 1,
                        "createTime": 1796544060,
                        "content": (
                            "<msg><appmsg><title>本地大模型 RAG 工程最佳实践</title>"
                            "<des>零成本高召回混合检索架构详解</des>"
                            "<url>https://mp.weixin.qq.com/s?__biz=MzA3&amp;mid=265&amp;idx=1&amp;sn=abc123</url>"
                            "<sourcedisplayname>量子位</sourcedisplayname></appmsg></msg>"
                        ),
                    },
                ],
            },
        }
        envs = im_bridge.parse_weflow_export(http_resp)
        self.assertEqual(len(envs), 2)
        self.assertEqual(envs[0]["source"], "wechat_weflow")
        self.assertEqual(envs[0]["chat_type"], "self")
        self.assertEqual(envs[0]["sender"], "我")
        self.assertEqual(envs[0]["ts"], 1796544000)
        self.assertEqual(len(envs[0]["mp_cards"]), 1)
        self.assertEqual(
            envs[0]["mp_cards"][0],
            {
                "name": "机器之心",
                "gh_id": "gh_3bf20588d735",
                "desc": "专业的人工智能媒体与产业服务平台",
            },
        )
        self.assertEqual(len(envs[0]["msg_hash"]), 64)

        self.assertEqual(
            envs[1]["urls"],
            ["https://mp.weixin.qq.com/s?__biz=MzA3&mid=265&idx=1&sn=abc123"],
        )
        self.assertIn("本地大模型 RAG 工程最佳实践", envs[1]["text"])

        # 2) WeFlow 多会话 JSON 文件导出（含小号 alt 与群聊 @chatroom）
        multi_payload = {
            "sessions": [
                {
                    "wxid": "wxid_alt_001",
                    "remark": "我的知识小号",
                    "messages": [
                        {
                            "senderName": "我",
                            "formattedTime": "2026-12-06 11:00:00",
                            "text": "[公众号名片] 少数派 | gh_sspai_life | 高效工作与品质生活",
                        }
                    ],
                },
                {
                    "wxid": "492817263@chatroom",
                    "displayName": "计算机学院通知群",
                    "messages": [
                        {
                            "senderName": "辅导员",
                            "formattedTime": "2026-12-06 14:30:00",
                            "text": "【学院演出通知】冬季音乐会将于 12月15日 19:30 在大礼堂举行，请有意参加的同学于 12月11日（本周五）18:00 前提交报名表。",
                        }
                    ],
                },
            ]
        }
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "weflow_export.json"
            p.write_text(json.dumps(multi_payload, ensure_ascii=False), encoding="utf-8")
            file_envs = im_bridge.parse_weflow_export(p)
        self.assertEqual(len(file_envs), 2)
        self.assertEqual(file_envs[0]["chat_type"], "alt")
        self.assertEqual(file_envs[0]["mp_cards"][0]["gh_id"], "gh_sspai_life")
        self.assertEqual(file_envs[0]["mp_cards"][0]["name"], "少数派")
        self.assertEqual(file_envs[0]["mp_cards"][0]["desc"], "高效工作与品质生活")
        self.assertEqual(file_envs[1]["chat_type"], "group")
        self.assertEqual(file_envs[1]["ts"], "2026-12-06T14:30:00")

    def test_parse_wechat_self_and_alt_text_export_cards_and_urls(self):
        raw = """
————— 2026-12-06 —————
我 09:15:00
[链接] 深度拆解 Agent 工作流编排
https://mp.weixin.qq.com/s/agent_workflow_2026
参考仓库：https://github.com/example/agent-kit

我 09:18:20
[公众号名片] 晚点LatePost (gh_latepost_01) 简介：聚焦商业与科技深度报道

我 09:20:00
<msg username="gh_geekpark_02" nickname="极客公园" desc="关注前沿科技与创新产品"/>

我 09:22:10
【公众号名片】数字生命卡兹克
gh_khazix_ai
简介：AI 应用与提示词实践
"""
        envs = im_bridge.parse_wechat_or_qq_text_export(
            raw,
            chat_name="文件传输助手",
            chat_type="self",
            source="wechat_export",
        )
        self.assertEqual(len(envs), 4)
        self.assertEqual(envs[0]["chat_type"], "self")
        self.assertEqual(envs[0]["ts"], "2026-12-06T09:15:00")
        self.assertIn("https://mp.weixin.qq.com/s/agent_workflow_2026", envs[0]["urls"])
        self.assertIn("https://github.com/example/agent-kit", envs[0]["urls"])

        self.assertEqual(
            envs[1]["mp_cards"],
            [{"name": "晚点LatePost", "gh_id": "gh_latepost_01", "desc": "聚焦商业与科技深度报道"}],
        )
        self.assertEqual(
            envs[2]["mp_cards"],
            [{"name": "极客公园", "gh_id": "gh_geekpark_02", "desc": "关注前沿科技与创新产品"}],
        )
        self.assertEqual(
            envs[3]["mp_cards"],
            [{"name": "数字生命卡兹克", "gh_id": "gh_khazix_ai", "desc": "AI 应用与提示词实践"}],
        )

    def test_parse_qq_text_export_and_merged_forward(self):
        qq_raw = """消息记录（此消息记录为文本格式，不支持重新导入）
================================================================
消息分组:我的群聊
================================================================
消息对象:研究生教务通知群
================================================================
2026-12-06 10:00:00 教务老师(1008611)
【答辩安排通知】中期答辩将于 12月20日 09:00 在主楼302举行，请各位同学务必于 12月12日 17:00 前提交开题报告终稿。
注意事项：逾期系统自动关闭，不予补交。

2026-12-06 10:05:12 路人甲(2009988)
今天天气真好，中午去二食堂吃面吗
"""
        envs = im_bridge.parse_wechat_or_qq_text_export(
            qq_raw,
            chat_name="研究生教务通知群",
            chat_type="group",
            source="qq_export",
        )
        self.assertEqual(len(envs), 2)
        self.assertEqual(envs[0]["source"], "qq_export")
        self.assertEqual(envs[0]["sender"], "教务老师")
        self.assertIn("注意事项：逾期系统自动关闭", envs[0]["text"])
        self.assertEqual(envs[1]["sender"], "路人甲")

    def test_parse_onebot_readonly(self):
        onebot_payload = {
            "status": "ok",
            "data": [
                {
                    "message_type": "group",
                    "group_id": 888999,
                    "group_name": "开源社区群",
                    "time": 1796544000,
                    "sender": {"card": "群主小王", "user_id": 12345},
                    "raw_message": "【开源沙龙】12月18日举行分享，请于12月14日18:00前提交议题 https://mp.weixin.qq.com/s/oss_salon",
                }
            ],
        }
        envs = im_bridge.parse_onebot_readonly(onebot_payload)
        self.assertEqual(len(envs), 1)
        self.assertEqual(envs[0]["source"], "onebot_readonly")
        self.assertEqual(envs[0]["chat_type"], "group")
        self.assertEqual(envs[0]["sender"], "群主小王")
        self.assertEqual(envs[0]["urls"], ["https://mp.weixin.qq.com/s/oss_salon"])


class IMBridgeIngestTests(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.db_path = Path(self._td.name) / "im_bridge_test.db"
        self.store = Store(db_path=self.db_path, auto_migrate_legacy=False, seed_demo=False)

    def tearDown(self):
        self.store.con.close()
        self._td.cleanup()

    def test_ingest_notice_ddl_cards_articles_and_idempotent_dedupe(self):
        group_raw = """
2026-12-06 14:00:00 班长
【学院演出通知】冬季音乐会将于 12月15日 19:30 在大礼堂举行，请有意参加的同学于 12月11日（本周五）18:00 前提交报名表。

2026-12-06 14:02:00 同学A
今天天气真好，晚上去操场跑步吧
"""
        self_raw = """
我 2026-12-06 15:00:00
[链接] 深度长文：知枢知识工作台架构设计
https://mp.weixin.qq.com/s/zhishu_v22_arch

我 2026-12-06 15:01:00
[公众号名片] 机器之心 (gh_almosthuman2014) 简介：专业AI媒体
"""
        envs = (
            im_bridge.parse_wechat_or_qq_text_export(
                group_raw, chat_name="学院通知群", chat_type="group", source="wechat_export"
            )
            + im_bridge.parse_wechat_or_qq_text_export(
                self_raw, chat_name="文件传输助手", chat_type="self", source="wechat_export"
            )
        )
        # 故意混入一条批次内重复信封
        envs_with_inbatch_dupe = envs + [dict(envs[0])]

        # 默认 auto_create_gtd=False：进入 pending_todos，不直接写 gtd_tasks
        res1 = im_bridge.ingest_envelopes(
            self.store,
            envs_with_inbatch_dupe,
            auto_create_gtd=False,
            ref_date=date(2026, 12, 6),
        )
        self.assertEqual(res1["processed"], 4)
        self.assertEqual(res1["skipped_dupes"], 1)
        self.assertEqual(res1["skipped_ignored"], 0)
        self.assertEqual(len(res1["mp_articles"]), 1)
        self.assertEqual(res1["mp_articles"][0]["url"], "https://mp.weixin.qq.com/s/zhishu_v22_arch")
        self.assertEqual(len(res1["mp_cards"]), 1)
        self.assertEqual(res1["mp_cards"][0]["gh_id"], "gh_almosthuman2014")
        self.assertEqual(res1["mp_cards"][0]["name"], "机器之心")

        # 准确识别截止日 2026-12-11（绝不被先出现的 12月15日 演出时间误导），且过滤了闲聊
        self.assertEqual(len(res1["pending_todos"]), 1)
        todo = res1["pending_todos"][0]
        self.assertEqual(todo["primary_due_date"], "2026-12-11")
        self.assertEqual(todo["event_date"], "2026-12-15")
        self.assertEqual(todo["source_chat"], "学院通知群")
        self.assertIn("提交报名表", todo["evidence_quote"])
        self.assertEqual(len(res1["created_todos"]), 0)
        self.assertEqual(len(self.store.list_gtd_tasks()), 0)

        # 二次重放完全幂等去重
        res2 = im_bridge.ingest_envelopes(
            self.store,
            envs,
            auto_create_gtd=True,
            ref_date=date(2026, 12, 6),
        )
        self.assertEqual(res2["processed"], 0)
        self.assertEqual(res2["skipped_dupes"], 4)
        self.assertEqual(res2["pending_todos"], [])
        self.assertEqual(res2["mp_articles"], [])
        self.assertEqual(res2["mp_cards"], [])
        self.assertEqual(len(self.store.list_gtd_tasks()), 0)

    def test_chat_rules_whitelist_ignore_manual_and_auto_create_gtd(self):
        env_auto = im_bridge.MessageEnvelope(
            source="wechat_weflow",
            chat_id="group_auto@chatroom",
            chat_name="实验室核心通知群",
            chat_type="group",
            sender="导师",
            ts="2026-12-06T09:00:00",
            text="【论文提交提醒】研讨会将于12月19日召开，请于12月13日18:00前提交论文初稿。",
        ).to_dict()
        env_manual = im_bridge.MessageEnvelope(
            source="wechat_weflow",
            chat_id="group_manual@chatroom",
            chat_name="兴趣社团群",
            chat_type="group",
            sender="社长",
            ts="2026-12-06T09:10:00",
            text="【活动报名】摄影外拍将于12月16日举行，请于12月12日20:00前完成报名。",
        ).to_dict()
        env_ignored = im_bridge.MessageEnvelope(
            source="wechat_weflow",
            chat_id="group_spam@chatroom",
            chat_name="水群闲聊",
            chat_type="group",
            sender="广告君",
            ts="2026-12-06T09:20:00",
            text="【通知】12月10日截止抢购优惠券 https://mp.weixin.qq.com/s/spam_coupon",
        ).to_dict()
        env_unlisted = im_bridge.MessageEnvelope(
            source="wechat_weflow",
            chat_id="group_unknown@chatroom",
            chat_name="未登记群",
            chat_type="group",
            sender="某人",
            ts="2026-12-06T09:30:00",
            text="【通知】请于12月14日12:00前提交统计表。",
        ).to_dict()

        im_bridge.set_chat_rule(
            self.store, "group_auto@chatroom", "auto", chat_name="实验室核心通知群", chat_type="group"
        )
        im_bridge.set_chat_rule(
            self.store, "group_manual@chatroom", "manual", chat_name="兴趣社团群", chat_type="group"
        )
        im_bridge.set_chat_rule(
            self.store, "group_spam@chatroom", "ignore", chat_name="水群闲聊", chat_type="group"
        )

        with self.assertRaises(ValueError):
            im_bridge.set_chat_rule(self.store, "group_bad", "invalid_rule")

        self.assertEqual(len(im_bridge.list_chat_rules(self.store)), 3)
        self.assertEqual(im_bridge.get_chat_rule(self.store, "group_spam@chatroom")["rule"], "ignore")

        # 开启 whitelist_only=True 与 auto_create_gtd=True：
        # - auto 群自动写入 gtd_tasks
        # - manual 群保留在 pending_todos 供人工确认
        # - ignore 群与未登记群被跳过计入 skipped_ignored
        res = im_bridge.ingest_envelopes(
            self.store,
            [env_auto, env_manual, env_ignored, env_unlisted],
            auto_create_gtd=True,
            whitelist_only=True,
            ref_date=date(2026, 12, 6),
        )
        self.assertEqual(res["processed"], 2)
        self.assertEqual(res["skipped_ignored"], 2)
        self.assertEqual(res["skipped_dupes"], 0)
        self.assertEqual(len(res["created_todos"]), 1)
        self.assertEqual(len(res["pending_todos"]), 1)
        self.assertEqual(res["mp_articles"], [])

        # 验证自动写入的 GTD 任务
        tasks = self.store.list_gtd_tasks()
        self.assertEqual(len(tasks), 1)
        self.assertEqual(tasks[0]["due_date"], "2026-12-13")
        self.assertIn("实验室核心通知群", tasks[0]["notes"])
        self.assertIn("提交论文初稿", tasks[0]["notes"])
        self.assertEqual(res["created_todos"][0]["gtd_task_id"], tasks[0]["id"])

        # manual 群待确认
        self.assertEqual(res["pending_todos"][0]["source_chat"], "兴趣社团群")
        self.assertEqual(res["pending_todos"][0]["primary_due_date"], "2026-12-12")

        # 被 ignore 的消息未记录 hash，取消 ignore 后可正常补录
        im_bridge.set_chat_rule(
            self.store, "group_spam@chatroom", "manual", chat_name="水群闲聊", chat_type="group"
        )
        res_unignore = im_bridge.ingest_envelopes(
            self.store,
            [env_ignored],
            auto_create_gtd=False,
            ref_date=date(2026, 12, 6),
        )
        self.assertEqual(res_unignore["processed"], 1)
        self.assertEqual(len(res_unignore["mp_articles"]), 1)

    def test_readonly_compliance_and_utf8_integrity(self):
        src = Path(im_bridge.__file__).read_text(encoding="utf-8")
        self.assertNotIn("ReadProcessMemory", src)
        self.assertNotIn("sqlcipher", src.lower())
        self.assertNotIn("import ctypes", src)
        self.assertNotIn("???", src)


if __name__ == "__main__":
    unittest.main()
