package cn.zhishu.knowledge.ui.schedule

import android.content.Intent
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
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
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.Refresh
import androidx.compose.material.icons.rounded.Warning
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.FilledTonalButton
import androidx.compose.material3.FilledTonalIconButton
import androidx.compose.material3.FilterChip
import androidx.compose.material3.FilterChipDefaults
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButtonDefaults
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.pulltorefresh.PullToRefreshBox
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import cn.zhishu.knowledge.core.model.RelayMode
import cn.zhishu.knowledge.core.model.ScheduleItem
import cn.zhishu.knowledge.core.schedule.CalendarIntentHelper
import cn.zhishu.knowledge.ui.components.BentoCard
import cn.zhishu.knowledge.ui.components.BentoEmptyState
import cn.zhishu.knowledge.ui.components.EmptyIllustrationKind
import cn.zhishu.knowledge.ui.components.SafeUrlHelper
import cn.zhishu.knowledge.ui.components.ScheduleLoadingSkeleton
import cn.zhishu.knowledge.ui.components.ZhishuIcons
import cn.zhishu.knowledge.ui.theme.BentoDimens
import cn.zhishu.knowledge.ui.theme.BentoTheme
import cn.zhishu.knowledge.ui.theme.TabularCodeStyle
import cn.zhishu.knowledge.ui.theme.TabularSubMetricStyle
import java.time.ZoneId

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun ScheduleScreen(
    viewModel: ScheduleViewModel,
    onNavigateToSettings: () -> Unit,
    onShowMessage: (String) -> Unit,
    modifier: Modifier = Modifier,
) {
    val state by viewModel.uiState.collectAsStateWithLifecycle()
    val context = LocalContext.current
    val bento = BentoTheme.colors

    PullToRefreshBox(
        isRefreshing = state.isRefreshing,
        onRefresh = { viewModel.refresh(isUserRefresh = true) },
        modifier = modifier.fillMaxSize(),
    ) {
        LazyColumn(
            modifier = Modifier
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
            // Header + Export .ics button
            item(key = "header") {
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Column(modifier = Modifier.weight(1f)) {
                        Text(
                            text = "群日程",
                            style = MaterialTheme.typography.headlineMedium,
                            color = MaterialTheme.colorScheme.onBackground,
                        )
                        val zoneLabel = ZoneId.systemDefault().id
                        val sub = state.lastSyncedAtText?.let { "同步于 $it · 时区 $zoneLabel" }
                            ?: "群秘书提取的正式日程与准备事项"
                        Text(
                            text = sub,
                            style = TabularCodeStyle,
                            color = bento.textMuted,
                            modifier = Modifier.padding(top = 2.dp),
                        )
                    }

                    Row(
                        horizontalArrangement = Arrangement.spacedBy(8.dp),
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        if (state.items.isNotEmpty()) {
                            FilledTonalButton(
                                onClick = {
                                    viewModel.exportAllToIcs(
                                        context = context,
                                        onReady = { uri ->
                                            val shareIntent = Intent(Intent.ACTION_SEND).apply {
                                                type = "text/calendar"
                                                putExtra(Intent.EXTRA_STREAM, uri)
                                                putExtra(Intent.EXTRA_SUBJECT, "知枢群日程导出")
                                                addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
                                            }
                                            runCatching {
                                                context.startActivity(
                                                    Intent.createChooser(shareIntent, "导出全部 .ics 日程"),
                                                )
                                            }.onFailure {
                                                onShowMessage("未找到可接收 .ics 文件的应用")
                                            }
                                        },
                                        onError = onShowMessage,
                                    )
                                },
                                enabled = !state.isExportingIcs,
                                shape = RoundedCornerShape(12.dp),
                                contentPadding = PaddingValues(horizontal = 12.dp, vertical = 8.dp),
                            ) {
                                if (state.isExportingIcs) {
                                    CircularProgressIndicator(
                                        modifier = Modifier.size(15.dp),
                                        strokeWidth = 2.dp,
                                    )
                                } else {
                                    Icon(
                                        imageVector = ZhishuIcons.ExportFile,
                                        contentDescription = null,
                                        modifier = Modifier.size(16.dp),
                                    )
                                }
                                Spacer(modifier = Modifier.width(6.dp))
                                Text(
                                    text = "导出全部 .ics",
                                    style = MaterialTheme.typography.labelMedium,
                                )
                            }
                        }

                        FilledTonalIconButton(
                            onClick = { viewModel.refresh(isUserRefresh = true) },
                            colors = IconButtonDefaults.filledTonalIconButtonColors(
                                containerColor = MaterialTheme.colorScheme.surface,
                                contentColor = MaterialTheme.colorScheme.primary,
                            ),
                        ) {
                            Icon(
                                imageVector = Icons.Rounded.Refresh,
                                contentDescription = "刷新群日程",
                                modifier = Modifier.size(20.dp),
                            )
                        }
                    }
                }
            }

            // Summary Bento split cards (Events vs Prep Tasks)
            if (state.status == ScheduleStatus.READY && state.items.isNotEmpty()) {
                item(key = "summary_split") {
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.spacedBy(10.dp),
                    ) {
                        BentoCard(
                            modifier = Modifier.weight(1f),
                            contentPadding = PaddingValues(14.dp),
                            borderColor = if (state.kindFilter == ScheduleKindFilter.EVENTS) {
                                MaterialTheme.colorScheme.primary.copy(alpha = 0.55f)
                            } else {
                                bento.hairline
                            },
                            onClick = {
                                viewModel.selectFilter(
                                    if (state.kindFilter == ScheduleKindFilter.EVENTS) {
                                        ScheduleKindFilter.ALL
                                    } else {
                                        ScheduleKindFilter.EVENTS
                                    },
                                )
                            },
                        ) {
                            Text(
                                text = "正式日程",
                                style = MaterialTheme.typography.labelMedium,
                                color = MaterialTheme.colorScheme.primary,
                            )
                            Spacer(modifier = Modifier.height(4.dp))
                            Text(
                                text = "${state.eventCount} 场",
                                style = TabularSubMetricStyle,
                                color = MaterialTheme.colorScheme.onSurface,
                            )
                            Text(
                                text = "按开始时间排期",
                                style = MaterialTheme.typography.labelSmall,
                                color = bento.textMuted,
                            )
                        }

                        BentoCard(
                            modifier = Modifier.weight(1f),
                            contentPadding = PaddingValues(14.dp),
                            borderColor = if (state.kindFilter == ScheduleKindFilter.PREP_TASKS) {
                                bento.aiViolet.copy(alpha = 0.55f)
                            } else {
                                bento.hairline
                            },
                            onClick = {
                                viewModel.selectFilter(
                                    if (state.kindFilter == ScheduleKindFilter.PREP_TASKS) {
                                        ScheduleKindFilter.ALL
                                    } else {
                                        ScheduleKindFilter.PREP_TASKS
                                    },
                                )
                            },
                        ) {
                            Text(
                                text = "准备事项",
                                style = MaterialTheme.typography.labelMedium,
                                color = bento.aiViolet,
                            )
                            Spacer(modifier = Modifier.height(4.dp))
                            Text(
                                text = "${state.prepTaskCount} 项",
                                style = TabularSubMetricStyle,
                                color = MaterialTheme.colorScheme.onSurface,
                            )
                            Text(
                                text = "按截止时间提醒",
                                style = MaterialTheme.typography.labelSmall,
                                color = bento.textMuted,
                            )
                        }
                    }
                }

                // Filter pills
                item(key = "filter_chips") {
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        ScheduleKindFilter.entries.forEach { filter ->
                            val selected = state.kindFilter == filter
                            FilterChip(
                                selected = selected,
                                onClick = { viewModel.selectFilter(filter) },
                                label = {
                                    Text(
                                        text = filter.label,
                                        style = MaterialTheme.typography.labelMedium,
                                    )
                                },
                                shape = RoundedCornerShape(10.dp),
                                colors = FilterChipDefaults.filterChipColors(
                                    containerColor = MaterialTheme.colorScheme.surface,
                                    selectedContainerColor = MaterialTheme.colorScheme.primaryContainer,
                                    selectedLabelColor = MaterialTheme.colorScheme.onPrimaryContainer,
                                ),
                                border = FilterChipDefaults.filterChipBorder(
                                    enabled = true,
                                    selected = selected,
                                    borderColor = bento.hairline,
                                    selectedBorderColor = MaterialTheme.colorScheme.primary.copy(alpha = 0.4f),
                                ),
                            )
                        }
                    }
                }
            }

            // Inline error banner when refresh fails with cached items
            val inlineError = state.errorMessage
            if (inlineError != null && state.status == ScheduleStatus.READY) {
                item(key = "inline_error") {
                    Surface(
                        modifier = Modifier.fillMaxWidth(),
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
                            TextButton(onClick = { viewModel.refresh(isUserRefresh = true) }) {
                                Text("重试", style = MaterialTheme.typography.labelMedium)
                            }
                        }
                    }
                }
            }

            // Main states
            when (state.status) {
                ScheduleStatus.LOADING -> {
                    item(key = "skeleton") {
                        ScheduleLoadingSkeleton()
                    }
                }

                ScheduleStatus.UNCONFIGURED -> {
                    item(key = "unconfigured") {
                        BentoEmptyState(
                            kind = EmptyIllustrationKind.RELAY_UNCONFIGURED,
                            title = "尚未配置个人 Relay",
                            description = "配置 Relay 地址与 API Token 后，即可查看桌面端群秘书提取的正式日程与准备事项，并一键写入手机日历。",
                            primaryActionLabel = "前往连接设置",
                            onPrimaryAction = onNavigateToSettings,
                        )
                    }
                }

                ScheduleStatus.MODE_UNAVAILABLE -> {
                    item(key = "mode_unavailable") {
                        val modeName = when (state.relayMode) {
                            RelayMode.LAN_DIRECT -> "局域网 LAN 直连"
                            RelayMode.COMMERCIAL_CLOUD -> "商业云中继"
                            else -> "当前连接模式"
                        }
                        BentoEmptyState(
                            kind = EmptyIllustrationKind.RELAY_UNCONFIGURED,
                            title = "$modeName 暂未开放",
                            description = "请切换回 Cloudflare 中继以同步群日程。",
                            primaryActionLabel = "前往连接设置",
                            onPrimaryAction = onNavigateToSettings,
                        )
                    }
                }

                ScheduleStatus.ERROR -> {
                    item(key = "error") {
                        BentoEmptyState(
                            kind = EmptyIllustrationKind.NETWORK_ERROR,
                            title = "拉取群日程失败",
                            description = state.errorMessage ?: "无法连接 Relay，请检查网络与鉴权配置。",
                            primaryActionLabel = "重新加载",
                            onPrimaryAction = { viewModel.refresh(isUserRefresh = true) },
                            secondaryActionLabel = "检查连接设置",
                            onSecondaryAction = onNavigateToSettings,
                        )
                    }
                }

                ScheduleStatus.READY -> {
                    val visible = state.visibleItems
                    if (state.items.isEmpty()) {
                        item(key = "empty") {
                            BentoEmptyState(
                                kind = EmptyIllustrationKind.SCHEDULE_EMPTY,
                                title = "目前没有待处理的群日程",
                                description = "当桌面端群秘书从群聊或通知中提取到活动时间与准备截止项后，会自动同步到这里。",
                                primaryActionLabel = "刷新看看",
                                onPrimaryAction = { viewModel.refresh(isUserRefresh = true) },
                            )
                        }
                    } else if (visible.isEmpty()) {
                        item(key = "empty_filter") {
                            BentoEmptyState(
                                kind = EmptyIllustrationKind.SCHEDULE_EMPTY,
                                title = "当前分组下暂无日程",
                                description = "点击下方按钮可切回查看全部 ${state.items.size} 条记录。",
                                primaryActionLabel = "查看全部日程",
                                onPrimaryAction = { viewModel.selectFilter(ScheduleKindFilter.ALL) },
                            )
                        }
                    } else {
                        items(
                            items = visible,
                            key = { it.id },
                        ) { item ->
                            ScheduleBentoCard(
                                item = item,
                                onAddToCalendar = {
                                    val intent = CalendarIntentHelper.buildInsertEventIntent(item)
                                    runCatching {
                                        context.startActivity(intent)
                                    }.onFailure {
                                        onShowMessage("未能打开手机日历应用，可尝试右上角导出 .ics 文件")
                                    }
                                },
                            )
                        }
                    }
                }
            }
        }
    }
}

