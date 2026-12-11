package cn.zhishu.knowledge.ui.feed

import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.rememberModalBottomSheetState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import cn.zhishu.knowledge.core.model.FeedCard
import cn.zhishu.knowledge.ui.components.CategoryPill
import cn.zhishu.knowledge.ui.components.EntertainmentBadge
import cn.zhishu.knowledge.ui.components.FeedCardAction
import cn.zhishu.knowledge.ui.components.FeedKeyFrame
import cn.zhishu.knowledge.ui.components.SafeUrlHelper
import cn.zhishu.knowledge.ui.components.ScoreBadge
import cn.zhishu.knowledge.ui.components.SourceMark
import cn.zhishu.knowledge.ui.components.ZhishuIcons
import cn.zhishu.knowledge.ui.theme.BentoDimens
import cn.zhishu.knowledge.ui.theme.BentoTheme
import cn.zhishu.knowledge.ui.theme.tabularCodeStyle
import coil3.ImageLoader

/** Narrow windows (< 840dp): smooth modal bottom sheet (Material caps its width at 640dp, centred). */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun FeedDetailSheet(
    card: FeedCard,
    relayBaseUrl: String,
    imageLoader: ImageLoader,
    isRead: Boolean,
    onDismiss: () -> Unit,
    onAction: (FeedCardAction) -> Unit,
    onShowMessage: (String) -> Unit,
) {
    val sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true)

    ModalBottomSheet(
        onDismissRequest = onDismiss,
        sheetState = sheetState,
        shape = RoundedCornerShape(topStart = 24.dp, topEnd = 24.dp),
        containerColor = MaterialTheme.colorScheme.surface,
        contentColor = MaterialTheme.colorScheme.onSurface,
        tonalElevation = 0.dp,
    ) {
        FeedDetailContent(
            card = card,
            relayBaseUrl = relayBaseUrl,
            imageLoader = imageLoader,
            isRead = isRead,
            onAction = onAction,
            onShowMessage = onShowMessage,
            onClose = onDismiss,
            modifier = Modifier
                .fillMaxWidth()
                .verticalScroll(rememberScrollState())
                .padding(horizontal = 20.dp)
                .navigationBarsPadding()
                .padding(bottom = 20.dp),
        )
    }
}

/**
 * Wide windows (>= 840dp): live reading + action pane on the right of the master list.
 * The reading column is centred and capped at [BentoDimens.ReadingMaxWidth] (680dp)
 * so long lines never fatigue the eye on a 1149dp-wide landscape Xiaomi Pad 6 Pro.
 */
@Composable
fun FeedDetailPane(
    card: FeedCard?,
    relayBaseUrl: String,
    imageLoader: ImageLoader,
    isRead: Boolean,
    onAction: (FeedCardAction) -> Unit,
    onShowMessage: (String) -> Unit,
    modifier: Modifier = Modifier,
) {
    val bento = BentoTheme.colors
    Box(
        modifier = modifier
            .background(MaterialTheme.colorScheme.surface)
            .statusBarsPadding(),
    ) {
        if (card == null) {
            Column(
                modifier = Modifier.fillMaxSize(),
                horizontalAlignment = Alignment.CenterHorizontally,
                verticalArrangement = Arrangement.Center,
            ) {
                Icon(
                    imageVector = ZhishuIcons.BentoGrid,
                    contentDescription = null,
                    modifier = Modifier.size(36.dp),
                    tint = bento.textMuted,
                )
                Spacer(modifier = Modifier.height(12.dp))
                Text(
                    text = "从左侧选择一条知识卡片开始阅读",
                    style = MaterialTheme.typography.bodyMedium,
                    color = bento.textMuted,
                )
            }
        } else {
            Box(
                modifier = Modifier
                    .fillMaxSize()
                    .verticalScroll(rememberScrollState()),
                contentAlignment = Alignment.TopCenter,
            ) {
                FeedDetailContent(
                    card = card,
                    relayBaseUrl = relayBaseUrl,
                    imageLoader = imageLoader,
                    isRead = isRead,
                    onAction = onAction,
                    onShowMessage = onShowMessage,
                    onClose = null,
                    modifier = Modifier
                        .widthIn(max = BentoDimens.ReadingMaxWidth)
                        .fillMaxWidth()
                        .padding(horizontal = 28.dp, vertical = 24.dp)
                        .navigationBarsPadding(),
                )
            }
        }
    }
}

