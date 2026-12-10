package cn.zhishu.knowledge.ui.settings

import cn.zhishu.knowledge.core.model.RelayMode
import cn.zhishu.knowledge.core.model.ThemeMode
import cn.zhishu.knowledge.core.network.RelayHealth

data class SettingsUiState(
    val selectedMode: RelayMode = RelayMode.CLOUDFLARE,
    val baseUrlInput: String = "",
    val baseUrlError: String? = null,
    val tokenInput: String = "",
    val tokenVisible: Boolean = false,
    val hasStoredToken: Boolean = false,
    val themeMode: ThemeMode = ThemeMode.FOLLOW_SYSTEM,
    val hideEntertainment: Boolean = true,
    val deviceId: String = "",
    val isSaving: Boolean = false,
    val isTestingConnection: Boolean = false,
    val isClearingCache: Boolean = false,
    val lastHealthResult: RelayHealth? = null,
    val healthError: String? = null,
) {
    val isSelectedModeUnavailable: Boolean
        get() = selectedMode == RelayMode.LAN_DIRECT || selectedMode == RelayMode.COMMERCIAL_CLOUD
}
