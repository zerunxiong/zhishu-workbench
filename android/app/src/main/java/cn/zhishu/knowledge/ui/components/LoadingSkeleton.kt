package cn.zhishu.knowledge.ui.components

import androidx.compose.animation.core.RepeatMode
import androidx.compose.animation.core.animateFloat
import androidx.compose.animation.core.infiniteRepeatable
import androidx.compose.animation.core.rememberInfiniteTransition
import androidx.compose.animation.core.tween
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.lerp
import androidx.compose.ui.unit.dp
import cn.zhishu.knowledge.ui.theme.BentoDimens
import cn.zhishu.knowledge.ui.theme.BentoTheme

/**
 * Calm, low-contrast breathing skeleton matching the Bento feed card layout.
 * Used only during initial cold load; refresh keeps existing items visible.
 */
@Composable
fun FeedLoadingSkeleton(
    modifier: Modifier = Modifier,
    count: Int = 3,
) {
    val bento = BentoTheme.colors
    val transition = rememberInfiniteTransition(label = "bento_skeleton")
    val progress by transition.animateFloat(
        initialValue = 0f,
        targetValue = 1f,
        animationSpec = infiniteRepeatable(
            animation = tween(durationMillis = 1050),
            repeatMode = RepeatMode.Reverse,
        ),
        label = "bento_skeleton_alpha",
    )
    val fill = lerp(bento.skeletonBase, bento.skeletonHighlight, progress)

    Column(
        modifier = modifier.fillMaxWidth(),
        verticalArrangement = Arrangement.spacedBy(BentoDimens.GridGap),
    ) {
        repeat(count) { index ->
            BentoCard(modifier = Modifier.fillMaxWidth()) {
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.SpaceBetween,
                ) {
                    SkeletonBar(fill, Modifier.width(64.dp).height(18.dp))
                    SkeletonBar(fill, Modifier.width(82.dp).height(18.dp))
                }
                Spacer(modifier = Modifier.height(12.dp))
                SkeletonBar(fill, Modifier.fillMaxWidth(0.9f).height(20.dp))
                Spacer(modifier = Modifier.height(8.dp))
                SkeletonBar(fill, Modifier.fillMaxWidth(0.65f).height(20.dp))
                Spacer(modifier = Modifier.height(12.dp))
                SkeletonBar(fill, Modifier.fillMaxWidth().height(44.dp))
                if (index == 0) {
                    Spacer(modifier = Modifier.height(12.dp))
                    Box(
                        modifier = Modifier
                            .fillMaxWidth()
                            .aspectRatio(16f / 9f)
                            .clip(RoundedCornerShape(12.dp))
                            .background(fill),
                    )
                }
            }
        }
    }
}

@Composable
fun ScheduleLoadingSkeleton(
    modifier: Modifier = Modifier,
    count: Int = 4,
) {
    val bento = BentoTheme.colors
    val transition = rememberInfiniteTransition(label = "schedule_skeleton")
    val progress by transition.animateFloat(
        initialValue = 0f,
        targetValue = 1f,
        animationSpec = infiniteRepeatable(
            animation = tween(durationMillis = 1050),
            repeatMode = RepeatMode.Reverse,
        ),
        label = "schedule_skeleton_alpha",
    )
    val fill = lerp(bento.skeletonBase, bento.skeletonHighlight, progress)

    Column(
        modifier = modifier.fillMaxWidth(),
        verticalArrangement = Arrangement.spacedBy(BentoDimens.GridGap),
    ) {
        repeat(count) {
            BentoCard(modifier = Modifier.fillMaxWidth()) {
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.SpaceBetween,
                ) {
                    SkeletonBar(fill, Modifier.width(74.dp).height(18.dp))
                    SkeletonBar(fill, Modifier.width(96.dp).height(16.dp))
                }
                Spacer(modifier = Modifier.height(10.dp))
                SkeletonBar(fill, Modifier.fillMaxWidth(0.78f).height(20.dp))
                Spacer(modifier = Modifier.height(8.dp))
                SkeletonBar(fill, Modifier.fillMaxWidth(0.55f).height(16.dp))
            }
        }
    }
}

@Composable
private fun SkeletonBar(
    color: Color,
    modifier: Modifier = Modifier,
) {
    Box(
        modifier = modifier
            .clip(RoundedCornerShape(8.dp))
            .background(color),
    )
}
