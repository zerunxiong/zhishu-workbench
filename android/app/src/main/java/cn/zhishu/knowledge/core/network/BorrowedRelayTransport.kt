package cn.zhishu.knowledge.core.network

import cn.zhishu.knowledge.core.crypto.Aes256GcmE2eeCipher
import cn.zhishu.knowledge.core.crypto.E2eeCipher
import cn.zhishu.knowledge.core.crypto.E2eeEnvelope
import cn.zhishu.knowledge.core.model.FeedCard
import cn.zhishu.knowledge.core.model.RelayMode
import cn.zhishu.knowledge.core.model.ScheduleItem
import java.io.File
import java.io.IOException
import java.nio.charset.StandardCharsets
import java.time.Clock
import java.time.Duration
import java.time.Instant
import java.util.Base64
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import kotlinx.serialization.decodeFromString
import kotlinx.serialization.json.Json
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody

/**
 * Zero-trust Borrowed Relay transport.
 *
 * Security invariants:
 * - Always encrypts capture payloads client-side via AES-256-GCM before sending to `/api/v1/e2ee/push`.
 * - Refuses all network transmission when pairing secret is absent; NEVER downgrades to `enc="none"`.
 * - Enforces `envelope.enc == "aes-256-gcm"` right before transmission.
 */
