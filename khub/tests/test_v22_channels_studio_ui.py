# -*- coding: utf-8 -*-
"""V2.2.1 三栏平台与同步工作室、侧边栏说人话清理、剪贴板/通用 API 连通测试与 BGM 读屏前端回归单测。"""
import re
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

INDEX_HTML_PATH = ROOT / "khub" / "static" / "index.html"
APP_JS_PATH = ROOT / "khub" / "static" / "app.js"
STYLES_CSS_PATH = ROOT / "khub" / "static" / "styles.css"
V21_CSS_PATH = ROOT / "khub" / "static" / "v21_views.css"


class V221ChannelsStudioUiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.index_html = INDEX_HTML_PATH.read_text(encoding="utf-8")
        cls.app_js = APP_JS_PATH.read_text(encoding="utf-8")
        cls.styles_css = STYLES_CSS_PATH.read_text(encoding="utf-8")
        cls.v21_css = V21_CSS_PATH.read_text(encoding="utf-8")

    def test_01_app_js_syntax_zero_errors(self):
        node_bin = shutil.which("node")
        if not node_bin:
            self.skipTest("node not installed")
        proc = subprocess.run(
            [node_bin, "--check", str(APP_JS_PATH)],
            capture_output=True,
            text=True,
            timeout=20,
        )
        self.assertEqual(proc.returncode, 0, f"node --check failed:\n{proc.stderr}")

    def test_02_sidebar_removed_triage_and_plain_chinese_menus(self):
        nav_match = re.search(r'<nav\s+class="nav"[\s\S]*?</nav>', self.index_html)
        self.assertIsNotNone(nav_match, "sidebar <nav> must exist")
        nav_html = nav_match.group(0)

        # 彻底移除左侧导航的“搬运分拣台”（triage）入口与让人困惑的“专题 · GTD · 渠道”
        self.assertNotIn('data-view="triage"', nav_html)
        self.assertNotIn("搬运分拣台", nav_html)
        self.assertNotIn('data-view="tools"', nav_html)
        self.assertNotIn("专题 · GTD · 渠道", nav_html)
        self.assertNotIn("GTD", nav_html)

        # 拆成两个直白的一级菜单：平台与同步（channels）与待办清单（gtd）
        self.assertIn('data-view="channels"', nav_html)
        self.assertIn("平台与同步", nav_html)
        self.assertIn('data-view="gtd"', nav_html)
        self.assertIn("待办清单", nav_html)

        # 对应视图容器存在
        self.assertIn('id="view-channels"', self.index_html)
        self.assertIn('id="channels-studio-root"', self.index_html)
        self.assertIn('id="view-gtd"', self.index_html)
        self.assertIn('id="gtd-hub-root"', self.index_html)

    def test_03_triage_route_compat_redirects_to_overview(self):
        self.assertIn("function normalizeRoute(", self.app_js)
        self.assertRegex(
            self.app_js,
            r'if\s*\(v\s*===\s*"triage"\)\s*return\s*\{\s*view:\s*"overview"',
        )
        node_bin = shutil.which("node")
        if node_bin:
            m_views = re.search(r"(const\s+VIEWS\s*=\s*\{[\s\S]*?\n\};)", self.app_js)
            m_norm = re.search(r"(function\s+normalizeRoute\s*\([\s\S]*?\n\})", self.app_js)
            self.assertIsNotNone(m_views)
            self.assertIsNotNone(m_norm)
            script = (
                m_views.group(1) + "\n" + m_norm.group(1) + "\n"
                "const r1 = normalizeRoute('triage', '');\n"
                "const r2 = normalizeRoute('tools', 'channels');\n"
                "const r3 = normalizeRoute('tools', 'topics');\n"
                "if (r1.view !== 'overview' || !r1.redirected) throw new Error('triage redirect failed');\n"
                "if (r2.view !== 'channels' || !r2.redirected) throw new Error('tools/channels redirect failed');\n"
                "if (r3.view !== 'gtd' || r3.sub !== 'topics') throw new Error('tools/topics redirect failed');\n"
                "console.log('OK');\n"
            )
            proc = subprocess.run([node_bin, "-e", script], capture_output=True, text=True, timeout=15)
            self.assertEqual(proc.returncode, 0, f"normalizeRoute runtime failed:\n{proc.stderr}")

    def test_04_three_column_liquid_glass_channels_studio(self):
        # 6 平台 + 子通道胶囊 + 私信头像/首字占位/三态策略/刷新联系人 + 预览卡片网格 + 右栏策略与主按钮
        self.assertIn("STUDIO_PLATFORMS", self.app_js)
        for plat in ("douyin", "bilibili", "xiaohongshu", "zhihu", "x", "facebook"):
            self.assertIn(f'key: "{plat}"', self.app_js)
        for sub_label in ("收藏夹", "红心喜欢", "私信", "稍后再看", "收藏与笔记"):
            self.assertIn(sub_label, self.app_js)

        # 左栏官方彩色 SVG（ZhishuIcons）与语义状态灯
        self.assertIn("ZhishuIcons", self.app_js)
        self.assertIn("platformLogoNode", self.app_js)
        self.assertIn("ch-status-dot", self.app_js)

        # 中栏私信联系人与封面卡片预览
        self.assertIn("buildDmAvatarNode", self.app_js)
        self.assertIn("ch-dm-avatar-fallback", self.app_js)
        self.assertIn("刷新联系人", self.app_js)
        self.assertIn("/api/channels/preview?platform=", self.app_js)
        self.assertIn('referrerPolicy: "no-referrer"', self.app_js)
        self.assertIn("ch-preview-grid", self.app_js)

        # 右栏策略面板与主操作按钮
        for policy_label in (
            "全部历史",
            "近7天",
            "近30天",
            "单批拉取数量",
            "拉取高赞热评与子评论",
            "AI 视觉摘要",
            "立即同步",
            "扫码连接 / 续期",
        ):
            self.assertIn(policy_label, self.app_js, f"missing right-column policy control: {policy_label}")

        # 三栏布局与 Apple Liquid Glass 磨砂玻璃样式
        self.assertIn("grid-template-columns: 210px minmax(0, 1fr) 280px", self.styles_css)
        self.assertIn(".ch-glass", self.styles_css)
        self.assertIn("backdrop-filter: blur(22px) saturate(165%)", self.styles_css)
        self.assertIn(".ch-studio .ch-glass", self.v21_css)

    def test_05_settings_clipboard_capture_and_generic_openai_test_connection(self):
        # 采集与剪贴板（默认关闭）
        self.assertIn("采集与剪贴板（默认关闭）", self.app_js)
        for label in (
            "Windows 系统剪贴板",
            "TieZ 本机剪贴板",
            "搜狗跨设备云剪贴板",
            "由 AI 自动过滤并直入知识库",
        ):
            self.assertIn(label, self.app_js)
        self.assertIn("/api/clipboard/settings", self.app_js)
        self.assertIn("/api/clipboard/auto_ingest", self.app_js)
        # 默认全部关闭
        self.assertRegex(
            self.app_js,
            r"clipboardCapture:\s*\{[\s\S]*?windows_clipboard:\s*false[\s\S]*?tiez_clipboard:\s*false[\s\S]*?sogou_cloud:\s*false[\s\S]*?ai_auto_ingest:\s*false",
        )

        # 通用自定义 OpenAI 兼容 API（Base URL / API Key / 模型名）+ 通用「测试连通」按钮
        self.assertIn("自定义 OpenAI 兼容 API（Base URL / API Key / 模型名）", self.app_js)
        self.assertIn("settings-llm-base-url", self.app_js)
        self.assertIn("settings-llm-model", self.app_js)
        self.assertIn("settings-llm-api-key", self.app_js)
        self.assertIn("测试连通", self.app_js)
        self.assertIn("/api/ai/test_connection", self.app_js)

        # 干净的通用产品契约：前端界面与静态资源绝不写死或暴露特定私有代理品牌字样
        for fname, content in (
            ("index.html", self.index_html),
            ("app.js", self.app_js),
            ("styles.css", self.styles_css),
            ("v21_views.css", self.v21_css),
        ):
            low = content.lower()
            self.assertNotIn("workbuddy", low, f"{fname} must not contain vendor-specific word 'workbuddy'")
            self.assertNotIn("hy4", low, f"{fname} must not contain vendor-specific word 'hy4'")

    def test_06_workbench_bgm_lyrics_banner(self):
        self.assertIn("transcript_is_bgm_lyrics", self.app_js)
        self.assertIn("检测到纯背景音乐歌词，已自动切换画面读屏", self.app_js)
        self.assertIn("visual_screen_text", self.app_js)
        self.assertIn("wb-bgm-banner", self.app_js)
        self.assertIn("wb-bgm-raw-lyrics", self.app_js)
        self.assertIn("♪", self.app_js)
        self.assertIn(".wb-bgm-banner", self.styles_css)


if __name__ == "__main__":
    unittest.main()
