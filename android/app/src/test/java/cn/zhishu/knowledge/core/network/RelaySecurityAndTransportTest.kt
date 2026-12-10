package cn.zhishu.knowledge.core.network

import cn.zhishu.knowledge.core.crypto.Aes256GcmE2eeCipher
import cn.zhishu.knowledge.core.crypto.E2eeEnvelope
import java.nio.charset.StandardCharsets
import java.time.Clock
import java.time.Instant
import java.time.ZoneOffset
import kotlinx.coroutines.test.runTest
import kotlinx.serialization.decodeFromString
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.mockwebserver.MockResponse
import okhttp3.mockwebserver.MockWebServer
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertThrows
import org.junit.Assert.assertTrue
import org.junit.Test

class RelaySecurityAndTransportTest {

    @Test
    fun `RelayUrl enforces HTTPS and strips trailing slashes and accidental api suffix`() {
        assertEquals(
            "https://relay.invalid",
            RelayUrl.normalizeBaseUrl("https://relay.invalid///", requireHttps = true),
        )
        assertEquals(
            "https://relay.invalid",
            RelayUrl.normalizeBaseUrl("https://relay.invalid/api/", requireHttps = true),
        )

        assertThrows(IllegalArgumentException::class.java) {
            RelayUrl.parseBaseUrl("http://relay.invalid", requireHttps = true)
        }
        assertThrows(IllegalArgumentException::class.java) {
            RelayUrl.parseBaseUrl("https://user:pass@relay.invalid", requireHttps = true)
        }
        assertThrows(IllegalArgumentException::class.java) {
            RelayUrl.parseBaseUrl("https://relay.invalid?token=1", requireHttps = true)
        }
    }

    @Test
    fun `BearerAuthInterceptor does not leak token to non-relay host and skips blank token`() {
        val server = MockWebServer()
        server.start()
        try {
            server.enqueue(MockResponse().setResponseCode(200))
            server.enqueue(MockResponse().setResponseCode(200))

            // Request goes to MockWebServer, while configured Relay is a completely different origin.
            val clientOffOrigin = OkHttpClient.Builder()
                .addInterceptor(
                    BearerAuthInterceptor(
                        baseUrlProvider = { "https://relay.invalid" },
                        tokenProvider = { "secret-should-not-leak" },
                        requireHttps = false,
                    ),
                )
                .build()

            clientOffOrigin.newCall(Request.Builder().url(server.url("/api/asset/x.jpg")).build())
                .execute().close()
            assertNull(server.takeRequest().getHeader("Authorization"))

            // Same origin, but token is blank -> Authorization header omitted.
            val serverBase = server.url("/").toString().trimEnd('/')
            val clientBlankToken = OkHttpClient.Builder()
                .addInterceptor(
                    BearerAuthInterceptor(
                        baseUrlProvider = { serverBase },
                        tokenProvider = { "   " },
                        requireHttps = false,
                    ),
                )
                .build()

            clientBlankToken.newCall(Request.Builder().url(server.url("/api/health")).build())
                .execute().close()
            assertNull(server.takeRequest().getHeader("Authorization"))
        } finally {
            server.shutdown()
        }
    }

    @Test
    fun `BorrowedRelayTransport refuses network call without pairing secret and encrypts with aes-256-gcm when paired`() = runTest {
        val server = MockWebServer()
        server.start()
        try {
            val baseUrl = server.url("/").toString().trimEnd('/')
            val unpaired = BorrowedRelayTransport(
                baseUrlProvider = { baseUrl },
                pairingSecretProvider = { "" },
                deviceIdProvider = { "dev-test" },
                httpClient = OkHttpClient(),
                requireHttps = false,
            )

            var refused = false
            try {
                unpaired.push(
                    PushCapture(
                        captureId = "cap-unpaired",
                        kind = "text",
                        text = "绝不能明文发出",
                        url = "",
                    ),
                )
            } catch (_: SecurityException) {
                refused = true
            }
            assertTrue("Missing pairing secret must throw SecurityException", refused)
            assertEquals(0, server.requestCount)

            val secret = "borrowed-relay-pairing-secret-123456"
            val cipher = Aes256GcmE2eeCipher()
            val fixedClock = Clock.fixed(Instant.parse("2026-12-10T12:00:00Z"), ZoneOffset.UTC)
            val paired = BorrowedRelayTransport(
                baseUrlProvider = { baseUrl },
                pairingSecretProvider = { secret },
                deviceIdProvider = { "dev-test" },
                httpClient = OkHttpClient(),
                cipher = cipher,
                clock = fixedClock,
                requireHttps = false,
            )

            server.enqueue(
                MockResponse()
                    .setResponseCode(200)
                    .setBody("""{"ok":true,"id":"e2ee-remote-1"}"""),
            )

            val receipt = paired.push(
                PushCapture(
                    captureId = "cap-paired-1",
                    kind = "text",
                    text = "端到端加密敏感草稿",
                    url = "https://example.com/private",
                ),
            )

            assertTrue(receipt.ok)
            assertEquals("e2ee-remote-1", receipt.remoteId)
            val recorded = server.takeRequest()
            assertEquals("/api/v1/e2ee/push", recorded.path)
            val bodyJson = recorded.body.readUtf8()
            // Server must never receive plaintext text or URL in envelope.
            assertTrue(!bodyJson.contains("端到端加密敏感草稿"))
            assertTrue(!bodyJson.contains("https://example.com/private"))

            val envelope = CloudflareRelayTransport.defaultRelayJson()
                .decodeFromString<E2eeEnvelope>(bodyJson)
            assertEquals("aes-256-gcm", envelope.enc)
            val decrypted = String(cipher.decrypt(envelope, secret), StandardCharsets.UTF_8)
            assertTrue(decrypted.contains("端到端加密敏感草稿"))
        } finally {
            server.shutdown()
        }
    }

    @Test
    fun `LanDirectTransport and CommercialCloudTransport honestly throw UnsupportedOperationException`() = runTest {
        val lan = LanDirectTransport()
        val cloud = CommercialCloudTransport()

        var lanThrew = false
        try {
            lan.health()
        } catch (ex: UnsupportedOperationException) {
            lanThrew = ex.message == "该传输模式服务端尚未开放"
        }
        assertTrue(lanThrew)

        var cloudThrew = false
        try {
            cloud.feed()
        } catch (ex: UnsupportedOperationException) {
            cloudThrew = ex.message == "该传输模式服务端尚未开放"
        }
        assertTrue(cloudThrew)
    }
}
