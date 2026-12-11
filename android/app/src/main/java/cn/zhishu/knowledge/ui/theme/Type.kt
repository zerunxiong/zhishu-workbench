package cn.zhishu.knowledge.ui.theme

import androidx.compose.material3.Typography
import androidx.compose.runtime.Composable
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.TextUnit
import androidx.compose.ui.unit.sp

/**
 * Dark-mode anti-halation: light-on-dark glyphs optically bloom, so in dark theme every weight
 * is stepped down by half a notch (Bold -> SemiBold -> Medium -> Normal) and tracking gets a
 * tiny positive nudge. Normal stays Normal (going lighter would hurt CJK legibility).
 */
fun FontWeight.forTheme(darkTheme: Boolean): FontWeight {
    if (!darkTheme) return this
    return when (weight) {
        FontWeight.ExtraBold.weight -> FontWeight.Bold
        FontWeight.Bold.weight -> FontWeight.SemiBold
        FontWeight.SemiBold.weight -> FontWeight.Medium
        FontWeight.Medium.weight -> FontWeight.Normal
        else -> this
    }
}

private fun style(
    darkTheme: Boolean,
    weight: FontWeight,
    size: TextUnit,
    lineHeight: TextUnit,
    letterSpacing: TextUnit,
    darkTracking: TextUnit = 0.15.sp,
    family: FontFamily = FontFamily.SansSerif,
    tabularNumerals: Boolean = false,
): TextStyle = TextStyle(
    fontFamily = family,
    fontWeight = weight.forTheme(darkTheme),
    fontSize = size,
    lineHeight = lineHeight,
    letterSpacing = if (darkTheme) (letterSpacing.value + darkTracking.value).sp else letterSpacing,
    fontFeatureSettings = if (tabularNumerals) "tnum" else null,
)

/**
 * Scale: page title 28/36 · card title 17/25 · body 14/22 · caption 12/18.
 * Pass the resolved dark flag so weights/tracking adapt (see [forTheme]).
 */
fun zhishuTypography(darkTheme: Boolean): Typography = Typography(
    displaySmall = style(darkTheme, FontWeight.Bold, 30.sp, 36.sp, (-0.5).sp, tabularNumerals = true),
    headlineMedium = style(darkTheme, FontWeight.Bold, 28.sp, 36.sp, (-0.4).sp),
    headlineSmall = style(darkTheme, FontWeight.SemiBold, 22.sp, 30.sp, (-0.2).sp),
    titleLarge = style(darkTheme, FontWeight.SemiBold, 19.sp, 26.sp, (-0.1).sp),
    titleMedium = style(darkTheme, FontWeight.SemiBold, 17.sp, 25.sp, 0.sp),
    titleSmall = style(darkTheme, FontWeight.SemiBold, 14.sp, 20.sp, 0.sp),
    bodyLarge = style(darkTheme, FontWeight.Normal, 15.sp, 24.sp, 0.sp),
    bodyMedium = style(darkTheme, FontWeight.Normal, 14.sp, 22.sp, 0.sp),
    bodySmall = style(darkTheme, FontWeight.Normal, 12.sp, 18.sp, 0.1.sp, darkTracking = 0.1.sp),
    labelLarge = style(darkTheme, FontWeight.SemiBold, 14.sp, 20.sp, 0.1.sp, darkTracking = 0.1.sp),
    labelMedium = style(darkTheme, FontWeight.Medium, 12.sp, 16.sp, 0.2.sp, darkTracking = 0.1.sp),
    labelSmall = style(darkTheme, FontWeight.Medium, 11.sp, 15.sp, 0.2.sp, darkTracking = 0.1.sp),
)

/** KPI numerals (tabular figures), theme aware. */
@Composable
fun tabularMetricStyle(): TextStyle {
    val dark = BentoTheme.colors.isDark
    return style(dark, FontWeight.Bold, 26.sp, 32.sp, (-0.5).sp, darkTracking = 0.sp, tabularNumerals = true)
}

@Composable
fun tabularSubMetricStyle(): TextStyle {
    val dark = BentoTheme.colors.isDark
    return style(dark, FontWeight.SemiBold, 18.sp, 24.sp, 0.sp, darkTracking = 0.sp, tabularNumerals = true)
}

/** Monospace tabular caption for timestamps, URLs and counters. */
@Composable
fun tabularCodeStyle(): TextStyle {
    val dark = BentoTheme.colors.isDark
    return style(
        darkTheme = dark,
        weight = FontWeight.Normal,
        size = 12.sp,
        lineHeight = 18.sp,
        letterSpacing = 0.sp,
        darkTracking = 0.1.sp,
        family = FontFamily.Monospace,
        tabularNumerals = true,
    )
}
