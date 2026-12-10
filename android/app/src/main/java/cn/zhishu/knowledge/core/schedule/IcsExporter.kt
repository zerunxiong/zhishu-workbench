package cn.zhishu.knowledge.core.schedule

import android.content.Context
import android.net.Uri
import androidx.core.content.FileProvider
import cn.zhishu.knowledge.core.model.ScheduleItem
import java.io.File
import java.nio.charset.StandardCharsets
import java.time.Instant
import java.time.LocalDateTime
import java.time.ZoneId
import java.time.ZoneOffset
import java.time.format.DateTimeFormatter

object IcsExporter {
    private const val CRLF = "\r\n"
    private const val ICS_SUBDIR = "ics"
    private const val MAX_LINE_OCTETS = 75
    private val ICS_LOCAL_DT_FORMATTER: DateTimeFormatter =
        DateTimeFormatter.ofPattern("yyyyMMdd'T'HHmmss")
    private val ICS_UTC_DT_FORMATTER: DateTimeFormatter =
        DateTimeFormatter.ofPattern("yyyyMMdd'T'HHmmss'Z'")
    private val SAFE_UID_REGEX = Regex("[^a-zA-Z0-9._-]")

    fun buildIcsContent(items: List<ScheduleItem>): String =
        buildIcsContent(
            items = items,
            dtStamp = Instant.now(),
            zoneId = ZoneId.systemDefault(),
        )

    internal fun buildIcsContent(
        items: List<ScheduleItem>,
        dtStamp: Instant,
        zoneId: ZoneId,
    ): String {
        val dtStampStr = ICS_UTC_DT_FORMATTER.format(dtStamp.atOffset(ZoneOffset.UTC))
        val lines = mutableListOf(
            "BEGIN:VCALENDAR",
            "VERSION:2.0",
            "PRODID:-//KHub//Secretary//CN",
            "CALSCALE:GREGORIAN",
            "METHOD:PUBLISH",
        )

        for (item in items) {
            val primaryRaw = if (item.isPrepTask) {
                item.dueAt.ifBlank { item.startAt }
            } else {
                item.startAt.ifBlank { item.dueAt }
            }
            val parsedStart = ScheduleDateParser.parse(primaryRaw, zoneId) ?: continue
            val parsedEnd = ScheduleDateParser.parse(item.endAt, zoneId)
            val startDt: LocalDateTime = parsedStart.localDateTime
            val endDt: LocalDateTime = parsedEnd?.localDateTime
                ?.takeIf { it.isAfter(startDt) }
                ?: startDt.plusHours(1)

            val summaryText = if (item.isPrepTask) {
                "[准备事项] ${item.title.trim()}"
            } else {
                item.title.trim()
            }
            val descriptionText = buildEventDescription(item)
            val uidBase = SAFE_UID_REGEX.replace(item.id.trim(), "_").ifEmpty {
                "item_${summaryText.hashCode()}"
            }

            lines += "BEGIN:VEVENT"
            lines += "UID:$uidBase@zhishu.local"
            lines += "DTSTAMP:$dtStampStr"
            lines += "DTSTART:${ICS_LOCAL_DT_FORMATTER.format(startDt)}"
            lines += "DTEND:${ICS_LOCAL_DT_FORMATTER.format(endDt)}"
            lines += "SUMMARY:${escapeIcsText(summaryText)}"
            if (item.location.isNotBlank()) {
                lines += "LOCATION:${escapeIcsText(item.location.trim())}"
            }
            if (descriptionText.isNotBlank()) {
                lines += "DESCRIPTION:${escapeIcsText(descriptionText)}"
            }
            lines += "END:VEVENT"
        }

        lines += "END:VCALENDAR"
        return lines.joinToString(separator = CRLF, postfix = CRLF) { foldLineUtf8(it) }
    }

    fun writeShareableIcs(context: Context, items: List<ScheduleItem>): Uri {
        val icsContent = buildIcsContent(items)
        val exportDir = File(context.cacheDir, ICS_SUBDIR)
        if (!exportDir.exists()) {
            exportDir.mkdirs()
        }
        val fileName = "zhishu-schedule-${System.currentTimeMillis()}.ics"
        val outFile = File(exportDir, fileName)
        outFile.writeText(icsContent, StandardCharsets.UTF_8)
        val authority = "${context.packageName}.fileprovider"
        return FileProvider.getUriForFile(context, authority, outFile)
    }

    internal fun escapeIcsText(raw: String): String {
        val normalizedNewlines = raw.replace("\r\n", "\n").replace("\r", "\n")
        val sb = StringBuilder(normalizedNewlines.length + 16)
        for (ch in normalizedNewlines) {
            when (ch) {
                '\\' -> sb.append("\\\\")
                ';' -> sb.append("\\;")
                ',' -> sb.append("\\,")
                '\n' -> sb.append("\\n")
                else -> sb.append(ch)
            }
        }
        return sb.toString()
    }

    /**
     * Folds a single RFC-5545 content line so no segment exceeds 75 UTF-8 octets,
     * never splitting multi-byte UTF-8 code points across lines.
     */
    internal fun foldLineUtf8(line: String): String {
        if (line.toByteArray(StandardCharsets.UTF_8).size <= MAX_LINE_OCTETS) {
            return line
        }
        val result = StringBuilder(line.length + 16)
        var currentOctets = 0
        var i = 0
        while (i < line.length) {
            val codePoint = line.codePointAt(i)
            val charCount = Character.charCount(codePoint)
            val chunk = line.substring(i, i + charCount)
            val chunkBytes = chunk.toByteArray(StandardCharsets.UTF_8).size

            if (currentOctets + chunkBytes > MAX_LINE_OCTETS && currentOctets > 0) {
                result.append(CRLF)
                result.append(' ')
                currentOctets = 1
            }
            result.append(chunk)
            currentOctets += chunkBytes
            i += charCount
        }
        return result.toString()
    }

    private fun buildEventDescription(item: ScheduleItem): String = buildString {
        if (item.sourceGroup.isNotBlank()) {
            append("来源: ")
            append(item.sourceGroup.trim())
        }
        if (item.notes.isNotBlank()) {
            if (isNotEmpty()) append('\n')
            append(item.notes.trim())
        }
    }
}
