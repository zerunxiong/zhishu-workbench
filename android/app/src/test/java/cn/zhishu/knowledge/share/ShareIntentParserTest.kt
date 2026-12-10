package cn.zhishu.knowledge.share

import org.junit.Assert.assertEquals
import org.junit.Test

class ShareIntentParserTest {

    @Test
    fun `extractFirstUrl strips trailing Chinese and ASCII punctuation`() {
        val raw = "强烈推荐这篇文章【https://example.com/articles/kotlin-2.1?ref=share】，非常干货！"
        assertEquals(
            "https://example.com/articles/kotlin-2.1?ref=share",
            ShareIntentParser.extractFirstUrl(raw),
        )
    }

    @Test
    fun `extractFirstUrl preserves balanced parentheses in Wikipedia links`() {
        val raw = "参考资料 (https://en.wikipedia.org/wiki/Kotlin_(programming_language))."
        assertEquals(
            "https://en.wikipedia.org/wiki/Kotlin_(programming_language)",
            ShareIntentParser.extractFirstUrl(raw),
        )
    }

    @Test
    fun `extractFirstUrl returns empty string when no URL exists`() {
        assertEquals("", ShareIntentParser.extractFirstUrl("纯文本随手记：明天下午三点开会"))
    }

    @Test
    fun `parseTextPayload detects xiaohongshu share link and preserves original text`() {
        val raw = "62 小红书笔记分享 http://xhslink.com/a/abc123 复制本条信息打开小红书"
        val parsed = ShareIntentParser.parseTextPayload(raw)

        assertEquals(raw, parsed.text)
        assertEquals("http://xhslink.com/a/abc123", parsed.url)
        assertEquals("xiaohongshu", parsed.sourceApp)
    }

    @Test
    fun `parseTextPayload detects douyin wechat x youtube and defaults to android`() {
        assertEquals(
            "douyin",
            ShareIntentParser.parseTextPayload("8.92 复制打开抖音 https://v.douyin.com/iRNBho6u/").sourceApp,
        )
        assertEquals(
            "wechat",
            ShareIntentParser.parseTextPayload("深度好文 https://mp.weixin.qq.com/s/test123").sourceApp,
        )
        assertEquals(
            "x",
            ShareIntentParser.parseTextPayload("Thread https://x.com/androiddev/status/12345").sourceApp,
        )
        assertEquals(
            "youtube",
            ShareIntentParser.parseTextPayload("Talk https://youtu.be/dQw4w9WgXcQ").sourceApp,
        )
        assertEquals(
            "android",
            ShareIntentParser.parseTextPayload("普通笔记 https://example.org/docs").sourceApp,
        )
    }

    @Test
    fun `referrer package takes precedence over generic text`() {
        val parsed = ShareIntentParser.parseTextPayload(
            rawText = "群里发了一段纯文字通知",
            referrerPackage = "com.tencent.mm",
        )
        assertEquals("wechat", parsed.sourceApp)
    }

    @Test
    fun `parseTextPayload combines subject when not already present in text`() {
        val parsed = ShareIntentParser.parseTextPayload(
            rawText = "https://example.com/post",
            subject = "Bento 架构笔记",
        )
        assertEquals("Bento 架构笔记\nhttps://example.com/post", parsed.text)
        assertEquals("https://example.com/post", parsed.url)
    }
}
