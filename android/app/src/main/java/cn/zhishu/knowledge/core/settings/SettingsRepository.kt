package cn.zhishu.knowledge.core.settings

import android.content.Context
import androidx.datastore.core.DataStore
import androidx.datastore.preferences.core.Preferences
import androidx.datastore.preferences.core.booleanPreferencesKey
import androidx.datastore.preferences.core.edit
import androidx.datastore.preferences.core.emptyPreferences
import androidx.datastore.preferences.core.stringPreferencesKey
import androidx.datastore.preferences.preferencesDataStore
import cn.zhishu.knowledge.core.crypto.TokenStore
import cn.zhishu.knowledge.core.model.AppSettings
import cn.zhishu.knowledge.core.model.RelayMode
import cn.zhishu.knowledge.core.model.ThemeMode
import cn.zhishu.knowledge.core.network.RelayUrl
import java.io.IOException
import java.util.UUID
import java.util.concurrent.atomic.AtomicReference
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.catch
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.flow.map
import kotlinx.coroutines.flow.onEach

private val Context.zhishuSettingsDataStore: DataStore<Preferences> by preferencesDataStore(
    name = "zhishu_app_settings",
)

class SettingsRepository(
    context: Context,
    private val tokenStore: TokenStore,
    private val dataStore: DataStore<Preferences> = context.applicationContext.zhishuSettingsDataStore,
) {
    private val appContext = context.applicationContext
    private val metaPrefs = appContext.getSharedPreferences(META_PREFS_NAME, Context.MODE_PRIVATE)

    private val cachedDeviceId: String = loadOrInitDeviceId()
    private val snapshotRef = AtomicReference(loadInitialSnapshot())

    val settingsFlow: Flow<AppSettings> = dataStore.data
        .catch { exception ->
            if (exception is IOException) {
                emit(emptyPreferences())
            } else {
                throw exception
            }
        }
        .map { prefs ->
            val mode = prefs[KEY_RELAY_MODE]?.let(::parseRelayMode)
                ?: snapshotRef.get().relayMode
            val baseUrl = prefs[KEY_RELAY_BASE_URL]
                ?: snapshotRef.get().relayBaseUrl
            val theme = prefs[KEY_THEME_MODE]?.let(::parseThemeMode)
                ?: ThemeMode.FOLLOW_SYSTEM
            val hideEnt = prefs[KEY_HIDE_ENTERTAINMENT] ?: true
            val deviceId = prefs[KEY_DEVICE_ID]?.takeIf { it.isNotBlank() } ?: cachedDeviceId
            AppSettings(
                relayMode = mode,
                relayBaseUrl = baseUrl,
                themeMode = theme,
                hideEntertainment = hideEnt,
                deviceId = deviceId,
            )
        }
        .onEach { updated ->
            snapshotRef.set(updated)
        }

    suspend fun currentSettings(): AppSettings {
        val resolved = settingsFlow.first()
        snapshotRef.set(resolved)
        return resolved
    }

    fun currentSettingsSnapshot(): AppSettings = snapshotRef.get()

    fun getOrCreateDeviceId(): String = cachedDeviceId

    suspend fun saveRelayConfig(
        mode: RelayMode,
        baseUrl: String,
        token: String?,
    ) {
        val normalizedUrl = normalizeBaseUrlForStorage(baseUrl)
        if (token != null) {
            if (token.isBlank()) {
                tokenStore.clearToken()
            } else {
                tokenStore.saveToken(token.trim())
            }
        }
        metaPrefs.edit()
            .putString(META_RELAY_MODE, mode.name)
            .putString(META_RELAY_BASE_URL, normalizedUrl)
            .putString(META_DEVICE_ID, cachedDeviceId)
            .apply()

        dataStore.edit { prefs ->
            prefs[KEY_RELAY_MODE] = mode.name
            prefs[KEY_RELAY_BASE_URL] = normalizedUrl
            prefs[KEY_DEVICE_ID] = cachedDeviceId
        }

        val prev = snapshotRef.get()
        snapshotRef.set(
            prev.copy(
                relayMode = mode,
                relayBaseUrl = normalizedUrl,
                deviceId = cachedDeviceId,
            ),
        )
    }

    suspend fun saveThemeMode(themeMode: ThemeMode) {
        dataStore.edit { prefs ->
            prefs[KEY_THEME_MODE] = themeMode.name
            prefs[KEY_DEVICE_ID] = cachedDeviceId
        }
        snapshotRef.set(snapshotRef.get().copy(themeMode = themeMode))
    }

    suspend fun saveHideEntertainment(hide: Boolean) {
        dataStore.edit { prefs ->
            prefs[KEY_HIDE_ENTERTAINMENT] = hide
            prefs[KEY_DEVICE_ID] = cachedDeviceId
        }
        snapshotRef.set(snapshotRef.get().copy(hideEntertainment = hide))
    }

    fun readToken(): String = tokenStore.readToken()

    fun hasToken(): Boolean = tokenStore.hasToken()

    fun clearToken() {
        tokenStore.clearToken()
    }

    fun savePairingSecret(secret: String) {
        tokenStore.savePairingSecret(secret)
    }

    fun readPairingSecret(): String = tokenStore.readPairingSecret()

    fun hasPairingSecret(): Boolean = tokenStore.hasPairingSecret()

    private fun loadOrInitDeviceId(): String {
        val existing = metaPrefs.getString(META_DEVICE_ID, null).orEmpty().trim()
        if (existing.isNotEmpty()) {
            return existing
        }
        val generated = UUID.randomUUID().toString()
        metaPrefs.edit().putString(META_DEVICE_ID, generated).apply()
        return generated
    }

    private fun loadInitialSnapshot(): AppSettings {
        val mode = metaPrefs.getString(META_RELAY_MODE, null)?.let(::parseRelayMode)
            ?: RelayMode.CLOUDFLARE
        val baseUrl = metaPrefs.getString(META_RELAY_BASE_URL, "").orEmpty()
        return AppSettings(
            relayMode = mode,
            relayBaseUrl = baseUrl,
            themeMode = ThemeMode.FOLLOW_SYSTEM,
            hideEntertainment = true,
            deviceId = cachedDeviceId,
        )
    }

    private fun normalizeBaseUrlForStorage(raw: String): String {
        val trimmed = raw.trim()
        if (trimmed.isEmpty()) {
            return ""
        }
        return runCatching { RelayUrl.normalizeBaseUrl(trimmed, requireHttps = true) }
            .getOrElse { trimmed.trimEnd('/') }
    }

    private fun parseRelayMode(value: String): RelayMode =
        RelayMode.entries.firstOrNull { it.name == value } ?: RelayMode.CLOUDFLARE

    private fun parseThemeMode(value: String): ThemeMode =
        ThemeMode.entries.firstOrNull { it.name == value } ?: ThemeMode.FOLLOW_SYSTEM

    companion object {
        private const val META_PREFS_NAME = "zhishu_settings_meta_cache"
        private const val META_DEVICE_ID = "device_id"
        private const val META_RELAY_MODE = "relay_mode"
        private const val META_RELAY_BASE_URL = "relay_base_url"

        private val KEY_RELAY_MODE = stringPreferencesKey("relay_mode")
        private val KEY_RELAY_BASE_URL = stringPreferencesKey("relay_base_url")
        private val KEY_THEME_MODE = stringPreferencesKey("theme_mode")
        private val KEY_HIDE_ENTERTAINMENT = booleanPreferencesKey("hide_entertainment")
        private val KEY_DEVICE_ID = stringPreferencesKey("device_id")
    }
}
