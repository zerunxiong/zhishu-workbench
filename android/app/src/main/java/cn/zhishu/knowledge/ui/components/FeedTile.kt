package cn.zhishu.knowledge.ui.components

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.IntrinsicSize
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import cn.zhishu.knowledge.core.model.FeedCard
import cn.zhishu.knowledge.ui.theme.BentoDimens
import cn.zhishu.knowledge.ui.theme.BentoTheme
import cn.zhishu.knowledge.ui.theme.TabularCodeStyle
import coil3.ImageLoader
import coil3.compose.AsyncImage
import coil3.request.ImageRequest
import coil3.request.crossfade
import java.util.Locale

/**
 * Scheme C Bento Feed Tile with strict 5-layer editorial hierarchy:
 * 1. Provenance row: platform badge + sourceBreadcrumb + category pill (or EntertainmentBadge)
 * 2. Primary title
 * 3. Left-accented summary highlight
 * 4. Optional 16:9 media loaded through the authenticated Coil 3 ImageLoader
 * 5. Footer metadata: score pill + relative timestamp + subtle detail affordance
 */
@Composable
fun FeedTile(
    card: FeedCard,
    relayBaseUrl: String,
    imageLoader: ImageLoader,
    onClick: () -> Unit,
    modifier: Modifier = Modifier,
    isHero: Boolean = false,
) {
    val bento = BentoTheme.colors
    val context = LocalContext.current
    val resolvedThumb = remember(card.thumbUrl, relayBaseUrl) {
        SafeUrlHelper.resolveSafeThumbUrl(card.thumbUrl, relayBaseUrl)
    }
    var imageFailed by remember(resolvedThumb) { mutableStateOf(false) }
    val showThumb = resolvedThumb != null && !imageFailed

    val borderColor = if (card.isEntertainment) {
        bento.amber.copy(alpha = 0.45f)
    } else if (isHero) {
        MaterialTheme.colorScheme.primary.copy(alpha = 0.35f)
    } else {
        bento.hairline
    }

    BentoCard(
        modifier = modifier.fillMaxWidth(),
        shape = RoundedCornerShape(if (isHero) BentoDimens.HeroRadius else BentoDimens.CardRadius),
        borderColor = borderColor,
        contentPadding = PaddingValues(BentoDimens.CardPadding),
        onClick = onClick,
    ) {
        // Layer 1: Provenance & category pill
        Row(
            modifier = Modifier.fillMaxWidth(),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            PlatformPill(sourceApp = card.sourceApp)

            val breadcrumb = buildString {
                if (card.sourceBreadcrumb.isNotBlank()) {
                    append(card.sourceBreadcrumb.trim())
                } else if (card.subcategory.isNotBlank()) {
                    append(card.subcategory.trim())
                }
            }
            if (breadcrumb.isNotEmpty()) {
                Text(
                    text = breadcrumb,
                    style = MaterialTheme.typography.bodySmall,
                    color = bento.textMuted,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis,
                    modifier = Modifier.weight(1f),
                )
            } else {
                Spacer(modifier = Modifier.weight(1f))
            }

            if (card.isEntertainment) {
                EntertainmentBadge(compact = true)
            } else if (card.category.isNotBlank()) {
                CategoryPill(label = card.category)
            }
        }

        Spacer(modifier = Modifier.height(10.dp))

        // Layer 2: Title
        Text(
            text = card.title.ifBlank { "未命名知枢条目" },
            style = if (isHero) MaterialTheme.typography.titleLarge else MaterialTheme.typography.titleMedium,
            color = MaterialTheme.colorScheme.onSurface,
            maxLines = 2,
            overflow = TextOverflow.Ellipsis,
        )

        // Layer 3: Highlighted conclusion strip
        if (card.summary.isNotBlank()) {
            Spacer(modifier = Modifier.height(10.dp))
            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .height(IntrinsicSize.Min)
                    .clip(RoundedCornerShape(10.dp))
                    .background(bento.insetSurface)
                    .padding(horizontal = 10.dp, vertical = 8.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Box(
                    modifier = Modifier
                        .width(3.dp)
                        .fillMaxHeight()
                        .clip(RoundedCornerShape(999.dp))
                        .background(
                            if (card.isEntertainment) bento.amber else MaterialTheme.colorScheme.primary
                        ),
                )
                Spacer(modifier = Modifier.width(10.dp))
                Text(
                    text = card.summary.trim(),
                    style = MaterialTheme.typography.bodyMedium,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                    maxLines = if (isHero) 3 else 2,
                    overflow = TextOverflow.Ellipsis,
                )
            }
        }

        // Layer 4: Media evidence (fixed 16:9 ratio to prevent layout jump)
        if (showThumb) {
            Spacer(modifier = Modifier.height(12.dp))
            Box(
                modifier = Modifier
                    .fillMaxWidth()
                    .aspectRatio(16f / 9f)
                    .clip(RoundedCornerShape(12.dp))
                    .background(bento.insetSurface),
            ) {
                AsyncImage(
                    model = ImageRequest.Builder(context)
                        .data(resolvedThumb)
                        .crossfade(true)
                        .build(),
                    contentDescription = card.title,
                    imageLoader = imageLoader,
                    contentScale = ContentScale.Crop,
                    onError = { imageFailed = true },
                    modifier = Modifier.matchParentSize(),
                )
                if (isHero) {
                    Surface(
                        modifier = Modifier
                            .align(Alignment.TopStart)
                            .padding(10.dp),
                        shape = RoundedCornerShape(8.dp),
                        color = MaterialTheme.colorScheme.scrim.copy(alpha = 0.72f),
                    ) {
                        Row(
                            modifier = Modifier.padding(horizontal = 8.dp, vertical = 4.dp),
                            verticalAlignment = Alignment.CenterVertically,
                            horizontalArrangement = Arrangement.spacedBy(4.dp),
                        ) {
                            Icon(
                                imageVector = ZhishuIcons.SparkleAi,
                                contentDescription = null,
                                modifier = Modifier.size(12.dp),
                                tint = Color.White,
                            )
                            Text(
                                text = "精选速览",
                                style = MaterialTheme.typography.labelSmall,
                                color = Color.White,
                            )
                        }
                    }
                }
            }
        }

        Spacer(modifier = Modifier.height(12.dp))

        // Layer 5: Footer score + time + affordance
        Row(
            modifier = Modifier.fillMaxWidth(),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            card.score?.let { score ->
                ScoreBadge(score = score)
            }

            val timeLabel = SafeUrlHelper.formatRelativeOrShort(card.updatedAt)
            if (timeLabel.isNotBlank()) {
                Text(
                    text = timeLabel,
                    style = TabularCodeStyle,
                    color = bento.textMuted,
                    maxLines = 1,
                )
            }

            Spacer(modifier = Modifier.weight(1f))

            Row(
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(3.dp),
            ) {
                Text(
                    text = "详情",
                    style = MaterialTheme.typography.labelMedium,
                    color = MaterialTheme.colorScheme.primary,
                )
                Icon(
                    imageVector = ZhishuIcons.ArrowRight,
                    contentDescription = null,
                    modifier = Modifier.size(14.dp),
                    tint = MaterialTheme.colorScheme.primary,
                )
            }
        }
    }
}

