package cn.zhishu.knowledge.core.schedule

import cn.zhishu.knowledge.core.model.ScheduleItem
import java.nio.charset.StandardCharsets
import java.time.Instant
import java.time.ZoneId
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class IcsExporterTest {

    @Test
    fun `escapeIcsText escapes backslash semicolon comma and newlines per RFC 5545`() {
        val raw = "路径C:\\Docs; 议题A, 议题B\r\n第二行\n第三行"
        val escaped = IcsExporter.escapeIcsText(raw)
        assertEquals("路径C:\\\\Docs\\; 议题A\\, 议题B\\n第二行\\n第三行", escaped)
    }

    @Test
    fun `buildIcsContent uses strict CRLF and formats event and prep_task while skipping undated items`() {
        val items = listOf(
            ScheduleItem(
                id = "evt-001",
                kind = "event",
                title = "知枢周会; 架构, 联调",
                startAt = "2026-12-12T14:00:00",
                endAt = "",
                location = "A座\\302, 会议室",
                notes = "带上测试机\n检查 R8 包体",
                sourceGroup = "核心研发群",
            ),
            ScheduleItem(
                id = "task-002",
                kind = "prep_task",
                title = "准备发布清单",
                dueAt = "2026-12-13T18:30:00",
                sourceGroup = "产品群",
            ),
            ScheduleItem(
                id = "undated-003",
                kind = "event",
                title = "待定时间事项",
                startAt = "",
            ),
        )

        val ics = IcsExporter.buildIcsContent(
            items = items,
            dtStamp = Instant.parse("2026-12-10T12:00:00Z"),
            zoneId = ZoneId.of("Asia/Shanghai"),
        )

        assertTrue(ics.startsWith("BEGIN:VCALENDAR\r\n"))
        assertTrue(ics.endsWith("END:VCALENDAR\r\n"))
        // Every newline must be CRLF; zero bare LF allowed.
        val withoutCrlf = ics.replace("\r\n", "")
        assertFalse(withoutCrlf.contains('\n'))
        assertFalse(withoutCrlf.contains('\r'))

        val unfolded = ics.replace("\r\n ", "")
        assertTrue(unfolded.contains("PRODID:-//KHub//Secretary//CN"))
        assertTrue(unfolded.contains("UID:evt-001@zhishu.local"))
        assertTrue(unfolded.contains("DTSTART:20261212T140000"))
        // Missing endAt defaults to +1 hour
        assertTrue(unfolded.contains("DTEND:20261212T150000"))
        assertTrue(unfolded.contains("SUMMARY:知枢周会\\; 架构\\, 联调"))
        assertTrue(unfolded.contains("LOCATION:A座\\\\302\\, 会议室"))
        assertTrue(unfolded.contains("DESCRIPTION:来源: 核心研发群\\n带上测试机\\n检查 R8 包体"))

        assertTrue(unfolded.contains("UID:task-002@zhishu.local"))
        assertTrue(unfolded.contains("DTSTART:20261213T183000"))
        assertTrue(unfolded.contains("SUMMARY:[准备事项] 准备发布清单"))

        // Item without a valid timestamp must be skipped instead of fabricating current time.
        assertFalse(unfolded.contains("undated-003"))
    }

    @Test
    fun `foldLineUtf8 keeps every physical line within 75 UTF-8 octets without splitting Chinese chars`() {
        val longLine = "SUMMARY:" + "知枢知识库日程导出测试内容".repeat(6)
        val folded = IcsExporter.foldLineUtf8(longLine)

        val physicalLines = folded.split("\r\n")
        assertTrue(physicalLines.size > 1)
        physicalLines.forEach { segment ->
            val octets = segment.toByteArray(StandardCharsets.UTF_8).size
            assertTrue("Segment exceeded 75 octets: $octets", octets <= 75)
        }
        // Unfolding must restore the exact original string cleanly.
        assertEquals(longLine, folded.replace("\r\n ", ""))
    }
}
