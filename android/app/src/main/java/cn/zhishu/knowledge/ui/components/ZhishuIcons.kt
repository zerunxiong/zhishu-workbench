package cn.zhishu.knowledge.ui.components

import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.StrokeJoin
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.graphics.vector.PathBuilder
import androidx.compose.ui.graphics.vector.path
import androidx.compose.ui.unit.dp

/**
 * Lightweight Lucide-inspired 24dp vector icon set (1.8dp stroke) so we never depend on
 * material-icons-extended and keep the release APK lean (< 15 MB target).
 */
object ZhishuIcons {

    val BentoGrid: ImageVector by lazy {
        strokeIcon("BentoGrid") {
            path(stroke = SolidColor(Color.Black), strokeLineWidth = 1.8f, strokeLineCap = StrokeCap.Round, strokeLineJoin = StrokeJoin.Round) {
                // Top-left large card
                moveTo(3.5f, 5.5f)
                quadTo(3.5f, 3.5f, 5.5f, 3.5f)
                lineTo(11f, 3.5f)
                quadTo(13f, 3.5f, 13f, 5.5f)
                lineTo(13f, 11f)
                quadTo(13f, 13f, 11f, 13f)
                lineTo(5.5f, 13f)
                quadTo(3.5f, 13f, 3.5f, 11f)
                close()
                // Top-right tall card
                moveTo(16f, 5.5f)
                quadTo(16f, 3.5f, 18f, 3.5f)
                lineTo(18.5f, 3.5f)
                quadTo(20.5f, 3.5f, 20.5f, 5.5f)
                lineTo(20.5f, 18.5f)
                quadTo(20.5f, 20.5f, 18.5f, 20.5f)
                lineTo(18f, 20.5f)
                quadTo(16f, 20.5f, 16f, 18.5f)
                close()
                // Bottom-left wide pill
                moveTo(3.5f, 17.5f)
                quadTo(3.5f, 16f, 5f, 16f)
                lineTo(11.5f, 16f)
                quadTo(13f, 16f, 13f, 17.5f)
                lineTo(13f, 19f)
                quadTo(13f, 20.5f, 11.5f, 20.5f)
                lineTo(5f, 20.5f)
                quadTo(3.5f, 20.5f, 3.5f, 19f)
                close()
            }
        }
    }

    val LinkChain: ImageVector by lazy {
        strokeIcon("LinkChain") {
            path(stroke = SolidColor(Color.Black), strokeLineWidth = 1.8f, strokeLineCap = StrokeCap.Round, strokeLineJoin = StrokeJoin.Round) {
                moveTo(10f, 13f)
                curveTo(10.43f, 13.57f, 10.98f, 14.05f, 11.61f, 14.4f)
                curveTo(12.88f, 15.1f, 14.47f, 14.87f, 15.5f, 13.84f)
                lineTo(18.5f, 10.84f)
                curveTo(20.16f, 9.18f, 20.16f, 6.49f, 18.5f, 4.83f)
                curveTo(16.84f, 3.17f, 14.15f, 3.17f, 12.49f, 4.83f)
                lineTo(10.77f, 6.55f)
                moveTo(14f, 11f)
                curveTo(13.57f, 10.43f, 13.02f, 9.95f, 12.39f, 9.6f)
                curveTo(11.12f, 8.9f, 9.53f, 9.13f, 8.5f, 10.16f)
                lineTo(5.5f, 13.16f)
                curveTo(3.84f, 14.82f, 3.84f, 17.51f, 5.5f, 19.17f)
                curveTo(7.16f, 20.83f, 9.85f, 20.83f, 11.51f, 19.17f)
                lineTo(13.22f, 17.46f)
            }
        }
    }

    val PhotoImage: ImageVector by lazy {
        strokeIcon("PhotoImage") {
            path(stroke = SolidColor(Color.Black), strokeLineWidth = 1.8f, strokeLineCap = StrokeCap.Round, strokeLineJoin = StrokeJoin.Round) {
                moveTo(5f, 3.5f)
                lineTo(19f, 3.5f)
                quadTo(20.5f, 3.5f, 20.5f, 5f)
                lineTo(20.5f, 19f)
                quadTo(20.5f, 20.5f, 19f, 20.5f)
                lineTo(5f, 20.5f)
                quadTo(3.5f, 20.5f, 3.5f, 19f)
                lineTo(3.5f, 5f)
                quadTo(3.5f, 3.5f, 5f, 3.5f)
                close()
                moveTo(3.5f, 16f)
                lineTo(8.5f, 11f)
                lineTo(13.5f, 16f)
                moveTo(12f, 14.5f)
                lineTo(15.5f, 11f)
                lineTo(20.5f, 16f)
            }
            path(fill = SolidColor(Color.Black)) {
                moveTo(9f, 8.5f)
                arcTo(1.2f, 1.2f, 0f, true, true, 6.6f, 8.5f)
                arcTo(1.2f, 1.2f, 0f, true, true, 9f, 8.5f)
                close()
            }
        }
    }

