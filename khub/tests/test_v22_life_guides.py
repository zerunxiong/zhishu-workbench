# -*- coding: utf-8 -*-
"""V2.2 Stream 4：通用生活实践闭环引擎单元测试。"""
import json
import unittest

from khub.life_guides import (
    DOMAIN_TEMPLATES,
    build_domain_guide,
    ensure_life_tables,
    evaluate_candidate,
    get_domain_guide,
    get_domain_template,
    import_lightweight_records,
    list_domain_templates,
    list_life_entries,
    register_domain_template,
)
from khub.schema import Record
from khub.store import Store


class LifeGuideTests(unittest.TestCase):
    def setUp(self):
        self.store = Store(":memory:", auto_migrate_legacy=False, seed_demo=False)

    def tearDown(self):
        self.store.con.close()

    def add_record(self, record_id, title, summary, *, density=88, tags=None):
        self.store.upsert(
            Record(
                record_id=record_id,
                platform="bilibili",
                title=title,
                media_type="video",
                status="text",
                density_score=density,
                density_tier="high" if density >= 70 else "low",
                summary=summary,
                transcript=summary,
                tags=tags or [],
            ),
            write_md=False,
        )

    def import_wardrobe_samples(self):
        items = [
            {
                "order_id": "tb-order-1", "platform": "淘宝", "entry_type": "purchase",
                "title": "夏季涤纶通勤 T 恤", "price": "¥129.00",
                "attributes": {"材质": "涤纶 35%", "尺码": "M"},
                "verdict": "avoid", "notes": "夏天闷热",
            },
            {
                "order_id": "jd-order-2", "platform": "京东", "entry_type": "experience",
                "title": "旧涤纶衬衫实穿复盘", "price": 99,
                "attributes": {"材质": "聚酯纤维 40%"},
                "verdict": "踩雷", "notes": "夏天闷热，不透气",
            },
            {
                "order_id": "dy-order-3", "platform": "抖音商城", "entry_type": "purchase",
                "title": "420g 重磅纯棉 T 恤", "price": 159,
                "attributes": {"材质": "100%重磅纯棉", "克重": "420g", "版型": "宽松"},
                "verdict": "love", "notes": "透气挺括，上身舒服",
            },
            {
                "platform": "manual", "entry_type": "experience", "title": "重磅纯棉居家服复盘",
                "attributes": {"材质": "重磅纯棉", "克重": "400g"},
                "verdict": "喜欢", "notes": "透气、舒适，愿意回购",
            },
            {
                "platform": "拼多多", "entry_type": "advice", "title": "夏季买 T 恤先看面料",
                "attributes": {"材质": "纯棉"},
                "verdict": "ok", "notes": "纯棉透气，涤纶夏天闷热",
            },
        ]
        return import_lightweight_records(self.store, "wardrobe", items)

    def test_four_templates_and_custom_domain(self):
        templates = list_domain_templates()
        self.assertEqual(len(templates), 4)
        self.assertEqual(
            {x["domain"] for x in templates}, {"wardrobe", "fitness", "meal_prep", "gear"}
        )
        self.assertIn("材质成分", DOMAIN_TEMPLATES["wardrobe"]["fields"])
        self.assertIn("目标肌群", DOMAIN_TEMPLATES["fitness"]["fields"])
        self.assertIn("热量/蛋白配比", DOMAIN_TEMPLATES["meal_prep"]["fields"])
        self.assertIn("替代方案", DOMAIN_TEMPLATES["gear"]["fields"])

        custom = register_domain_template(
            "coffee", {"title": "手冲咖啡指南", "keywords": ["咖啡", "手冲"], "signal_terms": ["浅烘"]}
        )
        self.assertEqual(custom["title"], "手冲咖啡指南")
        self.assertEqual(get_domain_template("new_area")["title"], "new_area实践指南")
        DOMAIN_TEMPLATES.pop("coffee", None)

    def test_schema_and_cross_platform_manual_import(self):
        result = self.import_wardrobe_samples()
        self.assertEqual(result["imported"], 5, result)
        self.assertEqual(result["failed"], 0)
        entries = list_life_entries(self.store, "wardrobe")
        self.assertEqual(len(entries), 5)
        self.assertEqual(
            {x["platform"] for x in entries}, {"taobao", "jd", "douyin_mall", "pdd", "manual"}
        )
        self.assertEqual(
            {x["entry_type"] for x in entries}, {"purchase", "experience", "advice"}
        )
        taobao = next(x for x in entries if x["platform"] == "taobao")
        self.assertEqual(taobao["price"], 129.0)
        self.assertEqual(taobao["attributes"]["材质"], "涤纶 35%")
        self.assertEqual(taobao["verdict"], "avoid")
        columns = {
            row[1] for row in self.store.con.execute("PRAGMA table_info(life_entries)").fetchall()
        }
        self.assertEqual(columns, {
            "id", "domain", "entry_type", "platform", "title", "price", "attributes_json",
            "verdict", "notes", "record_id", "created_at",
        })
        # 重复执行建表不会影响已有记录。
        ensure_life_tables(self.store)
        self.assertEqual(len(list_life_entries(self.store, "wardrobe")), 5)

    def test_lightweight_import_idempotent_dedupe(self):
        item = {
            "order_id": "same-order", "platform": "jd", "title": "机械键盘",
            "price": 399, "attributes": {"参数": "热插拔"}, "verdict": "love",
        }
        first = import_lightweight_records(self.store, "gear", [item, dict(item)])
        second = import_lightweight_records(self.store, "gear", [dict(item)])
        self.assertEqual(first["imported"], 1)
        self.assertEqual(first["duplicates"], 1)
        self.assertEqual(second["imported"], 0)
        self.assertEqual(second["duplicates"], 1)
        self.assertEqual(second["skipped"], 1)
        self.assertEqual(len(list_life_entries(self.store, "gear")), 1)

        bad = import_lightweight_records(self.store, "gear", [{"price": 10}])
        self.assertEqual(bad["failed"], 1)
        self.assertIn("标题", bad["errors"][0]["error"])

    def test_wardrobe_four_source_guide_and_candidate_guard(self):
        self.import_wardrobe_samples()
        self.add_record(
            "kb-wardrobe", "高密度穿搭面料挑选课",
            "重磅纯棉透气挺括。涤纶夏天闷热，不透气。下单还要看克重与肩宽。",
            tags=["穿搭", "面料"],
        )
        self.add_record("kb-low", "低质穿搭卡点", "涤纶内容不应作为高密依据", density=15)
        self.add_record("kb-other", "高密度编程课", "Python 数据结构", density=95)

        guide = build_domain_guide(self.store, "wardrobe", user_goal="夏季通勤不闷热")
        self.assertEqual(guide["title"], "个人专属穿搭指南")
        self.assertEqual(guide["source_counts"], {
            "purchases": 2, "experiences": 2, "advice": 1, "knowledge": 1,
        })
        self.assertEqual({x["source_type"] for x in guide["citations"]}, {
            "purchase", "experience", "advice", "knowledge",
        })
        black = {x["term"]: x for x in guide["black_list"]}
        red = {x["term"]: x for x in guide["red_list"]}
        self.assertIn("涤纶", black)
        self.assertGreaterEqual(black["涤纶"]["count"], 2)
        self.assertIn("重磅纯棉", red)
        self.assertTrue(any("克重" in rule for rule in guide["hard_rules"]))
        self.assertTrue(guide["next_actions"])
        self.assertIn("# 个人专属穿搭指南", guide["markdown"])
        self.assertIn("引用依据", guide["markdown"])

        # 持久化后可重读，不需要重新蒸馏。
        persisted = get_domain_guide(self.store, "wardrobe")
        self.assertEqual(persisted["title"], guide["title"])

        risky = evaluate_candidate(self.store, "wardrobe", {
            "title": "新款夏季通勤 T 恤", "price": 139,
            "attributes": {"材质": "棉 65%，涤纶 35%"}, "link": "https://example.test/item/1",
        })
        self.assertEqual(risky["verdict"], "avoid")
        self.assertLess(risky["score"], 60)
        self.assertTrue(any("涤纶" in x for x in risky["matched_risks"]), risky)
        self.assertTrue(any("夏天闷热" in x for x in risky["matched_risks"]), risky)
        self.assertTrue(any("历史记录" in x for x in risky["matched_risks"]), risky)
        self.assertIn("别急着下手", risky["advice"])

        good = evaluate_candidate(self.store, "wardrobe", {
            "title": "通勤基础款", "price": 169,
            "attributes": {"材质": "100%重磅纯棉", "克重": "420g", "肩宽": "48cm"},
        })
        self.assertEqual(good["verdict"], "recommend", good)
        self.assertGreaterEqual(good["score"], 80)
        self.assertTrue(any("重磅纯棉" in x for x in good["matched_strengths"]), good)
        self.assertFalse(good["matched_risks"])

    def test_meal_prep_four_source_guide(self):
        result = import_lightweight_records(self.store, "meal_prep", [
            {
                "platform": "manual", "entry_type": "purchase", "title": "一周鸡胸肉食材采购",
                "attributes": {"食材": ["鸡胸肉", "西兰花"]}, "verdict": "love",
                "notes": "高蛋白，备菜方便",
            },
            {
                "platform": "manual", "entry_type": "experience", "title": "鸡胸肉糙米便当复盘",
                "attributes": {"食材": "鸡胸肉、糙米", "热量": "480 kcal", "蛋白质": "42克", "耗时": "25分钟"},
                "verdict": "love", "notes": "好吃饱腹，第二天带饭也方便",
            },
            {
                "platform": "manual", "entry_type": "experience", "title": "油炸鸡块减脂餐踩雷",
                "attributes": {"食材": "油炸鸡块"}, "verdict": "avoid", "notes": "油腻，吃完不适",
            },
            {
                "platform": "manual", "entry_type": "advice", "title": "减脂备菜建议",
                "notes": "鸡胸肉高蛋白，清蒸比油炸更好",
            },
        ])
        self.assertEqual(result["imported"], 4)
        self.add_record(
            "kb-meal", "减脂餐一周备菜与采购清单",
            "鸡胸肉和豆腐高蛋白。油炸做法油腻，建议清蒸；提前核算热量和蛋白质。",
            tags=["减脂餐", "备菜"],
        )
        guide = build_domain_guide(self.store, "meal_prep", user_goal="工作日带饭")
        self.assertEqual(guide["title"], "个人专属减脂餐指南")
        self.assertEqual(guide["source_counts"], {
            "purchases": 1, "experiences": 2, "advice": 1, "knowledge": 1,
        })
        self.assertIn("鸡胸肉", {x["term"] for x in guide["red_list"]})
        self.assertIn("油炸", {x["term"] for x in guide["black_list"]})
        self.assertTrue(any("热量" in x for x in guide["hard_rules"]))
        self.assertTrue(any("采购清单" in x["title"] for x in guide["citations"] if x["source_type"] == "knowledge"))
        self.assertIn("个人专属减脂餐指南", guide["markdown"])

    def test_local_llm_polish_preserves_verified_lists(self):
        self.import_wardrobe_samples()
        local = build_domain_guide(self.store, "wardrobe")
        original_red = json.dumps(local["red_list"], ensure_ascii=False, sort_keys=True)
        original_black = json.dumps(local["black_list"], ensure_ascii=False, sort_keys=True)
        calls = []

        def fake_post(url, headers, payload):
            calls.append((url, headers, payload))
            return {"choices": [{"message": {"content": json.dumps({
                "overview": "围绕夏季通勤，把透气面料放在图案之前。",
                "hard_rules": ["先核对材质与克重，再看款式。"],
                "next_actions": ["下次实穿后补具体体感。"],
                "black_list": [],
            }, ensure_ascii=False)}}]}

        polished = build_domain_guide(
            self.store, "wardrobe", user_goal="夏季通勤",
            settings={"llm_api_key": "sk-test", "llm_base_url": "https://llm.test/v1", "llm_model": "mock"},
            http_post=fake_post,
        )
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0][0], "https://llm.test/v1/chat/completions")
        self.assertEqual(polished["generated_by"], "llm_polished")
        self.assertEqual(polished["polish_status"], "ok")
        self.assertEqual(polished["overview"], "围绕夏季通勤，把透气面料放在图案之前。")
        self.assertEqual(json.dumps(polished["red_list"], ensure_ascii=False, sort_keys=True), original_red)
        self.assertEqual(json.dumps(polished["black_list"], ensure_ascii=False, sort_keys=True), original_black)

    def test_zero_key_never_calls_llm_and_failures_fall_back(self):
        def must_not_call(*args):
            self.fail("零 Key 不应调用 LLM")

        guide = build_domain_guide(self.store, "fitness", settings={}, http_post=must_not_call)
        self.assertEqual(guide["generated_by"], "local")
        self.assertEqual(guide["polish_status"], "local")
        self.assertTrue(guide["next_actions"])

        def failed_post(*args):
            raise RuntimeError("offline")

        fallback = build_domain_guide(
            self.store, "fitness", settings={"llm_api_key": "sk-test"}, http_post=failed_post
        )
        self.assertEqual(fallback["generated_by"], "local")
        self.assertEqual(fallback["polish_status"], "fallback_local")
        self.assertTrue(get_domain_guide(self.store, "fitness"))

    def test_structured_hard_rule_and_cold_start_caution(self):
        ensure_life_tables(self.store)
        guide = build_domain_guide(self.store, "gear")
        guide["hard_rules"] = [{"field": "price", "operator": "<=", "value": 500, "label": "预算不超过 500 元"}]
        self.store.con.execute(
            "UPDATE life_guides SET guide_json=?, markdown=? WHERE domain=?",
            (json.dumps(guide, ensure_ascii=False), "test", "gear"),
        )
        self.store.con.commit()
        over = evaluate_candidate(self.store, "gear", {"title": "耳机", "price": 699, "参数": "降噪"})
        self.assertEqual(over["verdict"], "avoid")
        self.assertTrue(over["hard_rule_violations"])

        cold = evaluate_candidate(self.store, "fitness", {"title": "徒手深蹲计划"})
        self.assertEqual(cold["verdict"], "caution")
        self.assertTrue(cold["advice"])
        self.assertTrue(0 <= cold["score"] <= 100)


if __name__ == "__main__":
    unittest.main()
