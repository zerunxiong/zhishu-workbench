package cn.zhishu.knowledge.ui.feed

import androidx.lifecycle.ViewModel
import androidx.lifecycle.ViewModelProvider
import androidx.lifecycle.viewModelScope
import androidx.lifecycle.viewmodel.initializer
import androidx.lifecycle.viewmodel.viewModelFactory
import cn.zhishu.knowledge.AppContainer
import cn.zhishu.knowledge.core.model.FeedCard
import cn.zhishu.knowledge.core.model.RelayMode
import cn.zhishu.knowledge.core.model.ScheduleItem
import cn.zhishu.knowledge.ui.components.FeedCardAction
import cn.zhishu.knowledge.ui.components.SafeUrlHelper
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.async
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.collectLatest
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import java.time.LocalDate
import java.time.LocalTime
import java.time.ZoneId
import java.time.format.DateTimeFormatter

class FeedViewModel(
    private val container: AppContainer,
) : ViewModel() {

    private val _uiState = MutableStateFlow(FeedUiState())
    val uiState: StateFlow<FeedUiState> = _uiState.asStateFlow()

    private val syncTimeFmt = DateTimeFormatter.ofPattern("HH:mm:ss")

    init {
        observeSettings()
        observePendingCaptures()
    }

    private fun observeSettings() {
        viewModelScope.launch {
            var lastConfigKey: String? = null
            container.settings.settingsFlow.collectLatest { settings ->
                val hasToken = container.settings.hasToken()
                _uiState.update { state ->
                    state.copy(
                        relayMode = settings.relayMode,
                        relayBaseUrl = settings.relayBaseUrl,
                        hideEntertainment = settings.hideEntertainment,
                    )
                }
                val configKey = "${settings.relayMode}|${settings.relayBaseUrl}|$hasToken"
                if (configKey != lastConfigKey) {
                    lastConfigKey = configKey
                    refresh(isUserRefresh = false)
                }
            }
        }
    }

    private fun observePendingCaptures() {
        viewModelScope.launch {
            container.captures.observePendingCount().collectLatest { count ->
                _uiState.update { it.copy(pendingCaptureCount = count) }
            }
        }
    }

    fun refresh(isUserRefresh: Boolean = true) {
        viewModelScope.launch {
            val currentSettings = container.settings.currentSettings()
            val hasToken = container.settings.hasToken()

            if (currentSettings.relayMode == RelayMode.LAN_DIRECT ||
                currentSettings.relayMode == RelayMode.COMMERCIAL_CLOUD
            ) {
                _uiState.update {
                    it.copy(
                        status = FeedStatus.MODE_UNAVAILABLE,
                        isRefreshing = false,
                        errorMessage = null,
                    )
                }
                return@launch
            }

            if (currentSettings.relayBaseUrl.isBlank() || !hasToken) {
                _uiState.update {
                    it.copy(
                        status = FeedStatus.UNCONFIGURED,
                        isRefreshing = false,
                        allCards = emptyList(),
                        errorMessage = null,
                    )
                }
                return@launch
            }

            val hasExistingData = _uiState.value.allCards.isNotEmpty()
            _uiState.update { state ->
                state.copy(
                    status = if (hasExistingData) FeedStatus.READY else FeedStatus.LOADING,
                    isRefreshing = isUserRefresh || hasExistingData,
                    errorMessage = null,
                )
            }

            try {
                val (cards, schedules) = coroutineScope {
                    val feedDeferred = async { container.fetchFeed() }
                    val scheduleDeferred = async {
                        runCatching { container.fetchSchedule() }.getOrElse { emptyList() }
                    }
                    feedDeferred.await() to scheduleDeferred.await()
                }
                val todayCount = countTodaySchedules(schedules)
                val syncedText = LocalTime.now(ZoneId.systemDefault()).format(syncTimeFmt)
                _uiState.update { state ->
                    state.copy(
                        status = FeedStatus.READY,
                        isRefreshing = false,
                        allCards = cards,
                        todayScheduleCount = todayCount,
                        totalScheduleCount = schedules.size,
                        lastSyncedAtText = syncedText,
                        errorMessage = null,
                    )
                }
            } catch (ce: CancellationException) {
                throw ce
            } catch (t: Throwable) {
                val msg = formatFriendlyError(t)
                _uiState.update { state ->
                    state.copy(
                        status = if (state.allCards.isNotEmpty()) FeedStatus.READY else FeedStatus.ERROR,
                        isRefreshing = false,
                        errorMessage = msg,
                    )
                }
            }
        }
    }

    fun selectCategory(category: String?) {
        _uiState.update { it.copy(selectedCategory = category) }
    }

    fun toggleHideEntertainment() {
        val nextHide = !_uiState.value.hideEntertainment
        _uiState.update { it.copy(hideEntertainment = nextHide) }
        viewModelScope.launch {
            container.settings.saveHideEntertainment(nextHide)
        }
    }

    fun openDetail(card: FeedCard) {
        _uiState.update { it.copy(selectedCard = card, readIds = it.readIds + card.id) }
    }

    /** Wide-screen master/detail: highlight a card in the right-hand reading pane. */
    fun focusCard(card: FeedCard) {
        _uiState.update { it.copy(focusedCardId = card.id, readIds = it.readIds + card.id) }
    }

    /**
     * Optimistic, non-destructive triage: the UI state flips immediately. These flags are local to
     * this device session and are never written back to the relay (the screen says so honestly).
     */
    fun perform(action: FeedCardAction, card: FeedCard) {
        _uiState.update { state ->
            when (action) {
                FeedCardAction.MARK_READ -> state.copy(readIds = state.readIds + card.id)
                FeedCardAction.MARK_UNREAD -> state.copy(readIds = state.readIds - card.id)
                FeedCardAction.ARCHIVE -> state.copy(
                    archivedIds = state.archivedIds + card.id,
                    selectedCard = if (state.selectedCard?.id == card.id) null else state.selectedCard,
                )
                FeedCardAction.IGNORE -> state.copy(
                    ignoredIds = state.ignoredIds + card.id,
                    selectedCard = if (state.selectedCard?.id == card.id) null else state.selectedCard,
                )
            }
        }
    }

    fun undo(action: FeedCardAction, cardId: String) {
        _uiState.update { state ->
            when (action) {
                FeedCardAction.MARK_READ -> state.copy(readIds = state.readIds - cardId)
                FeedCardAction.MARK_UNREAD -> state.copy(readIds = state.readIds + cardId)
                FeedCardAction.ARCHIVE -> state.copy(archivedIds = state.archivedIds - cardId)
                FeedCardAction.IGNORE -> state.copy(ignoredIds = state.ignoredIds - cardId)
            }
        }
    }

    fun restoreTriaged() {
        _uiState.update { it.copy(archivedIds = emptySet(), ignoredIds = emptySet()) }
    }

    fun dismissDetail() {
        _uiState.update { it.copy(selectedCard = null) }
    }

    private fun countTodaySchedules(items: List<ScheduleItem>): Int {
        val today = LocalDate.now(ZoneId.systemDefault())
        return items.count { item ->
            val raw = if (item.isPrepTask) {
                item.dueAt.ifBlank { item.startAt }
            } else {
                item.startAt.ifBlank { item.dueAt }
            }
            SafeUrlHelper.parseFlexibleDateTime(raw)?.toLocalDate() == today
        }
    }

    private fun formatFriendlyError(t: Throwable): String {
        val raw = t.message.orEmpty()
        return when {
            raw.contains("401") || raw.contains("Unauthorized", ignoreCase = true) ->
                "API Token 校验未通过（401），请前往「连接设置」检查密钥"
            raw.contains("404") ->
                "未找到 Relay 接口（404），请确认基础地址未多填 /api"
            raw.contains("UnknownHost", ignoreCase = true) || raw.contains("Unable to resolve", ignoreCase = true) ->
                "无法解析 Relay 域名，请检查网络连接或服务器地址"
            raw.contains("timeout", ignoreCase = true) ->
                "连接 Relay 超时，请稍后下拉重试"
            raw.isNotBlank() -> "同步失败：$raw"
            else -> "暂时无法连接 Relay，请检查网络与连接设置"
        }
    }

    companion object {
        fun factory(container: AppContainer): ViewModelProvider.Factory = viewModelFactory {
            initializer { FeedViewModel(container) }
        }
    }
}
