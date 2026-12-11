package cn.zhishu.knowledge.ui.theme

import androidx.compose.runtime.Composable
import androidx.compose.runtime.ReadOnlyComposable
import androidx.compose.runtime.staticCompositionLocalOf

/**
 * Responsive width buckets (dp) driven by the real window width:
 *  - COMPACT  < 600dp   phones                  -> bottom NavigationBar
 *  - MEDIUM   600-839   tablet portrait         -> NavigationRail, single column
 *  - EXPANDED >= 840    tablet landscape/desktop -> NavigationRail + master/detail & bento columns
 *
 * Xiaomi Pad 6 Pro: ~718dp portrait (MEDIUM) and ~1149dp landscape (EXPANDED).
 */
enum class ZhishuWidthClass {
    COMPACT,
    MEDIUM,
    EXPANDED,
    ;

    val usesRail: Boolean get() = this != COMPACT
    val isExpanded: Boolean get() = this == EXPANDED

    companion object {
        const val MEDIUM_MIN_DP = 600f
        const val EXPANDED_MIN_DP = 840f

        fun fromWidthDp(widthDp: Float): ZhishuWidthClass = when {
            widthDp >= EXPANDED_MIN_DP -> EXPANDED
            widthDp >= MEDIUM_MIN_DP -> MEDIUM
            else -> COMPACT
        }
    }
}

val LocalZhishuWidthClass = staticCompositionLocalOf { ZhishuWidthClass.COMPACT }

object ZhishuWindow {
    val widthClass: ZhishuWidthClass
        @Composable
        @ReadOnlyComposable
        get() = LocalZhishuWidthClass.current
}
