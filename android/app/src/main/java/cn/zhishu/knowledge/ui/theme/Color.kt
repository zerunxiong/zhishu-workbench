package cn.zhishu.knowledge.ui.theme

import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.ui.graphics.Color

// Light Palette — Scheme C Bento
val LightCanvas = Color(0xFFF8FAFC)
val LightSurface = Color(0xFFFFFFFF)
val LightSurfaceVariant = Color(0xFFF1F5F9)
val LightOutline = Color(0xFFE2E8F0)
val LightOutlineVariant = Color(0xFFCBD5E1)
val LightTextPrimary = Color(0xFF0F172A)
val LightTextSecondary = Color(0xFF475569)
val LightTextMuted = Color(0xFF64748B)

val CobaltBlueLight = Color(0xFF2563EB)
val CobaltContainerLight = Color(0xFFDBEAFE)
val OnCobaltContainerLight = Color(0xFF1E3A8A)

val AiVioletLight = Color(0xFF7C3AED)
val AiVioletContainerLight = Color(0xFFEDE9FE)
val OnAiVioletContainerLight = Color(0xFF5B21B6)

val MintLight = Color(0xFF10B981)
val MintTextLight = Color(0xFF047857)
val MintContainerLight = Color(0xFFECFDF5)

val AmberLight = Color(0xFFF59E0B)
val AmberTextLight = Color(0xFFB45309)
val AmberContainerLight = Color(0xFFFFFBEB)

val ErrorLight = Color(0xFFB91C1C)
val ErrorContainerLight = Color(0xFFFEF2F2)
val OnErrorContainerLight = Color(0xFF7F1D1D)

// Dark Palette — Scheme C Bento
val DarkCanvas = Color(0xFF09090B)
val DarkSurface = Color(0xFF18181B)
val DarkSurfaceVariant = Color(0xFF27272A)
val DarkOutline = Color(0xFF27272A)
val DarkOutlineVariant = Color(0xFF3F3F46)
val DarkTextPrimary = Color(0xFFF8FAFC)
val DarkTextSecondary = Color(0xFF94A3B8)
val DarkTextMuted = Color(0xFF71717A)

val CobaltBlueDark = Color(0xFF3B82F6)
val OnCobaltDark = Color(0xFF0B1220)
val CobaltContainerDark = Color(0xFF172554)
val OnCobaltContainerDark = Color(0xFFBFDBFE)

val AiVioletDark = Color(0xFFA78BFA)
val OnAiVioletDark = Color(0xFF18181B)
val AiVioletContainerDark = Color(0xFF3B2764)
val OnAiVioletContainerDark = Color(0xFFDDD6FE)

val MintDark = Color(0xFF10B981)
val MintTextDark = Color(0xFF34D399)
val MintContainerDark = Color(0xFF064E3B)

val AmberDark = Color(0xFFF59E0B)
val AmberTextDark = Color(0xFFFBBF24)
val AmberContainerDark = Color(0xFF451A03)

val ErrorDark = Color(0xFFF87171)
val ErrorContainerDark = Color(0xFF450A0A)
val OnErrorContainerDark = Color(0xFFFECACA)

val ZhishuLightColorScheme = lightColorScheme(
    primary = CobaltBlueLight,
    onPrimary = Color.White,
    primaryContainer = CobaltContainerLight,
    onPrimaryContainer = OnCobaltContainerLight,
    secondary = AiVioletLight,
    onSecondary = Color.White,
    secondaryContainer = AiVioletContainerLight,
    onSecondaryContainer = OnAiVioletContainerLight,
    tertiary = MintTextLight,
    onTertiary = Color.White,
    tertiaryContainer = MintContainerLight,
    onTertiaryContainer = MintTextLight,
    background = LightCanvas,
    onBackground = LightTextPrimary,
    surface = LightSurface,
    onSurface = LightTextPrimary,
    surfaceVariant = LightSurfaceVariant,
    onSurfaceVariant = LightTextSecondary,
    surfaceContainerLowest = LightSurface,
    surfaceContainerLow = LightCanvas,
    surfaceContainer = LightSurface,
    surfaceContainerHigh = LightSurfaceVariant,
    surfaceContainerHighest = LightOutline,
    outline = LightOutline,
    outlineVariant = LightOutlineVariant,
    error = ErrorLight,
    onError = Color.White,
    errorContainer = ErrorContainerLight,
    onErrorContainer = OnErrorContainerLight,
    scrim = Color(0xFF0F172A),
)

val ZhishuDarkColorScheme = darkColorScheme(
    primary = CobaltBlueDark,
    onPrimary = OnCobaltDark,
    primaryContainer = CobaltContainerDark,
    onPrimaryContainer = OnCobaltContainerDark,
    secondary = AiVioletDark,
    onSecondary = OnAiVioletDark,
    secondaryContainer = AiVioletContainerDark,
    onSecondaryContainer = OnAiVioletContainerDark,
    tertiary = MintTextDark,
    onTertiary = Color(0xFF052E16),
    tertiaryContainer = MintContainerDark,
    onTertiaryContainer = MintTextDark,
    background = DarkCanvas,
    onBackground = DarkTextPrimary,
    surface = DarkSurface,
    onSurface = DarkTextPrimary,
    surfaceVariant = DarkSurfaceVariant,
    onSurfaceVariant = DarkTextSecondary,
    surfaceContainerLowest = DarkCanvas,
    surfaceContainerLow = DarkSurface,
    surfaceContainer = DarkSurface,
    surfaceContainerHigh = DarkSurfaceVariant,
    surfaceContainerHighest = DarkOutlineVariant,
    outline = DarkOutline,
    outlineVariant = DarkOutlineVariant,
    error = ErrorDark,
    onError = Color(0xFF450A0A),
    errorContainer = ErrorContainerDark,
    onErrorContainer = OnErrorContainerDark,
    scrim = Color.Black,
)
