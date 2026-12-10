package cn.zhishu.knowledge.ui.components

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import cn.zhishu.knowledge.ui.theme.BentoTheme

/**
 * Dual-coded (icon + text) badge marking entertainment items with quiet violet/amber isolation cues.
 */
@Composable
fun EntertainmentBadge(
    modifier: Modifier = Modifier,
    compact: Boolean = false,
) {
    val colors = BentoTheme.colors
    Surface(
        modifier = modifier,
        shape = RoundedCornerShape(999.dp),
        color = colors.amberContainer,
        border = BorderStroke(1.dp, colors.amber.copy(alpha = 0.45f)),
    ) {
        Row(
            modifier = Modifier.padding(horizontal = if (compact) 8.dp else 10.dp, vertical = 4.dp),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(4.dp),
        ) {
            Icon(
                imageVector = ZhishuIcons.FilterShield,
                contentDescription = null,
                modifier = Modifier.size(13.dp),
                tint = colors.amberText,
            )
            Text(
                text = if (compact) "娱乐降噪" else "娱乐预览 · 默认隔离",
                style = MaterialTheme.typography.labelSmall,
                color = colors.amberText,
            )
        }
    }
}
