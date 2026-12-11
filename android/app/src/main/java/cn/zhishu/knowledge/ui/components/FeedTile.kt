package cn.zhishu.knowledge.ui.components

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import cn.zhishu.knowledge.core.model.FeedCard
import cn.zhishu.knowledge.ui.theme.BentoDimens
import cn.zhishu.knowledge.ui.theme.BentoTheme
import cn.zhishu.knowledge.ui.theme.tabularCodeStyle
import coil3.ImageLoader
import coil3.compose.AsyncImage
import coil3.request.ImageRequest
import coil3.request.crossfade
import java.util.Locale

/** Non-destructive, optimistically applied card actions (each one is undoable from a Snackbar). */
enum class FeedCardAction {
    MARK_READ,
    MARK_UNREAD,
    ARCHIVE,
    IGNORE,
}

/**
 * Quiet Feed tile. At rest it only carries:
 *   source mark + source/time  ·  title  ·  one-line essence  ·  key-frame preview.
 * Secondary actions live in a single overflow menu. [compact] switches to the master-list
 * variant used by the landscape two-pane layout (thumbnail trails on the right).
 */
@Composable
fun FeedTile(
    card: FeedCard,
    relayBaseUrl: String,
    imageLoader: ImageLoader,
    onClick: () -> Unit,
    modifier: Modifier = Modifier,
    isHero: Boolean = false,
    isRead: Boolean = false,
    selected: Boolean = false,
    compact: Boolean = false,
    onAction: ((FeedCardAction) -> Unit)? = null,
) {
    val bento = BentoTheme.colors
    val resolvedThumb = remember(card.thumbUrl, relayBaseUrl) {
        SafeUrlHelper.resolveSafeThumbUrl(card.thumbUrl, relayBaseUrl)
    }
    var imageFailed by remember(resolvedThumb) { mutableStateOf(false) }
    val showThumb = resolvedThumb != null && !imageFailed

    val containerColor = when {
        !selected -> MaterialTheme.colorScheme.surface
        bento.isDark -> bento.raised
        else -> MaterialTheme.colorScheme.primaryContainer.copy(alpha = 0.45f)
    }
    val borderColor = if (selected) {
        MaterialTheme.colorScheme.primary.copy(alpha = 0.55f)
    } else {
        bento.hairline
    }

    BentoCard(
        modifier = modifier.fillMaxWidth(),
        shape = RoundedCornerShape(if (isHero) BentoDimens.HeroRadius else BentoDimens.CardRadius),
        containerColor = containerColor,
        borderColor = borderColor,
        borderWidth = if (selected) 1.dp else BentoDimens.BorderWidth,
        contentPadding = PaddingValues(start = 16.dp, top = 6.dp, end = 4.dp, bottom = 16.dp),
        onClick = onClick,
    ) {
        // Row 1 — source mark · source breadcrumb · time · overflow
        Row(
            modifier = Modifier.fillMaxWidth(),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(10.dp),
        ) {
            SourceMark(sourceApp = card.sourceApp)

            val platform = SafeUrlHelper.platformDisplayName(card.sourceApp)
            val trail = card.sourceBreadcrumb.trim().ifEmpty { card.subcategory.trim() }
            Text(
                text = if (trail.isNotEmpty()) "$platform · $trail" else platform,
                style = MaterialTheme.typography.labelMedium,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
                maxLines = 1,
                overflow = TextOverflow.Ellipsis,
                modifier = Modifier.weight(1f),
            )

            val timeLabel = SafeUrlHelper.formatRelativeOrShort(card.updatedAt)
            if (timeLabel.isNotBlank()) {
                Text(
                    text = timeLabel,
                    style = tabularCodeStyle(),
                    color = bento.textMuted,
                    maxLines = 1,
                )
            }

            if (onAction != null) {
                FeedTileMenu(isRead = isRead, onAction = onAction)
            } else {
                Spacer(modifier = Modifier.width(12.dp))
            }
        }

        Column(modifier = Modifier.padding(end = 12.dp)) {
            if (compact && showThumb) {
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.spacedBy(12.dp),
                    verticalAlignment = Alignment.Top,
                ) {
                    Column(modifier = Modifier.weight(1f)) {
                        TileTitleAndEssence(card = card, isHero = false, isRead = isRead)
                    }
                    FeedKeyFrame(
                        resolvedUrl = resolvedThumb.orEmpty(),
                        contentDescription = card.title,
                        imageLoader = imageLoader,
                        modifier = Modifier
                            .width(96.dp)
                            .height(64.dp)
                            .clip(RoundedCornerShape(10.dp)),
                        onFailed = { imageFailed = true },
                    )
                }
            } else {
                TileTitleAndEssence(card = card, isHero = isHero, isRead = isRead)
                if (showThumb) {
                    Spacer(modifier = Modifier.height(12.dp))
                    FeedKeyFrame(
                        resolvedUrl = resolvedThumb.orEmpty(),
                        contentDescription = card.title,
                        imageLoader = imageLoader,
                        modifier = Modifier
                            .fillMaxWidth()
                            .aspectRatio(16f / 9f)
                            .clip(RoundedCornerShape(12.dp)),
                        onFailed = { imageFailed = true },
                    )
                }
            }

            // Footer — quiet category / score capsules
            val hasCategory = card.isEntertainment || card.category.isNotBlank()
            if (hasCategory || card.score != null) {
                Spacer(modifier = Modifier.height(12.dp))
                Row(
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                ) {
                    if (card.isEntertainment) {
                        EntertainmentBadge(compact = true)
                    } else if (card.category.isNotBlank()) {
                        CategoryPill(label = card.category)
                    }
                    card.score?.let { ScoreBadge(score = it) }
                }
            }
        }
    }
}

