package cn.zhishu.knowledge.ui.schedule

import android.content.Context
import android.net.Uri
import androidx.lifecycle.ViewModel
import androidx.lifecycle.ViewModelProvider
import androidx.lifecycle.viewModelScope
import androidx.lifecycle.viewmodel.initializer
import androidx.lifecycle.viewmodel.viewModelFactory
import cn.zhishu.knowledge.AppContainer
import cn.zhishu.knowledge.core.model.RelayMode
import cn.zhishu.knowledge.core.model.ScheduleItem
import cn.zhishu.knowledge.core.schedule.IcsExporter
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.collectLatest
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import java.time.LocalTime
import java.time.ZoneId
import java.time.format.DateTimeFormatter

class ScheduleViewModel(
    private val container: AppContainer,
) : ViewModel() {

    private val _uiState = MutableStateFlow(ScheduleUiState())
    val uiState: StateFlow<ScheduleUiState> = _uiState.asStateFlow()

    private val syncTimeFmt = DateTimeFormatter.ofPattern("HH:mm:ss")

    init {
        viewModelScope.launch {
            var lastConfigKey: String? = null
            container.settings.settingsFlow.collectLatest { settings ->
                val hasToken = container.settings.hasToken()
                _uiState.update { it.copy(relayMode = settings.relayMode) }
                val configKey = "${settings.relayMode}|${settings.relayBaseUrl}|$hasToken"
                if (configKey != lastConfigKey) {
                    lastConfigKey = configKey
                    refresh(isUserRefresh = false)
                }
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
                        status = ScheduleStatus.MODE_UNAVAILABLE,
                        isRefreshing = false,
                        errorMessage = null,
                    )
                }
                return@launch
            }

            if (currentSettings.relayBaseUrl.isBlank() || !hasToken) {
                _uiState.update {
                    it.copy(
                        status = ScheduleStatus.UNCONFIGURED,
                        isRefreshing = false,
                        items = emptyList(),
                        errorMessage = null,
                    )
                }
                return@launch
            }

            val hasExisting = _uiState.value.items.isNotEmpty()
            _uiState.update {
                it.copy(
                    status = if (hasExisting) ScheduleStatus.READY else ScheduleStatus.LOADING,
                    isRefreshing = isUserRefresh || hasExisting,
                    errorMessage = null,
                )
            }

            try {
                val items = container.fetchSchedule()
                val syncedAt = LocalTime.now(ZoneId.systemDefault()).format(syncTimeFmt)
                _uiState.update {
                    it.copy(
                        status = ScheduleStatus.READY,
                        isRefreshing = false,
                        items = items,
                        lastSyncedAtText = syncedAt,
                        errorMessage = null,
                    )
                }
            } catch (ce: CancellationException) {
                throw ce
            } catch (t: Throwable) {
                val msg = formatError(t)
                _uiState.update {
                    it.copy(
                        status = if (it.items.isNotEmpty()) ScheduleStatus.READY else ScheduleStatus.ERROR,
                        isRefreshing = false,
                        errorMessage = msg,
                    )
                }
            }
        }
    }

    fun selectFilter(filter: ScheduleKindFilter) {
        _uiState.update { it.copy(kindFilter = filter) }
    }

    fun focusItem(id: String) {
        _uiState.update { it.copy(focusedItemId = id) }
    }

    fun exportAllToIcs(
        context: Context,
        onReady: (Uri) -> Unit,
        onError: (String) -> Unit,
    ) {
        exportToIcs(context, _uiState.value.items, onReady, onError)
    }

    /** Exports an explicit subset (e.g. the single previewed item) through the same IcsExporter. */
    fun exportToIcs(
        context: Context,
        items: List<ScheduleItem>,
        onReady: (Uri) -> Unit,
        onError: (String) -> Unit,
    ) {
        if (items.isEmpty()) {
            onError("当前没有可导出的日程条目")
            return
        }
        if (_uiState.value.isExportingIcs) return

        _uiState.update { it.copy(isExportingIcs = true) }
        viewModelScope.launch {
            try {
                val uri = withContext(Dispatchers.IO) {
                    IcsExporter.writeShareableIcs(context.applicationContext, items)
                }
                _uiState.update { it.copy(isExportingIcs = false) }
                onReady(uri)
            } catch (ce: CancellationException) {
                throw ce
            } catch (t: Throwable) {
                _uiState.update { it.copy(isExportingIcs = false) }
                onError("导出 .ics 失败：${t.message ?: "请稍后重试"}")
            }
        }
    }

    private fun formatError(t: Throwable): String {
        val raw = t.message.orEmpty()
        return when {
            raw.contains("401") || raw.contains("Unauthorized", ignoreCase = true) ->
                "API Token 无效（401），请前往「连接设置」检查"
            raw.contains("timeout", ignoreCase = true) ->
                "获取群日程超时，请稍后重试"
            raw.isNotBlank() -> "拉取日程失败：$raw"
            else -> "无法拉取群日程，请检查网络与 Relay 配置"
        }
    }

    companion object {
        fun factory(container: AppContainer): ViewModelProvider.Factory = viewModelFactory {
            initializer { ScheduleViewModel(container) }
        }
    }
}
