package cn.zhishu.knowledge.ui.feed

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
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.VerticalDivider
import androidx.compose.material3.pulltorefresh.PullToRefreshBox
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import cn.zhishu.knowledge.core.model.FeedCard
import cn.zhishu.knowledge.core.model.RelayMode
import cn.zhishu.knowledge.ui.components.BentoCard
import cn.zhishu.knowledge.ui.components.BentoEmptyState
import cn.zhishu.knowledge.ui.components.CategoryFilterRow
import cn.zhishu.knowledge.ui.components.EmptyIllustrationKind
import cn.zhishu.knowledge.ui.components.FeedCardAction
import cn.zhishu.knowledge.ui.components.FeedLoadingSkeleton
import cn.zhishu.knowledge.ui.components.FeedTile
import cn.zhishu.knowledge.ui.components.ZhishuIcons
import cn.zhishu.knowledge.ui.theme.BentoDimens
import cn.zhishu.knowledge.ui.theme.BentoTheme
import cn.zhishu.knowledge.ui.theme.ZhishuWindow
import cn.zhishu.knowledge.ui.theme.tabularCodeStyle
import cn.zhishu.knowledge.ui.theme.tabularMetricStyle
import coil3.ImageLoader

@Composable
fun FeedScreen(
    viewModel: FeedViewModel,
    imageLoader: ImageLoader,
    onNavigateToCapture: () -> Unit,
    onNavigateToSchedule: () -> Unit,
    onNavigateToSettings: () -> Unit,
    onShowMessage: (String) -> Unit,
    onShowUndo: (message: String, onUndo: () -> Unit) -> Unit,
    modifier: Modifier = Modifier,
) {
    val state by viewModel.uiState.collectAsStateWithLifecycle()
    val expanded = ZhishuWindow.widthClass.isExpanded

    // Optimistic update first, then offer an undo through the Snackbar.
    val onCardAction: (FeedCardAction, FeedCard) -> Unit = remember(viewModel, onShowUndo) {
        { action, card ->
            viewModel.perform(action, card)
            onShowUndo(feedActionMessage(action, card)) { viewModel.undo(action, card.id) }
        }
    }

    // Leaving the wide layout must not leave a stale modal sheet behind.
    LaunchedEffect(expanded) {
        if (expanded) viewModel.dismissDetail()
    }

    FeedScreenContent(
        state = state,
        expanded = expanded,
        imageLoader = imageLoader,
        onRefresh = { viewModel.refresh(isUserRefresh = true) },
        onSelectCategory = viewModel::selectCategory,
        onToggleHideEntertainment = viewModel::toggleHideEntertainment,
        onOpenCard = viewModel::openDetail,
        onFocusCard = viewModel::focusCard,
        onDismissDetail = viewModel::dismissDetail,
        onCardAction = onCardAction,
        onRestoreTriaged = viewModel::restoreTriaged,
        onNavigateToCapture = onNavigateToCapture,
        onNavigateToSchedule = onNavigateToSchedule,
        onNavigateToSettings = onNavigateToSettings,
        onShowMessage = onShowMessage,
        modifier = modifier,
    )
}

private fun feedActionMessage(action: FeedCardAction, card: FeedCard): String {
    val shortTitle = card.title.trim().let { if (it.length > 14) it.take(14) + "…" else it }
    return when (action) {
        FeedCardAction.MARK_READ -> "已标为已读"
        FeedCardAction.MARK_UNREAD -> "已标为未读"
        FeedCardAction.ARCHIVE -> if (shortTitle.isNotEmpty()) "已归档「$shortTitle」" else "已归档"
        FeedCardAction.IGNORE -> if (shortTitle.isNotEmpty()) "已忽略「$shortTitle」" else "已忽略此条"
    }
}

