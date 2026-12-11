package cn.zhishu.knowledge.ui.theme

import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.ui.graphics.Color

/*
 * 90 / 8 / 2 colour discipline
 *  - 90%  cool-grey neutral canvas + card surfaces
 *  - 8%   0.5dp / 1dp hairlines and secondary meta ink
 *  - 2%   one single cobalt accent (Light #2563EB / Dark #5B8DEF)
 *
 * Status / source capsules use a neutral base plus a soft, low-saturation indicator dot or text.
 * Dark mode never uses pure black (#000000) or pure white (#FFFFFF).
 */

// ── Light palette ────────────────────────────────────────────────────────────
val LightCanvas = Color(0xFFF8FAFC)
val LightSurface = Color(0xFFFFFFFF)
val LightSurfaceRaised = Color(0xFFF1F5F9)
val LightSurfaceFloating = Color(0xFFFFFFFF)
val LightOutline = Color(0xFFE2E8F0)
val LightOutlineStrong = Color(0xFFCBD5E1)
val LightTextPrimary = Color(0xFF0F172A)
val LightTextSecondary = Color(0xFF475569)
val LightTextMuted = Color(0xFF64748B)

val CobaltLight = Color(0xFF2563EB)
val CobaltSoftLight = Color(0xFFE8EFFD)
val OnCobaltSoftLight = Color(0xFF1E40AF)

val SuccessDotLight = Color(0xFF3F8F6B)
val SuccessTextLight = Color(0xFF2F6F52)
val WarningDotLight = Color(0xFFB7791F)
val WarningTextLight = Color(0xFF8A5A12)
val DangerDotLight = Color(0xFFC2473D)
val DangerTextLight = Color(0xFFB3261E)
val DangerSoftLight = Color(0xFFFBEEED)
val OnDangerSoftLight = Color(0xFF8C2A22)

// ── Dark palette (stepped elevation, anti-halation) ─────────────────────────
// background #101216 -> card #16191F -> raised/rail #1D2129 -> floating #222732
val DarkCanvas = Color(0xFF101216)
val DarkSurface = Color(0xFF16191F)
val DarkSurfaceRaised = Color(0xFF1D2129)
val DarkSurfaceFloating = Color(0xFF222732)
val DarkOutline = Color(0xFF262B35)
val DarkOutlineStrong = Color(0xFF343B48)
val DarkTextPrimary = Color(0xFFE5E7EB)
val DarkTextSecondary = Color(0xFF9CA3AF)
val DarkTextMuted = Color(0xFF8A93A1)

val CobaltDark = Color(0xFF5B8DEF)
val OnCobaltDark = Color(0xFF0B1220)
val CobaltSoftDark = Color(0xFF1C2A47)
val OnCobaltSoftDark = Color(0xFFC9D8FA)

val SuccessDotDark = Color(0xFF5FB08D)
val SuccessTextDark = Color(0xFF86C9AA)
val WarningDotDark = Color(0xFFC9A25A)
val WarningTextDark = Color(0xFFD9B974)
val DangerDotDark = Color(0xFFE07A72)
val DangerTextDark = Color(0xFFEBA19B)
val DangerSoftDark = Color(0xFF2A1D1F)
val OnDangerSoftDark = Color(0xFFF0B7B2)

val ZhishuLightColorScheme = lightColorScheme(
    primary = CobaltLight,
    onPrimary = Color.White,
    primaryContainer = CobaltSoftLight,
    onPrimaryContainer = OnCobaltSoftLight,
    secondary = LightTextSecondary,
    onSecondary = Color.White,
    secondaryContainer = LightSurfaceRaised,
    onSecondaryContainer = LightTextPrimary,
    tertiary = SuccessTextLight,
    onTertiary = Color.White,
    tertiaryContainer = LightSurfaceRaised,
    onTertiaryContainer = SuccessTextLight,
    background = LightCanvas,
    onBackground = LightTextPrimary,
    surface = LightSurface,
    onSurface = LightTextPrimary,
    surfaceVariant = LightSurfaceRaised,
    onSurfaceVariant = LightTextSecondary,
    surfaceTint = CobaltLight,
    inverseSurface = LightTextPrimary,
    inverseOnSurface = Color(0xFFF1F5F9),
    inversePrimary = CobaltDark,
    surfaceContainerLowest = LightSurface,
    surfaceContainerLow = LightCanvas,
    surfaceContainer = LightSurfaceRaised,
    surfaceContainerHigh = LightSurfaceRaised,
    surfaceContainerHighest = LightOutline,
    outline = LightOutlineStrong,
    outlineVariant = LightOutline,
    error = DangerTextLight,
    onError = Color.White,
    errorContainer = DangerSoftLight,
    onErrorContainer = OnDangerSoftLight,
    scrim = Color(0xFF0F172A),
)

val ZhishuDarkColorScheme = darkColorScheme(
    primary = CobaltDark,
    onPrimary = OnCobaltDark,
    primaryContainer = CobaltSoftDark,
    onPrimaryContainer = OnCobaltSoftDark,
    secondary = DarkTextSecondary,
    onSecondary = DarkCanvas,
    secondaryContainer = DarkSurfaceRaised,
    onSecondaryContainer = DarkTextPrimary,
    tertiary = SuccessTextDark,
    onTertiary = DarkCanvas,
    tertiaryContainer = DarkSurfaceRaised,
    onTertiaryContainer = SuccessTextDark,
    background = DarkCanvas,
    onBackground = DarkTextPrimary,
    surface = DarkSurface,
    onSurface = DarkTextPrimary,
    surfaceVariant = DarkSurfaceRaised,
    onSurfaceVariant = DarkTextSecondary,
    surfaceTint = CobaltDark,
    inverseSurface = DarkTextPrimary,
    inverseOnSurface = DarkCanvas,
    inversePrimary = CobaltLight,
    surfaceContainerLowest = DarkCanvas,
    surfaceContainerLow = DarkSurface,
    surfaceContainer = DarkSurfaceRaised,
    surfaceContainerHigh = DarkSurfaceFloating,
    surfaceContainerHighest = DarkOutline,
    outline = DarkOutlineStrong,
    outlineVariant = DarkOutline,
    error = DangerTextDark,
    onError = DarkCanvas,
    errorContainer = DangerSoftDark,
    onErrorContainer = OnDangerSoftDark,
    scrim = Color(0xFF0A0B0E),
)
