package cn.zhishu.knowledge.core.network

import cn.zhishu.knowledge.core.model.FeedCard
import cn.zhishu.knowledge.core.model.RelayMode
import cn.zhishu.knowledge.core.model.ScheduleItem
import java.io.File
import java.io.IOException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import kotlinx.serialization.decodeFromString
import kotlinx.serialization.json.Json
import okhttp3.HttpUrl
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.MultipartBody
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.asRequestBody
import okhttp3.RequestBody.Companion.toRequestBody
import okhttp3.Response

class CloudflareRelayTransport(
    private val baseUrlProvider: () -> String,
    private val httpClient: OkHttpClient,
    private val json: Json = defaultRelayJson(),
    private val requireHttps: Boolean = true,
) : RelayTransport {

    override val mode: RelayMode = RelayMode.CLOUDFLARE

    override suspend fun health(): RelayHealth = withContext(Dispatchers.IO) {
        val baseUrl = resolveBaseUrl()
        val request = Request.Builder()
            .url(RelayUrl.buildEndpoint(baseUrl, "/api/health"))
            .get()
            .build()

        httpClient.newCall(request).execute().use { response ->
            val bodyStr = response.body?.string().orEmpty()
            if (!response.isSuccessful) {
                val err = parseErrorCode(bodyStr)
                return@withContext RelayHealth(
                    ok = false,
                    message = formatHttpErrorMessage(response.code, err),
                )
            }
            val dto = runCatching { json.decodeFromString<HealthResponseDto>(bodyStr) }.getOrNull()
                ?: return@withContext RelayHealth(
                    ok = false,
                    message = "健康检查响应不是有效 JSON，请核对 Relay 地址",
                )
            val validService = dto.ok && dto.service == EXPECTED_SERVICE
            RelayHealth(
                ok = validService,
                service = dto.service,
                serverTs = dto.ts,
                message = if (validService) {
                    "连接正常"
                } else {
                    "目标地址不是知枢 Relay（service=${dto.service.ifBlank { "unknown" }}）"
                },
            )
        }
    }

    override suspend fun push(request: PushCapture): PushReceipt = withContext(Dispatchers.IO) {
        val baseUrl = resolveBaseUrl()
        val cleanText = request.text.trim()
        val cleanUrl = request.url.trim()
        val cleanSourceApp = request.sourceApp.trim().ifEmpty { "android" }.take(64)
        val imagePath = request.localImagePath?.trim().orEmpty()
        val hasImage = imagePath.isNotEmpty()

        if (cleanText.isEmpty() && cleanUrl.isEmpty() && !hasImage) {
            throw IllegalArgumentException("内容、链接与图片不能同时为空")
        }

        val kind = resolvePushKind(request.kind, cleanText, cleanUrl, hasImage)
        val endpoint = RelayUrl.buildEndpoint(baseUrl, "/api/push")

        val httpRequest = if (hasImage) {
            val imageFile = File(imagePath)
            if (!imageFile.isFile || !imageFile.canRead()) {
                throw IOException("本地待上传图片不存在或不可读")
            }
            val fileLength = imageFile.length()
            if (fileLength <= 0L) {
                throw IllegalArgumentException("本地待上传图片为空文件")
            }
            if (fileLength > MAX_IMAGE_BYTES) {
                throw RelayHttpException(
                    statusCode = 413,
                    errorCode = "image_too_large",
                    message = "图片超过 8 MiB 上限，无法上传",
                )
            }
            val mime = normalizeAllowedImageMime(request.imageMime)
                ?: throw RelayHttpException(
                    statusCode = 400,
                    errorCode = "unsupported_image_mime",
                    message = "不支持的图片格式：${request.imageMime ?: "unknown"}",
                )
            val multipartBody = MultipartBody.Builder()
                .setType(MultipartBody.FORM)
                .addFormDataPart("text", cleanText)
                .addFormDataPart("url", cleanUrl)
                .addFormDataPart("source_app", cleanSourceApp)
                .addFormDataPart("kind", kind)
                .addFormDataPart(
                    "image",
                    imageFile.name,
                    imageFile.asRequestBody(mime.toMediaType()),
                )
                .build()

            Request.Builder()
                .url(endpoint)
                .post(multipartBody)
                .build()
        } else {
            val payloadJson = json.encodeToString(
                PushJsonRequestDto.serializer(),
                PushJsonRequestDto(
                    text = cleanText,
                    url = cleanUrl,
                    sourceApp = cleanSourceApp,
                    kind = kind,
                ),
            )
            Request.Builder()
                .url(endpoint)
                .post(payloadJson.toRequestBody(JSON_MEDIA_TYPE))
                .build()
        }

        httpClient.newCall(httpRequest).execute().use { response ->
            val bodyStr = ensureSuccessAndReadBody(response)
            val dto = json.decodeFromString<PushResponseDto>(bodyStr)
            if (!dto.ok || dto.id.isBlank()) {
                throw IOException("Relay 投递响应缺少有效 id")
            }
            PushReceipt(
                ok = dto.ok,
                remoteId = dto.id,
                imageR2Key = dto.imageR2Key?.takeIf { it.isNotBlank() },
            )
        }
    }

    override suspend fun feed(): List<FeedCard> = withContext(Dispatchers.IO) {
        val baseUrl = resolveBaseUrl()
        val request = Request.Builder()
            .url(RelayUrl.buildEndpoint(baseUrl, "/api/mobile/feed"))
            .get()
            .build()

        httpClient.newCall(request).execute().use { response ->
            val bodyStr = ensureSuccessAndReadBody(response)
            val dto = json.decodeFromString<FeedResponseDto>(bodyStr)
            val rows = if (dto.items.isNotEmpty()) dto.items else dto.results
            rows.mapNotNull { row ->
                val resolvedId = row.recordId.ifBlank { row.id }.trim()
                if (resolvedId.isEmpty()) {
                    null
                } else {
                    FeedCard(
                        id = resolvedId,
                        title = row.title.trim(),
                        summary = row.oneLiner.ifBlank { row.summary }.trim(),
                        category = row.category.trim(),
                        subcategory = row.subcategory.trim(),
                        sourceApp = row.platform.trim(),
                        sourceBreadcrumb = row.sourceSub.trim(),
                        url = row.sourceUrl.ifBlank { row.url }.trim(),
                        thumbUrl = RelayUrl.resolveSafeThumbUrl(
                            baseUrl = baseUrl,
                            rawThumbUrl = row.thumbUrl,
                            rawThumbR2Key = row.thumbR2Key,
                        ),
                        score = row.densityScore,
                        updatedAt = row.updatedAt.ifBlank { row.createdAt }.trim(),
                    )
                }
            }
        }
    }

    override suspend fun schedule(): List<ScheduleItem> = withContext(Dispatchers.IO) {
        val baseUrl = resolveBaseUrl()
        val request = Request.Builder()
            .url(RelayUrl.buildEndpoint(baseUrl, "/api/mobile/schedule"))
            .get()
            .build()

        httpClient.newCall(request).execute().use { response ->
            val bodyStr = ensureSuccessAndReadBody(response)
            val dto = json.decodeFromString<ScheduleResponseDto>(bodyStr)
            val rows = if (dto.items.isNotEmpty()) dto.items else dto.results
            rows.mapNotNull { row ->
                val resolvedId = row.id.trim()
                val resolvedTitle = row.title.trim()
                if (resolvedId.isEmpty() && resolvedTitle.isEmpty()) {
                    null
                } else {
                    val normalizedKind = if (row.kind.trim() == "prep_task") "prep_task" else "event"
                    val startAt = row.startAt.trim()
                    val dueAt = row.dueAt.trim().ifEmpty {
                        if (normalizedKind == "prep_task") startAt else ""
                    }
                    ScheduleItem(
                        id = resolvedId.ifEmpty { "${normalizedKind}_${resolvedTitle.hashCode()}" },
                        kind = normalizedKind,
                        title = resolvedTitle,
                        startAt = startAt,
                        endAt = row.endAt.trim(),
                        dueAt = dueAt,
                        location = row.location.trim(),
                        notes = row.evidenceQuote.ifBlank { row.notes }.trim(),
                        sourceGroup = row.sourceLabel.ifBlank { row.sourceGroup }.trim(),
                    )
                }
            }
        }
    }

    private fun resolveBaseUrl(): HttpUrl =
        RelayUrl.parseBaseUrl(baseUrlProvider(), requireHttps = requireHttps)

    private fun ensureSuccessAndReadBody(response: Response): String {
        val bodyStr = response.body?.string().orEmpty()
        if (!response.isSuccessful) {
            val errCode = parseErrorCode(bodyStr)
            val retryAfter = response.header("Retry-After")?.trim()?.toLongOrNull()
            throw RelayHttpException(
                statusCode = response.code,
                errorCode = errCode,
                message = formatHttpErrorMessage(response.code, errCode),
                retryAfterSeconds = retryAfter,
            )
        }
        return bodyStr
    }

    private fun parseErrorCode(bodyStr: String): String {
        if (bodyStr.isBlank()) return ""
        return runCatching {
            val dto = json.decodeFromString<RelayErrorDto>(bodyStr)
            dto.error.ifBlank { dto.message }.trim()
        }.getOrDefault("")
    }

    private fun formatHttpErrorMessage(statusCode: Int, errorCode: String): String = when (statusCode) {
        400 -> "请求参数不被 Relay 接受（400${suffix(errorCode)}）"
        401 -> "API Token 鉴权失败，请检查连接设置（401）"
        403 -> "无访问权限（403${suffix(errorCode)}）"
        404 -> "Relay 接口不存在，请核对地址（404）"
        413 -> "图片体积超过 8 MiB 限制（413）"
        429 -> "请求过于频繁，请稍后重试（429）"
        in 500..599 -> "Relay 服务端异常（$statusCode${suffix(errorCode)}）"
        else -> "Relay 请求失败（HTTP $statusCode${suffix(errorCode)}）"
    }

    private fun suffix(errorCode: String): String =
        if (errorCode.isBlank()) "" else ": $errorCode"

    private fun resolvePushKind(
        explicitKind: String,
        text: String,
        url: String,
        hasImage: Boolean,
    ): String {
        val trimmed = explicitKind.trim()
        if (trimmed in ALLOWED_KINDS) {
            return trimmed
        }
        if (url.isNotEmpty() || URL_ONLY_REGEX.matches(text)) {
            return "link"
        }
        if (hasImage) {
            return "image"
        }
        return "text"
    }

    private fun normalizeAllowedImageMime(rawMime: String?): String? {
        val normalized = rawMime?.trim()?.lowercase().orEmpty()
        return when (normalized) {
            "image/png" -> "image/png"
            "image/jpeg", "image/jpg" -> "image/jpeg"
            "image/webp" -> "image/webp"
            "image/gif" -> "image/gif"
            else -> null
        }
    }

    companion object {
        const val MAX_IMAGE_BYTES: Long = 8L * 1024L * 1024L
        const val EXPECTED_SERVICE = "khub-relay"
        private val JSON_MEDIA_TYPE = "application/json; charset=utf-8".toMediaType()
        private val ALLOWED_KINDS = setOf("link", "text", "image", "notice", "chat_log")
        private val URL_ONLY_REGEX = Regex("^https?://\\S+$", RegexOption.IGNORE_CASE)

        fun defaultRelayJson(): Json = Json {
            ignoreUnknownKeys = true
            explicitNulls = false
            isLenient = true
        }
    }
}
