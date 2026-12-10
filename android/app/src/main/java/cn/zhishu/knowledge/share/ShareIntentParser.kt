package cn.zhishu.knowledge.share

import android.content.Intent
import android.net.Uri
import android.os.Build
import java.net.URI

object ShareIntentParser {
    private val URL_REGEX = Regex("https?://[^\\s<>\"'\\u4E00-\\u9FFF\\u3000-\\u303F\\uFF00-\\uFFEF]+", RegexOption.IGNORE_CASE)
    private val TRAILING_PUNCTUATION = setOf('.', ',', ';', '!', '?', ')', ']', '}', '>', '\'', '"', '。', '，', '！', '？', '）', '】', '》', '」')

    fun parse(
        intent: Intent?,
        referrerPackage: String? = null,
    ): ShareDraft? {
        if (intent == null) return null
        val action = intent.action ?: return null
        if (action != Intent.ACTION_SEND && action != Intent.ACTION_SEND_MULTIPLE) {
            return null
        }

        val mimeType = intent.type?.trim()?.lowercase().orEmpty()
        val rawText = intent.getStringExtra(Intent.EXTRA_TEXT)
        val subject = intent.getStringExtra(Intent.EXTRA_SUBJECT)
        val parsedText = parseTextPayload(rawText, subject, referrerPackage)

        val uris = linkedSetOf<Uri>()
        if (action == Intent.ACTION_SEND) {
            val streamUri = getParcelableExtraCompat(intent, Intent.EXTRA_STREAM)
            if (streamUri != null && (mimeType.isEmpty() || mimeType.startsWith("image/") || mimeType == "*/*")) {
                uris.add(streamUri)
            }
        } else if (action == Intent.ACTION_SEND_MULTIPLE) {
            val streamUris = getParcelableArrayListExtraCompat(intent, Intent.EXTRA_STREAM)
            if (streamUris != null && (mimeType.isEmpty() || mimeType.startsWith("image/") || mimeType == "*/*")) {
                uris.addAll(streamUris)
            }
        }

        // Supplement from ClipData when extras omit image streams, deduplicated by URI string.
        val clipData = intent.clipData
        if (clipData != null && (mimeType.startsWith("image/") || mimeType == "*/*")) {
            for (i in 0 until clipData.itemCount) {
                val clipUri = clipData.getItemAt(i)?.uri
                if (clipUri != null) {
                    uris.add(clipUri)
                }
            }
        }

        val dedupedUris = uris.distinctBy { it.toString() }
        val draft = ShareDraft(
            text = parsedText.text,
            url = parsedText.url,
            sourceApp = parsedText.sourceApp,
            imageUris = dedupedUris,
        )
        return draft.takeUnless { it.isEmpty }
    }

    fun parseTextPayload(
        rawText: String?,
        subject: String? = null,
        referrerPackage: String? = null,
    ): ParsedTextShare {
        val trimmedText = rawText?.trim().orEmpty()
        val trimmedSubject = subject?.trim().orEmpty()
        val combinedText = when {
            trimmedText.isNotEmpty() && trimmedSubject.isNotEmpty() && !trimmedText.contains(trimmedSubject) ->
                "$trimmedSubject\n$trimmedText"
            trimmedText.isNotEmpty() -> trimmedText
            else -> trimmedSubject
        }
        val firstUrl = extractFirstUrl(combinedText)
        val sourceApp = inferSourceApp(
            text = combinedText,
            url = firstUrl,
            referrerPackage = referrerPackage,
        )
        return ParsedTextShare(
            text = combinedText,
            url = firstUrl,
            sourceApp = sourceApp,
        )
    }

    fun extractFirstUrl(text: String): String {
        val match = URL_REGEX.find(text) ?: return ""
        var candidate = match.value
        while (candidate.isNotEmpty() && candidate.last() in TRAILING_PUNCTUATION) {
            // Keep balanced closing parenthesis when an opening parenthesis exists inside the URL.
            if (candidate.last() == ')' && candidate.count { it == '(' } >= candidate.count { it == ')' }) {
                break
            }
            candidate = candidate.dropLast(1)
        }
        return candidate
    }

    fun inferSourceApp(
        text: String,
        url: String,
        referrerPackage: String? = null,
    ): String {
        val pkg = referrerPackage?.trim()?.lowercase().orEmpty()
        when {
            pkg == "com.tencent.mm" -> return "wechat"
            pkg == "com.xingin.xhs" -> return "xiaohongshu"
            pkg == "com.ss.android.ugc.aweme" || pkg == "com.ss.android.ugc.aweme.lite" -> return "douyin"
            pkg == "com.twitter.android" -> return "x"
            pkg == "com.google.android.youtube" -> return "youtube"
        }

        val host = extractLowerHost(url)
        when {
            host == "mp.weixin.qq.com" || host.endsWith(".weixin.qq.com") || host == "weixin.qq.com" ->
                return "wechat"
            host == "xiaohongshu.com" || host.endsWith(".xiaohongshu.com") || host == "xhslink.com" || host.endsWith(".xhslink.com") ->
                return "xiaohongshu"
            host == "douyin.com" || host.endsWith(".douyin.com") || host.endsWith(".iesdouyin.com") ->
                return "douyin"
            host == "x.com" || host.endsWith(".x.com") || host == "twitter.com" || host.endsWith(".twitter.com") || host == "t.co" ->
                return "x"
            host == "youtube.com" || host.endsWith(".youtube.com") || host == "youtu.be" ->
                return "youtube"
        }

        val lowerText = text.lowercase()
        return when {
            "小红书" in text || "xhslink" in lowerText -> "xiaohongshu"
            "抖音" in text || "复制此链接，打开dou音" in lowerText -> "douyin"
            "微信公众号" in text || "mp.weixin.qq.com" in lowerText -> "wechat"
            "youtu.be" in lowerText || "youtube.com" in lowerText -> "youtube"
            "twitter.com" in lowerText || "https://x.com/" in lowerText -> "x"
            else -> "android"
        }
    }

    private fun extractLowerHost(url: String): String {
        if (url.isBlank()) return ""
        return runCatching { URI(url).host?.lowercase().orEmpty() }.getOrDefault("")
    }

    @Suppress("DEPRECATION")
    private fun getParcelableExtraCompat(intent: Intent, key: String): Uri? =
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            intent.getParcelableExtra(key, Uri::class.java)
        } else {
            intent.getParcelableExtra(key)
        }

    @Suppress("DEPRECATION")
    private fun getParcelableArrayListExtraCompat(intent: Intent, key: String): ArrayList<Uri>? =
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            intent.getParcelableArrayListExtra(key, Uri::class.java)
        } else {
            intent.getParcelableArrayListExtra(key)
        }
}