@Composable
fun PlatformPill(
    sourceApp: String,
    modifier: Modifier = Modifier,
) {
    val label = SafeUrlHelper.platformDisplayName(sourceApp)
    val bento = BentoTheme.colors
    Surface(
        modifier = modifier,
        shape = RoundedCornerShape(8.dp),
        color = MaterialTheme.colorScheme.primaryContainer.copy(alpha = if (bento.isDark) 0.55f else 0.7f),
    ) {
        Text(
            text = label,
            style = MaterialTheme.typography.labelSmall.copy(fontWeight = FontWeight.SemiBold),
            color = MaterialTheme.colorScheme.onPrimaryContainer,
            modifier = Modifier.padding(horizontal = 8.dp, vertical = 3.dp),
            maxLines = 1,
        )
    }
}

@Composable
fun CategoryPill(
    label: String,
    modifier: Modifier = Modifier,
) {
    val bento = BentoTheme.colors
    Surface(
        modifier = modifier,
        shape = RoundedCornerShape(999.dp),
        color = bento.insetSurface,
        border = BorderStroke(1.dp, bento.hairline),
    ) {
        Text(
            text = label,
            style = MaterialTheme.typography.labelSmall,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
            modifier = Modifier.padding(horizontal = 8.dp, vertical = 3.dp),
            maxLines = 1,
            overflow = TextOverflow.Ellipsis,
        )
    }
}

@Composable
fun ScoreBadge(
    score: Double,
    modifier: Modifier = Modifier,
) {
    val bento = BentoTheme.colors
    val normalized = if (score <= 10.0) score * 10.0 else score
    val (bg, fg, tierText) = when {
        normalized >= 80.0 -> Triple(bento.mintContainer, bento.mintText, "高密")
        normalized >= 60.0 -> Triple(MaterialTheme.colorScheme.primaryContainer, MaterialTheme.colorScheme.onPrimaryContainer, "精选")
        else -> Triple(bento.insetSurface, MaterialTheme.colorScheme.onSurfaceVariant, "评分")
    }
    val formattedScore = if (score % 1.0 == 0.0) {
        score.toInt().toString()
    } else {
        String.format(Locale.US, "%.1f", score)
    }
    Surface(
        modifier = modifier,
        shape = RoundedCornerShape(8.dp),
        color = bg,
    ) {
        Text(
            text = "$tierText $formattedScore",
            style = TabularCodeStyle.copy(fontWeight = FontWeight.SemiBold),
            color = fg,
            modifier = Modifier.padding(horizontal = 7.dp, vertical = 2.dp),
        )
    }
}
