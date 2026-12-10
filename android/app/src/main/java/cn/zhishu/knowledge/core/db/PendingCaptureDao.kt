package cn.zhishu.knowledge.core.db

import androidx.room.Dao
import androidx.room.Insert
import androidx.room.OnConflictStrategy
import androidx.room.Query
import androidx.room.Transaction
import kotlinx.coroutines.flow.Flow

@Dao
interface PendingCaptureDao {

    @Query("SELECT * FROM pending_captures ORDER BY createdAtEpochMs DESC")
    fun observeAll(): Flow<List<PendingCaptureEntity>>

    @Query("SELECT COUNT(*) FROM pending_captures WHERE syncState != 'SYNCED'")
    fun observePendingCount(): Flow<Int>

    @Query("SELECT * FROM pending_captures WHERE id = :id LIMIT 1")
    suspend fun getById(id: String): PendingCaptureEntity?

    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun insert(entity: PendingCaptureEntity)

    @Query("SELECT * FROM pending_captures WHERE syncState = 'PENDING' ORDER BY createdAtEpochMs ASC LIMIT 1")
    suspend fun selectOldestPending(): PendingCaptureEntity?

    @Query(
        """
        UPDATE pending_captures
        SET syncState = 'UPLOADING', errorMessage = NULL, updatedAtEpochMs = :nowEpochMs
        WHERE id = :id AND syncState = 'PENDING'
        """,
    )
    suspend fun markUploadingIfPending(id: String, nowEpochMs: Long): Int

    @Transaction
    suspend fun claimNextPending(nowEpochMs: Long): PendingCaptureEntity? {
        val candidate = selectOldestPending() ?: return null
        val affected = markUploadingIfPending(candidate.id, nowEpochMs)
        if (affected != 1) {
            return null
        }
        return candidate.copy(
            syncState = CaptureSyncState.UPLOADING,
            errorMessage = null,
            updatedAtEpochMs = nowEpochMs,
        )
    }

    @Query(
        """
        UPDATE pending_captures
        SET syncState = 'SYNCED', remoteId = :remoteId, errorMessage = NULL, updatedAtEpochMs = :nowEpochMs
        WHERE id = :id
        """,
    )
    suspend fun markSynced(id: String, remoteId: String, nowEpochMs: Long)

    @Query(
        """
        UPDATE pending_captures
        SET syncState = 'FAILED', errorMessage = :errorMessage, updatedAtEpochMs = :nowEpochMs
        WHERE id = :id
        """,
    )
    suspend fun markFailed(id: String, errorMessage: String, nowEpochMs: Long)

    @Query(
        """
        UPDATE pending_captures
        SET syncState = 'PENDING', errorMessage = :errorMessage, updatedAtEpochMs = :nowEpochMs
        WHERE id = :id
        """,
    )
    suspend fun revertToPending(id: String, errorMessage: String?, nowEpochMs: Long)

    @Query(
        """
        UPDATE pending_captures
        SET syncState = 'PENDING', errorMessage = NULL, updatedAtEpochMs = :nowEpochMs
        WHERE id = :id AND syncState = 'FAILED'
        """,
    )
    suspend fun resetOneFailedToPending(id: String, nowEpochMs: Long): Int

    @Query(
        """
        UPDATE pending_captures
        SET syncState = 'PENDING', errorMessage = NULL, updatedAtEpochMs = :nowEpochMs
        WHERE syncState = 'FAILED'
        """,
    )
    suspend fun resetAllFailedToPending(nowEpochMs: Long): Int

    @Query(
        """
        UPDATE pending_captures
        SET syncState = 'PENDING', errorMessage = :recoveryNote, updatedAtEpochMs = :nowEpochMs
        WHERE syncState = 'UPLOADING' AND updatedAtEpochMs < :staleBeforeEpochMs
        """,
    )
    suspend fun recoverStaleUploading(
        staleBeforeEpochMs: Long,
        nowEpochMs: Long,
        recoveryNote: String,
    ): Int

    @Query("SELECT * FROM pending_captures WHERE syncState = 'SYNCED'")
    suspend fun getSynced(): List<PendingCaptureEntity>

    @Query("DELETE FROM pending_captures WHERE syncState = 'SYNCED'")
    suspend fun deleteSynced()

    @Query("DELETE FROM pending_captures WHERE id = :id")
    suspend fun deleteById(id: String)

    @Query("SELECT COUNT(*) FROM pending_captures WHERE syncState = 'PENDING'")
    suspend fun countPendingOnly(): Int
}
