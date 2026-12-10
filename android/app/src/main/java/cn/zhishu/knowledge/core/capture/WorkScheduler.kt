package cn.zhishu.knowledge.core.capture

import android.content.Context
import androidx.work.BackoffPolicy
import androidx.work.Constraints
import androidx.work.ExistingWorkPolicy
import androidx.work.NetworkType
import androidx.work.OneTimeWorkRequestBuilder
import androidx.work.WorkManager
import androidx.work.workDataOf
import java.util.concurrent.TimeUnit

object WorkScheduler {
    const val UNIQUE_UPLOAD_WORK_NAME = "zhishu_capture_upload"
    const val KEY_TRIGGER = "trigger"

    fun enqueueUpload(
        context: Context,
        trigger: String = "capture",
        policy: ExistingWorkPolicy = ExistingWorkPolicy.KEEP,
    ) {
        val constraints = Constraints.Builder()
            .setRequiredNetworkType(NetworkType.CONNECTED)
            .build()

        val request = OneTimeWorkRequestBuilder<UploadCaptureWorker>()
            .setConstraints(constraints)
            .setBackoffCriteria(BackoffPolicy.EXPONENTIAL, 30L, TimeUnit.SECONDS)
            .setInputData(workDataOf(KEY_TRIGGER to trigger))
            .build()

        WorkManager.getInstance(context.applicationContext)
            .enqueueUniqueWork(UNIQUE_UPLOAD_WORK_NAME, policy, request)
    }

    fun enqueueContinuation(context: Context) {
        enqueueUpload(
            context = context,
            trigger = "continuation",
            policy = ExistingWorkPolicy.APPEND_OR_REPLACE,
        )
    }
}