class BorrowedRelayTransport(
    private val baseUrlProvider: () -> String,
    private val pairingSecretProvider: () -> String,
    private val deviceIdProvider: () -> String,
    private val httpClient: OkHttpClient,
    private val cipher: E2eeCipher = Aes256GcmE2eeCipher(),
    private val json: Json = CloudflareRelayTransport.defaultRelayJson(),
    private val clock: Clock = Clock.systemUTC(),
    private val defaultTtl: Duration = Duration.ofHours(24),
    private val requireHttps: Boolean = true,
) : RelayTransport {

    override val mode: RelayMode = RelayMode.BORROWED

    override suspend fun health(): RelayHealth = withContext(Dispatchers.IO) {
        val secret = pairingSecretProvider().trim()
        if (secret.isEmpty()) {
            return@withContext RelayHealth(
                ok = false,
                message = "未配置借用中继配对密钥，已禁用联网投递（禁止明文降级）",
            )
        }
        val baseUrl = RelayUrl.parseBaseUrl(baseUrlProvider(), requireHttps = requireHttps)
        val request = Request.Builder()
            .url(RelayUrl.buildEndpoint(baseUrl, "/api/health"))
            .get()
            .build()

        httpClient.newCall(request).execute().use { response ->
            val bodyStr = response.body?.string().orEmpty()
            if (!response.isSuccessful) {
                return@withContext RelayHealth(
                    ok = false,
                    message = "借用中继健康检查失败（HTTP ${response.code}）",
                )
            }
            val dto = runCatching { json.decodeFromString<HealthResponseDto>(bodyStr) }.getOrNull()
                ?: return@withContext RelayHealth(
                    ok = false,
                    message = "借用中继响应格式异常",
                )
            RelayHealth(
                ok = dto.ok,
                service = dto.service,
                serverTs = dto.ts,
                message = if (dto.ok) "借用中继在线（AES-256-GCM E2EE 已就绪）" else "借用中继不可用",
            )
        }
    }

    override suspend fun push(request: PushCapture): PushReceipt = withContext(Dispatchers.IO) {
        val pairingSecret = pairingSecretProvider().trim()
        if (pairingSecret.isEmpty()) {
            throw SecurityException("借用中继缺少配对密钥，已拒绝联网发送（绝不降级明文）")
        }
        if (cipher.algorithm != Aes256GcmE2eeCipher.ALGORITHM_NAME) {
            throw SecurityException("借用中继必须使用 ${Aes256GcmE2eeCipher.ALGORITHM_NAME}，已拒绝 ${cipher.algorithm}")
        }

        val baseUrl = RelayUrl.parseBaseUrl(baseUrlProvider(), requireHttps = requireHttps)
        val imagePath = request.localImagePath?.trim().orEmpty()
        var imageBase64: String? = null
        var imageMime: String? = null
        if (imagePath.isNotEmpty()) {
            val file = File(imagePath)
            if (!file.isFile || !file.canRead()) {
                throw IOException("本地待加密图片不存在或不可读")
            }
            if (file.length() > MAX_E2EE_IMAGE_BYTES) {
                throw RelayHttpException(
                    statusCode = 413,
                    errorCode = "e2ee_image_too_large",
                    message = "图片超过借用中继端到端加密上限（${MAX_E2EE_IMAGE_BYTES / (1024 * 1024)} MiB）",
                )
            }
            imageBase64 = Base64.getEncoder().encodeToString(file.readBytes())
            imageMime = request.imageMime?.trim()?.ifEmpty { "image/jpeg" }
        }

        val innerPayload = E2eeCapturePayloadDto(
            captureId = request.captureId,
            kind = request.kind.ifBlank { if (imageBase64 != null) "image" else "text" },
            text = request.text.trim(),
            url = request.url.trim(),
            sourceApp = request.sourceApp.trim().ifEmpty { "android" },
            imageBase64 = imageBase64,
            imageMime = imageMime,
        )
        val plaintextBytes = json.encodeToString(E2eeCapturePayloadDto.serializer(), innerPayload)
            .toByteArray(StandardCharsets.UTF_8)

        val now: Instant = clock.instant()
        val expiresAt: Instant = now.plus(defaultTtl)
        val envelope = cipher.encrypt(
            plaintext = plaintextBytes,
            pairingSecret = pairingSecret,
            deviceId = deviceIdProvider(),
            captureId = request.captureId,
            kind = innerPayload.kind,
            createdAt = now.toString(),
            expiresAt = expiresAt.toString(),
        )

        if (envelope.enc != Aes256GcmE2eeCipher.ALGORITHM_NAME) {
            throw SecurityException("检测到非法加密标记 '${envelope.enc}'，已中止发送")
        }

        val envelopeJson = json.encodeToString(E2eeEnvelope.serializer(), envelope)
        val httpRequest = Request.Builder()
            .url(RelayUrl.buildEndpoint(baseUrl, "/api/v1/e2ee/push"))
            .post(envelopeJson.toRequestBody(JSON_MEDIA_TYPE))
            .build()

        httpClient.newCall(httpRequest).execute().use { response ->
            val bodyStr = response.body?.string().orEmpty()
            if (!response.isSuccessful) {
                val err = runCatching { json.decodeFromString<RelayErrorDto>(bodyStr).error }.getOrDefault("")
                throw RelayHttpException(
                    statusCode = response.code,
                    errorCode = err,
                    message = "借用中继密文投递失败（HTTP ${response.code}${if (err.isBlank()) "" else ": $err"}）",
                    retryAfterSeconds = response.header("Retry-After")?.trim()?.toLongOrNull(),
                )
            }
            val dto = runCatching { json.decodeFromString<PushResponseDto>(bodyStr) }.getOrNull()
            val remoteId = dto?.id?.takeIf { it.isNotBlank() } ?: request.captureId
            PushReceipt(
                ok = dto?.ok ?: true,
                remoteId = remoteId,
                imageR2Key = dto?.imageR2Key,
            )
        }
    }

    override suspend fun feed(): List<FeedCard> {
        throw UnsupportedOperationException("借用中继仅支持端到端加密投递，不提供明文知识卡片读取")
    }

    override suspend fun schedule(): List<ScheduleItem> {
        throw UnsupportedOperationException("借用中继仅支持端到端加密投递，不提供明文日程读取")
    }

    companion object {
        // Reserve ~33% overhead for Base64 + JSON envelope within an 8 MiB payload budget.
        const val MAX_E2EE_IMAGE_BYTES: Long = 6L * 1024L * 1024L
        private val JSON_MEDIA_TYPE = "application/json; charset=utf-8".toMediaType()
    }
}
