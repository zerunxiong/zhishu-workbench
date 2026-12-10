package cn.zhishu.knowledge.ui.feed

import cn.zhishu.knowledge.core.model.FeedCard
import cn.zhishu.knowledge.core.model.RelayMode

enum class FeedStatus {
    LOADING,
    UNCONFIGURED,
    MODE_UNAVAILABLE,
    READY,
    ERROR,
}

data class FeedUiState(
    val status: FeedStatus = FeedStatus.LOADING,
    val isRefreshing: Boolean = false,
    val relayMode: RelayMode = RelayMode.CLOUDFLARE,
    val relayBaseUrl: String = "",
    val allCards: List<FeedCard> = emptyList(),
    val selectedCategory: String? = null,
    val hideEntertainment: Boolean = true,
    val pendingCaptureCount: Int = 0,
    val todayScheduleCount: Int = 0,
    val totalScheduleCount: Int = 0,
    val lastSyncedAtText: String? = null,
    val errorMessage: String? = null,
    val selectedCard: FeedCard? = null,
) {
    val hiddenEntertainmentCount: Int
        get() = if (hideEntertainment) allCards.count { it.isEntertainment } else 0

    val visibleCards: List<FeedCard>
        get() = allCards.filter { card ->
            val passEntertainment = !hideEntertainment || !card.isEntertainment
            val passCategory = selectedCategory == null || card.category == selectedCategory
            passEntertainment && passCategory
        }
}
