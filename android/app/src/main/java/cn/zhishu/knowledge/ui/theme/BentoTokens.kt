package cn.zhishu.knowledge.ui.theme

import androidx.compose.animation.core.SpringSpec
import androidx.compose.animation.core.spring
import androidx.compose.runtime.Immutable
import androidx.compose.runtime.staticCompositionLocalOf
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.unit.dp

@Immutable
data class BentoExtendedColors(
    val isDark: Boolean,
    val hairline: Color,
    val hairlineStrong: Color,
    val insetSurface: Color,
    val textMuted: Color,
    val mint: Color,
    val mintText: Color,
    val mintContainer: Color,
    val amber: Color,
    val amberText: Color,
    val amberContainer: Color,
    val aiViolet: Color,
    val aiVioletContainer: Color,
    val onAiVioletContainer: Color,
    val skeletonBase: Color,
    val skeletonHighlight: Color,
)

val LightBentoExtendedColors = BentoExtendedColors(
    isDark = false,
    hairline = LightOutline,
    hairlineStrong = LightOutlineVariant,
    insetSurface = LightSurfaceVariant,
    textMuted = LightTextMuted,
    mint = MintLight,
    mintText = MintTextLight,
    mintContainer = MintContainerLight,
    amber = AmberLight,
    amberText = AmberTextLight,
    amberContainer = AmberContainerLight,
    aiViolet = AiVioletLight,
    aiVioletContainer = AiVioletContainerLight,
    onAiVioletContainer = OnAiVioletContainerLight,
    skeletonBase = Color(0xFFE2E8F0),
    skeletonHighlight = Color(0xFFF1F5F9),
)

val DarkBentoExtendedColors = BentoExtendedColors(
    isDark = true,
    hairline = DarkOutline,
    hairlineStrong = DarkOutlineVariant,
    insetSurface = DarkSurfaceVariant,
    textMuted = DarkTextMuted,
    mint = MintDark,
    mintText = MintTextDark,
    mintContainer = MintContainerDark,
    amber = AmberDark,
    amberText = AmberTextDark,
    amberContainer = AmberContainerDark,
    aiViolet = AiVioletDark,
    aiVioletContainer = AiVioletContainerDark,
    onAiVioletContainer = OnAiVioletContainerDark,
    skeletonBase = Color(0xFF27272A),
    skeletonHighlight = Color(0xFF3F3F46),
)

val LocalBentoColors = staticCompositionLocalOf { LightBentoExtendedColors }

object BentoDimens {
    val ScreenHorizontal = 16.dp
    val GridGap = 12.dp
    val CardPadding = 16.dp
    val CompactPadding = 12.dp
    val CardRadius = 16.dp
    val HeroRadius = 20.dp
    val PillRadius = 10.dp
    val BorderWidth = 1.dp
    val MinTouchTarget = 48.dp
}

object BentoMotion {
    fun <T> gentleSpring(): SpringSpec<T> = spring(
        dampingRatio = 0.9f,
        stiffness = 400f,
    )
}
