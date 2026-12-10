package cn.zhishu.knowledge.core.schedule

import android.content.Intent
import android.provider.CalendarContract
import cn.zhishu.knowledge.core.model.ScheduleItem
import java.time.ZoneId

object CalendarIntentHelper {
    private const val DEFAULT_DURATION_MS: Long = 60L * 60L * 1000L

    fun buildInsertEventIntent(item: ScheduleItem): Intent {
        return buildInsertEventIntent(item, ZoneId.systemDefault())
    }

    internal fun buildInsertEventIntent(
        item: ScheduleItem,
        zoneId: ZoneId,
    ): Intent {
        val primaryRaw = if (item.isPrepTask) {
            item.dueAt.ifBlank { item.startAt }
        } else {
            item.startAt.ifBlank { item.dueAt }
        }
        val parsedStart = ScheduleDateParser.parse(primaryRaw, zoneId)
        val parsedEnd = ScheduleDateParser.parse(item.endAt, zoneId)

        val title = if (item.isPrepTask) {
            "【准备事项】${item.title.trim()}"
        } else {
            item.title.trim()
        }

        val description = buildDescription(item)

        return Intent(Intent.ACTION_INSERT).apply {
            data = CalendarContract.Events.CONTENT_URI
            putExtra(CalendarContract.Events.TITLE, title)
            if (item.location.isNotBlank()) {
                putExtra(CalendarContract.Events.EVENT_LOCATION, item.location.trim())
            }
            if (description.isNotBlank()) {
                putExtra(CalendarContract.Events.DESCRIPTION, description)
            }
            if (parsedStart != null) {
                val startMs = parsedStart.epochMillis
                val endMs = parsedEnd?.epochMillis?.takeIf { it > startMs }
                    ?: (startMs + DEFAULT_DURATION_MS)
                putExtra(CalendarContract.EXTRA_EVENT_BEGIN_TIME, startMs)
                putExtra(CalendarContract.EXTRA_EVENT_END_TIME, endMs)
            }
        }
    }

    private fun buildDescription(item: ScheduleItem): String = buildString {
        if (item.isPrepTask) {
            appendLine("类型：准备事项截止（本机日历提醒，不回写云端）")
        }
        if (item.sourceGroup.isNotBlank()) {
            appendLine("来源：${item.sourceGroup.trim()}")
        }
        if (item.notes.isNotBlank()) {
            append(item.notes.trim())
        }
    }.trim()
}
