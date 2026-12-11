package cn.zhishu.knowledge.ui.capture

import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.PickVisualMediaRequest
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyListScope
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.OutlinedTextFieldDefaults
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.VerticalDivider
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
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import cn.zhishu.knowledge.core.db.CaptureSyncState
import cn.zhishu.knowledge.core.db.PendingCaptureEntity
import cn.zhishu.knowledge.ui.components.BentoCard
import cn.zhishu.knowledge.ui.components.BentoEmptyState
import cn.zhishu.knowledge.ui.components.EmptyIllustrationKind
import cn.zhishu.knowledge.ui.components.QuietFilterChip
import cn.zhishu.knowledge.ui.components.SafeUrlHelper
import cn.zhishu.knowledge.ui.components.ZhishuIcons
import cn.zhishu.knowledge.ui.components.rememberThemeImageFilter
import cn.zhishu.knowledge.ui.theme.BentoDimens
import cn.zhishu.knowledge.ui.theme.BentoTheme
import cn.zhishu.knowledge.ui.theme.ZhishuWindow
import cn.zhishu.knowledge.ui.theme.tabularCodeStyle
import cn.zhishu.knowledge.ui.theme.tabularSubMetricStyle
import coil3.ImageLoader
import coil3.compose.AsyncImage
import coil3.request.ImageRequest

