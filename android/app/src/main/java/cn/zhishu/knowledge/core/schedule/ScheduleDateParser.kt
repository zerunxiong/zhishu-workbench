package cn.zhishu.knowledge.core.schedule

import java.time.Instant
import java.time.LocalDate
import java.time.LocalDateTime
import java.time.OffsetDateTime
import java.time.ZoneId
import java.time.ZonedDateTime
import java.time.format.DateTimeFormatter

data class ParsedScheduleTime(
    val epochMillis: Long,
    val localDateTime: LocalDateTime,
    val hasExplicitZone: Boolean,
)

object ScheduleDateParser {
    private val LOCAL_DATE_TIME_FORMATTERS = listOf(
        DateTimeFormatter.ISO_LOCAL_DATE_TIME,
        DateTimeFormatter.ofPattern("yyyy-MM-dd HH:mm:ss"),
        DateTimeFormatter.ofPattern("yyyy-MM-dd HH:mm"),
        DateTimeFormatter.ofPattern("yyyy/MM/dd HH:mm:ss"),
        DateTimeFormatter.ofPattern("yyyy/MM/dd HH:mm"),
    )

    private val LOCAL_DATE_FORMATTERS = listOf(
        DateTimeFormatter.ISO_LOCAL_DATE,
        DateTimeFormatter.ofPattern("yyyy/MM/dd"),
    )

    fun parse(
        raw: String?,
        zoneId: ZoneId = ZoneId.systemDefault(),
    ): ParsedScheduleTime? {
        val trimmed = raw?.trim().orEmpty()
        if (trimmed.isEmpty()) return null

        runCatching { OffsetDateTime.parse(trimmed) }.getOrNull()?.let { odt ->
            return ParsedScheduleTime(
                epochMillis = odt.toInstant().toEpochMilli(),
                localDateTime = odt.atZoneSameInstant(zoneId).toLocalDateTime(),
                hasExplicitZone = true,
            )
        }

        runCatching { ZonedDateTime.parse(trimmed) }.getOrNull()?.let { zdt ->
            return ParsedScheduleTime(
                epochMillis = zdt.toInstant().toEpochMilli(),
                localDateTime = zdt.withZoneSameInstant(zoneId).toLocalDateTime(),
                hasExplicitZone = true,
            )
        }

        runCatching { Instant.parse(trimmed) }.getOrNull()?.let { instant ->
            return ParsedScheduleTime(
                epochMillis = instant.toEpochMilli(),
                localDateTime = LocalDateTime.ofInstant(instant, zoneId),
                hasExplicitZone = true,
            )
        }

        for (formatter in LOCAL_DATE_TIME_FORMATTERS) {
            runCatching { LocalDateTime.parse(trimmed, formatter) }.getOrNull()?.let { ldt ->
                return ParsedScheduleTime(
                    epochMillis = ldt.atZone(zoneId).toInstant().toEpochMilli(),
                    localDateTime = ldt,
                    hasExplicitZone = false,
                )
            }
        }

        for (formatter in LOCAL_DATE_FORMATTERS) {
            runCatching { LocalDate.parse(trimmed, formatter) }.getOrNull()?.let { ld ->
                val ldt = ld.atTime(9, 0)
                return ParsedScheduleTime(
                    epochMillis = ldt.atZone(zoneId).toInstant().toEpochMilli(),
                    localDateTime = ldt,
                    hasExplicitZone = false,
                )
            }
        }

        return null
    }
}
