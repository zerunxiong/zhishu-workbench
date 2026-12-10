package cn.zhishu.knowledge.ui.feed

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.Refresh
import androidx.compose.material.icons.rounded.Warning
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.FilledTonalIconButton
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButtonDefaults
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.pulltorefresh.PullToRefreshBox
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import cn.zhishu.knowledge.core.model.RelayMode
import cn.zhishu.knowledge.ui.components.BentoCard
import cn.zhishu.knowledge.ui.components.BentoEmptyState
import cn.zhishu.knowledge.ui.components.CategoryFilterRow
import cn.zhishu.knowledge.ui.components.EmptyIllustrationKind
import cn.zhishu.knowledge.ui.components.FeedLoadingSkeleton
import cn.zhishu.knowledge.ui.components.FeedTile
import cn.zhishu.knowledge.ui.components.ZhishuIcons
import cn.zhishu.knowledge.ui.theme.BentoDimens
import cn.zhishu.knowledge.ui.theme.BentoTheme
import cn.zhishu.knowledge.ui.theme.TabularCodeStyle
import cn.zhishu.knowledge.ui.theme.TabularMetricStyle
import coil3.ImageLoader

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun FeedScreen(
    viewModel: FeedViewModel,
    imageLoader: ImageLoader,
    onNavigateToCapture: () -> Unit,
    onNavigateToSchedule: () -> Unit,
    onNavigateToSettings: () -> Unit,
    onShowMessage: (String) -> Unit,
    modifier: Modifier = Modifier,
) {
    val state by viewModel.uiState.collectAsStateWithLifecycle()

    FeedScreenContent(
        state = state,
        imageLoader = imageLoader,
        onRefresh = { viewModel.refresh(isUserRefresh = true) },
        onSelectCategory = viewModel::selectCategory,
        onToggleHideEntertainment = viewModel::toggleHideEntertainment,
        onOpenCard = viewModel::openDetail,
        onDismissDetail = viewModel::dismissDetail,
        onNavigateToCapture = onNavigateToCapture,
        onNavigateToSchedule = onNavigateToSchedule,
        onNavigateToSettings = onNavigateToSettings,
        onShowMessage = onShowMessage,
        modifier = modifier,
    )
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun FeedScreenContent(
    state: FeedUiState,
    imageLoader: ImageLoader,
    onRefresh: () -> Unit,
    onSelectCategory: (String?) -> Unit,
    onToggleHideEntertainment: () -> Unit,
    onOpenCard: (cn.zhishu.knowledge.core.model.FeedCard) -> Unit,
    onDismissDetail: () -> Unit,
    onNavigateToCapture: () -> Unit,
    onNavigateToSchedule: () -> Unit,
    onNavigateToSettings: () -> Unit,
    onShowMessage: (String) -> Unit,
    modifier: Modifier = Modifier,
) {
    val bento = BentoTheme.colors

    PullToRefreshBox(
        isRefreshing = state.isRefreshing,
        onRefresh = onRefresh,
        modifier = modifier.fillMaxSize(),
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
                        .padding(horizontal = BentoDimens.ScreenHorizontal),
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
                            style = TabularCodeStyle,
                            color = bento.textMuted,
                            modifier = Modifier.padding(top = 2.dp),
                        )
                    }

                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        FilledTonalIconButton(
                            onClick = onToggleHideEntertainment,
                            colors = IconButtonDefaults.filledTonalIconButtonColors(
                                containerColor = if (state.hideEntertainment) {
                                    MaterialTheme.colorScheme.surface
                                } else {
                                    bento.aiVioletContainer
                                },
                                contentColor = if (state.hideEntertainment) {
                                    MaterialTheme.colorScheme.onSurfaceVariant
                                } else {
                                    bento.onAiVioletContainer
                                },
                            ),
                        ) {
                            Icon(
                                imageVector = ZhishuIcons.FilterShield,
                                contentDescription = if (state.hideEntertainment) "当前已隐藏娱乐，点击显示" else "当前显示娱乐，点击隔离",
                                modifier = Modifier.size(19.dp),
                            )
                        }

                        FilledTonalIconButton(
                            onClick = onRefresh,
                            colors = IconButtonDefaults.filledTonalIconButtonColors(
                                containerColor = MaterialTheme.colorScheme.surface,
                                contentColor = MaterialTheme.colorScheme.primary,
                            ),
                        ) {
                            Icon(
                                imageVector = Icons.Rounded.Refresh,
                                contentDescription = "刷新知枢数据",
                                modifier = Modifier.size(20.dp),
                            )
                        }
                    }
                }
            }

            // Bento Hero 3-stat overview grid
            item(key = "hero_stats") {
                BentoHeroStatsRow(
                    syncedCount = state.allCards.size,
                    pendingCount = state.pendingCaptureCount,
                    todayScheduleCount = state.todayScheduleCount,
                    totalScheduleCount = state.totalScheduleCount,
                    onOpenCapture = onNavigateToCapture,
                    onOpenSchedule = onNavigateToSchedule,
                    modifier = Modifier.padding(horizontal = BentoDimens.ScreenHorizontal),
                )
            }

            // Inline error banner when refresh fails but cached cards remain visible
            val inlineError = state.errorMessage
            if (inlineError != null && state.status == FeedStatus.READY) {
                item(key = "inline_error") {
                    Surface(
                        modifier = Modifier
                            .fillMaxWidth()
                            .padding(horizontal = BentoDimens.ScreenHorizontal),
                        shape = RoundedCornerShape(14.dp),
                        color = MaterialTheme.colorScheme.errorContainer,
                        border = BorderStroke(1.dp, MaterialTheme.colorScheme.error.copy(alpha = 0.35f)),
                    ) {
                        Row(
                            modifier = Modifier.padding(horizontal = 12.dp, vertical = 10.dp),
                            verticalAlignment = Alignment.CenterVertically,
                            horizontalArrangement = Arrangement.spacedBy(8.dp),
                        ) {
                            Icon(
                                imageVector = Icons.Rounded.Warning,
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

            // Category filter strip (shown when configured or ready)
            if (state.status == FeedStatus.READY || state.status == FeedStatus.LOADING) {
                item(key = "categories") {
                    CategoryFilterRow(
                        selectedCategory = state.selectedCategory,
                        hideEntertainment = state.hideEntertainment,
                        onSelectCategory = onSelectCategory,
                        onToggleHideEntertainment = onToggleHideEntertainment,
                    )
                }
            }

            // Main content states — strictly separated
            when (state.status) {
                FeedStatus.LOADING -> {
                    item(key = "skeleton") {
                        FeedLoadingSkeleton(
                            modifier = Modifier.padding(horizontal = BentoDimens.ScreenHorizontal),
                        )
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
                            modifier = Modifier.padding(horizontal = BentoDimens.ScreenHorizontal),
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
                            modifier = Modifier.padding(horizontal = BentoDimens.ScreenHorizontal),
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
                            modifier = Modifier.padding(horizontal = BentoDimens.ScreenHorizontal),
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
                                modifier = Modifier.padding(horizontal = BentoDimens.ScreenHorizontal),
                            )
                        }
                    } else if (visible.isEmpty()) {
                        item(key = "empty_filtered") {
                            val hint = if (state.hiddenEntertainmentCount > 0 && state.selectedCategory == null) {
                                "当前已默认隔离 ${state.hiddenEntertainmentCount} 条娱乐休闲预览，点击下方按钮可临时查看。"
                            } else {
                                "当前分类「${state.selectedCategory.orEmpty()}」在最近同步的 ${state.allCards.size} 条中暂无匹配项。"
                            }
                            BentoEmptyState(
                                kind = EmptyIllustrationKind.BENTO_EMPTY,
                                title = "当前筛选下暂无条目",
                                description = hint,
                                primaryActionLabel = if (state.selectedCategory != null) "查看全部分类" else "临时显示娱乐预览",
                                onPrimaryAction = {
                                    if (state.selectedCategory != null) {
                                        onSelectCategory(null)
                                    } else {
                                        onToggleHideEntertainment()
                                    }
                                },
                                modifier = Modifier.padding(horizontal = BentoDimens.ScreenHorizontal),
                            )
                        }
                    } else {
                        if (state.hiddenEntertainmentCount > 0 && state.selectedCategory == null) {
                            item(key = "entertainment_notice") {
                                Row(
                                    modifier = Modifier
                                        .fillMaxWidth()
                                        .padding(horizontal = BentoDimens.ScreenHorizontal),
                                    verticalAlignment = Alignment.CenterVertically,
                                    horizontalArrangement = Arrangement.SpaceBetween,
                                ) {
                                    Text(
                                        text = "已自动隔离 ${state.hiddenEntertainmentCount} 条娱乐休闲预览",
                                        style = MaterialTheme.typography.bodySmall,
                                        color = bento.textMuted,
                                    )
                                    TextButton(
                                        onClick = onToggleHideEntertainment,
                                        contentPadding = PaddingValues(horizontal = 8.dp, vertical = 2.dp),
                                    ) {
                                        Text(
                                            text = "查看",
                                            style = MaterialTheme.typography.labelMedium,
                                        )
                                    }
                                }
                            }
                        }

                        itemsIndexed(
                            items = visible,
                            key = { _, card -> card.id },
                        ) { index, card ->
                            val isHero = index == 0 &&
                                state.selectedCategory == null &&
                                !card.isEntertainment
                            FeedTile(
                                card = card,
                                relayBaseUrl = state.relayBaseUrl,
                                imageLoader = imageLoader,
                                isHero = isHero,
                                onClick = { onOpenCard(card) },
                                modifier = Modifier.padding(horizontal = BentoDimens.ScreenHorizontal),
                            )
                        }
                    }
                }
            }
        }
    }

    state.selectedCard?.let { card ->
        FeedDetailSheet(
            card = card,
            relayBaseUrl = state.relayBaseUrl,
            imageLoader = imageLoader,
            onDismiss = onDismissDetail,
            onShowMessage = onShowMessage,
        )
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
            accentColor = MaterialTheme.colorScheme.primary,
            onClick = null,
            modifier = Modifier.weight(1f),
        )
        StatBentoTile(
            label = "待上传队列",
            value = pendingCount.toString(),
            caption = if (pendingCount > 0) "点击查看" else "队列已空",
            accentColor = if (pendingCount > 0) bento.amberText else bento.mintText,
            onClick = onOpenCapture,
            modifier = Modifier.weight(1f),
        )
        StatBentoTile(
            label = "今日日程",
            value = todayScheduleCount.toString(),
            caption = if (totalScheduleCount > 0) "共 $totalScheduleCount 条" else "暂无安排",
            accentColor = bento.aiViolet,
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
    accentColor: Color,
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
            style = TabularMetricStyle.copy(fontWeight = FontWeight.Bold),
            color = accentColor,
            maxLines = 1,
        )
        Spacer(modifier = Modifier.height(2.dp))
        Text(
            text = caption,
            style = MaterialTheme.typography.labelSmall,
            color = bento.textMuted,
            maxLines = 1,
        )
    }
}