    val ClipboardPaste: ImageVector by lazy {
        strokeIcon("ClipboardPaste") {
            path(stroke = SolidColor(Color.Black), strokeLineWidth = 1.8f, strokeLineCap = StrokeCap.Round, strokeLineJoin = StrokeJoin.Round) {
                moveTo(9f, 4f)
                lineTo(15f, 4f)
                quadTo(16f, 4f, 16f, 5f)
                lineTo(16f, 6f)
                quadTo(16f, 7f, 15f, 7f)
                lineTo(9f, 7f)
                quadTo(8f, 7f, 8f, 6f)
                lineTo(8f, 5f)
                quadTo(8f, 4f, 9f, 4f)
                close()
                moveTo(16f, 5.5f)
                lineTo(18f, 5.5f)
                quadTo(19.5f, 5.5f, 19.5f, 7f)
                lineTo(19.5f, 19f)
                quadTo(19.5f, 20.5f, 18f, 20.5f)
                lineTo(6f, 20.5f)
                quadTo(4.5f, 20.5f, 4.5f, 19f)
                lineTo(4.5f, 7f)
                quadTo(4.5f, 5.5f, 6f, 5.5f)
                lineTo(8f, 5.5f)
                moveTo(8.5f, 12f)
                lineTo(15.5f, 12f)
                moveTo(8.5f, 16f)
                lineTo(13f, 16f)
            }
        }
    }

    val EyeOpen: ImageVector by lazy {
        strokeIcon("EyeOpen") {
            path(stroke = SolidColor(Color.Black), strokeLineWidth = 1.8f, strokeLineCap = StrokeCap.Round, strokeLineJoin = StrokeJoin.Round) {
                moveTo(2.5f, 12f)
                curveTo(4.5f, 7.8f, 8f, 5.5f, 12f, 5.5f)
                curveTo(16f, 5.5f, 19.5f, 7.8f, 21.5f, 12f)
                curveTo(19.5f, 16.2f, 16f, 18.5f, 12f, 18.5f)
                curveTo(8f, 18.5f, 4.5f, 16.2f, 2.5f, 12f)
                close()
                moveTo(14.5f, 12f)
                arcTo(2.5f, 2.5f, 0f, true, true, 9.5f, 12f)
                arcTo(2.5f, 2.5f, 0f, true, true, 14.5f, 12f)
                close()
            }
        }
    }

    val EyeOff: ImageVector by lazy {
        strokeIcon("EyeOff") {
            path(stroke = SolidColor(Color.Black), strokeLineWidth = 1.8f, strokeLineCap = StrokeCap.Round, strokeLineJoin = StrokeJoin.Round) {
                moveTo(3f, 3f)
                lineTo(21f, 21f)
                moveTo(10.6f, 5.7f)
                curveTo(11.06f, 5.57f, 11.52f, 5.5f, 12f, 5.5f)
                curveTo(16f, 5.5f, 19.5f, 7.8f, 21.5f, 12f)
                curveTo(20.6f, 13.8f, 19.4f, 15.3f, 17.9f, 16.4f)
                moveTo(6.2f, 7.5f)
                curveTo(4.6f, 8.6f, 3.4f, 10.2f, 2.5f, 12f)
                curveTo(4.5f, 16.2f, 8f, 18.5f, 12f, 18.5f)
                curveTo(13.2f, 18.5f, 14.3f, 18.3f, 15.3f, 17.9f)
            }
        }
    }

    val ShieldLock: ImageVector by lazy {
        strokeIcon("ShieldLock") {
            path(stroke = SolidColor(Color.Black), strokeLineWidth = 1.8f, strokeLineCap = StrokeCap.Round, strokeLineJoin = StrokeJoin.Round) {
                moveTo(12f, 3f)
                lineTo(19.5f, 6f)
                lineTo(19.5f, 11.8f)
                curveTo(19.5f, 16.3f, 16.3f, 19.8f, 12f, 21f)
                curveTo(7.7f, 19.8f, 4.5f, 16.3f, 4.5f, 11.8f)
                lineTo(4.5f, 6f)
                close()
                moveTo(9.5f, 12f)
                lineTo(11.3f, 13.8f)
                lineTo(15f, 10.1f)
            }
        }
    }

