package cn.zhishu.knowledge.core.db

import android.content.Context
import androidx.room.Database
import androidx.room.Room
import androidx.room.RoomDatabase
import androidx.room.TypeConverter
import androidx.room.TypeConverters

class ZhishuTypeConverters {
    @TypeConverter
    fun fromSyncState(state: CaptureSyncState): String = state.name

    @TypeConverter
    fun toSyncState(value: String): CaptureSyncState =
        CaptureSyncState.entries.firstOrNull { it.name == value } ?: CaptureSyncState.FAILED
}

@Database(
    entities = [PendingCaptureEntity::class],
    version = 1,
    exportSchema = true,
)
@TypeConverters(ZhishuTypeConverters::class)
abstract class ZhishuDatabase : RoomDatabase() {
    abstract fun pendingCaptureDao(): PendingCaptureDao

    companion object {
        private const val DATABASE_NAME = "zhishu_knowledge.db"

        fun build(context: Context): ZhishuDatabase =
            Room.databaseBuilder(
                context.applicationContext,
                ZhishuDatabase::class.java,
                DATABASE_NAME,
            ).build()
    }
}
