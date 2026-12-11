package cn.zhishu.knowledge.ui.theme

import androidx.compose.animation.core.SpringSpec
import androidx.compose.animation.core.spring
import androidx.compose.runtime.Immutable
import androidx.compose.runtime.staticCompositionLocalOf
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.unit.dp

/**
 * Extended semantic palette. Only neutrals, hairlines and soft status dots/text live here;
 * the single saturated accent is `MaterialTheme.colorScheme.primary`.
 */
@Immutable
data class BentoExtendedColors(
    val isDark: Boolean,
    val hairline: Color,
    val hairlineStrong: Color,
    /** Inset wells inside cards (summary strips, code lines, chips). */
    val insetSurface: Color,
    /** Elevated panels: navigation rail, detail pane. */
    val raised: Color,
    /** Floating bars, popups, snackbars. */
    val floating: Color,
    val textMuted: Color,
    val success: Color,
    val successText: Color,
    val warning: Color,
    val warningText: Color,
    val danger: Color,
    val dangerText: Color,
    val skeletonBase: Color,
    val skeletonHighlight: Color,
)

val LightBentoExtendedColors = BentoExtendedColors(
    isDark = false,
    hairline = LightOutline,
    hairlineStrong = LightOutlineStrong,
    insetSurface = LightSurfaceRaised,
    raised = LightSurfaceRaised,
    floating = LightSurfaceFloating,
    textMuted = LightTextMuted,
    success = SuccessDotLight,
    successText = SuccessTextLight,
    warning = WarningDotLight,
    warningText = WarningTextLight,
    danger = DangerDotLight,
    dangerText = DangerTextLight,
    skeletonBase = Color(0xFFE8EDF3),
    skeletonHighlight = Color(0xFFF1F5F9),
)

val DarkBentoExtendedColors = BentoExtendedColors(
    isDark = true,
    hairline = DarkOutline,
    hairlineStrong = DarkOutlineStrong,
    insetSurface = DarkSurfaceRaised,
    raised = DarkSurfaceRaised,
    floating = DarkSurfaceFloating,
    textMuted = DarkTextMuted,
    success = SuccessDotDark,
    successText = SuccessTextDark,
    warning = WarningDotDark,
    warningText = WarningTextDark,
    danger = DangerDotDark,
    dangerText = DangerTextDark,
    skeletonBase = Color(0xFF1D2129),
    skeletonHighlight = Color(0xFF262B35),
)

val LocalBentoColors = staticCompositionLocalOf { LightBentoExtendedColors }

object BentoDimens {
    val ScreenHorizontal = 16.dp
    val ScreenHorizontalWide = 28.dp
    val GridGap = 12.dp
    val CardPadding = 16.dp
    val CompactPadding = 12.dp
    val CardRadius = 16.dp
    val HeroRadius = 20.dp
    val PillRadius = 10.dp

    /** Hairline used for card borders. */
    val BorderWidth = 0.5.dp

    /** Slightly heavier hairline for pane / rail separators. */
    val DividerWidth = 1.dp
    val MinTouchTarget = 48.dp

    /** Comfortable reading measure for long-form detail text. */
    val ReadingMaxWidth = 680.dp

    /** Settings column cap on wide windows. */
    val SettingsMaxWidth = 720.dp
}

object BentoMotion {
    fun <T> gentleSpring(): SpringSpec<T> = spring(
        dampingRatio = 0.9f,
        stiffness = 400f,
    )

    /** Skeleton placeholders only fade in after this delay to avoid flicker on fast loads. */
    const val SkeletonDelayMillis: Long = 250L
}