    val ExternalOpen: ImageVector by lazy {
        strokeIcon("ExternalOpen") {
            path(stroke = SolidColor(Color.Black), strokeLineWidth = 1.8f, strokeLineCap = StrokeCap.Round, strokeLineJoin = StrokeJoin.Round) {
                moveTo(14f, 4f)
                lineTo(20f, 4f)
                lineTo(20f, 10f)
                moveTo(20f, 4f)
                lineTo(11f, 13f)
                moveTo(18f, 13.5f)
                lineTo(18f, 18.5f)
                quadTo(18f, 20f, 16.5f, 20f)
                lineTo(5.5f, 20f)
                quadTo(4f, 20f, 4f, 18.5f)
                lineTo(4f, 7.5f)
                quadTo(4f, 6f, 5.5f, 6f)
                lineTo(10.5f, 6f)
            }
        }
    }

    val CalendarAdd: ImageVector by lazy {
        strokeIcon("CalendarAdd") {
            path(stroke = SolidColor(Color.Black), strokeLineWidth = 1.8f, strokeLineCap = StrokeCap.Round, strokeLineJoin = StrokeJoin.Round) {
                moveTo(5f, 5.5f)
                lineTo(19f, 5.5f)
                quadTo(20.5f, 5.5f, 20.5f, 7f)
                lineTo(20.5f, 19f)
                quadTo(20.5f, 20.5f, 19f, 20.5f)
                lineTo(5f, 20.5f)
                quadTo(3.5f, 20.5f, 3.5f, 19f)
                lineTo(3.5f, 7f)
                quadTo(3.5f, 5.5f, 5f, 5.5f)
                close()
                moveTo(8f, 3.5f)
                lineTo(8f, 6.5f)
                moveTo(16f, 3.5f)
                lineTo(16f, 6.5f)
                moveTo(3.5f, 10f)
                lineTo(20.5f, 10f)
                moveTo(12f, 12.5f)
                lineTo(12f, 17.5f)
                moveTo(9.5f, 15f)
                lineTo(14.5f, 15f)
            }
        }
    }

    val Clock: ImageVector by lazy {
        strokeIcon("Clock") {
            path(stroke = SolidColor(Color.Black), strokeLineWidth = 1.8f, strokeLineCap = StrokeCap.Round, strokeLineJoin = StrokeJoin.Round) {
                moveTo(20.5f, 12f)
                arcTo(8.5f, 8.5f, 0f, true, true, 3.5f, 12f)
                arcTo(8.5f, 8.5f, 0f, true, true, 20.5f, 12f)
                close()
                moveTo(12f, 7.5f)
                lineTo(12f, 12f)
                lineTo(15f, 13.8f)
            }
        }
    }

    val PinLocation: ImageVector by lazy {
        strokeIcon("PinLocation") {
            path(stroke = SolidColor(Color.Black), strokeLineWidth = 1.8f, strokeLineCap = StrokeCap.Round, strokeLineJoin = StrokeJoin.Round) {
                moveTo(12f, 20.5f)
                curveTo(12f, 20.5f, 18.5f, 15.2f, 18.5f, 10f)
                curveTo(18.5f, 6.4f, 15.6f, 3.5f, 12f, 3.5f)
                curveTo(8.4f, 3.5f, 5.5f, 6.4f, 5.5f, 10f)
                curveTo(5.5f, 15.2f, 12f, 20.5f, 12f, 20.5f)
                close()
                moveTo(14.2f, 10f)
                arcTo(2.2f, 2.2f, 0f, true, true, 9.8f, 10f)
                arcTo(2.2f, 2.2f, 0f, true, true, 14.2f, 10f)
                close()
            }
        }
    }

    val SparkleAi: ImageVector by lazy {
        strokeIcon("SparkleAi") {
            path(stroke = SolidColor(Color.Black), strokeLineWidth = 1.8f, strokeLineCap = StrokeCap.Round, strokeLineJoin = StrokeJoin.Round) {
                moveTo(12f, 3.5f)
                lineTo(13.8f, 9.2f)
                lineTo(19.5f, 11f)
                lineTo(13.8f, 12.8f)
                lineTo(12f, 18.5f)
                lineTo(10.2f, 12.8f)
                lineTo(4.5f, 11f)
                lineTo(10.2f, 9.2f)
                close()
                moveTo(18.5f, 16f)
                lineTo(19.2f, 17.8f)
                lineTo(21f, 18.5f)
                lineTo(19.2f, 19.2f)
                lineTo(18.5f, 21f)
                lineTo(17.8f, 19.2f)
                lineTo(16f, 18.5f)
                lineTo(17.8f, 17.8f)
                close()
            }
        }
    }

