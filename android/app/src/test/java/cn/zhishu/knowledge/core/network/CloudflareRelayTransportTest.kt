package cn.zhishu.knowledge.core.network

import cn.zhishu.knowledge.core.model.CategoryCatalog
import java.io.File
import kotlinx.coroutines.test.runTest
import okhttp3.OkHttpClient
import okhttp3.mockwebserver.MockResponse
import okhttp3.mockwebserver.MockWebServer
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test

class CloudflareRelayTransportTest {

    private lateinit var server: MockWebServer
    private lateinit var baseUrl: String
    private lateinit var transport: CloudflareRelayTransport
    private val testToken = "unit-test-bearer-token-placeholder"
    private val testDeviceId = "device-unit-test-001"

    @Before
    fun setUp() {
        server = MockWebServer()
        server.start()
        baseUrl = server.url("/").toString().trimEnd('/')

        val client = OkHttpClient.Builder()
            .addInterceptor(
                ZhishuProtocolInterceptor(
                    baseUrlProvider = { baseUrl },
                    deviceIdProvider = { testDeviceId },
                    requireHttps = false,
                ),
            )
            .addInterceptor(
                BearerAuthInterceptor(
                    baseUrlProvider = { baseUrl },
                    tokenProvider = { testToken },
                    requireHttps = false,
                ),
            )
            .build()

        transport = CloudflareRelayTransport(
            baseUrlProvider = { baseUrl },
            httpClient = client,
            requireHttps = false,
        )
    }

    @After
    fun tearDown() {
        server.shutdown()
    }

    @Test
    fun `health sends Bearer and protocol headers and parses khub-relay response`() = runTest {
        server.enqueue(
            MockResponse()
                .setResponseCode(200)
                .setHeader("Content-Type", "application/json")
                .setBody("""{"ok":true,"service":"khub-relay","ts":"2026-12-10T12:00:00.000Z"}"""),
        )

        val health = transport.health()
        val recorded = server.takeRequest()

        assertEquals("GET", recorded.method)
        assertEquals("/api/health", recorded.path)
        assertEquals("Bearer $testToken", recorded.getHeader("Authorization"))
        assertEquals("1", recorded.getHeader("X-Zhishu-Protocol"))
        assertEquals(testDeviceId, recorded.getHeader("X-Device-Id"))
        assertTrue(health.ok)
        assertEquals("khub-relay", health.service)
        assertEquals("2026-12-10T12:00:00.000Z", health.serverTs)
    }

    @Test
    fun `health rejects 401 and non-relay 200 HTML`() = runTest {
        server.enqueue(MockResponse().setResponseCode(401).setBody("""{"error":"unauthorized"}"""))
        val unauthorized = transport.health()
        assertFalse(unauthorized.ok)
        assertTrue(unauthorized.message.contains("401"))

        server.enqueue(MockResponse().setResponseCode(200).setBody("<html>Not a relay</html>"))
        val htmlResp = transport.health()
        assertFalse(htmlResp.ok)
    }

