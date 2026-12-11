package cn.zhishu.knowledge.ui.components

import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.core.RepeatMode
import androidx.compose.animation.core.animateFloat
import androidx.compose.animation.core.infiniteRepeatable
import androidx.compose.animation.core.rememberInfiniteTransition
import androidx.compose.animation.core.tween
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.lerp
import androidx.compose.ui.unit.dp
import cn.zhishu.knowledge.ui.theme.BentoDimens
import cn.zhishu.knowledge.ui.theme.BentoMotion
import cn.zhishu.knowledge.ui.theme.BentoTheme
import kotlinx.coroutines.delay

/**
 * Anti-flicker gate: the skeleton is only composed visible after [delayMillis] (default 250ms)
 * and then fades in softly. Loads that finish within the window never show a placeholder.
 */
@Composable
fun DelayedSkeleton(
    modifier: Modifier = Modifier,
    delayMillis: Long = BentoMotion.SkeletonDelayMillis,
    content: @Composable () -> Unit,
) {
    var visible by remember { mutableStateOf(false) }
    LaunchedEffect(Unit) {
        delay(delayMillis)
        visible = true
    }
    AnimatedVisibility(
        visible = visible,
        modifier = modifier,
        enter = fadeIn(animationSpec = tween(durationMillis = 260)),
        exit = fadeOut(animationSpec = tween(durationMillis = 120)),
    ) {
        content()
    }
}

@Composable
private fun rememberSkeletonFill(label: String): Color {
    val bento = BentoTheme.colors
    val transition = rememberInfiniteTransition(label = label)
    val progress by transition.animateFloat(
        initialValue = 0f,
        targetValue = 1f,
        animationSpec = infiniteRepeatable(
            animation = tween(durationMillis = 1400),
            repeatMode = RepeatMode.Reverse,
        ),
        label = "${label}_alpha",
    )
    return lerp(bento.skeletonBase, bento.skeletonHighlight, progress)
}

/**
 * Calm, low-contrast breathing skeleton that mirrors the quiet Feed tile
 * (source mark + title + one line + key frame). Delayed by 250ms before it fades in.
 */
@Composable
fun FeedLoadingSkeleton(
    modifier: Modifier = Modifier,
    count: Int = 3,
) {
    DelayedSkeleton(modifier = modifier) {
        val fill = rememberSkeletonFill("feed_skeleton")
        Column(
            modifier = Modifier.fillMaxWidth(),
            verticalArrangement = Arrangement.spacedBy(BentoDimens.GridGap),
        ) {
            repeat(count) { index ->
                BentoCard(modifier = Modifier.fillMaxWidth()) {
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(10.dp),
                    ) {
                        SkeletonBar(fill, Modifier.size(28.dp))
                        SkeletonBar(fill, Modifier.width(120.dp).height(14.dp))
                    }
                    Spacer(modifier = Modifier.height(14.dp))
                    SkeletonBar(fill, Modifier.fillMaxWidth(0.88f).height(18.dp))
                    Spacer(modifier = Modifier.height(8.dp))
                    SkeletonBar(fill, Modifier.fillMaxWidth(0.6f).height(14.dp))
                    if (index == 0) {
                        Spacer(modifier = Modifier.height(14.dp))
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
}

@Composable
fun ScheduleLoadingSkeleton(
    modifier: Modifier = Modifier,
    count: Int = 4,
) {
    DelayedSkeleton(modifier = modifier) {
        val fill = rememberSkeletonFill("schedule_skeleton")
        Column(
            modifier = Modifier.fillMaxWidth(),
            verticalArrangement = Arrangement.spacedBy(BentoDimens.GridGap),
        ) {
            repeat(count) {
                BentoCard(modifier = Modifier.fillMaxWidth()) {
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.SpaceBetween,
                    ) {
                        SkeletonBar(fill, Modifier.width(74.dp).height(16.dp))
                        SkeletonBar(fill, Modifier.width(96.dp).height(14.dp))
                    }
                    Spacer(modifier = Modifier.height(12.dp))
                    SkeletonBar(fill, Modifier.fillMaxWidth(0.78f).height(18.dp))
                    Spacer(modifier = Modifier.height(8.dp))
                    SkeletonBar(fill, Modifier.fillMaxWidth(0.5f).height(14.dp))
                }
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
