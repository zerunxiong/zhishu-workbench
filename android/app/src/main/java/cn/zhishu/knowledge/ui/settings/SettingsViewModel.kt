package cn.zhishu.knowledge.ui.settings

import android.util.Base64
import androidx.lifecycle.ViewModel
import androidx.lifecycle.ViewModelProvider
import androidx.lifecycle.viewModelScope
import androidx.lifecycle.viewmodel.initializer
import androidx.lifecycle.viewmodel.viewModelFactory
import cn.zhishu.knowledge.AppContainer
import cn.zhishu.knowledge.core.model.RelayMode
import cn.zhishu.knowledge.core.model.ThemeMode
import cn.zhishu.knowledge.ui.components.SafeUrlHelper
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.collectLatest
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch

class SettingsViewModel(
    private val container: AppContainer,
) : ViewModel() {

    private val _uiState = MutableStateFlow(SettingsUiState())
    val uiState: StateFlow<SettingsUiState> = _uiState.asStateFlow()

    private var initializedForm = false

    init {
        viewModelScope.launch {
            container.settings.settingsFlow.collectLatest { settings ->
                val storedTokenExists = container.settings.hasToken()
                _uiState.update { state ->
                    if (!initializedForm) {
                        initializedForm = true
                        state.copy(
                            selectedMode = settings.relayMode,
                            baseUrlInput = settings.relayBaseUrl,
                            hasStoredToken = storedTokenExists,
                            themeMode = settings.themeMode,
                            hideEntertainment = settings.hideEntertainment,
                            deviceId = settings.deviceId,
                        )
                    } else {
                        state.copy(
                            hasStoredToken = storedTokenExists,
                            themeMode = settings.themeMode,
                            hideEntertainment = settings.hideEntertainment,
                            deviceId = settings.deviceId,
                        )
                    }
                }
            }
        }
    }

    fun onSelectRelayMode(mode: RelayMode) {
        _uiState.update {
            it.copy(
                selectedMode = mode,
                lastHealthResult = null,
                healthError = null,
            )
        }
    }

    fun onBaseUrlChanged(value: String) {
        val error = if (value.isBlank()) null else SafeUrlHelper.validateRelayBaseUrl(value)
        _uiState.update {
            it.copy(
                baseUrlInput = value,
                baseUrlError = error,
                lastHealthResult = null,
                healthError = null,
            )
        }
    }

    fun onTokenChanged(value: String) {
        _uiState.update {
            it.copy(
                tokenInput = value,
                lastHealthResult = null,
                healthError = null,
            )
        }
    }

    fun toggleTokenVisibility() {
        _uiState.update { it.copy(tokenVisible = !it.tokenVisible) }
    }

    fun importPairingUri(raw: String, onMessage: (String) -> Unit) {
        val text = raw.trim()
        if (text.isEmpty()) {
            onMessage("请先粘贴桌面端生成的配对码")
            return
        }
        try {
            val encoded = when {
                text.contains("data=") -> text.substringAfter("data=").substringBefore("&")
                text.contains("pair=") -> text.substringAfter("pair=").substringBefore("&")
                else -> text
            }.trim()
            val decodedBytes = Base64.decode(encoded, Base64.URL_SAFE or Base64.NO_WRAP or Base64.NO_PADDING)
            val jsonText = String(decodedBytes, Charsets.UTF_8)
            val obj = org.json.JSONObject(jsonText)
            val url = (obj.optString("u").ifBlank { obj.optString("worker_url") }).trim().trimEnd('/')
            val token = (obj.optString("t").ifBlank { obj.optString("bearer_token") }).trim()
            val modeStr = (obj.optString("m").ifBlank { obj.optString("mode") }).trim().lowercase()
            if (url.isBlank() || token.isBlank()) {
                onMessage("配对码缺少有效的 Relay 地址或 Token")
                return
            }
            val urlErr = SafeUrlHelper.validateRelayBaseUrl(url)
            if (urlErr != null) {
                onMessage(urlErr)
                return
            }
            val mode = if (modeStr == "borrowed" || modeStr == "e2ee") RelayMode.BORROWED else RelayMode.CLOUDFLARE
            _uiState.update {
                it.copy(
                    selectedMode = mode,
                    baseUrlInput = url,
                    tokenInput = token,
                    baseUrlError = null,
                    lastHealthResult = null,
                    healthError = null,
                )
            }
            saveConfig(onMessage)
        } catch (_: Exception) {
            onMessage("配对码格式无效，请重新从桌面端复制")
        }
    }

    fun saveConfig(onMessage: (String) -> Unit) {
        val state = _uiState.value
        if (state.isSaving) return

        val normalizedUrl = state.baseUrlInput.trim().trimEnd('/')
        if (!state.isSelectedModeUnavailable) {
            val urlError = SafeUrlHelper.validateRelayBaseUrl(normalizedUrl)
            if (urlError != null) {
                _uiState.update { it.copy(baseUrlError = urlError) }
                onMessage(urlError)
                return
            }
            if (state.tokenInput.isBlank() && !state.hasStoredToken) {
                onMessage("首次连接请输入 API Token")
                return
            }
        }

        // Preserve existing Keystore token when tokenInput is left blank
        val tokenToSave: String? = state.tokenInput.trim().takeIf { it.isNotEmpty() }

        _uiState.update { it.copy(isSaving = true, baseUrlError = null) }
        viewModelScope.launch {
            try {
                container.settings.saveRelayConfig(
                    mode = state.selectedMode,
                    baseUrl = normalizedUrl,
                    token = tokenToSave,
                )
                val nowHasToken = container.settings.hasToken()
                _uiState.update {
                    it.copy(
                        isSaving = false,
                        baseUrlInput = normalizedUrl,
                        tokenInput = "",
                        tokenVisible = false,
                        hasStoredToken = nowHasToken,
                    )
                }
                onMessage(
                    if (state.isSelectedModeUnavailable) {
                        "已切换记录模式（该服务端尚未开放，暂不执行联网同步）"
                    } else if (tokenToSave == null) {
                        "配置已保存（原有 Keystore 密钥保持不变）"
                    } else {
                        "配置与新密钥已加密保存"
                    }
                )
            } catch (ce: CancellationException) {
                throw ce
            } catch (t: Throwable) {
                _uiState.update { it.copy(isSaving = false) }
                onMessage("保存失败：${t.message ?: "请重试"}")
            }
        }
    }

    fun testConnection(onMessage: (String) -> Unit) {
        val state = _uiState.value
        if (state.isTestingConnection) return

        if (state.isSelectedModeUnavailable) {
            _uiState.update {
                it.copy(
                    lastHealthResult = null,
                    healthError = "当前所选传输模式服务端尚未开放，暂不支持连接测试。",
                )
            }
            return
        }

        val normalizedUrl = state.baseUrlInput.trim().trimEnd('/')
        val urlError = SafeUrlHelper.validateRelayBaseUrl(normalizedUrl)
        if (urlError != null) {
            _uiState.update { it.copy(baseUrlError = urlError) }
            onMessage(urlError)
            return
        }
        if (state.tokenInput.isBlank() && !state.hasStoredToken) {
            onMessage("请先输入 API Token 再测试连接")
            return
        }

        val tokenToSave: String? = state.tokenInput.trim().takeIf { it.isNotEmpty() }

        _uiState.update {
            it.copy(
                isTestingConnection = true,
                baseUrlError = null,
                lastHealthResult = null,
                healthError = null,
            )
        }

        viewModelScope.launch {
            try {
                // Save current validated form first so container.testHealth() tests what the user sees
                container.settings.saveRelayConfig(
                    mode = state.selectedMode,
                    baseUrl = normalizedUrl,
                    token = tokenToSave,
                )
                val nowHasToken = container.settings.hasToken()
                val health = container.testHealth()
                _uiState.update {
                    it.copy(
                        isTestingConnection = false,
                        baseUrlInput = normalizedUrl,
                        tokenInput = "",
                        tokenVisible = false,
                        hasStoredToken = nowHasToken,
                        lastHealthResult = health,
                        healthError = if (!health.ok) {
                            health.message.ifBlank { "健康检查返回未就绪状态，请确认 Relay 服务与凭证" }
                        } else {
                            null
                        },
                    )
                }
            } catch (ce: CancellationException) {
                throw ce
            } catch (t: Throwable) {
                val friendly = formatHealthError(t)
                _uiState.update {
                    it.copy(
                        isTestingConnection = false,
                        lastHealthResult = null,
                        healthError = friendly,
                    )
                }
            }
        }
    }

    fun selectThemeMode(themeMode: ThemeMode) {
        _uiState.update { it.copy(themeMode = themeMode) }
        viewModelScope.launch {
            container.settings.saveThemeMode(themeMode)
        }
    }

    fun setHideEntertainment(hide: Boolean) {
        _uiState.update { it.copy(hideEntertainment = hide) }
        viewModelScope.launch {
            container.settings.saveHideEntertainment(hide)
        }
    }

    fun clearImageCache(onMessage: (String) -> Unit) {
        if (_uiState.value.isClearingCache) return
        _uiState.update { it.copy(isClearingCache = true) }
        viewModelScope.launch {
            runCatching { container.clearImageCache() }
                .onSuccess {
                    _uiState.update { it.copy(isClearingCache = false) }
                    onMessage("已清理本地图片缓存")
                }
                .onFailure { t ->
                    _uiState.update { it.copy(isClearingCache = false) }
                    onMessage("清理失败：${t.message ?: "请重试"}")
                }
        }
    }

    private fun formatHealthError(t: Throwable): String {
        val raw = t.message.orEmpty()
        return when {
            raw.contains("401") || raw.contains("Unauthorized", ignoreCase = true) ->
                "鉴权失败（401）：API Token 不匹配，请核对后重新输入"
            raw.contains("404") ->
                "接口不存在（404）：请检查 Relay 地址，不要末尾多加 /api"
            raw.contains("SSL", ignoreCase = true) || raw.contains("Cert", ignoreCase = true) ->
                "HTTPS 证书校验未通过，请检查域名 TLS 配置"
            raw.contains("UnknownHost", ignoreCase = true) || raw.contains("Unable to resolve", ignoreCase = true) ->
                "DNS 解析失败：无法访问该域名，请检查网络或拼写"
            raw.contains("timeout", ignoreCase = true) ->
                "连接超时：请检查网络通畅度或 Relay 节点状态"
            raw.isNotBlank() -> "测试失败：$raw"
            else -> "连接异常，请稍后重试"
        }
    }

    companion object {
        fun factory(container: AppContainer): ViewModelProvider.Factory = viewModelFactory {
            initializer { SettingsViewModel(container) }
        }
    }
}
