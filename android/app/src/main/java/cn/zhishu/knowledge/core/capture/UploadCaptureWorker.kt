package cn.zhishu.knowledge.core.capture

import android.content.Context
import androidx.work.CoroutineWorker
import androidx.work.WorkerParameters
import cn.zhishu.knowledge.ZhishuApplication
import cn.zhishu.knowledge.core.network.PushCapture
import cn.zhishu.knowledge.core.network.RelayHttpException
import java.io.IOException

class UploadCaptureWorker(
    appContext: Context,
    params: WorkerParameters,
) : CoroutineWorker(appContext, params) {

    override suspend fun doWork(): Result {
        val app = applicationContext as? ZhishuApplication ?: return Result.failure()
        val container = app.container
        val dao = container.database.pendingCaptureDao()

        val startMs = System.currentTimeMillis()
        dao.recoverStaleUploading(
            staleBeforeEpochMs = startMs - STALE_UPLOADING_TIMEOUT_MS,
            nowEpochMs = startMs,
            recoveryNote = "上次后台上传中断，已重新排队（Relay 无幂等键，可能重复）",
        )

        val currentMode = container.settings.currentSettingsSnapshot().relayMode.name
        var processed = 0

        while (processed < MAX_ITEMS_PER_RUN &&
            System.currentTimeMillis() - startMs < MAX_BATCH_DURATION_MS
        ) {
            val now = System.currentTimeMillis()
            val claimed = dao.claimNextPending(now) ?: break
            processed += 1

            // Safety guard: never auto-forward a draft created under a different transport mode.
            if (claimed.transportMode.isNotBlank() && claimed.transportMode != currentMode) {
                dao.markFailed(
                    id = claimed.id,
                    errorMessage = "当前传输模式已切换（草稿所属模式：${claimed.transportMode}），请确认后手动重试",
                    nowEpochMs = System.currentTimeMillis(),
                )
                continue
            }

            try {
                val receipt = container.currentTransport().push(
                    PushCapture(
                        captureId = claimed.id,
                        kind = claimed.kind,
                        text = claimed.text,
                        url = claimed.url,
                        sourceApp = claimed.sourceApp,
                        localImagePath = claimed.localImagePath,
                        imageMime = claimed.imageMime,
                    ),
                )
                dao.markSynced(
                    id = claimed.id,
                    remoteId = receipt.remoteId,
                    nowEpochMs = System.currentTimeMillis(),
                )
            } catch (httpEx: RelayHttpException) {
                val failNow = System.currentTimeMillis()
                when {
                    httpEx.isAuthFailure -> {
                        dao.markFailed(claimed.id, httpEx.message ?: "鉴权失败（401）", failNow)
                        return Result.failure()
                    }
                    httpEx.isTerminalClientError -> {
                        dao.markFailed(claimed.id, httpEx.message ?: "请求被拒绝（${httpEx.statusCode}）", failNow)
                    }
                    httpEx.isRetryable && runAttemptCount < MAX_AUTO_RETRIES -> {
                        dao.revertToPending(claimed.id, httpEx.message, failNow)
                        return Result.retry()
                    }
                    else -> {
                        dao.markFailed(claimed.id, httpEx.message ?: "Relay 暂不可用", failNow)
                    }
                }
            } catch (securityEx: SecurityException) {
                dao.markFailed(
                    claimed.id,
                    securityEx.message ?: "安全校验未通过，已中止上传",
                    System.currentTimeMillis(),
                )
                return Result.failure()
            } catch (unsupportedEx: UnsupportedOperationException) {
                dao.markFailed(
                    claimed.id,
                    unsupportedEx.message ?: "当前传输模式暂不支持上传",
                    System.currentTimeMillis(),
                )
                return Result.failure()
            } catch (argEx: IllegalArgumentException) {
                dao.markFailed(
                    claimed.id,
                    argEx.message ?: "投递内容或配置无效",
                    System.currentTimeMillis(),
                )
            } catch (ioEx: IOException) {
                val failNow = System.currentTimeMillis()
                if (runAttemptCount < MAX_AUTO_RETRIES) {
                    dao.revertToPending(
                        claimed.id,
                        "网络波动，等待恢复后重试",
                        failNow,
                    )
                    return Result.retry()
                }
                dao.markFailed(
                    claimed.id,
                    ioEx.message ?: "网络连接失败，请稍后手动重试",
                    failNow,
                )
            }
        }

        if (dao.countPendingOnly() > 0) {
            WorkScheduler.enqueueContinuation(applicationContext)
        }
        return Result.success()
    }

    companion object {
        private const val MAX_ITEMS_PER_RUN = 10
        private const val MAX_BATCH_DURATION_MS = 120_000L
        private const val STALE_UPLOADING_TIMEOUT_MS = 5 * 60_000L
        private const val MAX_AUTO_RETRIES = 5
    }
}
