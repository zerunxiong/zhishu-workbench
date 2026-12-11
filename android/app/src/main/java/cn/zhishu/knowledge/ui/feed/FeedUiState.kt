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
    /** Card shown in the modal detail sheet (narrow windows < 840dp). */
    val selectedCard: FeedCard? = null,
    /** Card highlighted in the landscape master/detail pane (>= 840dp). */
    val focusedCardId: String? = null,
    /** Local-only, optimistic triage state (kept for the app session, never written back to the relay). */
    val readIds: Set<String> = emptySet(),
    val archivedIds: Set<String> = emptySet(),
    val ignoredIds: Set<String> = emptySet(),
) {
    val hiddenEntertainmentCount: Int
        get() = if (hideEntertainment) allCards.count { it.isEntertainment } else 0

    val visibleCards: List<FeedCard>
        get() = allCards.filter { card ->
            val passEntertainment = !hideEntertainment || !card.isEntertainment
            val passCategory = selectedCategory == null || card.category == selectedCategory
            val passTriage = card.id !in archivedIds && card.id !in ignoredIds
            passEntertainment && passCategory && passTriage
        }

    /** Cards the user archived / ignored locally (can be restored in one tap). */
    val triagedCount: Int
        get() = allCards.count { it.id in archivedIds || it.id in ignoredIds }

    /** The card the wide-screen detail pane should show: focused one if still visible, else first. */
    val activeCard: FeedCard?
        get() {
            val visible = visibleCards
            return visible.firstOrNull { it.id == focusedCardId } ?: visible.firstOrNull()
        }

    fun isRead(id: String): Boolean = id in readIds
}
