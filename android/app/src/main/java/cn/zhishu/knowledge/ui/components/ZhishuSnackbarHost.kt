package cn.zhishu.knowledge.ui.components

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Snackbar
import androidx.compose.material3.SnackbarHost
import androidx.compose.material3.SnackbarHostState
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import cn.zhishu.knowledge.ui.theme.BentoTheme

/**
 * Floating toast / undo bar. Light mode: ink (#0F172A) bar with soft text; dark mode: the
 * topmost floating step (#222732) with a hairline so it lifts without any glow.
 */
@Composable
fun ZhishuSnackbarHost(
    hostState: SnackbarHostState,
    modifier: Modifier = Modifier,
) {
    val bento = BentoTheme.colors
    val container = if (bento.isDark) bento.floating else MaterialTheme.colorScheme.inverseSurface
    val content = if (bento.isDark) {
        MaterialTheme.colorScheme.onSurface
    } else {
        MaterialTheme.colorScheme.inverseOnSurface
    }
    val action = if (bento.isDark) {
        MaterialTheme.colorScheme.primary
    } else {
        MaterialTheme.colorScheme.inversePrimary
    }

    SnackbarHost(
        hostState = hostState,
        modifier = modifier,
    ) { data ->
        Snackbar(
            snackbarData = data,
            modifier = Modifier.padding(horizontal = 16.dp, vertical = 8.dp),
            shape = RoundedCornerShape(14.dp),
            containerColor = container,
            contentColor = content,
            actionColor = action,
            actionContentColor = action,
            dismissActionContentColor = content,
        )
    }
}

/** Convenience border used by floating surfaces in dark mode. */
@Composable
fun floatingBorder(): BorderStroke = BorderStroke(0.5.dp, BentoTheme.colors.hairline)