@Composable
fun CaptureScreen(
    viewModel: CaptureViewModel,
    imageLoader: ImageLoader,
    onNavigateToSettings: () -> Unit,
    onShowMessage: (String) -> Unit,
    modifier: Modifier = Modifier,
) {
    val state by viewModel.uiState.collectAsStateWithLifecycle()
    val context = LocalContext.current
    val expanded = ZhishuWindow.widthClass.isExpanded
    var confirmClearSynced by remember { mutableStateOf(false) }

    val pickMediaLauncher = rememberLauncherForActivityResult(
        contract = ActivityResultContracts.PickVisualMedia(),
    ) { uri ->
        if (uri != null) {
            viewModel.onImageSelected(uri)
        }
    }
    val launchPicker: () -> Unit = {
        pickMediaLauncher.launch(
            PickVisualMediaRequest(ActivityResultContracts.PickVisualMedia.ImageOnly),
        )
    }

    if (expanded) {
        // Two-column Bento: left = quick input / clipboard / one-tap store, right = queue state
        Row(modifier = modifier.fillMaxSize()) {
            LazyColumn(
                modifier = Modifier
                    .weight(1f)
                    .fillMaxHeight()
                    .statusBarsPadding(),
                contentPadding = PaddingValues(start = 28.dp, end = 20.dp, top = 12.dp, bottom = 28.dp),
                verticalArrangement = Arrangement.spacedBy(BentoDimens.GridGap),
            ) {
                composerItems(
                    state = state,
                    viewModel = viewModel,
                    imageLoader = imageLoader,
                    onNavigateToSettings = onNavigateToSettings,
                    onShowMessage = onShowMessage,
                    onPickImage = launchPicker,
                )
            }
            VerticalDivider(
                modifier = Modifier.fillMaxHeight(),
                thickness = BentoDimens.DividerWidth,
                color = BentoTheme.colors.hairline,
            )
            LazyColumn(
                modifier = Modifier
                    .weight(1f)
                    .fillMaxHeight()
                    .statusBarsPadding(),
                contentPadding = PaddingValues(start = 20.dp, end = 28.dp, top = 12.dp, bottom = 28.dp),
                verticalArrangement = Arrangement.spacedBy(BentoDimens.GridGap),
            ) {
                item(key = "sync_overview") {
                    QueueOverviewCard(state = state)
                }
                queueItems(
                    state = state,
                    viewModel = viewModel,
                    context = context,
                    onShowMessage = onShowMessage,
                    onRequestClearSynced = { confirmClearSynced = true },
                )
            }
        }
    } else {
        LazyColumn(
            modifier = modifier
                .fillMaxSize()
                .statusBarsPadding(),
            contentPadding = PaddingValues(
                start = BentoDimens.ScreenHorizontal,
                end = BentoDimens.ScreenHorizontal,
                top = 12.dp,
                bottom = 28.dp,
            ),
            verticalArrangement = Arrangement.spacedBy(BentoDimens.GridGap),
        ) {
            composerItems(
                state = state,
                viewModel = viewModel,
                imageLoader = imageLoader,
                onNavigateToSettings = onNavigateToSettings,
                onShowMessage = onShowMessage,
                onPickImage = launchPicker,
            )
            queueItems(
                state = state,
                viewModel = viewModel,
                context = context,
                onShowMessage = onShowMessage,
                onRequestClearSynced = { confirmClearSynced = true },
            )
        }
    }

    // Irreversible deletion always requires an explicit confirmation
    state.pendingDeleteItem?.let { item ->
        val synced = item.syncState == CaptureSyncState.SYNCED
        AlertDialog(
            onDismissRequest = viewModel::dismissDeleteDialog,
            containerColor = BentoTheme.colors.floating,
            title = {
                Text(
                    text = if (synced) "删除本机记录？" else "删除未受理草稿？",
                    style = MaterialTheme.typography.titleMedium,
                )
            },
            text = {
                Text(
                    text = if (synced) {
                        "该条目已被 Relay 受理；删除只会清除本机队列记录与私有图片副本，不影响云端，且不可撤销。"
                    } else {
                        "该条目尚未被 Relay 受理，删除后会同时清除本机队列与私有图片副本，且不可撤销。"
                    },
                    style = MaterialTheme.typography.bodyMedium,
                )
            },
            confirmButton = {
                Button(
                    onClick = { viewModel.confirmDelete(onShowMessage) },
                    colors = ButtonDefaults.buttonColors(
                        containerColor = MaterialTheme.colorScheme.error,
                        contentColor = MaterialTheme.colorScheme.onError,
                    ),
                ) {
                    Text("确认删除")
                }
            },
            dismissButton = {
                TextButton(onClick = viewModel::dismissDeleteDialog) {
                    Text("取消")
                }
            },
        )
    }

    if (confirmClearSynced) {
        AlertDialog(
            onDismissRequest = { confirmClearSynced = false },
            containerColor = BentoTheme.colors.floating,
            title = { Text("清理已受理记录？", style = MaterialTheme.typography.titleMedium) },
            text = {
                Text(
                    text = "将移除本机队列中所有已被 Relay 受理的 ${state.syncedCount} 条记录与对应图片副本，云端内容不受影响，且不可撤销。",
                    style = MaterialTheme.typography.bodyMedium,
                )
            },
            confirmButton = {
                Button(
                    onClick = {
                        confirmClearSynced = false
                        viewModel.clearSynced(onShowMessage)
                    },
                    colors = ButtonDefaults.buttonColors(
                        containerColor = MaterialTheme.colorScheme.error,
                        contentColor = MaterialTheme.colorScheme.onError,
                    ),
                ) {
                    Text("确认清理")
                }
            },
            dismissButton = {
                TextButton(onClick = { confirmClearSynced = false }) {
                    Text("取消")
                }
            },
        )
    }
}

// ─────────────────────────────── Left column / top section ───────────────────────────────