@Composable
private fun TileTitleAndEssence(
    card: FeedCard,
    isHero: Boolean,
    isRead: Boolean,
) {
    Spacer(modifier = Modifier.height(6.dp))
    Text(
        text = card.title.ifBlank { "未命名知枢条目" },
        style = if (isHero) MaterialTheme.typography.titleLarge else MaterialTheme.typography.titleMedium,
        color = if (isRead) MaterialTheme.colorScheme.onSurfaceVariant else MaterialTheme.colorScheme.onSurface,
        maxLines = 2,
        overflow = TextOverflow.Ellipsis,
    )
    if (card.summary.isNotBlank()) {
        Spacer(modifier = Modifier.height(4.dp))
        Text(
            text = card.summary.trim(),
            style = MaterialTheme.typography.bodyMedium,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
            maxLines = 1,
            overflow = TextOverflow.Ellipsis,
        )
    }
}

@Composable
private fun FeedTileMenu(
    isRead: Boolean,
    onAction: (FeedCardAction) -> Unit,
) {
    var expanded by remember { mutableStateOf(false) }
    Box {
        IconButton(onClick = { expanded = true }) {
            Icon(
                imageVector = ZhishuIcons.MoreHorizontal,
                contentDescription = "更多操作",
                modifier = Modifier.size(20.dp),
                tint = MaterialTheme.colorScheme.onSurfaceVariant,
            )
        }
        DropdownMenu(
            expanded = expanded,
            onDismissRequest = { expanded = false },
            containerColor = BentoTheme.colors.floating,
            shadowElevation = 0.dp,
            tonalElevation = 0.dp,
        ) {
            FeedCardActionMenuItem(
                label = if (isRead) "标为未读" else "标为已读",
                icon = ZhishuIcons.Check,
                onClick = {
                    expanded = false
                    onAction(if (isRead) FeedCardAction.MARK_UNREAD else FeedCardAction.MARK_READ)
                },
            )
            FeedCardActionMenuItem(
                label = "归档",
                icon = ZhishuIcons.Archive,
                onClick = {
                    expanded = false
                    onAction(FeedCardAction.ARCHIVE)
                },
            )
            FeedCardActionMenuItem(
                label = "忽略此条",
                icon = ZhishuIcons.EyeOff,
                onClick = {
                    expanded = false
                    onAction(FeedCardAction.IGNORE)
                },
            )
        }
    }
}

@Composable
private fun FeedCardActionMenuItem(
    label: String,
    icon: androidx.compose.ui.graphics.vector.ImageVector,
    onClick: () -> Unit,
) {
    DropdownMenuItem(
        text = { Text(text = label, style = MaterialTheme.typography.bodyMedium) },
        leadingIcon = {
            Icon(
                imageVector = icon,
                contentDescription = null,
                modifier = Modifier.size(18.dp),
                tint = MaterialTheme.colorScheme.onSurfaceVariant,
            )
        },
        onClick = onClick,
    )
}

/**
 * Key-frame preview with the authenticated Coil 3 loader. In dark mode the frame is pulled
 * down to ~0.92 brightness so bright imagery never glares against the stepped dark surfaces.
 */
@Composable
fun FeedKeyFrame(
    resolvedUrl: String,
    contentDescription: String?,
    imageLoader: ImageLoader,
    modifier: Modifier = Modifier,
    onFailed: () -> Unit = {},
) {
    val context = LocalContext.current
    val filter = rememberThemeImageFilter()
    Box(
        modifier = modifier.background(BentoTheme.colors.insetSurface),
    ) {
        AsyncImage(
            model = ImageRequest.Builder(context)
                .data(resolvedUrl)
                .crossfade(true)
                .build(),
            contentDescription = contentDescription,
            imageLoader = imageLoader,
            contentScale = ContentScale.Crop,
            colorFilter = filter,
            onError = { onFailed() },
            modifier = Modifier.matchParentSize(),
        )
    }
}

@Composable
fun CategoryPill(
    label: String,
    modifier: Modifier = Modifier,
) {
    QuietPill(
        label = label,
        modifier = modifier,
        bordered = true,
    )
}

/** Score capsule: neutral base, a soft indicator dot for high-density items. */
@Composable
fun ScoreBadge(
    score: Double,
    modifier: Modifier = Modifier,
) {
    val bento = BentoTheme.colors
    val normalized = if (score <= 10.0) score * 10.0 else score
    val tierText = when {
        normalized >= 80.0 -> "高密"
        normalized >= 60.0 -> "精选"
        else -> "评分"
    }
    val dot = when {
        normalized >= 80.0 -> bento.success
        normalized >= 60.0 -> MaterialTheme.colorScheme.primary
        else -> null
    }
    val formattedScore = if (score % 1.0 == 0.0) {
        score.toInt().toString()
    } else {
        String.format(Locale.US, "%.1f", score)
    }
    QuietPill(
        label = "$tierText $formattedScore",
        modifier = modifier,
        dotColor = dot,
    )
}