@Composable
private fun ScheduleBentoCard(
    item: ScheduleItem,
    onAddToCalendar: () -> Unit,
) {
    val bento = BentoTheme.colors
    val isPrep = item.isPrepTask

    val badgeBg = if (isPrep) bento.aiVioletContainer else MaterialTheme.colorScheme.primaryContainer
    val badgeFg = if (isPrep) bento.onAiVioletContainer else MaterialTheme.colorScheme.onPrimaryContainer
    val badgeLabel = if (isPrep) "准备事项" else "正式日程"

    val timeDisplay = if (isPrep) {
        val rawDue = item.dueAt.ifBlank { item.startAt }
        if (rawDue.isBlank()) "截止时间待确认" else "截止 · ${SafeUrlHelper.formatSchedulePoint(rawDue)}"
    } else {
        val startStr = SafeUrlHelper.formatSchedulePoint(item.startAt)
        val endStr = if (item.endAt.isNotBlank()) SafeUrlHelper.formatSchedulePoint(item.endAt) else ""
        when {
            item.startAt.isBlank() -> "开始时间待确认"
            endStr.isNotBlank() -> "$startStr — $endStr"
            else -> startStr
        }
    }

    BentoCard(
        modifier = Modifier.fillMaxWidth(),
        borderColor = if (isPrep) bento.aiViolet.copy(alpha = 0.35f) else bento.hairline,
    ) {
        // Top row: Kind badge + Source group
        Row(
            modifier = Modifier.fillMaxWidth(),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            Surface(
                shape = RoundedCornerShape(8.dp),
                color = badgeBg,
            ) {
                Row(
                    modifier = Modifier.padding(horizontal = 8.dp, vertical = 3.dp),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(4.dp),
                ) {
                    Icon(
                        imageVector = if (isPrep) ZhishuIcons.TaskCheck else ZhishuIcons.Clock,
                        contentDescription = null,
                        modifier = Modifier.size(13.dp),
                        tint = badgeFg,
                    )
                    Text(
                        text = badgeLabel,
                        style = MaterialTheme.typography.labelSmall.copy(fontWeight = FontWeight.SemiBold),
                        color = badgeFg,
                    )
                }
            }

            if (item.sourceGroup.isNotBlank()) {
                Surface(
                    shape = RoundedCornerShape(8.dp),
                    color = bento.insetSurface,
                ) {
                    Text(
                        text = item.sourceGroup.trim(),
                        style = MaterialTheme.typography.labelSmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                        modifier = Modifier.padding(horizontal = 8.dp, vertical = 3.dp),
                        maxLines = 1,
                    )
                }
            }
        }

        Spacer(modifier = Modifier.height(10.dp))

        // Title
        Text(
            text = item.title.ifBlank { "未命名日程" },
            style = MaterialTheme.typography.titleMedium,
            color = MaterialTheme.colorScheme.onSurface,
        )

        Spacer(modifier = Modifier.height(8.dp))

        // Time line
        Row(
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(6.dp),
        ) {
            Icon(
                imageVector = ZhishuIcons.Clock,
                contentDescription = null,
                modifier = Modifier.size(15.dp),
                tint = if (isPrep) bento.aiViolet else MaterialTheme.colorScheme.primary,
            )
            Text(
                text = timeDisplay,
                style = TabularCodeStyle.copy(fontWeight = FontWeight.SemiBold),
                color = if (isPrep) bento.aiViolet else MaterialTheme.colorScheme.primary,
            )
        }

        // Location if present
        if (item.location.isNotBlank()) {
            Spacer(modifier = Modifier.height(5.dp))
            Row(
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(6.dp),
            ) {
                Icon(
                    imageVector = ZhishuIcons.PinLocation,
                    contentDescription = null,
                    modifier = Modifier.size(15.dp),
                    tint = bento.textMuted,
                )
                Text(
                    text = item.location.trim(),
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
            }
        }

        // Evidence / notes if present
        if (item.notes.isNotBlank()) {
            Spacer(modifier = Modifier.height(10.dp))
            Box(
                modifier = Modifier
                    .fillMaxWidth()
                    .clip(RoundedCornerShape(10.dp))
                    .background(bento.insetSurface)
                    .padding(horizontal = 10.dp, vertical = 8.dp),
            ) {
                Text(
                    text = item.notes.trim(),
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
            }
        }

        Spacer(modifier = Modifier.height(12.dp))

        // One-tap system calendar insert (zero calendar runtime permission required)
        Row(
            modifier = Modifier.fillMaxWidth(),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.SpaceBetween,
        ) {
            Text(
                text = if (isPrep) "创建本机日历提醒，不回写云端" else "无需日历权限，直接唤起系统日历",
                style = MaterialTheme.typography.labelSmall,
                color = bento.textMuted,
                modifier = Modifier.weight(1f),
            )
            Spacer(modifier = Modifier.width(8.dp))
            OutlinedButton(
                onClick = onAddToCalendar,
                shape = RoundedCornerShape(10.dp),
                border = BorderStroke(1.dp, bento.hairlineStrong),
                contentPadding = PaddingValues(horizontal = 12.dp, vertical = 8.dp),
            ) {
                Icon(
                    imageVector = ZhishuIcons.CalendarAdd,
                    contentDescription = null,
                    modifier = Modifier.size(16.dp),
                    tint = MaterialTheme.colorScheme.primary,
                )
                Spacer(modifier = Modifier.width(6.dp))
                Text(
                    text = "写入手机日历",
                    style = MaterialTheme.typography.labelMedium,
                    color = MaterialTheme.colorScheme.primary,
                )
            }
        }
    }
}