private fun LazyListScope.composerItems(
    state: CaptureUiState,
    viewModel: CaptureViewModel,
    imageLoader: ImageLoader,
    onNavigateToSettings: () -> Unit,
    onShowMessage: (String) -> Unit,
    onPickImage: () -> Unit,
) {
    item(key = "header") {
        val bento = BentoTheme.colors
        Row(
            modifier = Modifier.fillMaxWidth(),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Column(modifier = Modifier.weight(1f)) {
                Text(
                    text = "快录投递",
                    style = MaterialTheme.typography.headlineMedium,
                    color = MaterialTheme.colorScheme.onBackground,
                )
                Row(
                    modifier = Modifier.padding(top = 2.dp),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(6.dp),
                ) {
                    Box(
                        modifier = Modifier
                            .size(6.dp)
                            .background(if (state.isRelayReady) bento.success else bento.warning, CircleShape),
                    )
                    Text(
                        text = if (state.isRelayReady) {
                            "本机先落盘，后台自动投递至个人 Relay"
                        } else {
                            "未配置 Relay · 当前内容仅保存在本机离线队列"
                        },
                        style = MaterialTheme.typography.bodySmall,
                        color = bento.textMuted,
                    )
                }
            }
            if (!state.isRelayReady) {
                TextButton(onClick = onNavigateToSettings) {
                    Text("去配置", style = MaterialTheme.typography.labelMedium)
                }
            }
        }
    }

    item(key = "clipboard_bar") {
        val context = LocalContext.current
        ClipboardQuickDetectBar(
            detectedUrl = state.detectedClipboardUrl,
            detectedText = state.detectedClipboardText,
            onReadClipboard = {
                val clipboard = context.getSystemService(Context.CLIPBOARD_SERVICE) as? ClipboardManager
                val raw = clipboard?.primaryClip?.takeIf { it.itemCount > 0 }
                    ?.getItemAt(0)?.coerceToText(context)?.toString()
                viewModel.inspectClipboardText(raw, onShowMessage)
            },
            onApplyDetected = { viewModel.applyDetectedClipboard(onShowMessage) },
            onDismissDetected = viewModel::dismissDetectedClipboard,
        )
    }

    item(key = "composer") {
        val context = LocalContext.current
        val bento = BentoTheme.colors
        val imageFilter = rememberThemeImageFilter()
        BentoCard(
            modifier = Modifier.fillMaxWidth(),
            shape = RoundedCornerShape(BentoDimens.HeroRadius),
        ) {
            Text(
                text = "随手记录链接、摘录或图片",
                style = MaterialTheme.typography.titleSmall,
                color = MaterialTheme.colorScheme.onSurface,
            )
            Spacer(modifier = Modifier.height(10.dp))

            OutlinedTextField(
                value = state.urlInput,
                onValueChange = viewModel::onUrlChanged,
                modifier = Modifier.fillMaxWidth(),
                singleLine = true,
                shape = RoundedCornerShape(12.dp),
                placeholder = {
                    Text(
                        text = "可选：粘贴 https:// 链接",
                        style = MaterialTheme.typography.bodyMedium,
                    )
                },
                leadingIcon = {
                    Icon(
                        imageVector = ZhishuIcons.LinkChain,
                        contentDescription = null,
                        modifier = Modifier.size(18.dp),
                        tint = bento.textMuted,
                    )
                },
                trailingIcon = if (state.urlInput.isNotEmpty()) {
                    {
                        IconButton(onClick = { viewModel.onUrlChanged("") }) {
                            Icon(
                                imageVector = ZhishuIcons.Close,
                                contentDescription = "清空链接",
                                modifier = Modifier.size(18.dp),
                            )
                        }
                    }
                } else {
                    null
                },
                colors = quietTextFieldColors(),
            )

            Spacer(modifier = Modifier.height(10.dp))

            OutlinedTextField(
                value = state.textInput,
                onValueChange = viewModel::onTextChanged,
                modifier = Modifier.fillMaxWidth(),
                minLines = 3,
                maxLines = 6,
                shape = RoundedCornerShape(12.dp),
                placeholder = {
                    Text(
                        text = "输入灵感笔记、群通知、分享口令或待脱水摘录…",
                        style = MaterialTheme.typography.bodyMedium,
                    )
                },
                colors = quietTextFieldColors(),
            )

            // Selected image preview strip
            state.selectedImageUri?.let { uri ->
                Spacer(modifier = Modifier.height(12.dp))
                Surface(
                    modifier = Modifier.fillMaxWidth(),
                    shape = RoundedCornerShape(12.dp),
                    color = bento.insetSurface,
                    border = BorderStroke(0.5.dp, bento.hairline),
                ) {
                    Row(
                        modifier = Modifier.padding(start = 8.dp, top = 8.dp, bottom = 8.dp, end = 0.dp),
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(10.dp),
                    ) {
                        AsyncImage(
                            model = ImageRequest.Builder(context).data(uri).build(),
                            contentDescription = "已选图片预览",
                            imageLoader = imageLoader,
                            contentScale = ContentScale.Crop,
                            colorFilter = imageFilter,
                            modifier = Modifier
                                .size(56.dp)
                                .clip(RoundedCornerShape(8.dp))
                                .background(MaterialTheme.colorScheme.surface),
                        )
                        Column(modifier = Modifier.weight(1f)) {
                            Text(
                                text = "已附加 1 张图片",
                                style = MaterialTheme.typography.labelLarge,
                                color = MaterialTheme.colorScheme.onSurface,
                            )
                            Text(
                                text = "提交时将自动拷入应用私有区，安全上传（单图上限 8 MiB）",
                                style = MaterialTheme.typography.bodySmall,
                                color = bento.textMuted,
                                maxLines = 2,
                            )
                        }
                        IconButton(onClick = { viewModel.onImageSelected(null) }) {
                            Icon(
                                imageVector = ZhishuIcons.Close,
                                contentDescription = "移除图片",
                                modifier = Modifier.size(20.dp),
                                tint = MaterialTheme.colorScheme.onSurfaceVariant,
                            )
                        }
                    }
                }
            }

            Spacer(modifier = Modifier.height(14.dp))

            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.spacedBy(10.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                OutlinedButton(
                    onClick = onPickImage,
                    modifier = Modifier.height(48.dp),
                    shape = RoundedCornerShape(12.dp),
                    border = BorderStroke(0.5.dp, bento.hairlineStrong),
                ) {
                    Icon(
                        imageVector = ZhishuIcons.PhotoImage,
                        contentDescription = null,
                        modifier = Modifier.size(18.dp),
                    )
                    Spacer(modifier = Modifier.width(6.dp))
                    Text(
                        text = if (state.selectedImageUri == null) "选择图片" else "更换图片",
                        style = MaterialTheme.typography.labelLarge,
                    )
                }

                Button(
                    onClick = { viewModel.submitCapture(context, onShowMessage) },
                    enabled = state.canSubmit,
                    modifier = Modifier
                        .weight(1f)
                        .height(48.dp),
                    shape = RoundedCornerShape(12.dp),
                    colors = ButtonDefaults.buttonColors(
                        containerColor = MaterialTheme.colorScheme.primary,
                        contentColor = MaterialTheme.colorScheme.onPrimary,
                    ),
                ) {
                    if (state.isSubmitting) {
                        CircularProgressIndicator(
                            modifier = Modifier.size(18.dp),
                            strokeWidth = 2.dp,
                            color = MaterialTheme.colorScheme.onPrimary,
                        )
                        Spacer(modifier = Modifier.width(8.dp))
                        Text("正在收下…", style = MaterialTheme.typography.labelLarge)
                    } else {
                        Icon(
                            imageVector = ZhishuIcons.PaperPlane,
                            contentDescription = null,
                            modifier = Modifier.size(18.dp),
                        )
                        Spacer(modifier = Modifier.width(6.dp))
                        Text(
                            text = if (state.isRelayReady) "收下并投递" else "暂存本机队列",
                            style = MaterialTheme.typography.labelLarge,
                        )
                    }
                }
            }
        }
    }
}

