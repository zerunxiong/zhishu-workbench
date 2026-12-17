# -*- coding: utf-8 -*-
"""V2.1.5 Polish 3（主交互总装层）前端静态契约与回归单测。"""
import re
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

APP_JS_PATH = ROOT / "khub" / "static" / "app.js"


class V215PolishUiContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app_js = APP_JS_PATH.read_text(encoding="utf-8")

    def test_01_app_js_syntax_clean(self):
        self.assertGreater(len(self.app_js), 10000)
        node_bin = shutil.which("node")
        if node_bin:
            proc = subprocess.run(
                [node_bin, "--check", str(APP_JS_PATH)],
                capture_output=True,
                text=True,
                timeout=20,
            )
            self.assertEqual(proc.returncode, 0, f"node --check failed:\n{proc.stderr}")

    def test_02_legacy_controls_and_jargon_removed(self):
        forbidden = (
            "强制联网查证",
            "恢复 5:5",
            "wb-reset-split",
            "开始一场高密度思辨",
            "要求举反例",
            "多轮思辨对话",
            "kf-strip",
        )
        for token in forbidden:
            self.assertNotIn(token, self.app_js, f"legacy token {token!r} must be removed from app.js")

    def test_03_global_external_link_interceptor(self):
        self.assertIn("initExternalLinkInterceptor", self.app_js)
        self.assertIn("/api/open_external", self.app_js)
        self.assertIn('a[href^="http://"], a[href^="https://"]', self.app_js)
        self.assertIn("window.open", self.app_js)
        self.assertRegex(
            self.app_js,
            r"function\s+bootstrap\s*\(\)\s*\{[\s\S]*?initExternalLinkInterceptor\(\);",
        )

    def test_04_dynamic_island_toast_key_redirect_and_ban_undo(self):
        # 灵动岛语义类与操作按钮
        self.assertIn("toast toast-${type} is-${type}", self.app_js)
        self.assertIn("opts.action.onClick", self.app_js)
        # 余额不足 / 401 / 402 / Arrearage 自动直达「去换 Key」并聚焦输入框
        self.assertIn("isLlmKeyOrQuotaError", self.app_js)
        self.assertIn("去换 Key", self.app_js)
        self.assertIn("settings-llm-api-key", self.app_js)
        self.assertIn("arrearage", self.app_js.lower())
        self.assertIn("402", self.app_js)
        self.assertIn("jumpToLlmKeySettings", self.app_js)
        # 极简屏蔽图标 + 5 秒撤销调用 /api/records/unblock
        self.assertIn("icon-ban-btn", self.app_js)
        self.assertIn('icon("ban"', self.app_js)
        self.assertIn('offerUndo("已剔除且不再收录"', self.app_js)
        self.assertIn("/api/records/unblock", self.app_js)

    def test_05_global_platform_states_and_read_unread_classes(self):
        for plat in ("douyin", "bilibili", "xiaohongshu", "zhihu", "x", "facebook"):
            self.assertIn(f'key: "{plat}"', self.app_js)
        for state_cls in ("is-connected", "is-expired", "is-disconnected", "is-syncing", "btn-connected"):
            self.assertIn(state_cls, self.app_js)
        self.assertIn("✓ 已连接", self.app_js)
        self.assertIn("重新扫码", self.app_js)
        self.assertIn('isRead ? "is-read" : "is-unread"', self.app_js)

    def test_06_workbench_five_polishes(self):
        # 1) 左侧主标题旁「切换记录」锚点
        self.assertIn("syncWorkbenchBackAnchor", self.app_js)
        self.assertIn("wb-back-btn", self.app_js)
        self.assertIn("切换记录", self.app_js)
        # 2) 48%-52% 自动磁吸 50% + .wb-split-handle + .is-snapped + 双击回 50%
        self.assertIn("wb-split-handle", self.app_js)
        self.assertIn("is-snapped", self.app_js)
        self.assertRegex(self.app_js, r"next\s*>=\s*48\s*&&\s*next\s*<=\s*52")
        self.assertIn('splitter.addEventListener("dblclick", () => applyRatio(50', self.app_js)
        # 3) 工作台头部右侧极简屏蔽与移出工作台图标
        self.assertIn("wb-remove-btn", self.app_js)
        self.assertIn("移出工作台", self.app_js)
        # 4) 关键帧网格灯箱 + 一句话导读 + 折叠原平台完整文案
        self.assertIn("kf-grid", self.app_js)
        self.assertIn("kf-lightbox", self.app_js)
        self.assertIn('e.key === "ArrowLeft"', self.app_js)
        self.assertIn('e.key === "ArrowRight"', self.app_js)
        self.assertIn('e.key === "Escape"', self.app_js)
        self.assertIn("tldr_one_liner", self.app_js)
        self.assertIn("一句话导读", self.app_js)
        self.assertIn("查看原平台完整文案", self.app_js)
        # 5) 知枢秘书 + 3-4 个体裁动态建议胶囊 + 自动联网核实轻标
        self.assertIn("知枢秘书", self.app_js)
        self.assertIn("secretary_suggestions", self.app_js)
        self.assertIn("getSecretarySuggestions", self.app_js)
        for pill in ("人性道理", "画面与 BGM", "适不适合我", "10 分钟清单"):
            self.assertIn(pill, self.app_js)
        self.assertIn("used_web", self.app_js)
        self.assertIn("已自动联网核实", self.app_js)

    def test_07_dm_picker_settings_folding_and_title_cleaning(self):
        # 抖音私信会话可视化勾选器
        self.assertIn("/api/channels/dm_conversations", self.app_js)
        self.assertIn("/api/channels/dm_rules", self.app_js)
        self.assertIn("选择私信联系人", self.app_js)
        for label in ("长期自动拉取", "仅手动", "永久忽略"):
            self.assertIn(label, self.app_js)
        # 设置中心低频折叠面板
        self.assertIn("SETTINGS_ADVANCED_KEYS", self.app_js)
        self.assertIn('h("details", { class: "set-advanced"', self.app_js)
        # cleanDisplayTitle 优先 short_title + cleanEditorialTitle + 剥离 #话题/@提及
        self.assertIn("short_title", self.app_js)
        self.assertIn("cleanEditorialTitle", self.app_js)
        self.assertTrue(
            re.search(r"function\s+cleanDisplayTitle\s*\(", self.app_js) is not None
        )

    def test_08_clean_display_title_runtime_behavior(self):
        node_bin = shutil.which("node")
        if not node_bin:
            self.skipTest("node not installed")
        m = re.search(
            r"(function\s+cleanDisplayTitle\s*\([\s\S]*?\n\})",
            self.app_js,
        )
        self.assertIsNotNone(m, "cleanDisplayTitle definition not found")
        script = (
            "const isObj = (v) => v !== null && typeof v === 'object' && !Array.isArray(v);\n"
            "const window = {};\n"
            + m.group(1)
            + "\n"
            "const r1 = cleanDisplayTitle({ short_title: '极简 RAG 落地指南', title: '超长抖音标题 #AI #干货 @老王 哈哈哈' });\n"
            "const r2 = cleanDisplayTitle('手把手教你搭本地知识库 #知识管理 #效率 @知枢助手 真的超实用');\n"
            "if (r1 !== '极简 RAG 落地指南') throw new Error('short_title failed: ' + r1);\n"
            "if (r2.includes('#') || r2.includes('@')) throw new Error('tag strip failed: ' + r2);\n"
            "console.log('OK:' + r1 + '|' + r2);\n"
        )
        proc = subprocess.run(
            [node_bin, "-e", script],
            capture_output=True,
            text=True,
            timeout=15,
        )
        self.assertEqual(proc.returncode, 0, f"runtime check failed:\n{proc.stderr}\n{proc.stdout}")


if __name__ == "__main__":
    unittest.main()
