package cn.zhishu.knowledge.ui.schedule

import cn.zhishu.knowledge.core.model.RelayMode
import cn.zhishu.knowledge.core.model.ScheduleItem

enum class ScheduleStatus {
    LOADING,
    UNCONFIGURED,
    MODE_UNAVAILABLE,
    READY,
    ERROR,
}

enum class ScheduleKindFilter(val label: String) {
    ALL("全部"),
    EVENTS("正式日程"),
    PREP_TASKS("准备事项"),
}

data class ScheduleUiState(
    val status: ScheduleStatus = ScheduleStatus.LOADING,
    val isRefreshing: Boolean = false,
    val isExportingIcs: Boolean = false,
    val relayMode: RelayMode = RelayMode.CLOUDFLARE,
    val items: List<ScheduleItem> = emptyList(),
    val kindFilter: ScheduleKindFilter = ScheduleKindFilter.ALL,
    val lastSyncedAtText: String? = null,
    val errorMessage: String? = null,
) {
    val eventCount: Int
        get() = items.count { !it.isPrepTask }

    val prepTaskCount: Int
        get() = items.count { it.isPrepTask }

    val visibleItems: List<ScheduleItem>
        get() = when (kindFilter) {
            ScheduleKindFilter.ALL -> items
            ScheduleKindFilter.EVENTS -> items.filter { !it.isPrepTask }
            ScheduleKindFilter.PREP_TASKS -> items.filter { it.isPrepTask }
        }
}
