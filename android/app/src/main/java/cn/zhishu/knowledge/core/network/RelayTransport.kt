package cn.zhishu.knowledge.core.network

import cn.zhishu.knowledge.core.model.FeedCard
import cn.zhishu.knowledge.core.model.RelayMode
import cn.zhishu.knowledge.core.model.ScheduleItem
import java.io.IOException

data class RelayHealth(
    val ok: Boolean,
    val service: String = "",
    val serverTs: String = "",
    val message: String = "",
)

data class PushCapture(
    val captureId: String,
    val kind: String,
    val text: String,
    val url: String,
    val sourceApp: String = "android",
    val localImagePath: String? = null,
    val imageMime: String? = null,
)

data class PushReceipt(
    val ok: Boolean,
    val remoteId: String,
    val imageR2Key: String? = null,
)

interface RelayTransport {
    val mode: RelayMode
    suspend fun health(): RelayHealth
    suspend fun push(request: PushCapture): PushReceipt
    suspend fun feed(): List<FeedCard>
    suspend fun schedule(): List<ScheduleItem>
}

class RelayHttpException(
    val statusCode: Int,
    val errorCode: String,
    message: String,
    val retryAfterSeconds: Long? = null,
) : IOException(message) {
    val isAuthFailure: Boolean
        get() = statusCode == 401 || statusCode == 403

    val isTerminalClientError: Boolean
        get() = statusCode == 400 || statusCode == 404 || statusCode == 413 || statusCode == 415 || statusCode == 422

    val isRetryable: Boolean
        get() = statusCode == 408 || statusCode == 429 || statusCode in 500..599
}
