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
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.Close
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
import androidx.compose.material3.rememberModalBottomSheetState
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
import cn.zhishu.knowledge.ui.components.CategoryPill
import cn.zhishu.knowledge.ui.components.EntertainmentBadge
import cn.zhishu.knowledge.ui.components.PlatformPill
import cn.zhishu.knowledge.ui.components.SafeUrlHelper
import cn.zhishu.knowledge.ui.components.ScoreBadge
import cn.zhishu.knowledge.ui.components.ZhishuIcons
import cn.zhishu.knowledge.ui.theme.BentoTheme
import cn.zhishu.knowledge.ui.theme.TabularCodeStyle
import coil3.ImageLoader
import coil3.compose.AsyncImage
import coil3.request.ImageRequest
import coil3.request.crossfade

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun FeedDetailSheet(
    card: FeedCard,
    relayBaseUrl: String,
    imageLoader: ImageLoader,
    onDismiss: () -> Unit,
    onShowMessage: (String) -> Unit,
) {
    val sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true)
    val context = LocalContext.current
    val bento = BentoTheme.colors
    val resolvedThumb = remember(card.thumbUrl, relayBaseUrl) {
        SafeUrlHelper.resolveSafeThumbUrl(card.thumbUrl, relayBaseUrl)
    }
    var imageFailed by remember(resolvedThumb) { mutableStateOf(false) }
    val validWebUri = remember(card.url) { SafeUrlHelper.sanitizeExternalWebUrl(card.url) }

    ModalBottomSheet(
        onDismissRequest = onDismiss,
        sheetState = sheetState,
        shape = RoundedCornerShape(topStart = 24.dp, topEnd = 24.dp),
        containerColor = MaterialTheme.colorScheme.surface,
        contentColor = MaterialTheme.colorScheme.onSurface,
    ) {
        Column(
            modifier = Modifier
                .fillMaxWidth()
                .verticalScroll(rememberScrollState())
                .padding(horizontal = 20.dp)
                .navigationBarsPadding()
                .padding(bottom = 20.dp),
        ) {
            // Header provenance + close button
            Row(
                modifier = Modifier.fillMaxWidth(),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(8.dp),
            ) {
                PlatformPill(sourceApp = card.sourceApp)
                if (card.isEntertainment) {
                    EntertainmentBadge(compact = false)
                } else if (card.category.isNotBlank()) {
                    CategoryPill(label = card.category)
                }
                Spacer(modifier = Modifier.weight(1f))
                IconButton(onClick = onDismiss) {
                    Icon(
                        imageVector = Icons.Rounded.Close,
                        contentDescription = "关闭详情",
                        tint = MaterialTheme.colorScheme.onSurfaceVariant,
                    )
                }
            }

            if (card.sourceBreadcrumb.isNotBlank() || card.subcategory.isNotBlank()) {
                val path = listOf(card.category, card.subcategory, card.sourceBreadcrumb)
                    .map { it.trim() }
                    .filter { it.isNotEmpty() }
                    .distinct()
                    .joinToString(" · ")
                Text(
                    text = path,
                    style = MaterialTheme.typography.bodySmall,
                    color = bento.textMuted,
                    modifier = Modifier.padding(top = 4.dp),
                )
            }

            Spacer(modifier = Modifier.height(12.dp))

            // Full title
            Text(
                text = card.title.ifBlank { "未命名知枢条目" },
                style = MaterialTheme.typography.headlineSmall,
                color = MaterialTheme.colorScheme.onSurface,
            )

            Spacer(modifier = Modifier.height(10.dp))

            // Score + updated time row
            Row(
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(10.dp),
            ) {
                card.score?.let { ScoreBadge(score = it) }
                val updated = SafeUrlHelper.formatRelativeOrShort(card.updatedAt)
                if (updated.isNotBlank()) {
                    Text(
                        text = "同步于 $updated",
                        style = TabularCodeStyle,
                        color = bento.textMuted,
                    )
                }
            }

            // Full 16:9 image if present
            if (resolvedThumb != null && !imageFailed) {
                Spacer(modifier = Modifier.height(16.dp))
                Box(
                    modifier = Modifier
                        .fillMaxWidth()
                        .aspectRatio(16f / 9f)
                        .clip(RoundedCornerShape(16.dp))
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
                }
            }

            // Full summary card
            if (card.summary.isNotBlank()) {
                Spacer(modifier = Modifier.height(16.dp))
                Surface(
                    modifier = Modifier.fillMaxWidth(),
                    shape = RoundedCornerShape(14.dp),
                    color = bento.insetSurface,
                    border = BorderStroke(1.dp, bento.hairline),
                ) {
                    Column(modifier = Modifier.padding(14.dp)) {
                        Text(
                            text = "核心摘要",
                            style = MaterialTheme.typography.labelMedium,
                            color = MaterialTheme.colorScheme.primary,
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

            // Source URL card
            if (card.url.isNotBlank()) {
                Spacer(modifier = Modifier.height(14.dp))
                Surface(
                    modifier = Modifier.fillMaxWidth(),
                    shape = RoundedCornerShape(12.dp),
                    color = MaterialTheme.colorScheme.surface,
                    border = BorderStroke(1.dp, bento.hairline),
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
                            style = TabularCodeStyle,
                            color = MaterialTheme.colorScheme.onSurfaceVariant,
                            maxLines = 2,
                            overflow = TextOverflow.Ellipsis,
                            modifier = Modifier.weight(1f),
                        )
                    }
                }
            }

            Spacer(modifier = Modifier.height(18.dp))
            HorizontalDivider(thickness = 1.dp, color = bento.hairline)
            Spacer(modifier = Modifier.height(14.dp))

            // Actions row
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
                        Spacer(modifier = Modifier.width(6.dp))
                        Text(
                            text = "打开原内容",
                            style = MaterialTheme.typography.labelLarge,
                        )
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
                        border = BorderStroke(1.dp, bento.hairlineStrong),
                    ) {
                        Icon(
                            imageVector = ZhishuIcons.CopyText,
                            contentDescription = null,
                            modifier = Modifier.size(17.dp),
                        )
                        Spacer(modifier = Modifier.width(6.dp))
                        Text(
                            text = "复制链接",
                            style = MaterialTheme.typography.labelLarge,
                        )
                    }
                }
            }

            if (card.url.isNotBlank() && validWebUri == null) {
                Text(
                    text = "该条目来源链接非 http/https 协议，已出于安全原因阻止外部跳转。",
                    style = MaterialTheme.typography.bodySmall,
                    color = bento.amberText,
                    modifier = Modifier.padding(top = 8.dp),
                )
            }
        }
    }
}