@Composable
private fun FeedDetailContent(
    card: FeedCard,
    relayBaseUrl: String,
    imageLoader: ImageLoader,
    isRead: Boolean,
    onAction: (FeedCardAction) -> Unit,
    onShowMessage: (String) -> Unit,
    onClose: (() -> Unit)?,
    modifier: Modifier = Modifier,
) {
    val context = LocalContext.current
    val bento = BentoTheme.colors
    val resolvedThumb = remember(card.thumbUrl, relayBaseUrl) {
        SafeUrlHelper.resolveSafeThumbUrl(card.thumbUrl, relayBaseUrl)
    }
    var imageFailed by remember(resolvedThumb) { mutableStateOf(false) }
    val validWebUri = remember(card.url) { SafeUrlHelper.sanitizeExternalWebUrl(card.url) }

    Column(modifier = modifier) {
        // Provenance row (+ close on sheet)
        Row(
            modifier = Modifier.fillMaxWidth(),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(10.dp),
        ) {
            SourceMark(sourceApp = card.sourceApp, size = 32.dp)
            Column(modifier = Modifier.weight(1f)) {
                Text(
                    text = SafeUrlHelper.platformDisplayName(card.sourceApp),
                    style = MaterialTheme.typography.labelLarge,
                    color = MaterialTheme.colorScheme.onSurface,
                    maxLines = 1,
                )
                val updated = SafeUrlHelper.formatRelativeOrShort(card.updatedAt)
                if (updated.isNotBlank()) {
                    Text(
                        text = "同步于 $updated",
                        style = tabularCodeStyle(),
                        color = bento.textMuted,
                        maxLines = 1,
                    )
                }
            }
            if (onClose != null) {
                IconButton(onClick = onClose) {
                    Icon(
                        imageVector = ZhishuIcons.Close,
                        contentDescription = "关闭详情",
                        modifier = Modifier.size(20.dp),
                        tint = MaterialTheme.colorScheme.onSurfaceVariant,
                    )
                }
            }
        }

        val path = listOf(card.category, card.subcategory, card.sourceBreadcrumb)
            .map { it.trim() }
            .filter { it.isNotEmpty() }
            .distinct()
            .joinToString(" · ")
        if (path.isNotEmpty()) {
            Spacer(modifier = Modifier.height(10.dp))
            Text(
                text = path,
                style = MaterialTheme.typography.bodySmall,
                color = bento.textMuted,
            )
        }

        Spacer(modifier = Modifier.height(12.dp))
        Text(
            text = card.title.ifBlank { "未命名知枢条目" },
            style = MaterialTheme.typography.headlineSmall,
            color = MaterialTheme.colorScheme.onSurface,
        )

        Spacer(modifier = Modifier.height(10.dp))
        Row(
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            if (card.isEntertainment) {
                EntertainmentBadge(compact = false)
            } else if (card.category.isNotBlank()) {
                CategoryPill(label = card.category)
            }
            card.score?.let { ScoreBadge(score = it) }
        }

        if (resolvedThumb != null && !imageFailed) {
            Spacer(modifier = Modifier.height(16.dp))
            FeedKeyFrame(
                resolvedUrl = resolvedThumb,
                contentDescription = card.title,
                imageLoader = imageLoader,
                modifier = Modifier
                    .fillMaxWidth()
                    .aspectRatio(16f / 9f)
                    .clip(RoundedCornerShape(16.dp)),
                onFailed = { imageFailed = true },
            )
        }

        if (card.summary.isNotBlank()) {
            Spacer(modifier = Modifier.height(16.dp))
            Surface(
                modifier = Modifier.fillMaxWidth(),
                shape = RoundedCornerShape(14.dp),
                color = bento.insetSurface,
                border = BorderStroke(0.5.dp, bento.hairline),
            ) {
                Column(modifier = Modifier.padding(16.dp)) {
                    Text(
                        text = "核心摘要",
                        style = MaterialTheme.typography.labelMedium,
                        color = bento.textMuted,
                    )
                    Spacer(modifier = Modifier.height(6.dp))
                    Text(
                        text = card.summary.trim(),
                        style = MaterialTheme.typography.bodyLarge,
                        color = MaterialTheme.colorScheme.onSurface,
                    )
                }
            }
        }

        if (card.url.isNotBlank()) {
            Spacer(modifier = Modifier.height(12.dp))
            Surface(
                modifier = Modifier.fillMaxWidth(),
                shape = RoundedCornerShape(12.dp),
                color = MaterialTheme.colorScheme.surface,
                border = BorderStroke(0.5.dp, bento.hairline),
            ) {
                Row(
                    modifier = Modifier.padding(horizontal = 12.dp, vertical = 10.dp),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                ) {
                    Icon(
                        imageVector = ZhishuIcons.LinkChain,
                        contentDescription = null,
                        modifier = Modifier.size(16.dp),
                        tint = bento.textMuted,
                    )
                    Text(
                        text = card.url.trim(),
                        style = tabularCodeStyle(),
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                        maxLines = 2,
                        overflow = TextOverflow.Ellipsis,
                        modifier = Modifier.weight(1f),
                    )
                }
            }
        }

        Spacer(modifier = Modifier.height(18.dp))
        HorizontalDivider(thickness = 0.5.dp, color = bento.hairline)
        Spacer(modifier = Modifier.height(14.dp))

        // Primary actions
        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.spacedBy(10.dp),
        ) {
            if (validWebUri != null) {
                Button(
                    onClick = {
                        val opened = SafeUrlHelper.openExternalUrl(context, card.url)
                        if (!opened) {
                            onShowMessage("无法打开此链接，请检查设备默认浏览器")
                        }
                    },
                    modifier = Modifier
                        .weight(1f)
                        .height(48.dp),
                    shape = RoundedCornerShape(12.dp),
                    colors = ButtonDefaults.buttonColors(
                        containerColor = MaterialTheme.colorScheme.primary,
                        contentColor = MaterialTheme.colorScheme.onPrimary,
                    ),
                ) {
                    Icon(
                        imageVector = ZhishuIcons.ExternalOpen,
                        contentDescription = null,
                        modifier = Modifier.size(18.dp),
                    )
                    Spacer(modifier = Modifier.size(6.dp))
                    Text(text = "打开原内容", style = MaterialTheme.typography.labelLarge)
                }
            }

            if (card.url.isNotBlank()) {
                OutlinedButton(
                    onClick = {
                        val clipboard = context.getSystemService(Context.CLIPBOARD_SERVICE) as? ClipboardManager
                        clipboard?.setPrimaryClip(ClipData.newPlainText("知枢链接", card.url.trim()))
                        onShowMessage("已复制原链接")
                    },
                    modifier = Modifier.height(48.dp),
                    shape = RoundedCornerShape(12.dp),
                    border = BorderStroke(0.5.dp, bento.hairlineStrong),
                ) {
                    Icon(
                        imageVector = ZhishuIcons.CopyText,
                        contentDescription = null,
                        modifier = Modifier.size(17.dp),
                    )
                    Spacer(modifier = Modifier.size(6.dp))
                    Text(text = "复制链接", style = MaterialTheme.typography.labelLarge)
                }
            }
        }

        if (card.url.isNotBlank() && validWebUri == null) {
            Text(
                text = "该条目来源链接非 http/https 协议，已出于安全原因阻止外部跳转。",
                style = MaterialTheme.typography.bodySmall,
                color = bento.warningText,
                modifier = Modifier.padding(top = 8.dp),
            )
        }

        // Quiet triage row — optimistic, with Snackbar undo handled by the caller
        Spacer(modifier = Modifier.height(10.dp))
        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.spacedBy(4.dp),
        ) {
            TriageButton(
                label = if (isRead) "标为未读" else "标为已读",
                icon = ZhishuIcons.Check,
                onClick = {
                    onAction(if (isRead) FeedCardAction.MARK_UNREAD else FeedCardAction.MARK_READ)
                },
                modifier = Modifier.weight(1f),
            )
            TriageButton(
                label = "归档",
                icon = ZhishuIcons.Archive,
                onClick = { onAction(FeedCardAction.ARCHIVE) },
                modifier = Modifier.weight(1f),
            )
            TriageButton(
                label = "忽略",
                icon = ZhishuIcons.EyeOff,
                onClick = { onAction(FeedCardAction.IGNORE) },
                modifier = Modifier.weight(1f),
            )
        }
        Text(
            text = "归档 / 忽略仅作用于本机当前会话，不会回写云端，可随时撤销。",
            style = MaterialTheme.typography.bodySmall,
            color = bento.textMuted,
            modifier = Modifier.padding(top = 6.dp),
        )
    }
}

@Composable
private fun TriageButton(
    label: String,
    icon: ImageVector,
    onClick: () -> Unit,
    modifier: Modifier = Modifier,
) {
    TextButton(
        onClick = onClick,
        modifier = modifier.height(48.dp),
        shape = RoundedCornerShape(12.dp),
    ) {
        Icon(
            imageVector = icon,
            contentDescription = null,
            modifier = Modifier.size(17.dp),
        )
        Spacer(modifier = Modifier.size(6.dp))
        Text(text = label, style = MaterialTheme.typography.labelLarge, maxLines = 1)
    }
}
