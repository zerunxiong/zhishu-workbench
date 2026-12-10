package cn.zhishu.knowledge.core.network

import okhttp3.Interceptor
import okhttp3.Response

/**
 * Attaches lightweight cross-version protocol headers to Relay traffic:
 * - `X-Zhishu-Protocol: 1`
 * - `X-Device-Id: <persistent random UUID>`
 */
class ZhishuProtocolInterceptor(
    private val baseUrlProvider: () -> String,
    private val deviceIdProvider: () -> String,
    private val requireHttps: Boolean = true,
) : Interceptor {

    override fun intercept(chain: Interceptor.Chain): Response {
        val original = chain.request()
        val rawBase = baseUrlProvider().trim()
        val relayBase = rawBase.takeIf { it.isNotEmpty() }
            ?.let { runCatching { RelayUrl.parseBaseUrl(it, requireHttps) }.getOrNull() }

        if (relayBase != null && !RelayUrl.isSameOrigin(original.url, relayBase)) {
            return chain.proceed(original)
        }

        val deviceId = deviceIdProvider().trim()
        val builder = original.newBuilder()
            .header(HEADER_PROTOCOL, PROTOCOL_VERSION)
        if (deviceId.isNotEmpty()) {
            builder.header(HEADER_DEVICE_ID, deviceId)
        }
        return chain.proceed(builder.build())
    }

    companion object {
        const val HEADER_PROTOCOL = "X-Zhishu-Protocol"
        const val HEADER_DEVICE_ID = "X-Device-Id"
        const val PROTOCOL_VERSION = "1"
    }
}
