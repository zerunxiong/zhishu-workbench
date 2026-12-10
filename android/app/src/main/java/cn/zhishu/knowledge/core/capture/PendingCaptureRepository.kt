package cn.zhishu.knowledge.core.capture

import android.content.Context
import android.net.Uri
import androidx.work.ExistingWorkPolicy
import cn.zhishu.knowledge.core.db.CaptureSyncState
import cn.zhishu.knowledge.core.db.PendingCaptureDao
import cn.zhishu.knowledge.core.db.PendingCaptureEntity
import cn.zhishu.knowledge.core.settings.SettingsRepository
import cn.zhishu.knowledge.share.ShareIntentParser
import java.util.UUID
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.withContext

class PendingCaptureRepository(
    context: Context,
    private val dao: PendingCaptureDao,
    private val settings: SettingsRepository,
) {
    private val appContext = context.applicationContext

    fun observeAll(): Flow<List<PendingCaptureEntity>> = dao.observeAll()

    fun observePendingCount(): Flow<Int> = dao.observePendingCount()

    suspend fun enqueueTextOrLink(
        text: String,
        url: String,
        sourceApp: String = "android",
    ): PendingCaptureEntity = withContext(Dispatchers.IO) {
        val cleanText = text.trim()
        val extractedUrl = url.trim().ifEmpty { ShareIntentParser.extractFirstUrl(cleanText) }
        require(cleanText.isNotEmpty() || extractedUrl.isNotEmpty()) {
            "请至少输入一段文本或链接"
        }

        val now = System.currentTimeMillis()
        val resolvedSource = sourceApp.trim().ifEmpty {
            ShareIntentParser.inferSourceApp(cleanText, extractedUrl)
        }
        val kind = if (extractedUrl.isNotEmpty()) "link" else "text"
        val currentMode = settings.currentSettingsSnapshot().relayMode.name

        val entity = PendingCaptureEntity(
            id = UUID.randomUUID().toString(),
            kind = kind,
            text = cleanText,
            url = extractedUrl,
            sourceApp = resolvedSource,
            localImagePath = null,
            imageMime = null,
            syncState = CaptureSyncState.PENDING,
            remoteId = null,
            errorMessage = null,
            transportMode = currentMode,
            createdAtEpochMs = now,
            updatedAtEpochMs = now,
        )
        dao.insert(entity)
        WorkScheduler.enqueueUpload(appContext, trigger = "text_or_link")
        entity
    }

    suspend fun enqueueWithImageUri(
        context: Context,
        imageUri: Uri,
        text: String = "",
        url: String = "",
        sourceApp: String = "android",
    ): PendingCaptureEntity = withContext(Dispatchers.IO) {
        val captureId = UUID.randomUUID().toString()
        val now = System.currentTimeMillis()
        val cleanText = text.trim()
        val extractedUrl = url.trim().ifEmpty { ShareIntentParser.extractFirstUrl(cleanText) }
        val resolvedSource = sourceApp.trim().ifEmpty {
            ShareIntentParser.inferSourceApp(cleanText, extractedUrl)
        }
        val currentMode = settings.currentSettingsSnapshot().relayMode.name

        val importResult = runCatching {
            ImageImportProcessor.importFromUri(
                context = context,
                imageUri = imageUri,
                captureId = captureId,
            )
        }

        val entity = importResult.fold(
            onSuccess = { imported ->
                PendingCaptureEntity(
                    id = captureId,
                    kind = "image",
                    text = cleanText,
                    url = extractedUrl,
                    sourceApp = resolvedSource,
                    localImagePath = imported.localPath,
                    imageMime = imported.mimeType,
                    syncState = CaptureSyncState.PENDING,
                    remoteId = null,
                    errorMessage = null,
                    transportMode = currentMode,
                    createdAtEpochMs = now,
                    updatedAtEpochMs = now,
                )
            },
            onFailure = { error ->
                PendingCaptureEntity(
                    id = captureId,
                    kind = "image",
                    text = cleanText,
                    url = extractedUrl,
                    sourceApp = resolvedSource,
                    localImagePath = null,
                    imageMime = null,
                    syncState = CaptureSyncState.FAILED,
                    remoteId = null,
                    errorMessage = error.message ?: "图片导入失败",
                    transportMode = currentMode,
                    createdAtEpochMs = now,
                    updatedAtEpochMs = now,
                )
            },
        )

        dao.insert(entity)
        if (entity.syncState == CaptureSyncState.PENDING) {
            WorkScheduler.enqueueUpload(appContext, trigger = "image")
        }
        entity
    }

    suspend fun retryOne(captureId: String) = withContext(Dispatchers.IO) {
        val existing = dao.getById(captureId) ?: return@withContext
        val now = System.currentTimeMillis()
        val currentMode = settings.currentSettingsSnapshot().relayMode.name
        val updated = existing.copy(
            syncState = CaptureSyncState.PENDING,
            errorMessage = null,
            transportMode = currentMode,
            updatedAtEpochMs = now,
        )
        dao.insert(updated)
        WorkScheduler.enqueueUpload(
            context = appContext,
            trigger = "retry_one",
            policy = ExistingWorkPolicy.REPLACE,
        )
    }

    suspend fun retryAllFailed() = withContext(Dispatchers.IO) {
        val affected = dao.resetAllFailedToPending(System.currentTimeMillis())
        if (affected > 0) {
            WorkScheduler.enqueueUpload(
                context = appContext,
                trigger = "retry_all",
                policy = ExistingWorkPolicy.REPLACE,
            )
        }
    }

    suspend fun clearSynced() = withContext(Dispatchers.IO) {
        val synced = dao.getSynced()
        synced.forEach { ImageImportProcessor.deleteFileQuietly(it.localImagePath) }
        dao.deleteSynced()
    }

    suspend fun deleteOne(captureId: String) = withContext(Dispatchers.IO) {
        val existing = dao.getById(captureId)
        if (existing != null) {
            ImageImportProcessor.deleteFileQuietly(existing.localImagePath)
            dao.deleteById(captureId)
        }
    }
}
