package cn.zhishu.knowledge.core.network

import okhttp3.Interceptor
import okhttp3.Response

/**
 * Injects `Authorization: Bearer <token>` strictly for requests targeting the currently
 * configured Relay origin (including `/api/health`, `/api/push`, `/api/mobile/...`, and `/api/asset/{id}`).
 *
 * Security invariants:
 * - Never attaches Bearer credentials to non-Relay hosts.
 * - Skips header injection when token is blank.
 * - Never logs the token value.
 */
class BearerAuthInterceptor(
    private val baseUrlProvider: () -> String,
    private val tokenProvider: () -> String,
    private val requireHttps: Boolean = true,
) : Interceptor {

    override fun intercept(chain: Interceptor.Chain): Response {
        val original = chain.request()
        val rawBase = baseUrlProvider().trim()
        if (rawBase.isEmpty()) {
            return chain.proceed(original)
        }
        val relayBase = runCatching { RelayUrl.parseBaseUrl(rawBase, requireHttps) }.getOrNull()
            ?: return chain.proceed(original)

        if (!RelayUrl.isSameOrigin(original.url, relayBase)) {
            return chain.proceed(original)
        }
        if (requireHttps && !original.url.isHttps) {
            throw IllegalStateException("拒绝通过非 HTTPS 连接发送 Bearer 凭据")
        }

        val token = tokenProvider().trim()
        if (token.isEmpty()) {
            return chain.proceed(original)
        }

        val authorized = original.newBuilder()
            .header("Authorization", "Bearer $token")
            .build()
        return chain.proceed(authorized)
    }
}