    val PaperPlane: ImageVector by lazy {
        strokeIcon("PaperPlane") {
            path(stroke = SolidColor(Color.Black), strokeLineWidth = 1.8f, strokeLineCap = StrokeCap.Round, strokeLineJoin = StrokeJoin.Round) {
                moveTo(20.5f, 3.5f)
                lineTo(10.5f, 13.5f)
                moveTo(20.5f, 3.5f)
                lineTo(14f, 20.5f)
                lineTo(10.5f, 13.5f)
                lineTo(3.5f, 10f)
                close()
            }
        }
    }

    val ExportFile: ImageVector by lazy {
        strokeIcon("ExportFile") {
            path(stroke = SolidColor(Color.Black), strokeLineWidth = 1.8f, strokeLineCap = StrokeCap.Round, strokeLineJoin = StrokeJoin.Round) {
                moveTo(12f, 3.5f)
                lineTo(12f, 14.5f)
                moveTo(8f, 7.5f)
                lineTo(12f, 3.5f)
                lineTo(16f, 7.5f)
                moveTo(4.5f, 14.5f)
                lineTo(4.5f, 18.5f)
                quadTo(4.5f, 20f, 6f, 20f)
                lineTo(18f, 20f)
                quadTo(19.5f, 20f, 19.5f, 18.5f)
                lineTo(19.5f, 14.5f)
            }
        }
    }

    val ArrowRight: ImageVector by lazy {
        strokeIcon("ArrowRight") {
            path(stroke = SolidColor(Color.Black), strokeLineWidth = 1.8f, strokeLineCap = StrokeCap.Round, strokeLineJoin = StrokeJoin.Round) {
                moveTo(5f, 12f)
                lineTo(19f, 12f)
                moveTo(13.5f, 6.5f)
                lineTo(19f, 12f)
                lineTo(13.5f, 17.5f)
            }
        }
    }

    val CopyText: ImageVector by lazy {
        strokeIcon("CopyText") {
            path(stroke = SolidColor(Color.Black), strokeLineWidth = 1.8f, strokeLineCap = StrokeCap.Round, strokeLineJoin = StrokeJoin.Round) {
                moveTo(9.5f, 9.5f)
                lineTo(18.5f, 9.5f)
                quadTo(20f, 9.5f, 20f, 11f)
                lineTo(20f, 18.5f)
                quadTo(20f, 20f, 18.5f, 20f)
                lineTo(11f, 20f)
                quadTo(9.5f, 20f, 9.5f, 18.5f)
                close()
                moveTo(14.5f, 9.5f)
                lineTo(14.5f, 5.5f)
                quadTo(14.5f, 4f, 13f, 4f)
                lineTo(5.5f, 4f)
                quadTo(4f, 4f, 4f, 5.5f)
                lineTo(4f, 13f)
                quadTo(4f, 14.5f, 5.5f, 14.5f)
                lineTo(9.5f, 14.5f)
            }
        }
    }

    val TaskCheck: ImageVector by lazy {
        strokeIcon("TaskCheck") {
            path(stroke = SolidColor(Color.Black), strokeLineWidth = 1.8f, strokeLineCap = StrokeCap.Round, strokeLineJoin = StrokeJoin.Round) {
                moveTo(5.5f, 4f)
                lineTo(18.5f, 4f)
                quadTo(20f, 4f, 20f, 5.5f)
                lineTo(20f, 18.5f)
                quadTo(20f, 20f, 18.5f, 20f)
                lineTo(5.5f, 20f)
                quadTo(4f, 20f, 4f, 18.5f)
                lineTo(4f, 5.5f)
                quadTo(4f, 4f, 5.5f, 4f)
                close()
                moveTo(8.5f, 12f)
                lineTo(11f, 14.5f)
                lineTo(15.8f, 9.5f)
            }
        }
    }

    val FilterShield: ImageVector by lazy {
        strokeIcon("FilterShield") {
            path(stroke = SolidColor(Color.Black), strokeLineWidth = 1.8f, strokeLineCap = StrokeCap.Round, strokeLineJoin = StrokeJoin.Round) {
                moveTo(4f, 5.5f)
                lineTo(20f, 5.5f)
                lineTo(14f, 12.5f)
                lineTo(14f, 18.5f)
                lineTo(10f, 16.5f)
                lineTo(10f, 12.5f)
                close()
            }
        }
    }

    // ───────────────────────── Thin-line system icons (1.6dp stroke) ─────────────────────────

