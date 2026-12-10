package cn.zhishu.knowledge.ui.components

import android.content.Context
import android.content.Intent
import android.net.Uri
import java.time.Instant
import java.time.LocalDate
import java.time.LocalDateTime
import java.time.OffsetDateTime
import java.time.ZoneId
import java.time.ZonedDateTime
import java.time.format.DateTimeFormatter
import java.time.temporal.ChronoUnit

/**
 * URL, timestamp, and provenance formatting helpers shared across UI screens.
 */
object SafeUrlHelper {
    private val URL_EXTRACT_REGEX = Regex("""https?://[^\s<>"'\]\)）】，。；;]+""", RegexOption.IGNORE_CASE)
    private val TIME_ONLY_FMT = DateTimeFormatter.ofPattern("HH:mm")
    private val MONTH_DAY_TIME_FMT = DateTimeFormatter.ofPattern("MM-dd HH:mm")
    private val FULL_DATE_TIME_FMT = DateTimeFormatter.ofPattern("yyyy-MM-dd HH:mm")

    /**
     * Validates an external web link strictly allowing only http:// or https:// with a non-blank host.
     */
    fun sanitizeExternalWebUrl(raw: String?): Uri? {
        val trimmed = raw?.trim().orEmpty()
        if (trimmed.isEmpty()) return null
        val uri = runCatching { Uri.parse(trimmed) }.getOrNull() ?: return null
        val scheme = uri.scheme?.lowercase() ?: return null
        if (scheme != "http" && scheme != "https") return null
        if (uri.host.isNullOrBlank()) return null
        return uri
    }

    /**
     * Opens an external http/https URL safely in the user's browser.
     * Returns true if launched, false if the URL is rejected or no handler exists.
     */
    fun openExternalUrl(context: Context, rawUrl: String?): Boolean {
        val uri = sanitizeExternalWebUrl(rawUrl) ?: return false
        val intent = Intent(Intent.ACTION_VIEW, uri).apply {
            addCategory(Intent.CATEGORY_BROWSABLE)
            addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        }
        return runCatching {
            context.startActivity(intent)
            true
        }.getOrDefault(false)
    }

    /**
     * Resolves a FeedCard's thumbUrl to an HTTPS URL pointing to the configured Relay origin
     * (or passes through a valid same-origin /asset HTTPS URL) to prevent leaking Bearer tokens.
     */
    fun resolveSafeThumbUrl(thumbUrl: String?, relayBaseUrl: String): String? {
        val raw = thumbUrl?.trim().orEmpty()
        if (raw.isEmpty()) return null
        val normalizedBase = relayBaseUrl.trim().trimEnd('/')
        if (raw.startsWith("/api/asset/")) {
            val baseUri = runCatching { Uri.parse(normalizedBase) }.getOrNull() ?: return null
            if (baseUri.scheme?.lowercase() != "https" || baseUri.host.isNullOrBlank()) return null
            return "$normalizedBase$raw"
        }
        val parsed = runCatching { Uri.parse(raw) }.getOrNull() ?: return null
        if (parsed.scheme?.lowercase() != "https" || parsed.host.isNullOrBlank()) return null
        if (normalizedBase.isNotEmpty()) {
            val baseUri = runCatching { Uri.parse(normalizedBase) }.getOrNull()
            if (baseUri != null && !baseUri.host.isNullOrBlank()) {
                val sameHost = parsed.host.equals(baseUri.host, ignoreCase = true)
                val samePort = parsed.port == baseUri.port
                if (!sameHost || !samePort) return null
            }
        }
        return raw
    }

    /**
     * Extracts the first http(s) URL from arbitrary pasted/shared text.
     */
    fun extractFirstHttpUrl(text: String?): String? {
        if (text.isNullOrBlank()) return null
        val match = URL_EXTRACT_REGEX.find(text)?.value ?: return null
        return if (sanitizeExternalWebUrl(match) != null) match else null
    }

