import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = str(Path(__file__).resolve().parents[2])
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from khub.settings_schema import (
    DEFAULT_CUSTOM_SETTINGS,
    export_settings_bundle,
    get_settings_schema_meta,
    import_settings_bundle,
    merge_with_legacy_settings,
    validate_settings_patch,
)
from khub.store import Store
from khub.taxonomy import (
    DEFAULT_TAXONOMY,
    ENTERTAINMENT_CATEGORY,
    ISOLATED_VOCAB_CATEGORY,
    backfill_empty_categories,
    classify_record_taxonomy,
    delete_category,
    format_source_breadcrumb,
    list_categories,
    reorder_categories,
    update_record_category,
    upsert_category,
)


class TaxonomySettingsTests(unittest.TestCase):
    def test_classification_and_crud(self):
        s = {"taxonomy": {"categories": DEFAULT_TAXONOMY}}
        self.assertEqual(classify_record_taxonomy("Python API", rules=s)["category_id"], "ai")
        self.assertTrue(classify_record_taxonomy("搞笑生日碎片")["is_entertainment"])
        self.assertEqual(classify_record_taxonomy("word", source="codex-vocab")["category"], ISOLATED_VOCAB_CATEGORY)

        upsert_category({"id": "custom", "name": "自定义", "keywords": ["foo"], "pinned": True, "subcategories": []}, s)
        self.assertEqual(classify_record_taxonomy("foo", rules=s)["category_id"], "custom")
        # Pinned category survives douyin_like entertainment filtering
        like_res = classify_record_taxonomy("foo", source="douyin_like", rules=s)
        self.assertFalse(like_res["is_entertainment"])
        self.assertEqual(like_res["category_id"], "custom")

        # Non-hardcore douyin_like gets entertainment preview
        like_ent = classify_record_taxonomy("今日晚霞真好看", source="douyin_like", rules=s)
        self.assertTrue(like_ent["is_entertainment"])
        self.assertEqual(like_ent["category"], ENTERTAINMENT_CATEGORY)

        reorder_categories([c["id"] for c in list_categories(s)][::-1], s)
        delete_category("custom", s)

    def test_backfill_and_vocab_isolation(self):
        with TemporaryDirectory() as d:
            st = Store(Path(d) / "x.db", auto_migrate_legacy=False)
            try:
                st.con.execute(
                    "INSERT INTO records(record_id,platform,title,summary,transcript,source,category) VALUES(?,?,?,?,?,?,?)",
                    ("1", "x", "Python API", "", "", "", ""),
                )
                st.con.execute(
                    "INSERT INTO records(record_id,platform,title,source,category) VALUES(?,?,?,?,?)",
                    ("v", "x", "word", "codex-vocab", ""),
                )
                st.con.commit()
                out = backfill_empty_categories(st)
                self.assertEqual(out["updated"], 1)
                self.assertEqual(st.get("1").category, "AI 与工程")
                self.assertEqual(st.get("v").category, "")

                self.assertTrue(update_record_category(st, "1", "科研与论文", "学术写作"))
                self.assertEqual(st.get("1").category, "科研与论文")
                self.assertFalse(update_record_category(st, "v", "AI 与工程"))
                self.assertEqual(st.get("v").category, "")
            finally:
                st.con.close()

    def test_breadcrumbs(self):
        self.assertEqual(format_source_breadcrumb("douyin", "douyin_dm:师兄")["breadcrumb"], "抖音 › 私信 › 师兄")
        self.assertEqual(format_source_breadcrumb("notice", "notice")["breadcrumb"], "通知")
        self.assertEqual(format_source_breadcrumb("xianyu", "xianyu")["breadcrumb"], "闲鱼")
        self.assertEqual(format_source_breadcrumb("bilibili", "bilibili_fav:研究")["breadcrumb"], "哔哩哔哩 › 收藏夹 › 研究")

    def test_settings_schema_validation_and_secret_safety(self):
        old = {
            "llm_api_key": "sk-secret-key",
            "bilibili_cookie": "SESSDATA=abc",
            "channels": {"douyin_dm": True},
            "cloud_mobile": {"worker_url": "https://relay.example.com", "bearer_token": "tok-123"},
        }
        merged = merge_with_legacy_settings(old)
        self.assertEqual(merged["llm_api_key"], "sk-secret-key")
        self.assertEqual(len(get_settings_schema_meta()), 6)

        clean, errors = validate_settings_patch({"media_frames": {"max_frames": 99}})
        self.assertEqual(clean["media_frames"]["max_frames"], 8)
        self.assertTrue(errors)

        bad_thresh, thresh_errs = validate_settings_patch({"ai_routing": {"low_max": 80, "high_min": 50}})
        self.assertTrue(any("low_max" in e for e in thresh_errs))
        self.assertNotIn("low_max", bad_thresh.get("ai_routing", {}))

        preset_clean, preset_errs = validate_settings_patch({"ui_preferences": {"theme_preset": "scheme_d"}})
        self.assertFalse(preset_errs)
        self.assertEqual(preset_clean["ui_preferences"]["theme_preset"], "scheme_d")

        bundle = export_settings_bundle(merged)
        self.assertNotIn("sk-secret-key", str(bundle))
        self.assertNotIn("tok-123", str(bundle))
        reimported = import_settings_bundle(bundle, merged)
        self.assertEqual(reimported["llm_api_key"], "sk-secret-key")
        self.assertEqual(reimported["cloud_mobile"]["bearer_token"], "tok-123")


if __name__ == "__main__":
    unittest.main()