    val Inbox: ImageVector by lazy {
        strokeIcon("Inbox") {
            thinPath {
                moveTo(3.5f, 13f)
                lineTo(6.6f, 5.9f)
                quadTo(7f, 5f, 8f, 5f)
                lineTo(16f, 5f)
                quadTo(17f, 5f, 17.4f, 5.9f)
                lineTo(20.5f, 13f)
                lineTo(20.5f, 18f)
                quadTo(20.5f, 19.5f, 19f, 19.5f)
                lineTo(5f, 19.5f)
                quadTo(3.5f, 19.5f, 3.5f, 18f)
                close()
                moveTo(3.5f, 13f)
                lineTo(8.6f, 13f)
                quadTo(9.1f, 13f, 9.4f, 13.6f)
                lineTo(9.8f, 14.4f)
                quadTo(10.1f, 15f, 10.8f, 15f)
                lineTo(13.2f, 15f)
                quadTo(13.9f, 15f, 14.2f, 14.4f)
                lineTo(14.6f, 13.6f)
                quadTo(14.9f, 13f, 15.4f, 13f)
                lineTo(20.5f, 13f)
            }
        }
    }

    val CalendarDays: ImageVector by lazy {
        strokeIcon("CalendarDays") {
            thinPath {
                moveTo(5f, 5.5f)
                lineTo(19f, 5.5f)
                quadTo(20.5f, 5.5f, 20.5f, 7f)
                lineTo(20.5f, 19f)
                quadTo(20.5f, 20.5f, 19f, 20.5f)
                lineTo(5f, 20.5f)
                quadTo(3.5f, 20.5f, 3.5f, 19f)
                lineTo(3.5f, 7f)
                quadTo(3.5f, 5.5f, 5f, 5.5f)
                close()
                moveTo(8f, 3.5f)
                lineTo(8f, 6.5f)
                moveTo(16f, 3.5f)
                lineTo(16f, 6.5f)
                moveTo(3.5f, 10f)
                lineTo(20.5f, 10f)
                moveTo(8f, 14f)
                lineTo(8.2f, 14f)
                moveTo(12f, 14f)
                lineTo(12.2f, 14f)
                moveTo(16f, 14f)
                lineTo(16.2f, 14f)
                moveTo(8f, 17.2f)
                lineTo(8.2f, 17.2f)
                moveTo(12f, 17.2f)
                lineTo(12.2f, 17.2f)
            }
        }
    }

    val Sliders: ImageVector by lazy {
        strokeIcon("Sliders") {
            thinPath {
                moveTo(4f, 7f)
                lineTo(7f, 7f)
                moveTo(11f, 7f)
                lineTo(20f, 7f)
                circle(9f, 7f, 2f)
                moveTo(4f, 12f)
                lineTo(13f, 12f)
                moveTo(17f, 12f)
                lineTo(20f, 12f)
                circle(15f, 12f, 2f)
                moveTo(4f, 17f)
                lineTo(6f, 17f)
                moveTo(10f, 17f)
                lineTo(20f, 17f)
                circle(8f, 17f, 2f)
            }
        }
    }

    val Refresh: ImageVector by lazy {
        strokeIcon("Refresh") {
            thinPath {
                moveTo(19.5f, 12f)
                arcTo(7.5f, 7.5f, 0f, true, true, 17.75f, 7.18f)
                moveTo(19f, 3.8f)
                lineTo(19f, 7.6f)
                lineTo(15.2f, 7.6f)
            }
        }
    }

    val Warning: ImageVector by lazy {
        strokeIcon("Warning") {
            thinPath {
                moveTo(12f, 4f)
                lineTo(21f, 19.5f)
                lineTo(3f, 19.5f)
                close()
                moveTo(12f, 10f)
                lineTo(12f, 14f)
                moveTo(12f, 16.9f)
                lineTo(12.1f, 16.9f)
            }
        }
    }

    val Close: ImageVector by lazy {
        strokeIcon("Close") {
            thinPath {
                moveTo(6f, 6f)
                lineTo(18f, 18f)
                moveTo(18f, 6f)
                lineTo(6f, 18f)
            }
        }
    }

    val Check: ImageVector by lazy {
        strokeIcon("Check") {
            thinPath {
                moveTo(5f, 12.5f)
                lineTo(10f, 17.5f)
                lineTo(19f, 7f)
            }
        }
    }