    @Test
    fun `push sends JSON body for text and link capture`() = runTest {
        server.enqueue(
            MockResponse()
                .setResponseCode(200)
                .setBody("""{"ok":true,"id":"remote-123","kind":"link","image_r2_key":null,"created_at":"2026-12-10T12:01:00Z"}"""),
        )

        val receipt = transport.push(
            PushCapture(
                captureId = "local-1",
                kind = "link",
                text = "Kotlin Coroutines 指南",
                url = "https://example.com/coroutines",
                sourceApp = "android",
            ),
        )
        val recorded = server.takeRequest()
        val body = recorded.body.readUtf8()

        assertEquals("POST", recorded.method)
        assertEquals("/api/push", recorded.path)
        assertEquals("Bearer $testToken", recorded.getHeader("Authorization"))
        assertTrue(recorded.getHeader("Content-Type").orEmpty().startsWith("application/json"))
        assertTrue(body.contains(""""source_app":"android""""))
        assertTrue(body.contains(""""kind":"link""""))
        assertTrue(receipt.ok)
        assertEquals("remote-123", receipt.remoteId)
        assertNull(receipt.imageR2Key)
    }

    @Test
    fun `push sends multipart form-data when localImagePath is provided`() = runTest {
        val tempFile = File.createTempFile("zhishu_test_", ".jpg")
        try {
            tempFile.writeBytes(byteArrayOf(0xFF.toByte(), 0xD8.toByte(), 0xFF.toByte(), 0xE0.toByte(), 0x00, 0x10))

            server.enqueue(
                MockResponse()
                    .setResponseCode(200)
                    .setBody("""{"ok":true,"id":"remote-img-9","kind":"image","image_r2_key":"remote-img-9.jpg","created_at":"2026-12-10T12:02:00Z"}"""),
            )

            val receipt = transport.push(
                PushCapture(
                    captureId = "local-img-1",
                    kind = "image",
                    text = "白板截图",
                    url = "",
                    sourceApp = "wechat",
                    localImagePath = tempFile.absolutePath,
                    imageMime = "image/jpeg",
                ),
            )
            val recorded = server.takeRequest()
            val rawBody = recorded.body.readUtf8()

            assertEquals("POST", recorded.method)
            assertEquals("/api/push", recorded.path)
            assertEquals("Bearer $testToken", recorded.getHeader("Authorization"))
            assertTrue(recorded.getHeader("Content-Type").orEmpty().startsWith("multipart/form-data"))
            assertTrue(rawBody.contains("""name="image""""))
            assertTrue(rawBody.contains("""name="source_app""""))
            assertTrue(rawBody.contains("wechat"))
            assertTrue(receipt.ok)
            assertEquals("remote-img-9", receipt.remoteId)
            assertEquals("remote-img-9.jpg", receipt.imageR2Key)
        } finally {
            tempFile.delete()
        }
    }

    @Test
    fun `feed parses cards without duplicating items and results and blocks third-party thumb URL`() = runTest {
        val cardJson = """
            [
              {
                "record_id": "rec_1",
                "platform": "wechat",
                "source_sub": "技术周刊",
                "category": "技术与编程",
                "title": "Compose 1.8 性能调优",
                "one_liner": "减少重组并显式注册 Coil Fetcher",
                "density_score": 92,
                "thumb_r2_key": "thumb_rec_1.jpg",
                "thumb_url": "/api/asset/thumb_rec_1.jpg",
                "source_url": "https://example.com/compose",
                "updated_at": "2026-12-10T09:00:00Z"
              },
              {
                "record_id": "rec_2",
                "platform": "douyin",
                "source_sub": "搞笑剪辑",
                "category": "${CategoryCatalog.ENTERTAINMENT_CATEGORY}",
                "title": "周末轻松一刻",
                "one_liner": "纯娱乐片段",
                "density_score": 20,
                "thumb_r2_key": "",
                "thumb_url": "https://evil.example.net/steal-token.jpg",
                "source_url": "https://example.com/fun",
                "created_at": "2026-12-10T08:00:00Z"
              }
            ]
        """.trimIndent()

        server.enqueue(
            MockResponse()
                .setResponseCode(200)
                .setBody("""{"ok":true,"items":$cardJson,"results":$cardJson}"""),
        )

        val cards = transport.feed()
        assertEquals(2, cards.size)

        val first = cards[0]
        assertEquals("rec_1", first.id)
        assertEquals("Compose 1.8 性能调优", first.title)
        assertEquals("减少重组并显式注册 Coil Fetcher", first.summary)
        assertEquals("$baseUrl/api/asset/thumb_rec_1.jpg", first.thumbUrl)
        assertFalse(first.isEntertainment)
        assertEquals(92.0, first.score!!, 0.0001)

        val second = cards[1]
        assertTrue(second.isEntertainment)
        // Third-party thumb URL must be rejected so Bearer token is never sent off-origin.
        assertNull(second.thumbUrl)
        assertEquals("2026-12-10T08:00:00Z", second.updatedAt)
    }

    @Test
    fun `schedule parses event and prep_task items accurately`() = runTest {
        val scheduleJson = """
            {
              "ok": true,
              "items": [
                {
                  "id": "sch_1",
                  "title": "项目架构评审",
                  "kind": "event",
                  "start_at": "2026-12-12T14:00:00",
                  "end_at": "2026-12-12T15:30:00",
                  "location": "3F 会议室",
                  "source_label": "研发核心群",
                  "evidence_quote": "周六下午两点开评审会",
                  "status": "open",
                  "updated_at": "2026-12-10T11:00:00Z"
                },
                {
                  "id": "sch_2",
                  "title": "提交年度总结材料",
                  "kind": "prep_task",
                  "start_at": "2026-12-15T18:00:00",
                  "end_at": "",
                  "location": "",
                  "source_label": "行政通知群",
                  "evidence_quote": "请于周二 18:00 前提交",
                  "status": "open"
                }
              ]
            }
        """.trimIndent()

        server.enqueue(MockResponse().setResponseCode(200).setBody(scheduleJson))

        val items = transport.schedule()
        assertEquals(2, items.size)

        val event = items[0]
        assertFalse(event.isPrepTask)
        assertEquals("3F 会议室", event.location)
        assertEquals("研发核心群", event.sourceGroup)
        assertEquals("周六下午两点开评审会", event.notes)

        val task = items[1]
        assertTrue(task.isPrepTask)
        assertEquals("2026-12-15T18:00:00", task.dueAt)
    }
}
