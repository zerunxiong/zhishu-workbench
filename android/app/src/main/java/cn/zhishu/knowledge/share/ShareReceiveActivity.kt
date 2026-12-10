package cn.zhishu.knowledge.share

import android.content.Intent
import android.os.Bundle
import android.widget.Toast
import androidx.activity.ComponentActivity
import androidx.lifecycle.lifecycleScope
import cn.zhishu.knowledge.ZhishuApplication
import cn.zhishu.knowledge.core.db.CaptureSyncState
import kotlinx.coroutines.launch

/**
 * Lightweight system share-sheet entry point.
 *
 * Copies all shared `content://` image streams into app-private storage (`filesDir/pending_uploads/`)
 * inside the active Activity lifecycle before finishing, writes them into the Room offline queue,
 * schedules WorkManager, and returns control to the caller app without interruption.
 */
class ShareReceiveActivity : ComponentActivity() {

    private var handlingIntent = false

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        handleIncomingIntent(intent)
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        setIntent(intent)
        handleIncomingIntent(intent)
    }

    private fun handleIncomingIntent(incoming: Intent?) {
        if (handlingIntent) return
        val referrerPkg = referrer?.host
        val draft = ShareIntentParser.parse(incoming, referrerPackage = referrerPkg)
        if (draft == null || draft.isEmpty) {
            Toast.makeText(applicationContext, "未检测到可保存的分享内容", Toast.LENGTH_SHORT).show()
            finishQuietly()
            return
        }

        handlingIntent = true
        val app = application as ZhishuApplication
        val repository = app.container.captures

        lifecycleScope.launch {
            var failedCount = 0
            try {
                if (draft.imageUris.isNotEmpty()) {
                    draft.imageUris.forEachIndexed { index, uri ->
                        val entity = repository.enqueueWithImageUri(
                            context = this@ShareReceiveActivity,
                            imageUri = uri,
                            text = if (index == 0) draft.text else "",
                            url = if (index == 0) draft.url else "",
                            sourceApp = draft.sourceApp,
                        )
                        if (entity.syncState == CaptureSyncState.FAILED) {
                            failedCount += 1
                        }
                    }
                } else {
                    repository.enqueueTextOrLink(
                        text = draft.text,
                        url = draft.url,
                        sourceApp = draft.sourceApp,
                    )
                }

                val message = if (failedCount > 0) {
                    "已保存草稿，其中 $failedCount 张图片导入失败，请在快录队列查看"
                } else {
                    "已加入知枢上传队列"
                }
                Toast.makeText(applicationContext, message, Toast.LENGTH_SHORT).show()
            } catch (_: Exception) {
                Toast.makeText(applicationContext, "保存分享内容失败，请重试", Toast.LENGTH_SHORT).show()
            } finally {
                handlingIntent = false
                finishQuietly()
            }
        }
    }

    private fun finishQuietly() {
        finishAndRemoveTask()
        @Suppress("DEPRECATION")
        overridePendingTransition(0, 0)
    }
}