    val Trash: ImageVector by lazy {
        strokeIcon("Trash") {
            thinPath {
                moveTo(4.5f, 7f)
                lineTo(19.5f, 7f)
                moveTo(9.5f, 7f)
                lineTo(9.5f, 5f)
                quadTo(9.5f, 4f, 10.5f, 4f)
                lineTo(13.5f, 4f)
                quadTo(14.5f, 4f, 14.5f, 5f)
                lineTo(14.5f, 7f)
                moveTo(6.5f, 7f)
                lineTo(7.3f, 19f)
                quadTo(7.4f, 20f, 8.4f, 20f)
                lineTo(15.6f, 20f)
                quadTo(16.6f, 20f, 16.7f, 19f)
                lineTo(17.5f, 7f)
                moveTo(10f, 11f)
                lineTo(10f, 16f)
                moveTo(14f, 11f)
                lineTo(14f, 16f)
            }
        }
    }

    val Archive: ImageVector by lazy {
        strokeIcon("Archive") {
            thinPath {
                moveTo(4f, 5f)
                lineTo(20f, 5f)
                quadTo(20.5f, 5f, 20.5f, 5.5f)
                lineTo(20.5f, 9f)
                lineTo(3.5f, 9f)
                lineTo(3.5f, 5.5f)
                quadTo(3.5f, 5f, 4f, 5f)
                close()
                moveTo(5f, 9f)
                lineTo(5f, 18f)
                quadTo(5f, 19.5f, 6.5f, 19.5f)
                lineTo(17.5f, 19.5f)
                quadTo(19f, 19.5f, 19f, 18f)
                lineTo(19f, 9f)
                moveTo(10f, 13f)
                lineTo(14f, 13f)
            }
        }
    }

    val Undo: ImageVector by lazy {
        strokeIcon("Undo") {
            thinPath {
                moveTo(9f, 7f)
                lineTo(4.5f, 11.5f)
                lineTo(9f, 16f)
                moveTo(4.5f, 11.5f)
                lineTo(14.5f, 11.5f)
                quadTo(19.5f, 11.5f, 19.5f, 15.5f)
                quadTo(19.5f, 19.5f, 14.5f, 19.5f)
                lineTo(10f, 19.5f)
            }
        }
    }

    val ChevronRight: ImageVector by lazy {
        strokeIcon("ChevronRight") {
            thinPath {
                moveTo(9.5f, 5.5f)
                lineTo(16f, 12f)
                lineTo(9.5f, 18.5f)
            }
        }
    }

    val MoreHorizontal: ImageVector by lazy {
        strokeIcon("MoreHorizontal") {
            path(fill = SolidColor(Color.Black)) {
                circle(6f, 12f, 1.5f)
                circle(12f, 12f, 1.5f)
                circle(18f, 12f, 1.5f)
            }
        }
    }

    val Globe: ImageVector by lazy {
        strokeIcon("Globe") {
            thinPath {
                circle(12f, 12f, 8.5f)
                moveTo(3.5f, 12f)
                lineTo(20.5f, 12f)
                moveTo(12f, 3.5f)
                quadTo(7.5f, 12f, 12f, 20.5f)
                moveTo(12f, 3.5f)
                quadTo(16.5f, 12f, 12f, 20.5f)
            }
        }
    }

    val CodeBrackets: ImageVector by lazy {
        strokeIcon("CodeBrackets") {
            thinPath {
                moveTo(8.5f, 7.5f)
                lineTo(4f, 12f)
                lineTo(8.5f, 16.5f)
                moveTo(15.5f, 7.5f)
                lineTo(20f, 12f)
                lineTo(15.5f, 16.5f)
                moveTo(13.5f, 5.5f)
                lineTo(10.5f, 18.5f)
            }
        }
    }

    val PhoneDevice: ImageVector by lazy {
        strokeIcon("PhoneDevice") {
            thinPath {
                moveTo(8.5f, 3.5f)
                lineTo(15.5f, 3.5f)
                quadTo(17f, 3.5f, 17f, 5f)
                lineTo(17f, 19f)
                quadTo(17f, 20.5f, 15.5f, 20.5f)
                lineTo(8.5f, 20.5f)
                quadTo(7f, 20.5f, 7f, 19f)
                lineTo(7f, 5f)
                quadTo(7f, 3.5f, 8.5f, 3.5f)
                close()
                moveTo(10.5f, 17.5f)
                lineTo(13.5f, 17.5f)
            }
        }
    }

    // ───────────────────── Platform outline marks (neutral, monochrome, tintable) ─────────────────────

    /** 抖音 — outlined musical note. */
    val Douyin: ImageVector by lazy {
        strokeIcon("Douyin") {
            thinPath {
                circle(10.8f, 16.6f, 3.6f)
                moveTo(14.4f, 16.6f)
                lineTo(14.4f, 4f)
                moveTo(14.4f, 4f)
                curveTo(14.7f, 7.2f, 16.7f, 8.7f, 19.8f, 8.9f)
            }
        }
    }