@Composable
private fun quietTextFieldColors() = OutlinedTextFieldDefaults.colors(
    focusedBorderColor = MaterialTheme.colorScheme.primary,
    unfocusedBorderColor = BentoTheme.colors.hairlineStrong,
    focusedContainerColor = BentoTheme.colors.insetSurface.copy(alpha = 0.5f),
    unfocusedContainerColor = BentoTheme.colors.insetSurface.copy(alpha = 0.5f),
)

// ─────────────────────────────── Right column / bottom section ───────────────────────────────

private fun LazyListScope.queueItems(
    state: CaptureUiState,
    viewModel: CaptureViewModel,
    context: Context,
    onShowMessage: (String) -> Unit,
    onRequestClearSynced: () -> Unit,
) {
    item(key = "queue_header") {
        Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
            Row(
                modifier = Modifier.fillMaxWidth(),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.SpaceBetween,
            ) {
                Text(
                    text = "本机投递队列 (${state.items.size})",
                    style = MaterialTheme.typography.titleMedium,
                    color = MaterialTheme.colorScheme.onBackground,
                )
                Row(horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                    if (state.failedCount > 0) {
                        TextButton(onClick = { viewModel.retryAllFailed(onShowMessage) }) {
                            Text(
                                text = "重试失败 (${state.failedCount})",
                                style = MaterialTheme.typography.labelMedium,
                                color = MaterialTheme.colorScheme.error,
                            )
                        }
                    }
                    if (state.syncedCount > 0) {
                        TextButton(onClick = onRequestClearSynced) {
                            Text(
                                text = "清理已受理",
                                style = MaterialTheme.typography.labelMedium,
                            )
                        }
                    }
                }
            }

            LazyRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                items(QueueFilter.entries, key = { it.name }) { filter ->
                    val count = when (filter) {
                        QueueFilter.ALL -> state.items.size
                        QueueFilter.ACTIVE -> state.activeCount
                        QueueFilter.FAILED -> state.failedCount
                        QueueFilter.SYNCED -> state.syncedCount
                    }
                    QuietFilterChip(
                        label = "${filter.label} $count",
                        selected = state.queueFilter == filter,
                        onClick = { viewModel.onFilterSelected(filter) },
                    )
                }
            }
        }
    }

    val filtered = state.filteredItems
    if (filtered.isEmpty()) {
        item(key = "queue_empty") {
            BentoEmptyState(
                kind = EmptyIllustrationKind.CAPTURE_EMPTY,
                title = if (state.items.isEmpty()) "投递队列目前是空的" else "该状态下暂无记录",
                description = if (state.items.isEmpty()) {
                    "在输入区粘贴链接或选图投递，也可以直接在微信、X、浏览器中通过「系统分享 → 知枢」一键收下。"
                } else {
                    "切换到「全部」可查看完整的本机投递记录。"
                },
                primaryActionLabel = if (state.queueFilter != QueueFilter.ALL) "查看全部队列" else null,
                onPrimaryAction = if (state.queueFilter != QueueFilter.ALL) {
                    { viewModel.onFilterSelected(QueueFilter.ALL) }
                } else {
                    null
                },
            )
        }
    } else {
        items(
            items = filtered,
            key = { it.id },
        ) { entity ->
            CaptureQueueCard(
                entity = entity,
                onRetry = { viewModel.retryOne(entity.id, onShowMessage) },
                onCopy = {
                    val content = listOf(entity.text.trim(), entity.url.trim())
                        .filter { it.isNotEmpty() }
                        .joinToString("\n")
                    if (content.isNotEmpty()) {
                        val clipboard = context.getSystemService(Context.CLIPBOARD_SERVICE) as? ClipboardManager
                        clipboard?.setPrimaryClip(ClipData.newPlainText("知枢草稿", content))
                        onShowMessage("已复制原文")
                    }
                },
                onDelete = { viewModel.requestDelete(entity, onShowMessage) },
            )
        }
    }
}

