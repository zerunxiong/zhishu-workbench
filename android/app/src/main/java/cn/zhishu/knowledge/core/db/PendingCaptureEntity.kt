package cn.zhishu.knowledge.core.db

import androidx.room.Entity
import androidx.room.PrimaryKey

@Entity(tableName = "pending_captures")
data class PendingCaptureEntity(
    @PrimaryKey val id: String,
    val kind: String,
    val text: String,
    val url: String,
    val sourceApp: String,
    val localImagePath: String?,
    val imageMime: String?,
    val syncState: CaptureSyncState,
    val remoteId: String?,
    val errorMessage: String?,
    val transportMode: String,
    val createdAtEpochMs: Long,
    val updatedAtEpochMs: Long,
)