    /** B 站 — little TV with two antennae and a smile. */
    val Bilibili: ImageVector by lazy {
        strokeIcon("Bilibili") {
            thinPath {
                moveTo(6f, 7.5f)
                lineTo(18f, 7.5f)
                quadTo(20.5f, 7.5f, 20.5f, 10f)
                lineTo(20.5f, 16.5f)
                quadTo(20.5f, 19f, 18f, 19f)
                lineTo(6f, 19f)
                quadTo(3.5f, 19f, 3.5f, 16.5f)
                lineTo(3.5f, 10f)
                quadTo(3.5f, 7.5f, 6f, 7.5f)
                close()
                moveTo(8f, 3.8f)
                lineTo(10.5f, 7.5f)
                moveTo(16f, 3.8f)
                lineTo(13.5f, 7.5f)
                moveTo(8.5f, 11.6f)
                lineTo(8.5f, 13.1f)
                moveTo(15.5f, 11.6f)
                lineTo(15.5f, 13.1f)
                moveTo(10.4f, 15.6f)
                quadTo(12f, 16.8f, 13.6f, 15.6f)
            }
        }
    }

    /** 小红书 — rounded tile with the "书" glyph abstracted. */
    val Xiaohongshu: ImageVector by lazy {
        strokeIcon("Xiaohongshu") {
            thinPath {
                moveTo(6f, 3.5f)
                lineTo(18f, 3.5f)
                quadTo(20.5f, 3.5f, 20.5f, 6f)
                lineTo(20.5f, 18f)
                quadTo(20.5f, 20.5f, 18f, 20.5f)
                lineTo(6f, 20.5f)
                quadTo(3.5f, 20.5f, 3.5f, 18f)
                lineTo(3.5f, 6f)
                quadTo(3.5f, 3.5f, 6f, 3.5f)
                close()
                moveTo(7.6f, 9f)
                lineTo(16.4f, 9f)
                moveTo(12f, 7f)
                lineTo(12f, 16.6f)
                quadTo(12f, 17.6f, 11f, 17.6f)
                lineTo(10.2f, 17.6f)
                moveTo(8.2f, 12.8f)
                lineTo(15.8f, 12.8f)
            }
        }
    }

    /** 微信 / 公众号 — two overlapping speech bubbles. */
    val Wechat: ImageVector by lazy {
        strokeIcon("Wechat") {
            thinPath {
                moveTo(15.2f, 9.3f)
                curveTo(15f, 6.5f, 12.5f, 4.5f, 9.5f, 4.5f)
                curveTo(6.2f, 4.5f, 3.5f, 6.8f, 3.5f, 9.7f)
                curveTo(3.5f, 11.3f, 4.3f, 12.7f, 5.6f, 13.7f)
                lineTo(5f, 15.8f)
                lineTo(7.4f, 14.6f)
                curveTo(8f, 14.8f, 8.7f, 14.9f, 9.4f, 14.9f)
                moveTo(10.3f, 14f)
                curveTo(10.3f, 11.6f, 12.6f, 9.6f, 15.4f, 9.6f)
                curveTo(18.2f, 9.6f, 20.5f, 11.6f, 20.5f, 14f)
                curveTo(20.5f, 15.3f, 19.8f, 16.5f, 18.7f, 17.3f)
                lineTo(19.2f, 19.1f)
                lineTo(17.2f, 18.1f)
                curveTo(16.7f, 18.2f, 16.1f, 18.4f, 15.4f, 18.4f)
                curveTo(12.6f, 18.4f, 10.3f, 16.4f, 10.3f, 14f)
            }
            path(fill = SolidColor(Color.Black)) {
                circle(7.2f, 8.6f, 0.85f)
                circle(11.6f, 8.6f, 0.85f)
                circle(13.5f, 13.4f, 0.75f)
                circle(17.3f, 13.4f, 0.75f)
            }
        }
    }

    /** 知乎 — rounded tile with an abstracted "知". */
    val Zhihu: ImageVector by lazy {
        strokeIcon("Zhihu") {
            thinPath {
                moveTo(6f, 3.5f)
                lineTo(18f, 3.5f)
                quadTo(20.5f, 3.5f, 20.5f, 6f)
                lineTo(20.5f, 18f)
                quadTo(20.5f, 20.5f, 18f, 20.5f)
                lineTo(6f, 20.5f)
                quadTo(3.5f, 20.5f, 3.5f, 18f)
                lineTo(3.5f, 6f)
                quadTo(3.5f, 3.5f, 6f, 3.5f)
                close()
                moveTo(6.8f, 9f)
                lineTo(11.2f, 9f)
                moveTo(9f, 6.8f)
                lineTo(9f, 17.2f)
                moveTo(6.8f, 13.2f)
                lineTo(11.2f, 13.2f)
                moveTo(13.4f, 10f)
                lineTo(17.4f, 10f)
                lineTo(17.4f, 16.6f)
                lineTo(13.4f, 16.6f)
                close()
            }
        }
    }

