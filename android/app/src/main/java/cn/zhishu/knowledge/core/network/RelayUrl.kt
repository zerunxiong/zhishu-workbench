package cn.zhishu.knowledge.core.network

import java.net.URLEncoder
import java.nio.charset.StandardCharsets
import okhttp3.HttpUrl
import okhttp3.HttpUrl.Companion.toHttpUrlOrNull

object RelayUrl {
    private val ASSET_KEY_REGEX = Regex("^[a-zA-Z0-9][a-zA-Z0-9._-]{0,127}$")

    fun parseBaseUrl(rawUrl: String, requireHttps: Boolean = true): HttpUrl {
        val trimmed = rawUrl.trim()
        require(trimmed.isNotEmpty()) { "尚未配置 Relay 地址" }
        val parsed = trimmed.toHttpUrlOrNull()
            ?: throw IllegalArgumentException("Relay 地址格式无效")
        if (requireHttps) {
            require(parsed.isHttps) { "Relay 地址必须使用 HTTPS" }
        } else {
            require(parsed.scheme == "https" || parsed.scheme == "http") { "Relay 地址协议无效" }
        }
        require(parsed.username.isEmpty() && parsed.password.isEmpty()) {
            "Relay 地址禁止包含内嵌账号密码"
        }
        require(parsed.query == null) { "Relay 地址禁止包含查询参数" }
        require(parsed.fragment == null) { "Relay 地址禁止包含锚点" }

        val cleanPath = parsed.encodedPath.trimEnd('/').let { path ->
            if (path.endsWith("/api")) path.removeSuffix("/api") else path
        }
        val rebuilt = buildString {
            append(parsed.scheme)
            append("://")
            append(parsed.host)
            val isDefaultPort = (parsed.scheme == "https" && parsed.port == 443) ||
                (parsed.scheme == "http" && parsed.port == 80)
            if (!isDefaultPort) {
                append(":")
                append(parsed.port)
            }
            if (cleanPath.isNotEmpty() && cleanPath != "/") {
                append(cleanPath)
            }
        }
        return rebuilt.toHttpUrlOrNull()
            ?: throw IllegalArgumentException("Relay 地址规范化失败")
    }

    fun normalizeBaseUrl(rawUrl: String, requireHttps: Boolean = true): String =
        parseBaseUrl(rawUrl, requireHttps).toString().trimEnd('/')

    fun buildEndpoint(baseUrl: HttpUrl, apiPath: String): HttpUrl {
        val normalizedBase = baseUrl.toString().trimEnd('/')
        val normalizedPath = if (apiPath.startsWith("/")) apiPath else "/$apiPath"
        return "$normalizedBase$normalizedPath".toHttpUrlOrNull()
            ?: throw IllegalArgumentException("无法拼接接口路径: $apiPath")
    }

    fun isSameOrigin(target: HttpUrl, relayBase: HttpUrl): Boolean =
        target.scheme.equals(relayBase.scheme, ignoreCase = true) &&
            target.host.equals(relayBase.host, ignoreCase = true) &&
            target.port == relayBase.port

    fun isSafeAssetKey(key: String): Boolean =
        ASSET_KEY_REGEX.matches(key) && !key.contains("..")

    /**
     * Resolves a thumbnail URL against the configured Relay origin.
     * Only relative `/api/asset/...` paths or same-origin `/api/asset/...` URLs are accepted
     * so untrusted server fields cannot redirect authenticated requests to third-party hosts.
     */
    fun resolveSafeThumbUrl(
        baseUrl: HttpUrl,
        rawThumbUrl: String?,
        rawThumbR2Key: String?,
    ): String? {
        val candidate = rawThumbUrl?.trim().orEmpty()
        if (candidate.isNotEmpty()) {
            if (candidate.startsWith("/api/asset/")) {
                val encodedKey = candidate.removePrefix("/api/asset/")
                if (encodedKey.isNotEmpty() && !encodedKey.contains("..") && !encodedKey.contains("/")) {
                    return buildEndpoint(baseUrl, candidate).toString()
                }
            } else {
                val parsed = candidate.toHttpUrlOrNull()
                if (parsed != null && isSameOrigin(parsed, baseUrl) && parsed.encodedPath.startsWith("/api/asset/")) {
                    return parsed.toString()
                }
            }
        }

        val key = rawThumbR2Key?.trim().orEmpty()
        if (key.isNotEmpty() && isSafeAssetKey(key)) {
            val encoded = URLEncoder.encode(key, StandardCharsets.UTF_8.name()).replace("+", "%20")
            return buildEndpoint(baseUrl, "/api/asset/$encoded").toString()
        }
        return null
    }
}