@Composable
private fun FeedScreenContent(
    state: FeedUiState,
    expanded: Boolean,
    imageLoader: ImageLoader,
    onRefresh: () -> Unit,
    onSelectCategory: (String?) -> Unit,
    onToggleHideEntertainment: () -> Unit,
    onOpenCard: (FeedCard) -> Unit,
    onFocusCard: (FeedCard) -> Unit,
    onDismissDetail: () -> Unit,
    onCardAction: (FeedCardAction, FeedCard) -> Unit,
    onRestoreTriaged: () -> Unit,
    onNavigateToCapture: () -> Unit,
    onNavigateToSchedule: () -> Unit,
    onNavigateToSettings: () -> Unit,
    onShowMessage: (String) -> Unit,
    modifier: Modifier = Modifier,
) {
    val bento = BentoTheme.colors

    if (expanded) {
        // Landscape master / detail: ~42% card stream | 1dp hairline | ~58% reading pane
        val active = state.activeCard
        Row(modifier = modifier.fillMaxSize()) {
            FeedMasterList(
                state = state,
                expanded = true,
                activeCardId = active?.id,
                imageLoader = imageLoader,
                onRefresh = onRefresh,
                onSelectCategory = onSelectCategory,
                onToggleHideEntertainment = onToggleHideEntertainment,
                onTileClick = onFocusCard,
                onCardAction = onCardAction,
                onRestoreTriaged = onRestoreTriaged,
                onNavigateToCapture = onNavigateToCapture,
                onNavigateToSchedule = onNavigateToSchedule,
                onNavigateToSettings = onNavigateToSettings,
                modifier = Modifier
                    .weight(0.42f)
                    .fillMaxHeight(),
            )
            VerticalDivider(
                modifier = Modifier.fillMaxHeight(),
                thickness = BentoDimens.DividerWidth,
                color = bento.hairline,
            )
            FeedDetailPane(
                card = active,
                relayBaseUrl = state.relayBaseUrl,
                imageLoader = imageLoader,
                isRead = active?.let { state.isRead(it.id) } ?: false,
                onAction = { action -> active?.let { onCardAction(action, it) } },
                onShowMessage = onShowMessage,
                modifier = Modifier
                    .weight(0.58f)
                    .fillMaxHeight(),
            )
        }
    } else {
        FeedMasterList(
            state = state,
            expanded = false,
            activeCardId = null,
            imageLoader = imageLoader,
            onRefresh = onRefresh,
            onSelectCategory = onSelectCategory,
            onToggleHideEntertainment = onToggleHideEntertainment,
            onTileClick = onOpenCard,
            onCardAction = onCardAction,
            onRestoreTriaged = onRestoreTriaged,
            onNavigateToCapture = onNavigateToCapture,
            onNavigateToSchedule = onNavigateToSchedule,
            onNavigateToSettings = onNavigateToSettings,
            modifier = modifier.fillMaxSize(),
        )

        state.selectedCard?.let { card ->
            FeedDetailSheet(
                card = card,
                relayBaseUrl = state.relayBaseUrl,
                imageLoader = imageLoader,
                isRead = state.isRead(card.id),
                onDismiss = onDismissDetail,
                onAction = { action -> onCardAction(action, card) },
                onShowMessage = onShowMessage,
            )
        }
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun FeedMasterList(
    state: FeedUiState,
    expanded: Boolean,
    activeCardId: String?,
    imageLoader: ImageLoader,
    onRefresh: () -> Unit,
    onSelectCategory: (String?) -> Unit,
    onToggleHideEntertainment: () -> Unit,
    onTileClick: (FeedCard) -> Unit,
    onCardAction: (FeedCardAction, FeedCard) -> Unit,
    onRestoreTriaged: () -> Unit,
    onNavigateToCapture: () -> Unit,
    onNavigateToSchedule: () -> Unit,
    onNavigateToSettings: () -> Unit,
    modifier: Modifier = Modifier,
) {
    val bento = BentoTheme.colors
    val gutter: Dp = if (expanded) 20.dp else BentoDimens.ScreenHorizontal

    PullToRefreshBox(
        isRefreshing = state.isRefreshing,
        onRefresh = onRefresh,
        modifier = modifier,
    ) {
        LazyColumn(
            modifier = Modifier
                .fillMaxSize()
                .statusBarsPadding(),
            contentPadding = PaddingValues(top = 12.dp, bottom = 28.dp),
            verticalArrangement = Arrangement.spacedBy(BentoDimens.GridGap),
        ) {
            // Top editorial header
            item(key = "header") {
                Row(
                    modifier = Modifier
                        .fillMaxWidth()
                        .padding(start = gutter, end = gutter - 8.dp),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Column(modifier = Modifier.weight(1f)) {
                        Text(
                            text = "今日知枢",
                            style = MaterialTheme.typography.headlineMedium,
                            color = MaterialTheme.colorScheme.onBackground,
                        )
                        val subtitle = when {
                            state.lastSyncedAtText != null -> "最近同步 ${state.lastSyncedAtText}"
                            state.status == FeedStatus.UNCONFIGURED -> "尚未连接个人 Relay"
                            state.status == FeedStatus.MODE_UNAVAILABLE -> "当前传输模式暂未开放"
                            else -> "个人知识 Bento 总览"
                        }
                        Text(
                            text = subtitle,
                            style = tabularCodeStyle(),
                            color = bento.textMuted,
                            modifier = Modifier.padding(top = 2.dp),
                        )
                    }

                    IconButton(onClick = onToggleHideEntertainment) {
                        Icon(
                            imageVector = ZhishuIcons.FilterShield,
                            contentDescription = if (state.hideEntertainment) {
                                "当前已隐藏娱乐，点击显示"
                            } else {
                                "当前显示娱乐，点击隔离"
                            },
                            modifier = Modifier.size(21.dp),
                            tint = if (state.hideEntertainment) {
                                MaterialTheme.colorScheme.onSurfaceVariant
                            } else {
                                MaterialTheme.colorScheme.primary
                            },
                        )
                    }
                    IconButton(onClick = onRefresh) {
                        Icon(
                            imageVector = ZhishuIcons.Refresh,
                            contentDescription = "刷新知枢数据",
                            modifier = Modifier.size(21.dp),
                            tint = MaterialTheme.colorScheme.onSurfaceVariant,
                        )
                    }
                }
            }

            // Bento 3-stat overview
            item(key = "hero_stats") {
                BentoHeroStatsRow(
                    syncedCount = state.allCards.size,
                    pendingCount = state.pendingCaptureCount,
                    todayScheduleCount = state.todayScheduleCount,
                    totalScheduleCount = state.totalScheduleCount,
                    onOpenCapture = onNavigateToCapture,
                    onOpenSchedule = onNavigateToSchedule,
                    modifier = Modifier.padding(horizontal = gutter),
                )
            }

            // Inline error banner when refresh fails but cached cards remain visible
            val inlineError = state.errorMessage
            if (inlineError != null && state.status == FeedStatus.READY) {
                item(key = "inline_error") {
                    Surface(
                        modifier = Modifier
                            .fillMaxWidth()
                            .padding(horizontal = gutter),
                        shape = RoundedCornerShape(14.dp),
                        color = MaterialTheme.colorScheme.errorContainer,
                        border = BorderStroke(0.5.dp, bento.danger.copy(alpha = 0.35f)),
                    ) {
                        Row(
                            modifier = Modifier.padding(start = 12.dp, end = 4.dp, top = 4.dp, bottom = 4.dp),
                            verticalAlignment = Alignment.CenterVertically,
                            horizontalArrangement = Arrangement.spacedBy(8.dp),
                        ) {
                            Icon(
                                imageVector = ZhishuIcons.Warning,
                                contentDescription = null,
                                tint = MaterialTheme.colorScheme.error,
                                modifier = Modifier.size(18.dp),
                            )
                            Text(
                                text = inlineError,
                                style = MaterialTheme.typography.bodySmall,
                                color = MaterialTheme.colorScheme.onErrorContainer,
                                modifier = Modifier.weight(1f),
                            )
                            TextButton(onClick = onRefresh) {
                                Text("重试", style = MaterialTheme.typography.labelMedium)
                            }
                        }
                    }
                }
            }

            // Category filter strip
            if (state.status == FeedStatus.READY || state.status == FeedStatus.LOADING) {
                item(key = "categories") {
                    CategoryFilterRow(
                        selectedCategory = state.selectedCategory,
                        hideEntertainment = state.hideEntertainment,
                        onSelectCategory = onSelectCategory,
                        onToggleHideEntertainment = onToggleHideEntertainment,
                        horizontalPadding = gutter,
                    )
                }
            }

            // Main content states — strictly separated
            when (state.status) {
                FeedStatus.LOADING -> {
                    item(key = "skeleton") {
                        FeedLoadingSkeleton(modifier = Modifier.padding(horizontal = gutter))
                    }
                }

                FeedStatus.UNCONFIGURED -> {
                    item(key = "unconfigured") {
                        BentoEmptyState(
                            kind = EmptyIllustrationKind.RELAY_UNCONFIGURED,
                            title = "还没有配置知枢 Relay",
                            description = "填入你的个人 Relay 地址与 API Token 后，即可在手机上同步精选摘要与群日程；即使暂未配置，你仍可在「快录投递」离线暂存灵感。",
                            primaryActionLabel = "前往连接设置",
                            onPrimaryAction = onNavigateToSettings,
                            secondaryActionLabel = "去离线快录",
                            onSecondaryAction = onNavigateToCapture,
                            modifier = Modifier.padding(horizontal = gutter),
                        )
                    }
                }

                FeedStatus.MODE_UNAVAILABLE -> {
                    item(key = "mode_unavailable") {
                        val modeLabel = when (state.relayMode) {
                            RelayMode.LAN_DIRECT -> "局域网 LAN 直连"
                            RelayMode.COMMERCIAL_CLOUD -> "商业云中继"
                            else -> "当前模式"
                        }
                        BentoEmptyState(
                            kind = EmptyIllustrationKind.RELAY_UNCONFIGURED,
                            title = "$modeLabel 服务端暂未开放",
                            description = "请切换回 Cloudflare 个人中继以同步 Feed 与群日程，或先在「快录投递」将内容保存在本机队列中。",
                            primaryActionLabel = "切换连接模式",
                            onPrimaryAction = onNavigateToSettings,
                            modifier = Modifier.padding(horizontal = gutter),
                        )
                    }
                }

                FeedStatus.ERROR -> {
                    item(key = "error") {
                        BentoEmptyState(
                            kind = EmptyIllustrationKind.NETWORK_ERROR,
                            title = "同步知枢内容失败",
                            description = state.errorMessage ?: "无法连接到 Relay，请检查网络或鉴权凭证。",
                            primaryActionLabel = "重新加载",
                            onPrimaryAction = onRefresh,
                            secondaryActionLabel = "检查连接设置",
                            onSecondaryAction = onNavigateToSettings,
                            modifier = Modifier.padding(horizontal = gutter),
                        )
                    }
                }

                FeedStatus.READY -> {
                    val visible = state.visibleCards
                    if (state.allCards.isEmpty()) {
                        item(key = "empty_feed") {
                            BentoEmptyState(
                                kind = EmptyIllustrationKind.BENTO_EMPTY,
                                title = "Relay 里还没有同步条目",
                                description = "当你从手机分享链接或桌面端完成一次快照同步后，脱水摘要会自动出现在这里。",
                                primaryActionLabel = "去快录投递一条",
                                onPrimaryAction = onNavigateToCapture,
                                secondaryActionLabel = "立即刷新",
                                onSecondaryAction = onRefresh,
                                modifier = Modifier.padding(horizontal = gutter),
                            )
                        }
                    } else if (visible.isEmpty()) {
                        item(key = "empty_filtered") {
                            val hint = when {
                                state.triagedCount > 0 && state.selectedCategory == null ->
                                    "已有 ${state.triagedCount} 条被你归档或忽略（仅本机），可一键恢复。"
                                state.hiddenEntertainmentCount > 0 && state.selectedCategory == null ->
                                    "当前已默认隔离 ${state.hiddenEntertainmentCount} 条娱乐休闲预览，点击下方按钮可临时查看。"
                                else ->
                                    "当前分类「${state.selectedCategory.orEmpty()}」在最近同步的 ${state.allCards.size} 条中暂无匹配项。"
                            }
                            BentoEmptyState(
                                kind = EmptyIllustrationKind.BENTO_EMPTY,
                                title = "当前筛选下暂无条目",
                                description = hint,
                                primaryActionLabel = when {
                                    state.triagedCount > 0 && state.selectedCategory == null -> "恢复已归档 / 已忽略"
                                    state.selectedCategory != null -> "查看全部分类"
                                    else -> "临时显示娱乐预览"
                                },
                                onPrimaryAction = {
                                    when {
                                        state.triagedCount > 0 && state.selectedCategory == null -> onRestoreTriaged()
                                        state.selectedCategory != null -> onSelectCategory(null)
                                        else -> onToggleHideEntertainment()
                                    }
                                },
                                modifier = Modifier.padding(horizontal = gutter),
                            )
                        }
                    } else {
                        if (state.hiddenEntertainmentCount > 0 && state.selectedCategory == null) {
                            item(key = "entertainment_notice") {
                                QuietNoticeRow(
                                    text = "已自动隔离 ${state.hiddenEntertainmentCount} 条娱乐休闲预览",
                                    actionLabel = "查看",
                                    onAction = onToggleHideEntertainment,
                                    gutter = gutter,
                                )
                            }
                        }
                        if (state.triagedCount > 0) {
                            item(key = "triaged_notice") {
                                QuietNoticeRow(
                                    text = "已归档 / 忽略 ${state.triagedCount} 条（仅本机会话）",
                                    actionLabel = "全部恢复",
                                    onAction = onRestoreTriaged,
                                    gutter = gutter,
                                )
                            }
                        }

                        itemsIndexed(
                            items = visible,
                            key = { _, card -> card.id },
                        ) { index, card ->
                            val isHero = !expanded &&
                                index == 0 &&
                                state.selectedCategory == null &&
                                !card.isEntertainment
                            FeedTile(
                                card = card,
                                relayBaseUrl = state.relayBaseUrl,
                                imageLoader = imageLoader,
                                isHero = isHero,
                                isRead = state.isRead(card.id),
                                selected = expanded && card.id == activeCardId,
                                compact = expanded,
                                onClick = { onTileClick(card) },
                                onAction = { action -> onCardAction(action, card) },
                                modifier = Modifier.padding(horizontal = gutter),
                            )
                        }
                    }
                }
            }
        }
    }
}

@Composable
private fun QuietNoticeRow(
    text: String,
    actionLabel: String,
    onAction: () -> Unit,
    gutter: Dp,
) {
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .padding(start = gutter, end = gutter - 8.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.SpaceBetween,
    ) {
        Text(
            text = text,
            style = MaterialTheme.typography.bodySmall,
            color = BentoTheme.colors.textMuted,
            modifier = Modifier.weight(1f),
        )
        TextButton(onClick = onAction) {
            Text(
                text = actionLabel,
                style = MaterialTheme.typography.labelMedium,
            )
        }
    }
}

@Composable
private fun BentoHeroStatsRow(
    syncedCount: Int,
    pendingCount: Int,
    todayScheduleCount: Int,
    totalScheduleCount: Int,
    onOpenCapture: () -> Unit,
    onOpenSchedule: () -> Unit,
    modifier: Modifier = Modifier,
) {
    val bento = BentoTheme.colors
    Row(
        modifier = modifier.fillMaxWidth(),
        horizontalArrangement = Arrangement.spacedBy(10.dp),
    ) {
        StatBentoTile(
            label = "已同步条目",
            value = syncedCount.toString(),
            caption = "最新快照",
            dotColor = null,
            onClick = null,
            modifier = Modifier.weight(1f),
        )
        StatBentoTile(
            label = "待上传队列",
            value = pendingCount.toString(),
            caption = if (pendingCount > 0) "点击查看" else "队列已空",
            dotColor = if (pendingCount > 0) bento.warning else bento.success,
            onClick = onOpenCapture,
            modifier = Modifier.weight(1f),
        )
        StatBentoTile(
            label = "今日日程",
            value = todayScheduleCount.toString(),
            caption = if (totalScheduleCount > 0) "共 $totalScheduleCount 条" else "暂无安排",
            dotColor = null,
            onClick = onOpenSchedule,
            modifier = Modifier.weight(1f),
        )
    }
}

@Composable
private fun StatBentoTile(
    label: String,
    value: String,
    caption: String,
    dotColor: Color?,
    onClick: (() -> Unit)?,
    modifier: Modifier = Modifier,
) {
    val bento = BentoTheme.colors
    BentoCard(
        modifier = modifier,
        shape = RoundedCornerShape(BentoDimens.CardRadius),
        contentPadding = PaddingValues(horizontal = 12.dp, vertical = 12.dp),
        onClick = onClick,
    ) {
        Text(
            text = label,
            style = MaterialTheme.typography.labelMedium,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
            maxLines = 1,
        )
        Spacer(modifier = Modifier.height(6.dp))
        Text(
            text = value,
            style = tabularMetricStyle(),
            color = MaterialTheme.colorScheme.onSurface,
            maxLines = 1,
        )
        Spacer(modifier = Modifier.height(2.dp))
        Row(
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
            Text(
                text = caption,
                style = MaterialTheme.typography.labelSmall,
                color = bento.textMuted,
                maxLines = 1,
            )
        }
    }
}
