package cn.zhishu.knowledge.core.model

enum class ThemeMode {
    FOLLOW_SYSTEM,
    LIGHT,
    DARK,
}

enum class RelayMode {
    CLOUDFLARE,
    BORROWED,
    LAN_DIRECT,
    COMMERCIAL_CLOUD,
}

data class AppSettings(
    val relayMode: RelayMode = RelayMode.CLOUDFLARE,
    val relayBaseUrl: String = "",
    val themeMode: ThemeMode = ThemeMode.FOLLOW_SYSTEM,
    val hideEntertainment: Boolean = true,
    val deviceId: String = "",
)