/** Wide-screen only: at-a-glance state of the offline / sync queue. */
@Composable
private fun QueueOverviewCard(state: CaptureUiState) {
    val bento = BentoTheme.colors
    BentoCard(
        modifier = Modifier.fillMaxWidth(),
        shape = RoundedCornerShape(BentoDimens.HeroRadius),
    ) {
        Text(
            text = "同步队列概览",
            style = MaterialTheme.typography.titleSmall,
            color = MaterialTheme.colorScheme.onSurface,
        )
        Row(
            modifier = Modifier.padding(top = 4.dp),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(6.dp),
        ) {
            Box(
                modifier = Modifier
                    .size(6.dp)
                    .background(if (state.isRelayReady) bento.success else bento.warning, CircleShape),
            )
            Text(
                text = if (state.isRelayReady) "Relay 已就绪 · 后台自动重试上传" else "Relay 未就绪 · 仅本机离线队列",
                style = MaterialTheme.typography.bodySmall,
                color = bento.textMuted,
            )
        }
        Spacer(modifier = Modifier.height(14.dp))
        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.spacedBy(10.dp),
        ) {
            OverviewMetric("待上传", state.activeCount, bento.warning, Modifier.weight(1f))
            OverviewMetric("失败", state.failedCount, bento.danger, Modifier.weight(1f))
            OverviewMetric("已受理", state.syncedCount, bento.success, Modifier.weight(1f))
        }
    }
}

