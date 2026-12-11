package cn.zhishu.knowledge.ui.schedule

import cn.zhishu.knowledge.core.model.ScheduleItem
import cn.zhishu.knowledge.ui.components.SafeUrlHelper
import java.time.Instant

/**
 * Pure time-overlap detector for formal events. Prep tasks are deadlines, not blocks of time,
 * so they never conflict. Events without a clock time (date-only) are skipped to avoid
 * false alarms. A missing end time defaults to 1 hour, matching the system-calendar insert intent.
 */
object ScheduleConflicts {
    private const val DEFAULT_DURATION_SECONDS = 60L * 60L

    private data class Span(val item: ScheduleItem, val start: Instant, val end: Instant)

    /** Returns `itemId -> other events that overlap it` (only items that actually conflict). */
    fun detect(items: List<ScheduleItem>): Map<String, List<ScheduleItem>> {
        val spans = items.mapNotNull { toSpan(it) }
        if (spans.size < 2) return emptyMap()

        val result = LinkedHashMap<String, MutableList<ScheduleItem>>()
        for (i in spans.indices) {
            for (j in i + 1 until spans.size) {
                val a = spans[i]
                val b = spans[j]
                if (a.start < b.end && b.start < a.end) {
                    result.getOrPut(a.item.id) { mutableListOf() }.add(b.item)
                    result.getOrPut(b.item.id) { mutableListOf() }.add(a.item)
                }
            }
        }
        return result
    }

    private fun toSpan(item: ScheduleItem): Span? {
        if (item.isPrepTask) return null
        val rawStart = item.startAt.ifBlank { item.dueAt }.trim()
        if (rawStart.length <= 10) return null // date-only, no clock time
        val start = SafeUrlHelper.parseFlexibleDateTime(rawStart)?.toInstant() ?: return null
        val parsedEnd = SafeUrlHelper.parseFlexibleDateTime(item.endAt)?.toInstant()
        val end = parsedEnd?.takeIf { it.isAfter(start) } ?: start.plusSeconds(DEFAULT_DURATION_SECONDS)
        return Span(item, start, end)
    }
}