    val Youtube: ImageVector by lazy {
        strokeIcon("Youtube") {
            thinPath {
                moveTo(5.5f, 6f)
                lineTo(18.5f, 6f)
                quadTo(21f, 6f, 21f, 8.5f)
                lineTo(21f, 15.5f)
                quadTo(21f, 18f, 18.5f, 18f)
                lineTo(5.5f, 18f)
                quadTo(3f, 18f, 3f, 15.5f)
                lineTo(3f, 8.5f)
                quadTo(3f, 6f, 5.5f, 6f)
                close()
                moveTo(10f, 9.3f)
                lineTo(15f, 12f)
                lineTo(10f, 14.7f)
                close()
            }
        }
    }

    /** X (Twitter) — the slashed X mark. */
    val XSocial: ImageVector by lazy {
        strokeIcon("XSocial") {
            thinPath {
                moveTo(4.5f, 4f)
                lineTo(8f, 4f)
                lineTo(19.5f, 20f)
                lineTo(16f, 20f)
                close()
                moveTo(4.8f, 20f)
                lineTo(10.7f, 13.4f)
                moveTo(13.3f, 10.6f)
                lineTo(19.2f, 4f)
            }
        }
    }

    val Facebook: ImageVector by lazy {
        strokeIcon("Facebook") {
            thinPath {
                circle(12f, 12f, 8.5f)
                moveTo(13.2f, 20.4f)
                lineTo(13.2f, 12.6f)
                moveTo(10.6f, 12.6f)
                lineTo(16f, 12.6f)
                moveTo(13.2f, 12.6f)
                lineTo(13.2f, 10f)
                quadTo(13.2f, 8.1f, 15.1f, 8.1f)
                lineTo(16.2f, 8.1f)
            }
        }
    }

    /** Zhishu hub mark: ring + core + four cardinal ticks. */
    val LogoMark: ImageVector by lazy {
        strokeIcon("LogoMark") {
            thinPath {
                circle(12f, 12f, 6.6f)
                moveTo(12f, 2.8f)
                lineTo(12f, 5f)
                moveTo(12f, 19f)
                lineTo(12f, 21.2f)
                moveTo(2.8f, 12f)
                lineTo(5f, 12f)
                moveTo(19f, 12f)
                lineTo(21.2f, 12f)
            }
            path(fill = SolidColor(Color.Black)) {
                circle(12f, 12f, 2.3f)
            }
        }
    }

    /** Maps a `FeedCard.sourceApp` / platform string to its neutral outline mark. */
    fun forSource(sourceApp: String): ImageVector {
        val key = sourceApp.trim().lowercase()
        return when {
            key == "bilibili" || key == "bili" || key == "b站" -> Bilibili
            key == "xiaohongshu" || key == "xhs" || key == "小红书" -> Xiaohongshu
            key == "douyin" || key == "抖音" || key == "tiktok" -> Douyin
            key == "zhihu" || key == "知乎" -> Zhihu
            key == "wechat" || key == "weixin" || key == "微信" || key.contains("公众号") || key == "mp" -> Wechat
            key == "x" || key == "twitter" -> XSocial
            key == "youtube" || key == "yt" -> Youtube
            key == "facebook" || key == "fb" -> Facebook
            key == "github" -> CodeBrackets
            key == "android" -> PhoneDevice
            else -> Globe
        }
    }

    private fun ImageVector.Builder.thinPath(block: PathBuilder.() -> Unit) {
        path(
            stroke = SolidColor(Color.Black),
            strokeLineWidth = 1.6f,
            strokeLineCap = StrokeCap.Round,
            strokeLineJoin = StrokeJoin.Round,
            pathBuilder = block,
        )
    }

    private fun PathBuilder.circle(cx: Float, cy: Float, r: Float) {
        moveTo(cx + r, cy)
        arcTo(r, r, 0f, true, true, cx - r, cy)
        arcTo(r, r, 0f, true, true, cx + r, cy)
        close()
    }

    private fun strokeIcon(
        name: String,
        block: ImageVector.Builder.() -> Unit,
    ): ImageVector = ImageVector.Builder(
        name = name,
        defaultWidth = 24.dp,
        defaultHeight = 24.dp,
        viewportWidth = 24f,
        viewportHeight = 24f,
    ).apply(block).build()
}
