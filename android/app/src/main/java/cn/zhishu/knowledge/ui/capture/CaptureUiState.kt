package cn.zhishu.knowledge.ui.capture

import android.net.Uri
import cn.zhishu.knowledge.core.db.CaptureSyncState
import cn.zhishu.knowledge.core.db.PendingCaptureEntity

enum class QueueFilter(val label: String) {
    ALL("全部"),
    ACTIVE("待上传"),
    FAILED("失败"),
    SYNCED("已受理"),
}

data class CaptureUiState(
    val textInput: String = "",
    val urlInput: String = "",
    val selectedImageUri: Uri? = null,
    val detectedClipboardUrl: String? = null,
    val detectedClipboardText: String? = null,
    val isSubmitting: Boolean = false,
    val isRelayReady: Boolean = false,
    val queueFilter: QueueFilter = QueueFilter.ALL,
    val items: List<PendingCaptureEntity> = emptyList(),
    val pendingDeleteItem: PendingCaptureEntity? = null,
) {
    val canSubmit: Boolean
        get() = !isSubmitting && (
            textInput.isNotBlank() ||
                urlInput.isNotBlank() ||
                selectedImageUri != null
            )

    val failedCount: Int
        get() = items.count { it.syncState == CaptureSyncState.FAILED }

    val syncedCount: Int
        get() = items.count { it.syncState == CaptureSyncState.SYNCED }

    val activeCount: Int
        get() = items.count {
            it.syncState == CaptureSyncState.PENDING || it.syncState == CaptureSyncState.UPLOADING
        }

    val filteredItems: List<PendingCaptureEntity>
        get() = when (queueFilter) {
            QueueFilter.ALL -> items
            QueueFilter.ACTIVE -> items.filter {
                it.syncState == CaptureSyncState.PENDING || it.syncState == CaptureSyncState.UPLOADING
            }
            QueueFilter.FAILED -> items.filter { it.syncState == CaptureSyncState.FAILED }
            QueueFilter.SYNCED -> items.filter { it.syncState == CaptureSyncState.SYNCED }
        }
}
