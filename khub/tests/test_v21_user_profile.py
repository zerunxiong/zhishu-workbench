# -*- coding: utf-8 -*-
"""V2.1 Block E：知枢多维用户画像引擎与 V2.2 算法反向飞轮底座单元测试。"""
from __future__ import annotations

import json
import sys
import tempfile
import time
import unittest
from datetime import datetime, timedelta
from pathlib import Path

ROOT = str(Path(__file__).resolve().parents[2])
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from khub import config
from khub.schema import Record
from khub.store import Store
from khub.user_profile import (
    PROFILE_META_KEY,
    PROFILE_SCHEMA_V,
    STEERING_CONTRACT_VERSION,
    build_user_profile,
    load_cached_user_profile,
    save_user_profile,
)


def _iso_days_ago(days: int) -> str:
    return (datetime.now() - timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%S")


def _insert_record(store: Store, rec: Record, *, days_ago: int = 3) -> Record:
    ts = _iso_days_ago(days_ago)
    rec.created_at = ts
    store.upsert(rec, write_md=False)
    store.con.execute(
        "UPDATE records SET created_at=?, updated_at=? WHERE record_id=?",
        (ts, ts, rec.record_id),
    )
    store.con.commit()
    return rec


def _seed_rich_store(store: Store, *, with_ignored_table: bool = True) -> None:
    # 1) B站：AI 与工程（高密度、高频信任博主、近期密集、步骤高完成率 -> 真落地领域 + rising）
    ai_specs = [
        ("bili_ai_1", "林亦LYi", "本地 RAG 架构实战拆解", 90, "tutorial_method", "周末照着搭本地 RAG 知识库", 2, ["RAG", "向量检索"]),
        ("bili_ai_2", "林亦LYi", "多 Agent 编排工具链选型对比", 88, "tool_project", "做 Agent 框架选型对比", 5, ["Agent", "开源工具"]),
        ("bili_ai_3", "林亦LYi", "Prompt 评估基准与回归测试", 89, "tutorial_method", "周末实操复现评估工作流", 8, ["Prompt", "RAG"]),
        ("bili_ai_4", "跟李沐学AI", "论文精读：注意力机制工程优化", 86, "tutorial_method", "源码阅读与写论文参考", 12, ["论文", "源码阅读"]),
        ("bili_ai_5", "跟李沐学AI", "大模型推理量化实测对比", 84, "tool_project", "工具选型对比推理框架", 45, ["量化", "Agent"]),
    ]
    for rid, author, title, score, ctype, intent, days_ago, tags in ai_specs:
        _insert_record(
            store,
            Record(
                record_id=rid,
                platform="bilibili",
                platform_id=rid,
                title=title,
                author=author,
                status="text",
                density_score=score,
                density_tier="high",
                content_type=ctype,
                horizon_dim="depth",
                category="AI 与工程",
                tags=tags,
                workbench_state="active",
                starred=(rid in ("bili_ai_1", "bili_ai_2")),
                source="bilibili_favorites",
                extra={"user_intent": intent},
                transcript=title + " 的详细工程实操内容。",
            ),
            days_ago=days_ago,
        )

    # AI 与工程行动步骤：5 步完成 4 步（80%）+ 1 份交付物
    s1 = store.add_action_step("bili_ai_1", "搭建本地 SQLite+FTS 检索")
    s2 = store.add_action_step("bili_ai_1", "跑通 20 条评测集")
    s3 = store.add_action_step("bili_ai_2", "对比 3 个 Agent 编排器")
    s4 = store.add_action_step("bili_ai_3", "补齐回归测试断言")
    store.add_action_step("bili_ai_4", "精读 FlashAttention 源码")
    for sid in (s1, s2, s3, s4):
        store.toggle_action_step(sid, True)
    store.con.execute(
        "INSERT INTO deliverables(record_id,action_kind,title,markdown,sources_json,md_path,created_at) "
        "VALUES(?,?,?,?,?,?,?)",
        ("bili_ai_2", "evaluate", "Agent 框架选型评估单", "## 结论\n优先轻量纯标准库方案", "[]", "", _iso_days_ago(4)),
    )

    # 2) B站 + 知乎：效率与工具（高密度 + 真落地）
    _insert_record(
        store,
        Record(
            record_id="bili_tool_1",
            platform="bilibili",
            title="自动化工作流脚本实战模板",
            author="工具狂魔",
            status="text",
            density_score=82,
            density_tier="high",
            content_type="tool_project",
            horizon_dim="depth",
            category="效率与工具",
            tags=["自动化", "工作流"],
            workbench_state="active",
            source="bilibili_favorites",
            extra={"user_intent": "优化日常自动化工作流"},
            transcript="自动化脚本提效方案。",
        ),
        days_ago=6,
    )
    _insert_record(
        store,
        Record(
            record_id="zhihu_tool_2",
            platform="zhihu",
            title="开源效率工具横向测评清单",
            author="工具狂魔",
            status="text",
            density_score=79,
            density_tier="high",
            content_type="tool_project",
            horizon_dim="depth",
            category="效率与工具",
            tags=["开源项目", "工作流"],
            workbench_state="active",
            source="zhihu_favorites",
            extra={"user_intent": "工具选型对比替代方案"},
            transcript="开源效率工具测评。",
        ),
        days_ago=14,
    )
    st_t1 = store.add_action_step("bili_tool_1", "迁移定时脚本到本地调度")
    st_t2 = store.add_action_step("zhihu_tool_2", "试用候选工具 15 分钟")
    store.toggle_action_step(st_t1, True)
    store.toggle_action_step(st_t2, True)

    # 3) 公众号：商业与财经（全部在 45-70 天前 -> falling，且 4 步 0 完成 -> 纯囤积积灰区！）
    biz_specs = [
        ("wx_biz_1", "宏观研究院", "周期视角下的资产配置框架", 76, 50),
        ("wx_biz_2", "宏观研究院", "企业现金流质量分析方法", 74, 58),
        ("wx_biz_3", "商业观察家", "SaaS 定价与留存底层逻辑", 72, 65),
    ]
    for rid, author, title, score, days_ago in biz_specs:
        _insert_record(
            store,
            Record(
                record_id=rid,
                platform="wechat",
                title=title,
                author=author,
                status="text",
                density_score=score,
                density_tier="high",
                content_type="claim_opinion",
                horizon_dim="depth",
                category="商业与财经",
                tags=["商业模式", "宏观"],
                workbench_state="inbox",
                source="rss_wechat",
                extra={"user_intent": "以后有空再做投资参考"},
                transcript=title + " 的深度商业分析。",
            ),
            days_ago=days_ago,
        )
    store.add_action_step("wx_biz_1", "整理家庭资产配置表")
    store.add_action_step("wx_biz_2", "复盘近两年财报指标")
    store.add_action_step("wx_biz_3", "拆解自家产品定价梯度")
    store.add_action_step("wx_biz_3", "补充竞品留存数据")

    # 4) 跨界视野（breadth）
    _insert_record(
        store,
        Record(
            record_id="zhihu_cross_1",
            platform="zhihu",
            title="物理学熵增与组织协作演进史",
            author="人文漫谈",
            status="text",
            density_score=85,
            density_tier="high",
            content_type="insight_cross",
            horizon_dim="breadth",
            category="视野与人文",
            tags=["跨界思维", "历史"],
            workbench_state="none",
            starred=True,
            source="zhihu_favorites",
            extra={"user_intent": "跨界启发拓宽认知边界"},
            transcript="从热力学熵增看现代组织管理。",
        ),
        days_ago=7,
    )

    # 5) 抖音低密度噪音内容（拉低抖音信噪比）
    dy_noise = [
        ("dy_low_1", "营销号小王", "震惊！三秒学会暴富带货秘籍", 10, "标题党带货广告无干货", "douyin_like", 4),
        ("dy_low_2", "卡点达人", "纯卡点BGM炫酷转场合集", 6, "纯音乐、无对白，纯卡点画面", "douyin_like", 9),
        ("dy_med_3", "健身老张", "肩部热身三个基础动作", 54, "", "douyin_collection", 20),
    ]
    for rid, author, title, score, nreason, src, days_ago in dy_noise:
        is_low = score < 35
        _insert_record(
            store,
            Record(
                record_id=rid,
                platform="douyin",
                title=title,
                author=author,
                status="no_content" if score < 10 else "text",
                density_score=score,
                density_tier="low" if is_low else "medium",
                noise_reason=nreason,
                content_type="claim_opinion",
                horizon_dim="depth",
                category="无干货/纯画面" if is_low else "生活与健康",
                tags=["带货"] if "带货" in title else [],
                workbench_state="none",
                source=src,
                transcript="" if score < 10 else title,
            ),
            days_ago=days_ago,
        )

    # 6) 独立英语词汇记录（应与主认知画像隔离）
    _insert_record(
        store,
        Record(
            record_id="vocab_001",
            platform="douyin",
            title="词根 spect 记忆法",
            author="背词老师",
            status="text",
            density_score=62,
            density_tier="medium",
            category="语言与词汇积累",
            source="codex-vocab",
            transcript="inspect respect perspective 词根词缀记忆",
        ),
        days_ago=3,
    )

    # 7) 模拟 V2.1 ignored_records 负向反馈表
    if with_ignored_table:
        store.con.execute(
            """CREATE TABLE IF NOT EXISTS ignored_records (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                record_id TEXT,
                platform TEXT,
                source TEXT,
                title TEXT,
                author TEXT,
                category TEXT,
                reason TEXT,
                created_at TEXT
            )"""
        )
        ignored_rows = [
            ("ig_1", "douyin", "99%的人不知道的带货话术", "营销号小王", "软广带货太水", time.time() - 3 * 86400),
            ("ig_2", "douyin", "震惊！明天开始彻底变天", "营销号小王", "标题党制造焦虑", time.time() - 6 * 86400),
            ("ig_3", "douyin", "全网最火搞笑段子合集", "搞笑搬运工", "纯娱乐无信息量", time.time() - 11 * 86400),
        ]
        store.con.executemany(
            "INSERT OR REPLACE INTO ignored_records(record_id,platform,title,author,reason,blocked_at) "
            "VALUES(?,?,?,?,?,?)",
            ignored_rows,
        )
        store.con.commit()


class TestV21UserProfile(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self._old_data_dir = config.DATA_DIR
        self.db_path = Path(self._tmp.name) / "profile_test.db"
        self.store = Store(db_path=self.db_path, auto_migrate_legacy=False)

    def tearDown(self):
        self.store.con.close()
        config.DATA_DIR = self._old_data_dir
        self._tmp.cleanup()

    def test_empty_store_fallback(self):
        profile = build_user_profile(self.store)

        self.assertEqual(profile["schema_v"], PROFILE_SCHEMA_V)
        self.assertTrue(profile["generated_at"])
        self.assertEqual(profile["sample_size"], 0)
        self.assertFalse(profile["llm_polished"])

        # 6 大维度 + Markdown 报告完整存在且空库安全
        for key in (
            "identity_facets",
            "topic_spectrum",
            "trusted_authors",
            "intent_and_action",
            "noise_aversion",
            "algo_steering_profile",
            "markdown_portrait",
        ):
            self.assertIn(key, profile)

        self.assertEqual(len(profile["identity_facets"]), 1)
        self.assertEqual(profile["identity_facets"][0]["evidence_count"], 0)
        self.assertEqual(profile["topic_spectrum"]["categories"], [])
        self.assertEqual(profile["trusted_authors"], [])
        self.assertEqual(profile["intent_and_action"]["completion_rate"], 0.0)
        self.assertEqual(profile["noise_aversion"]["ignored_count"], 0)
        self.assertIsInstance(profile["noise_aversion"]["ignored_table_available"], bool)
        self.assertEqual(profile["algo_steering_profile"]["contract_version"], STEERING_CONTRACT_VERSION)
        self.assertIn("知枢用户多维画像", profile["markdown_portrait"])
        self.assertIn("冷启动", profile["markdown_portrait"])
        self.assertIsNone(load_cached_user_profile(self.store))

    def test_missing_ignored_records_table_graceful(self):
        _seed_rich_store(self.store, with_ignored_table=False)
        self.store.con.execute("DROP TABLE IF EXISTS ignored_records")
        self.store.con.commit()
        profile = build_user_profile(self.store)

        self.assertGreater(profile["sample_size"], 0)
        self.assertFalse(profile["noise_aversion"]["ignored_table_available"])
        self.assertEqual(profile["noise_aversion"]["ignored_count"], 0)
        # 仍可从 records 中的低密折叠内容提取噪音信号
        self.assertGreaterEqual(profile["noise_aversion"]["low_density_count"], 2)

    def test_multi_platform_rich_profile_and_ignored_signals(self):
        _seed_rich_store(self.store, with_ignored_table=True)
        profile = build_user_profile(self.store, recent_days=30, use_llm=False)

        # 独立词汇卡已隔离，主馆藏共 14 条（5 AI + 2 工具 + 3 商业 + 1 人文 + 3 抖音）
        self.assertEqual(profile["sample_size"], 14)
        self.assertEqual(profile["sample_breakdown"]["vocab_records"], 1)
        self.assertEqual(profile["sample_breakdown"]["ignored_records"], 3)

        # 1) 多侧面人话镜像：3~5 条，均有数据佐证，且诚实指出积灰盲区
        facets = profile["identity_facets"]
        self.assertTrue(3 <= len(facets) <= 5, facets)
        for f in facets:
            self.assertTrue(f["label"])
            self.assertTrue(f["summary"])
            self.assertGreater(f["evidence_count"], 0)
            self.assertTrue(f["evidence_note"])
        tones = {f["tone"] for f in facets}
        self.assertIn("blindspot", tones, "必须坦诚指出只存不做的积灰盲区")
        self.assertTrue(
            any("商业与财经" in (f["label"] + f["summary"] + f["evidence_note"]) for f in facets if f["tone"] == "blindspot"),
            facets,
        )

        # 2) 信任博主矩阵：林亦LYi(3篇)、跟李沐学AI(2篇)、宏观研究院(2篇) 在列，营销号小王被剔除
        authors = profile["trusted_authors"]
        self.assertGreaterEqual(len(authors), 3)
        top_author = authors[0]
        self.assertEqual(top_author["author"], "林亦LYi")
        self.assertEqual(top_author["platform"], "bilibili")
        self.assertEqual(top_author["category"], "AI 与工程")
        self.assertEqual(top_author["count"], 3)
        self.assertAlmostEqual(top_author["avg_density"], 89.0, places=1)
        author_names = {a["author"] for a in authors}
        self.assertNotIn("营销号小王", author_names)

        # 3) 分享目的与行动力侧写：user_intent 关键词 + 步骤完成率 + 真落地 vs 纯囤积
        ia = profile["intent_and_action"]
        self.assertGreaterEqual(ia["intent_records_count"], 10)
        kw_set = {k["keyword"] for k in ia["intent_keywords"]}
        self.assertTrue(kw_set & {"RAG", "Agent", "选型对比", "工作流", "工具选型"}, kw_set)
        # 共 11 步（AI 5步完4 + 工具 2步完2 + 商业 4步完0）-> 6/11
        self.assertEqual(ia["steps_total"], 11)
        self.assertEqual(ia["steps_done"], 6)
        self.assertAlmostEqual(ia["completion_rate"], round(6 / 11, 4), places=4)
        real_cats = {x["category"] for x in ia["real_action_domains"]}
        hoard_cats = {x["category"] for x in ia["hoarding_domains"]}
        self.assertIn("AI 与工程", real_cats)
        self.assertIn("效率与工具", real_cats)
        self.assertIn("商业与财经", hoard_cats)
        self.assertTrue(real_cats.isdisjoint(hoard_cats))

        # 4) 信息洁癖与排斥雷达
        na = profile["noise_aversion"]
        self.assertTrue(na["ignored_table_available"])
        self.assertEqual(na["ignored_count"], 3)
        self.assertEqual(na["low_density_count"], 2)
        self.assertEqual(na["total_noise_signals"], 5)
        self.assertEqual(na["noisy_platforms"][0]["platform"], "douyin")
        self.assertGreater(na["noisy_platforms"][0]["noise_rate"], 0.7)
        self.assertEqual(na["noisy_channels"][0]["source"], "douyin_like")
        rej_authors = {a["author"] for a in na["rejected_authors"]}
        self.assertIn("营销号小王", rej_authors)
        pat_names = {p["pattern"] for p in na["noise_patterns"]}
        self.assertIn("营销带货与软广", pat_names)
        self.assertIn("标题党与情绪宣泄", pat_names)

        # 5) Markdown 画像报告内容完备
        md = profile["markdown_portrait"]
        for expected in (
            "# 知枢用户多维画像",
            "多侧面人话镜像",
            "关注光谱",
            "高信任博主矩阵",
            "林亦LYi",
            "商业与财经",
            "信息洁癖与排斥雷达",
            "V2.2 算法反向驯化建议",
        ):
            self.assertIn(expected, md)

    def test_recent_30d_topic_migration(self):
        _seed_rich_store(self.store, with_ignored_table=True)
        profile = build_user_profile(self.store, recent_days=30)
        ts = profile["topic_spectrum"]

        cats_by_name = {c["category"]: c for c in ts["categories"]}
        # AI 与工程：全量 5/14 (35.7%)，近30天 4/10 (40.0%) -> 略升；再加 2 条近期科研验证明显上升
        _insert_record(
            self.store,
            Record(
                record_id="bili_ai_6",
                platform="bilibili",
                title="RAG 重排器最新进展",
                author="林亦LYi",
                status="text",
                density_score=91,
                density_tier="high",
                category="AI 与工程",
                tags=["RAG"],
            ),
            days_ago=1,
        )
        _insert_record(
            self.store,
            Record(
                record_id="bili_ai_7",
                platform="bilibili",
                title="MCP 协议工程实践",
                author="林亦LYi",
                status="text",
                density_score=90,
                density_tier="high",
                category="AI 与工程",
                tags=["MCP"],
            ),
            days_ago=2,
        )
        profile2 = build_user_profile(self.store, recent_days=30)
        ts2 = profile2["topic_spectrum"]
        cats2 = {c["category"]: c for c in ts2["categories"]}

        ai_cat = cats2["AI 与工程"]
        biz_cat = cats2["商业与财经"]
        self.assertGreater(ai_cat["recent_30d_share"], ai_cat["all_time_share"])
        self.assertEqual(ai_cat["trend"], "rising")
        self.assertIn("AI 与工程", ts2["rising_topics"])

        self.assertEqual(biz_cat["recent_30d_share"], 0.0)
        self.assertLess(biz_cat["share_delta"], -0.1)
        self.assertEqual(biz_cat["trend"], "falling")
        self.assertIn("商业与财经", ts2["cooling_topics"])
        self.assertGreater(ts2["horizon_balance"]["breadth_share"], 0.0)
        self.assertIn("AI 与工程", cats_by_name)

    def test_algo_steering_profile_v22_contract(self):
        _seed_rich_store(self.store, with_ignored_table=True)
        profile = build_user_profile(self.store)
        steer = profile["algo_steering_profile"]

        self.assertEqual(steer["contract_version"], STEERING_CONTRACT_VERSION)

        # boost_topics：优先高密且有行动支撑的主题，纯囤积积灰区不被误推
        boost_topics = steer["boost_topics"]
        self.assertTrue(boost_topics)
        self.assertEqual(boost_topics[0]["topic"], "AI 与工程")
        self.assertTrue(boost_topics[0]["action_backed"])
        self.assertGreater(boost_topics[0]["weight"], 0.7)
        boost_topic_names = {t["topic"] for t in boost_topics}
        self.assertNotIn("商业与财经", boost_topic_names)

        # boost_authors：白名单含林亦LYi，且与 suppress_signals.authors 互不矛盾
        boost_author_names = {a["author"] for a in steer["boost_authors"]}
        self.assertIn("林亦LYi", boost_author_names)
        suppress_author_names = {a["author"] for a in steer["suppress_signals"]["authors"]}
        self.assertIn("营销号小王", suppress_author_names)
        self.assertTrue(boost_author_names.isdisjoint(suppress_author_names))

        # suppress_signals：识别出抖音及 douyin_like 噪音通道与屏蔽词
        sup = steer["suppress_signals"]
        self.assertIn("douyin", sup["platforms"])
        self.assertIn("douyin_like", sup["channels"])
        self.assertTrue(len(sup["keywords"]) > 0)
        self.assertTrue(len(sup["patterns"]) > 0)

        # platform_distribution：B站均分最高评级 S/A，抖音信噪比垫底
        pdist = {p["platform"]: p for p in steer["platform_distribution"]}
        self.assertIn("bilibili", pdist)
        self.assertIn("douyin", pdist)
        self.assertGreater(pdist["bilibili"]["avg_density"], pdist["douyin"]["avg_density"])
        self.assertIn(pdist["bilibili"]["signal_to_noise_grade"], ("S", "A"))
        self.assertEqual(pdist["douyin"]["signal_to_noise_grade"], "D")
        self.assertEqual(steer["steering_summary"]["noisiest_platform"], "douyin")

    def test_meta_cache_roundtrip_and_corruption_safety(self):
        _seed_rich_store(self.store, with_ignored_table=True)
        profile = build_user_profile(self.store)

        save_user_profile(self.store, profile)
        loaded = load_cached_user_profile(self.store)
        self.assertIsNotNone(loaded)
        self.assertEqual(loaded["schema_v"], PROFILE_SCHEMA_V)
        self.assertEqual(loaded["sample_size"], profile["sample_size"])
        self.assertEqual(loaded["algo_steering_profile"], profile["algo_steering_profile"])
        self.assertEqual(loaded["markdown_portrait"], profile["markdown_portrait"])

        # 确认确实写入 meta 表指定 key
        row = self.store.con.execute("SELECT v FROM meta WHERE k=?", (PROFILE_META_KEY,)).fetchone()
        self.assertIsNotNone(row)

        # 缓存损坏时安全返回 None，不崩溃
        self.store.con.execute("INSERT OR REPLACE INTO meta(k,v) VALUES(?,?)", (PROFILE_META_KEY, "{broken json"))
        self.store.con.commit()
        self.assertIsNone(load_cached_user_profile(self.store))

    def test_optional_llm_polish_mock_and_fallback(self):
        _seed_rich_store(self.store, with_ignored_table=True)
        local_profile = build_user_profile(self.store, use_llm=False)
        local_facets = local_profile["identity_facets"]

        # Case 1: 未配置 llm_api_key -> 不触发 HTTP 调用，直接本地降级
        called = {"n": 0}

        def _should_not_call(*args, **kwargs):
            called["n"] += 1
            return {}

        p_nokey = build_user_profile(
            self.store,
            settings={"llm_api_key": ""},
            use_llm=True,
            http_post=_should_not_call,
        )
        self.assertEqual(called["n"], 0)
        self.assertFalse(p_nokey["llm_polished"])
        self.assertEqual(p_nokey["llm_fallback_reason"], "missing_api_key")
        self.assertEqual(p_nokey["identity_facets"], local_facets)

        # Case 2: Mock 成功润色 -> 使用 LLM 润色后的 label/summary，且保留本地核验 evidence_count
        captured = {}

        def _fake_ok_post(url, headers, payload, timeout=30):
            captured["url"] = url
            captured["headers"] = headers
            captured["payload"] = payload
            polished_items = [
                {
                    "id": local_facets[0]["id"],
                    "label": "硬核工程落地型学习者",
                    "tone": "strength",
                    "summary": "你把 B 站当成了工程文档库，收藏完 AI 教程是真的会动手写代码跑通。",
                    "evidence_count": 9999,  # 故意传入幻觉数字，验证引擎用本地核验数覆盖！
                    "evidence_note": local_facets[0]["evidence_note"],
                },
                {
                    "id": "hoarding_blindspot",
                    "label": "财经板块的优雅囤积者",
                    "tone": "blindspot",
                    "summary": "宏观与商业文章存了不少，但工作台至今零推进，别让收藏夹替你焦虑。",
                    "evidence_note": "商业与财经 3 篇，4 步待办 0 完成。",
                },
                {
                    "id": "noise_aversion",
                    "label": "零容忍水文的洁癖猎手",
                    "tone": "trait",
                    "summary": "面对抖音带货软广与标题党绝不手软，直接拉黑清理出注意力视野。",
                    "evidence_note": "累计拦截 5 条噪音信号。",
                },
            ]
            return {
                "choices": [
                    {"message": {"content": json.dumps({"identity_facets": polished_items}, ensure_ascii=False)}}
                ]
            }

        p_ok = build_user_profile(
            self.store,
            settings={
                "llm_provider": "openai_compat",
                "llm_base_url": "https://mock.llm.local/v1",
                "llm_model": "gpt-4o-mini",
                "llm_api_key": "sk-mock-123",
            },
            use_llm=True,
            http_post=_fake_ok_post,
        )
        self.assertTrue(p_ok["llm_polished"])
        self.assertEqual(p_ok["llm_fallback_reason"], "")
        self.assertEqual(captured["url"], "https://mock.llm.local/v1/chat/completions")
        self.assertEqual(captured["headers"]["Authorization"], "Bearer sk-mock-123")
        self.assertEqual(p_ok["identity_facets"][0]["label"], "硬核工程落地型学习者")
        # 幻觉数字 9999 被本地核验数字覆盖
        self.assertEqual(p_ok["identity_facets"][0]["evidence_count"], local_facets[0]["evidence_count"])
        self.assertIn("硬核工程落地型学习者", p_ok["markdown_portrait"])

        # Case 3: HTTP 异常 -> 自动降级回本地结果，不抛异常
        def _fake_err_post(url, headers, payload, timeout=30):
            raise RuntimeError("mock upstream 503")

        p_err = build_user_profile(
            self.store,
            settings={
                "llm_base_url": "https://mock.llm.local/v1",
                "llm_model": "gpt-4o-mini",
                "llm_api_key": "sk-mock-123",
            },
            use_llm=True,
            http_post=_fake_err_post,
        )
        self.assertFalse(p_err["llm_polished"])
        self.assertIn("RuntimeError", p_err["llm_fallback_reason"])
        self.assertEqual(p_err["identity_facets"], local_facets)

        # Case 4: 返回坏 JSON -> 自动降级回本地结果，不抛异常
        def _fake_bad_json(url, headers, payload, timeout=30):
            return {"choices": [{"message": {"content": "这不是 JSON"}}]}

        p_bad = build_user_profile(
            self.store,
            settings={"llm_api_key": "sk-mock-123"},
            use_llm=True,
            http_post=_fake_bad_json,
        )
        self.assertFalse(p_bad["llm_polished"])
        self.assertTrue(p_bad["llm_fallback_reason"])
        self.assertEqual(p_bad["identity_facets"], local_facets)


if __name__ == "__main__":
    unittest.main()
