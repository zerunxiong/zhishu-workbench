package cn.zhishu.knowledge.ui.components

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.ColorFilter
import androidx.compose.ui.graphics.ColorMatrix
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import cn.zhishu.knowledge.ui.theme.BentoTheme

/**
 * Platform origin mark: a neutral grey tile that carries the vector outline of the source site
 * (Douyin / Bilibili / Xiaohongshu / WeChat / Zhihu / YouTube / X / Facebook ...).
 * No saturated brand colour is ever used - the mark is tinted with secondary ink.
 */
@Composable
fun SourceMark(
    sourceApp: String,
    modifier: Modifier = Modifier,
    size: Dp = 28.dp,
) {
    val bento = BentoTheme.colors
    Box(
        modifier = modifier
            .size(size)
            .background(bento.insetSurface, RoundedCornerShape(size * 0.3f)),
        contentAlignment = Alignment.Center,
    ) {
        Icon(
            imageVector = ZhishuIcons.forSource(sourceApp),
            contentDescription = null,
            modifier = Modifier.size(size * 0.6f),
            tint = MaterialTheme.colorScheme.onSurfaceVariant,
        )
    }
}

/** Neutral capsule with an optional soft status dot or thin-line glyph. Never a saturated fill. */
@Composable
fun QuietPill(
    label: String,
    modifier: Modifier = Modifier,
    dotColor: Color? = null,
    icon: ImageVector? = null,
    contentColor: Color = MaterialTheme.colorScheme.onSurfaceVariant,
    bordered: Boolean = false,
) {
    val bento = BentoTheme.colors
    Surface(
        modifier = modifier,
        shape = RoundedCornerShape(999.dp),
        color = bento.insetSurface,
        border = if (bordered) BorderStroke(0.5.dp, bento.hairline) else null,
    ) {
        Row(
            modifier = Modifier.padding(horizontal = 9.dp, vertical = 3.dp),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(5.dp),
        ) {
            if (dotColor != null) {
                Box(
                    modifier = Modifier
                        .size(6.dp)
                        .background(dotColor, CircleShape),
                )
            }
            if (icon != null) {
                Icon(
                    imageVector = icon,
                    contentDescription = null,
                    modifier = Modifier.size(12.dp),
                    tint = contentColor,
                )
            }
            Text(
                text = label,
                style = MaterialTheme.typography.labelSmall,
                color = contentColor,
                maxLines = 1,
                overflow = TextOverflow.Ellipsis,
            )
        }
    }
}

/**
 * Dark mode only: gently pulls thumbnails / key frames down (~0.92 brightness) so bright
 * imagery does not glare against the stepped dark surfaces. Light mode returns null.
 */
@Composable
fun rememberThemeImageFilter(): ColorFilter? {
    val isDark = BentoTheme.colors.isDark
    return remember(isDark) {
        if (isDark) {
            ColorFilter.colorMatrix(ColorMatrix().apply { setToScale(0.92f, 0.92f, 0.92f, 1f) })
        } else {
            null
        }
    }
}
