package cn.zhishu.knowledge

import android.content.Context
import cn.zhishu.knowledge.core.capture.PendingCaptureRepository
import cn.zhishu.knowledge.core.crypto.Aes256GcmE2eeCipher
import cn.zhishu.knowledge.core.crypto.AndroidKeyStoreTokenStore
import cn.zhishu.knowledge.core.crypto.TokenStore
import cn.zhishu.knowledge.core.db.ZhishuDatabase
import cn.zhishu.knowledge.core.model.FeedCard
import cn.zhishu.knowledge.core.model.RelayMode
import cn.zhishu.knowledge.core.model.ScheduleItem
import cn.zhishu.knowledge.core.network.BearerAuthInterceptor
import cn.zhishu.knowledge.core.network.BorrowedRelayTransport
import cn.zhishu.knowledge.core.network.CloudflareRelayTransport
import cn.zhishu.knowledge.core.network.CommercialCloudTransport
import cn.zhishu.knowledge.core.network.LanDirectTransport
import cn.zhishu.knowledge.core.network.RelayHealth
import cn.zhishu.knowledge.core.network.RelayImageLoaderFactory
import cn.zhishu.knowledge.core.network.RelayTransport
import cn.zhishu.knowledge.core.network.ZhishuProtocolInterceptor
import cn.zhishu.knowledge.core.settings.SettingsRepository
import coil3.ImageLoader
import java.util.concurrent.TimeUnit
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import kotlinx.serialization.json.Json
import okhttp3.OkHttpClient

class AppContainer(context: Context) {
    private val appContext = context.applicationContext

    val tokenStore: TokenStore = AndroidKeyStoreTokenStore(appContext)
    val settings: SettingsRepository = SettingsRepository(appContext, tokenStore)
    val database: ZhishuDatabase = ZhishuDatabase.build(appContext)
    val json: Json = CloudflareRelayTransport.defaultRelayJson()

    val httpClient: OkHttpClient by lazy {
        OkHttpClient.Builder()
            .connectTimeout(15, TimeUnit.SECONDS)
            .readTimeout(30, TimeUnit.SECONDS)
            .writeTimeout(60, TimeUnit.SECONDS)
            .addInterceptor(
                ZhishuProtocolInterceptor(
                    baseUrlProvider = { settings.currentSettingsSnapshot().relayBaseUrl },
                    deviceIdProvider = { settings.getOrCreateDeviceId() },
                    requireHttps = true,
                ),
            )
            .addInterceptor(
                BearerAuthInterceptor(
                    baseUrlProvider = { settings.currentSettingsSnapshot().relayBaseUrl },
                    tokenProvider = { settings.readToken() },
                    requireHttps = true,
                ),
            )
            .build()
    }

    private val cloudflareTransport: CloudflareRelayTransport by lazy {
        CloudflareRelayTransport(
            baseUrlProvider = { settings.currentSettingsSnapshot().relayBaseUrl },
            httpClient = httpClient,
            json = json,
            requireHttps = true,
        )
    }

    private val borrowedTransport: BorrowedRelayTransport by lazy {
        BorrowedRelayTransport(
            baseUrlProvider = { settings.currentSettingsSnapshot().relayBaseUrl },
            pairingSecretProvider = { settings.readPairingSecret() },
            deviceIdProvider = { settings.getOrCreateDeviceId() },
            httpClient = httpClient,
            cipher = Aes256GcmE2eeCipher(),
            json = json,
            requireHttps = true,
        )
    }

    private val lanDirectTransport: LanDirectTransport by lazy { LanDirectTransport() }
    private val commercialCloudTransport: CommercialCloudTransport by lazy { CommercialCloudTransport() }

    val captures: PendingCaptureRepository by lazy {
        PendingCaptureRepository(
            context = appContext,
            dao = database.pendingCaptureDao(),
            settings = settings,
        )
    }

    val imageLoader: ImageLoader by lazy {
        RelayImageLoaderFactory(appContext, httpClient).create()
    }

    fun currentTransport(): RelayTransport = when (settings.currentSettingsSnapshot().relayMode) {
        RelayMode.CLOUDFLARE -> cloudflareTransport
        RelayMode.BORROWED -> borrowedTransport
        RelayMode.LAN_DIRECT -> lanDirectTransport
        RelayMode.COMMERCIAL_CLOUD -> commercialCloudTransport
    }

    suspend fun testHealth(): RelayHealth = currentTransport().health()

    suspend fun fetchFeed(): List<FeedCard> = currentTransport().feed()

    suspend fun fetchSchedule(): List<ScheduleItem> = currentTransport().schedule()

    suspend fun clearImageCache() {
        imageLoader.memoryCache?.clear()
        withContext(Dispatchers.IO) {
            imageLoader.diskCache?.clear()
        }
    }
}
