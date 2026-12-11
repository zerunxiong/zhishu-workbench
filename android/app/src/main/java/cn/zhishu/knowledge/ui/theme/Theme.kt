package cn.zhishu.knowledge.ui.theme

import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.material3.MaterialTheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.ReadOnlyComposable
import androidx.compose.runtime.remember
import cn.zhishu.knowledge.core.model.ThemeMode

@Composable
fun shouldUseDarkTheme(themeMode: ThemeMode): Boolean = when (themeMode) {
    ThemeMode.FOLLOW_SYSTEM -> isSystemInDarkTheme()
    ThemeMode.LIGHT -> false
    ThemeMode.DARK -> true
}

@Composable
fun ZhishuTheme(
    themeMode: ThemeMode = ThemeMode.FOLLOW_SYSTEM,
    content: @Composable () -> Unit,
) {
    val darkTheme = shouldUseDarkTheme(themeMode)
    val colorScheme = if (darkTheme) ZhishuDarkColorScheme else ZhishuLightColorScheme
    val bentoColors = if (darkTheme) DarkBentoExtendedColors else LightBentoExtendedColors
    val typography = remember(darkTheme) { zhishuTypography(darkTheme) }

    CompositionLocalProvider(LocalBentoColors provides bentoColors) {
        MaterialTheme(
            colorScheme = colorScheme,
            typography = typography,
            shapes = ZhishuShapes,
            content = content,
        )
    }
}

object BentoTheme {
    val colors: BentoExtendedColors
        @Composable
        @ReadOnlyComposable
        get() = LocalBentoColors.current
}
