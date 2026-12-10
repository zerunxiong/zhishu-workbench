package cn.zhishu.knowledge

import android.app.Application
import cn.zhishu.knowledge.core.capture.ImageImportProcessor
import coil3.ImageLoader
import coil3.PlatformContext
import coil3.SingletonImageLoader
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.launch

class ZhishuApplication : Application(), SingletonImageLoader.Factory {

    val container: AppContainer by lazy { AppContainer(this) }

    private val appScope = CoroutineScope(SupervisorJob() + Dispatchers.IO)

    override fun onCreate() {
        super.onCreate()
        appScope.launch {
            ImageImportProcessor.cleanupOrphanPartFiles(this@ZhishuApplication)
        }
    }

    override fun newImageLoader(context: PlatformContext): ImageLoader = container.imageLoader
}
