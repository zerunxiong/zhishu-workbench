package cn.zhishu.knowledge.core.network

import android.content.Context
import coil3.ImageLoader
import coil3.disk.DiskCache
import coil3.memory.MemoryCache
import coil3.network.okhttp.OkHttpNetworkFetcherFactory
import java.io.File
import okhttp3.OkHttpClient
import okio.Path.Companion.toOkioPath

/**
 * Builds the shared Coil 3 [ImageLoader] with an explicit [OkHttpNetworkFetcherFactory]
 * backed by the authenticated Relay [OkHttpClient].
 *
 * Explicit registration guarantees Release R8 shrinking never strips the network fetcher
 * and ensures protected `/api/asset/{id}` thumbnails carry the Relay Bearer header.
 */
class RelayImageLoaderFactory(
    private val context: Context,
    private val okHttpClient: OkHttpClient,
) {
    fun create(): ImageLoader {
        val appContext = context.applicationContext
        val diskCacheDir = File(appContext.cacheDir, IMAGE_CACHE_DIR_NAME)
        return ImageLoader.Builder(appContext)
            .components {
                add(OkHttpNetworkFetcherFactory(callFactory = { okHttpClient }))
            }
            .memoryCache {
                MemoryCache.Builder()
                    .maxSizePercent(appContext, MEMORY_CACHE_PERCENT)
                    .build()
            }
            .diskCache {
                DiskCache.Builder()
                    .directory(diskCacheDir.toOkioPath())
                    .maxSizeBytes(DISK_CACHE_MAX_BYTES)
                    .build()
            }
            .build()
    }

    companion object {
        private const val IMAGE_CACHE_DIR_NAME = "image_cache"
        private const val MEMORY_CACHE_PERCENT = 0.20
        private const val DISK_CACHE_MAX_BYTES = 64L * 1024L * 1024L
    }
}