@Composable
private fun OverviewMetric(
    label: String,
    value: Int,
    dot: androidx.compose.ui.graphics.Color,
    modifier: Modifier = Modifier,
) {
    val bento = BentoTheme.colors
    Surface(
        modifier = modifier,
        shape = RoundedCornerShape(12.dp),
        color = bento.insetSurface,
    ) {
        Column(modifier = Modifier.padding(horizontal = 12.dp, vertical = 10.dp)) {
            Row(
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(5.dp),
            ) {
                Box(
                    modifier = Modifier
                        .size(6.dp)
                        .background(dot, CircleShape),
                )
                Text(
                    text = label,
                    style = MaterialTheme.typography.labelMedium,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
            }
            Text(
                text = value.toString(),
                style = tabularSubMetricStyle(),
                color = MaterialTheme.colorScheme.onSurface,
                modifier = Modifier.padding(top = 4.dp),
            )
        }
    }
}

@Composable
private fun ClipboardQuickDetectBar(
    detectedUrl: String?,
    detectedText: String?,
    onReadClipboard: () -> Unit,
    onApplyDetected: () -> Unit,
    onDismissDetected: () -> Unit,
) {
    val bento = BentoTheme.colors
    if (detectedUrl != null || detectedText != null) {
        BentoCard(
            modifier = Modifier.fillMaxWidth(),
            containerColor = bento.insetSurface,
            borderColor = MaterialTheme.colorScheme.primary.copy(alpha = 0.35f),
            contentPadding = PaddingValues(start = 14.dp, top = 6.dp, bottom = 6.dp, end = 4.dp),
        ) {
            Row(
                modifier = Modifier.fillMaxWidth(),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(8.dp),
            ) {
                Icon(
                    imageVector = ZhishuIcons.LinkChain,
                    contentDescription = null,
                    modifier = Modifier.size(18.dp),
                    tint = MaterialTheme.colorScheme.primary,
                )
                Column(modifier = Modifier.weight(1f)) {
                    Text(
                        text = if (detectedUrl != null) "已识别剪贴板链接" else "已读取剪贴板文本",
                        style = MaterialTheme.typography.labelLarge,
                        color = MaterialTheme.colorScheme.onSurface,
                    )
                    Text(
                        text = detectedUrl ?: detectedText.orEmpty(),
                        style = tabularCodeStyle(),
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                        maxLines = 1,
                        overflow = TextOverflow.Ellipsis,
                    )
                }
                TextButton(onClick = onApplyDetected) {
                    Text("一键填入", style = MaterialTheme.typography.labelLarge)
                }
                IconButton(onClick = onDismissDetected) {
                    Icon(
                        imageVector = ZhishuIcons.Close,
                        contentDescription = "关闭提示",
                        modifier = Modifier.size(18.dp),
                        tint = MaterialTheme.colorScheme.onSurfaceVariant,
                    )
                }
            }
        }
    } else {
        BentoCard(
            modifier = Modifier.fillMaxWidth(),
            contentPadding = PaddingValues(horizontal = 14.dp, vertical = 12.dp),
            onClick = onReadClipboard,
        ) {
            Row(
                modifier = Modifier.fillMaxWidth(),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(10.dp),
            ) {
                Box(
                    modifier = Modifier
                        .size(36.dp)
                        .background(bento.insetSurface, RoundedCornerShape(10.dp)),
                    contentAlignment = Alignment.Center,
                ) {
                    Icon(
                        imageVector = ZhishuIcons.ClipboardPaste,
                        contentDescription = null,
                        modifier = Modifier.size(19.dp),
                        tint = MaterialTheme.colorScheme.onSurfaceVariant,
                    )
                }
                Column(modifier = Modifier.weight(1f)) {
                    Text(
                        text = "剪贴板链接快速识别",
                        style = MaterialTheme.typography.titleSmall,
                        color = MaterialTheme.colorScheme.onSurface,
                    )
                    Text(
                        text = "点此读取剪贴板中的 http/https 链接或文本（不后台监听）",
                        style = MaterialTheme.typography.bodySmall,
                        color = bento.textMuted,
                    )
                }
                Text(
                    text = "识别",
                    style = MaterialTheme.typography.labelLarge,
                    color = MaterialTheme.colorScheme.primary,
                )
            }
        }
    }
}

@Composable
private fun CaptureQueueCard(
    entity: PendingCaptureEntity,
    onRetry: () -> Unit,
    onCopy: () -> Unit,
    onDelete: () -> Unit,
) {
    val bento = BentoTheme.colors
    val hasImage = !entity.localImagePath.isNullOrBlank()
    val borderColor = if (entity.syncState == CaptureSyncState.FAILED) {
        bento.danger.copy(alpha = 0.45f)
    } else {
        bento.hairline
    }

    BentoCard(
        modifier = Modifier.fillMaxWidth(),
        borderColor = borderColor,
        contentPadding = PaddingValues(start = 14.dp, top = 14.dp, end = 6.dp, bottom = 4.dp),
    ) {
        Column(modifier = Modifier.padding(end = 8.dp)) {
            Row(
                modifier = Modifier.fillMaxWidth(),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(8.dp),
            ) {
                SyncStatePill(syncState = entity.syncState)

                if (hasImage) {
                    Surface(
                        shape = RoundedCornerShape(6.dp),
                        color = bento.insetSurface,
                    ) {
                        Row(
                            modifier = Modifier.padding(horizontal = 6.dp, vertical = 2.dp),
                            verticalAlignment = Alignment.CenterVertically,
                            horizontalArrangement = Arrangement.spacedBy(3.dp),
                        ) {
                            Icon(
                                imageVector = ZhishuIcons.PhotoImage,
                                contentDescription = null,
                                modifier = Modifier.size(12.dp),
                                tint = bento.textMuted,
                            )
                            Text(
                                text = entity.imageMime?.substringAfter("/")?.uppercase() ?: "图片",
                                style = tabularCodeStyle(),
                                color = bento.textMuted,
                            )
                        }
                    }
                }

                Spacer(modifier = Modifier.weight(1f))

                Text(
                    text = SafeUrlHelper.formatEpochMs(entity.createdAtEpochMs),
                    style = tabularCodeStyle(),
                    color = bento.textMuted,
                )
            }

            if (entity.text.isNotBlank()) {
                Spacer(modifier = Modifier.height(8.dp))
                Text(
                    text = entity.text.trim(),
                    style = MaterialTheme.typography.bodyMedium,
                    color = MaterialTheme.colorScheme.onSurface,
                    maxLines = 3,
                    overflow = TextOverflow.Ellipsis,
                )
            }

            if (entity.url.isNotBlank()) {
                Spacer(modifier = Modifier.height(6.dp))
                Row(
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(6.dp),
                ) {
                    Icon(
                        imageVector = ZhishuIcons.LinkChain,
                        contentDescription = null,
                        modifier = Modifier.size(14.dp),
                        tint = MaterialTheme.colorScheme.primary,
                    )
                    Text(
                        text = entity.url.trim(),
                        style = tabularCodeStyle(),
                        color = MaterialTheme.colorScheme.primary,
                        maxLines = 1,
                        overflow = TextOverflow.Ellipsis,
                    )
                }
            }

            if (entity.text.isBlank() && entity.url.isBlank() && hasImage) {
                Spacer(modifier = Modifier.height(8.dp))
                Text(
                    text = "纯图片投递（${entity.sourceApp.ifBlank { "android" }}）",
                    style = MaterialTheme.typography.bodyMedium,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
            }

            if (entity.syncState == CaptureSyncState.SYNCED) {
                Spacer(modifier = Modifier.height(8.dp))
                val remoteTag = entity.remoteId?.takeIf { it.isNotBlank() }?.let { " · 受理号 ${it.take(10)}" }.orEmpty()
                Text(
                    text = "Relay 已接收$remoteTag（等待桌面端拉取与脱水）",
                    style = MaterialTheme.typography.bodySmall,
                    color = bento.successText,
                )
            }

            val errorText = entity.errorMessage
            if (entity.syncState == CaptureSyncState.FAILED && !errorText.isNullOrBlank()) {
                Spacer(modifier = Modifier.height(8.dp))
                Surface(
                    modifier = Modifier.fillMaxWidth(),
                    shape = RoundedCornerShape(10.dp),
                    color = MaterialTheme.colorScheme.errorContainer,
                ) {
                    Row(
                        modifier = Modifier.padding(horizontal = 10.dp, vertical = 8.dp),
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(6.dp),
                    ) {
                        Icon(
                            imageVector = ZhishuIcons.Warning,
                            contentDescription = null,
                            modifier = Modifier.size(15.dp),
                            tint = MaterialTheme.colorScheme.error,
                        )
                        Text(
                            text = errorText,
                            style = MaterialTheme.typography.bodySmall,
                            color = MaterialTheme.colorScheme.onErrorContainer,
                            maxLines = 3,
                            overflow = TextOverflow.Ellipsis,
                        )
                    }
                }
            }
        }

        Spacer(modifier = Modifier.height(2.dp))
        Row(
            modifier = Modifier.fillMaxWidth(),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.End,
        ) {
            if (entity.text.isNotBlank() || entity.url.isNotBlank()) {
                QueueActionButton(label = "复制", icon = ZhishuIcons.CopyText, onClick = onCopy)
            }
            if (entity.syncState == CaptureSyncState.FAILED) {
                QueueActionButton(label = "重试", icon = ZhishuIcons.Refresh, onClick = onRetry)
            }
            QueueActionButton(
                label = "删除",
                icon = ZhishuIcons.Trash,
                onClick = onDelete,
                muted = true,
            )
        }
    }
}

@Composable
private fun QueueActionButton(
    label: String,
    icon: androidx.compose.ui.graphics.vector.ImageVector,
    onClick: () -> Unit,
    muted: Boolean = false,
) {
    val tint = if (muted) BentoTheme.colors.textMuted else MaterialTheme.colorScheme.primary
    TextButton(
        onClick = onClick,
        modifier = Modifier.heightIn(min = 48.dp),
        contentPadding = PaddingValues(horizontal = 12.dp, vertical = 4.dp),
    ) {
        Icon(
            imageVector = icon,
            contentDescription = null,
            modifier = Modifier.size(16.dp),
            tint = tint,
        )
        Spacer(modifier = Modifier.width(4.dp))
        Text(
            text = label,
            style = MaterialTheme.typography.labelMedium,
            color = tint,
        )
    }
}

@Composable
private fun SyncStatePill(syncState: CaptureSyncState) {
    val bento = BentoTheme.colors
    val (label, dot) = when (syncState) {
        CaptureSyncState.PENDING -> "等待上传" to bento.warning
        CaptureSyncState.UPLOADING -> "正在上传" to MaterialTheme.colorScheme.primary
        CaptureSyncState.SYNCED -> "Relay 已受理" to bento.success
        CaptureSyncState.FAILED -> "上传失败" to bento.danger
    }
    val textColor = when (syncState) {
        CaptureSyncState.FAILED -> bento.dangerText
        else -> MaterialTheme.colorScheme.onSurfaceVariant
    }

    Surface(
        shape = RoundedCornerShape(999.dp),
        color = bento.insetSurface,
    ) {
        Row(
            modifier = Modifier.padding(horizontal = 9.dp, vertical = 3.dp),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(6.dp),
        ) {
            if (syncState == CaptureSyncState.UPLOADING) {
                CircularProgressIndicator(
                    modifier = Modifier.size(11.dp),
                    strokeWidth = 1.6.dp,
                    color = dot,
                )
            } else {
                Box(
                    modifier = Modifier
                        .size(6.dp)
                        .background(dot, CircleShape),
                )
            }
            Text(
                text = label,
                style = MaterialTheme.typography.labelSmall,
                color = textColor,
            )
        }
    }
}