    /**
     * Validates a Relay Base URL: must be https://, non-empty host, no userinfo/query/fragment.
     */
    fun validateRelayBaseUrl(raw: String): String? {
        val trimmed = raw.trim()
        if (trimmed.isEmpty()) return "请输入 Relay 地址（以 https:// 开头）"
        val uri = runCatching { Uri.parse(trimmed) }.getOrNull()
            ?: return "地址格式无效，请检查拼写"
        if (!uri.scheme.equals("https", ignoreCase = true)) {
            return "出于安全要求，Relay 必须使用 https:// 协议"
        }
        if (uri.host.isNullOrBlank()) {
            return "缺少有效域名或主机地址"
        }
        if (!uri.userInfo.isNullOrEmpty()) {
            return "Relay 地址不允许包含账号密码信息"
        }
        if (!uri.query.isNullOrEmpty() || !uri.fragment.isNullOrEmpty()) {
            return "只需填写基础地址（不含 ? 查询参数或 # 锚点）"
        }
        return null
    }

    /**
     * Parses an ISO-8601 timestamp (offset, instant, or floating local datetime) into ZonedDateTime
     * in the device's current zone while respecting explicit offsets when provided.
     */
    fun parseFlexibleDateTime(raw: String?): ZonedDateTime? {
        val text = raw?.trim().orEmpty()
        if (text.isEmpty()) return null
        val zone = ZoneId.systemDefault()
        runCatching { return OffsetDateTime.parse(text).atZoneSameInstant(zone) }
        runCatching { return Instant.parse(text).atZone(zone) }
        val normalized = text.replace(' ', 'T')
        runCatching { return LocalDateTime.parse(normalized).atZone(zone) }
        runCatching { return LocalDate.parse(text).atStartOfDay(zone) }
        return null
    }

    fun formatRelativeOrShort(raw: String?): String {
        val zdt = parseFlexibleDateTime(raw) ?: return raw?.trim().orEmpty()
        val now = ZonedDateTime.now(ZoneId.systemDefault())
        val minutes = ChronoUnit.MINUTES.between(zdt, now)
        return when {
            minutes in 0..1 -> "刚刚"
            minutes in 2..59 -> "${minutes} 分钟前"
            zdt.toLocalDate() == now.toLocalDate() -> "今天 ${zdt.format(TIME_ONLY_FMT)}"
            zdt.toLocalDate() == now.toLocalDate().minusDays(1) -> "昨天 ${zdt.format(TIME_ONLY_FMT)}"
            zdt.year == now.year -> zdt.format(MONTH_DAY_TIME_FMT)
            else -> zdt.format(FULL_DATE_TIME_FMT)
        }
    }

    fun formatEpochMs(epochMs: Long): String {
        if (epochMs <= 0L) return ""
        val zdt = Instant.ofEpochMilli(epochMs).atZone(ZoneId.systemDefault())
        val now = ZonedDateTime.now(ZoneId.systemDefault())
        return when {
            zdt.toLocalDate() == now.toLocalDate() -> "今天 ${zdt.format(TIME_ONLY_FMT)}"
            zdt.toLocalDate() == now.toLocalDate().minusDays(1) -> "昨天 ${zdt.format(TIME_ONLY_FMT)}"
            zdt.year == now.year -> zdt.format(MONTH_DAY_TIME_FMT)
            else -> zdt.format(FULL_DATE_TIME_FMT)
        }
    }

    fun formatSchedulePoint(raw: String?): String {
        val trimmed = raw?.trim().orEmpty()
        if (trimmed.isEmpty()) return "待确认"
        val zdt = parseFlexibleDateTime(trimmed) ?: return trimmed
        val today = LocalDate.now(ZoneId.systemDefault())
        val date = zdt.toLocalDate()
        val timePart = zdt.format(TIME_ONLY_FMT)
        return when (date) {
            today -> "今天 $timePart"
            today.plusDays(1) -> "明天 $timePart"
            today.minusDays(1) -> "昨天 $timePart"
            else -> if (date.year == today.year) zdt.format(MONTH_DAY_TIME_FMT) else zdt.format(FULL_DATE_TIME_FMT)
        }
    }

    fun platformDisplayName(sourceApp: String): String {
        return when (sourceApp.trim().lowercase()) {
            "bilibili", "bili", "b站" -> "B站"
            "xiaohongshu", "xhs", "小红书" -> "小红书"
            "douyin", "抖音" -> "抖音"
            "zhihu", "知乎" -> "知乎"
            "wechat", "weixin", "微信" -> "微信"
            "x", "twitter" -> "X"
            "github" -> "GitHub"
            "youtube", "yt" -> "YouTube"
            "android" -> "Android 快录"
            "web", "pwa" -> "网页端"
            "" -> "知枢"
            else -> sourceApp.trim()
        }
    }
}
