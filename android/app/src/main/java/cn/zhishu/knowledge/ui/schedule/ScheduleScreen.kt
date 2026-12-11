package cn.zhishu.knowledge.ui.schedule

import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import android.content.Intent
import android.net.Uri
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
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
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.VerticalDivider
import androidx.compose.material3.pulltorefresh.PullToRefreshBox
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import cn.zhishu.knowledge.core.model.RelayMode
import cn.zhishu.knowledge.core.model.ScheduleItem
import cn.zhishu.knowledge.core.schedule.CalendarIntentHelper
import cn.zhishu.knowledge.ui.components.BentoCard
import cn.zhishu.knowledge.ui.components.BentoEmptyState
import cn.zhishu.knowledge.ui.components.EmptyIllustrationKind
import cn.zhishu.knowledge.ui.components.QuietFilterChip
import cn.zhishu.knowledge.ui.components.QuietPill
import cn.zhishu.knowledge.ui.components.SafeUrlHelper
import cn.zhishu.knowledge.ui.components.ScheduleLoadingSkeleton
import cn.zhishu.knowledge.ui.components.ZhishuIcons
import cn.zhishu.knowledge.ui.theme.BentoDimens
import cn.zhishu.knowledge.ui.theme.BentoTheme
import cn.zhishu.knowledge.ui.theme.ZhishuWidthClass
import cn.zhishu.knowledge.ui.theme.ZhishuWindow
import cn.zhishu.knowledge.ui.theme.forTheme
import cn.zhishu.knowledge.ui.theme.tabularCodeStyle
import cn.zhishu.knowledge.ui.theme.tabularSubMetricStyle
import java.time.ZoneId

@Composable
fun ScheduleScreen(
    viewModel: ScheduleViewModel,
    onNavigateToSettings: () -> Unit,
    onShowMessage: (String) -> Unit,
    modifier: Modifier = Modifier,
) {
    val state by viewModel.uiState.collectAsStateWithLifecycle()
    val context = LocalContext.current
    val widthClass = ZhishuWindow.widthClass
    val expanded = widthClass.isExpanded
    val conflicts = remember(state.items) { ScheduleConflicts.detect(state.items) }

    val onAddToCalendar: (ScheduleItem) -> Unit = remember(context, onShowMessage) {
        { item ->
            val intent = CalendarIntentHelper.buildInsertEventIntent(item)
            runCatching {
                context.startActivity(intent)
            }.onFailure {
                onShowMessage("未能打开系统日历应用，可改用导出 .ics 文件")
            }
        }
    }

    val onExportAllIcs: () -> Unit = remember(viewModel, context, onShowMessage) {
        {
            viewModel.exportAllToIcs(
                context = context,
                onReady = { uri ->
                    shareIcsFile(
                        context = context,
                        uri = uri,
                        subject = "知枢群日程导出",
                        chooserTitle = "导出全部 .ics 日程",
                        onShowMessage = onShowMessage,
                    )
                },
                onError = onShowMessage,
            )
        }
    }

    val onExportSingleIcs: (ScheduleItem) -> Unit = remember(viewModel, context, onShowMessage) {
        { item ->
            viewModel.exportToIcs(
                context = context,
                items = listOf(item),
                onReady = { uri ->
                    shareIcsFile(
                        context = context,
                        uri = uri,
                        subject = item.title.ifBlank { "知枢日程" },
                        chooserTitle = "导出此条 .ics 日程",
                        onShowMessage = onShowMessage,
                    )
                },
                onError = onShowMessage,
            )
        }
    }

    val onCopySummary: (ScheduleItem) -> Unit = remember(context, onShowMessage) {
        { item ->
            val summaryText = buildScheduleSummaryText(item)
            val clipboard = context.getSystemService(Context.CLIPBOARD_SERVICE) as? ClipboardManager
            clipboard?.setPrimaryClip(ClipData.newPlainText("知枢日程", summaryText))
            onShowMessage("已复制日程摘要")
        }
    }

    if (expanded) {
        val active = state.activeItem
        Row(modifier = modifier.fillMaxSize()) {
            ScheduleMasterList(
                state = state,
                conflicts = conflicts,
                expanded = true,
                gutter = 20.dp,
                activeItemId = active?.id,
                onRefresh = { viewModel.refresh(isUserRefresh = true) },
                onSelectFilter = viewModel::selectFilter,
                onExportAllIcs = onExportAllIcs,
                onCardClick = { viewModel.focusItem(it.id) },
                onAddToCalendar = onAddToCalendar,
                onExportSingleIcs = onExportSingleIcs,
                onNavigateToSettings = onNavigateToSettings,
                modifier = Modifier
                    .weight(0.45f)
                    .fillMaxHeight(),
            )
            VerticalDivider(
                modifier = Modifier.fillMaxHeight(),
                thickness = BentoDimens.DividerWidth,
                color = BentoTheme.colors.hairline,
            )
            ScheduleDetailPane(
                item = active,
                overlaps = active?.let { conflicts[it.id].orEmpty() }.orEmpty(),
                isExportingIcs = state.isExportingIcs,
                onFocusItem = viewModel::focusItem,
                onAddToCalendar = onAddToCalendar,
                onExportSingleIcs = onExportSingleIcs,
                onCopySummary = onCopySummary,
                modifier = Modifier
                    .weight(0.55f)
                    .fillMaxHeight(),
            )
        }
    } else {
        val gutter = if (widthClass == ZhishuWidthClass.MEDIUM) 24.dp else BentoDimens.ScreenHorizontal
        ScheduleMasterList(
            state = state,
            conflicts = conflicts,
            expanded = false,
            gutter = gutter,
            activeItemId = null,
            onRefresh = { viewModel.refresh(isUserRefresh = true) },
            onSelectFilter = viewModel::selectFilter,
            onExportAllIcs = onExportAllIcs,
            onCardClick = null,
            onAddToCalendar = onAddToCalendar,
            onExportSingleIcs = onExportSingleIcs,
            onNavigateToSettings = onNavigateToSettings,
            modifier = modifier.fillMaxSize(),
        )
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun ScheduleMasterList(
    state: ScheduleUiState,
    conflicts: Map<String, List<ScheduleItem>>,
    expanded: Boolean,
    gutter: Dp,
    activeItemId: String?,
    onRefresh: () -> Unit,
    onSelectFilter: (ScheduleKindFilter) -> Unit,
    onExportAllIcs: () -> Unit,
    onCardClick: ((ScheduleItem) -> Unit)?,
    onAddToCalendar: (ScheduleItem) -> Unit,
    onExportSingleIcs: (ScheduleItem) -> Unit,
    onNavigateToSettings: () -> Unit,
    modifier: Modifier = Modifier,
) {
    val bento = BentoTheme.colors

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
                            text = "群日程",
                            style = MaterialTheme.typography.headlineMedium,
                            color = MaterialTheme.colorScheme.onBackground,
                        )
                        val zoneLabel = remember { ZoneId.systemDefault().id }
                        val sub = state.lastSyncedAtText?.let { "同步于 $it · $zoneLabel" }
                            ?: "群秘书提取的正式日程与准备事项"
                        Text(
                            text = sub,
                            style = tabularCodeStyle(),
                            color = bento.textMuted,
                            maxLines = 1,
                            overflow = TextOverflow.Ellipsis,
                            modifier = Modifier.padding(top = 2.dp),
                        )
                    }

                    Row(
                        horizontalArrangement = Arrangement.spacedBy(4.dp),
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        if (state.items.isNotEmpty()) {
                            OutlinedButton(
                                onClick = onExportAllIcs,
                                enabled = !state.isExportingIcs,
                                modifier = Modifier.heightIn(min = BentoDimens.MinTouchTarget),
                                shape = RoundedCornerShape(12.dp),
                                border = BorderStroke(BentoDimens.BorderWidth, bento.hairlineStrong),
                                contentPadding = PaddingValues(horizontal = 12.dp, vertical = 10.dp),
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
                                        tint = MaterialTheme.colorScheme.onSurfaceVariant,
                                    )
                                }
                                Spacer(modifier = Modifier.width(6.dp))
                                Text(
                                    text = "导出 .ics",
                                    style = MaterialTheme.typography.labelMedium,
                                    color = MaterialTheme.colorScheme.onSurface,
                                )
                            }
                        }

                        IconButton(onClick = onRefresh) {
                            Icon(
                                imageVector = ZhishuIcons.Refresh,
                                contentDescription = "刷新群日程",
                                modifier = Modifier.size(21.dp),
                                tint = MaterialTheme.colorScheme.onSurfaceVariant,
                            )
                        }
                    }
                }
            }

            // Summary Bento split cards (Events vs Prep Tasks)
            if (state.status == ScheduleStatus.READY && state.items.isNotEmpty()) {
                item(key = "summary_split") {
                    Row(
                        modifier = Modifier
                            .fillMaxWidth()
                            .padding(horizontal = gutter),
                        horizontalArrangement = Arrangement.spacedBy(10.dp),
                    ) {
                        ScheduleSummaryTile(
                            label = "正式日程",
                            value = "${state.eventCount} 场",
                            caption = if (conflicts.isNotEmpty()) "含 ${conflicts.size} 场时间重叠" else "按开始时间排期",
                            dotColor = if (conflicts.isNotEmpty()) bento.warning else MaterialTheme.colorScheme.primary,
                            selected = state.kindFilter == ScheduleKindFilter.EVENTS,
                            onClick = {
                                onSelectFilter(
                                    if (state.kindFilter == ScheduleKindFilter.EVENTS) {
                                        ScheduleKindFilter.ALL
                                    } else {
                                        ScheduleKindFilter.EVENTS
                                    },
                                )
                            },
                            modifier = Modifier.weight(1f),
                        )

                        ScheduleSummaryTile(
                            label = "准备事项",
                            value = "${state.prepTaskCount} 项",
                            caption = "按截止时间提醒",
                            dotColor = bento.textMuted,
                            selected = state.kindFilter == ScheduleKindFilter.PREP_TASKS,
                            onClick = {
                                onSelectFilter(
                                    if (state.kindFilter == ScheduleKindFilter.PREP_TASKS) {
                                        ScheduleKindFilter.ALL
                                    } else {
                                        ScheduleKindFilter.PREP_TASKS
                                    },
                                )
                            },
                            modifier = Modifier.weight(1f),
                        )
                    }
                }

                // Filter strip (quiet neutral chips, single cobalt selected state)
                item(key = "filter_chips") {
                    LazyRow(
                        contentPadding = PaddingValues(horizontal = gutter),
                        horizontalArrangement = Arrangement.spacedBy(8.dp),
                    ) {
                        items(ScheduleKindFilter.entries, key = { it.name }) { filter ->
                            val count = when (filter) {
                                ScheduleKindFilter.ALL -> state.items.size
                                ScheduleKindFilter.EVENTS -> state.eventCount
                                ScheduleKindFilter.PREP_TASKS -> state.prepTaskCount
                            }
                            QuietFilterChip(
                                label = "${filter.label} $count",
                                selected = state.kindFilter == filter,
                                onClick = { onSelectFilter(filter) },
                            )
                        }
                    }
                }

                // Calm overlap notice banner when conflicts exist
                if (conflicts.isNotEmpty() && state.kindFilter != ScheduleKindFilter.PREP_TASKS) {
                    item(key = "conflict_notice") {
                        Surface(
                            modifier = Modifier
                                .fillMaxWidth()
                                .padding(horizontal = gutter),
                            shape = RoundedCornerShape(12.dp),
                            color = bento.insetSurface,
                            border = BorderStroke(BentoDimens.BorderWidth, bento.warning.copy(alpha = 0.45f)),
                        ) {
                            Row(
                                modifier = Modifier.padding(horizontal = 12.dp, vertical = 10.dp),
                                verticalAlignment = Alignment.CenterVertically,
                                horizontalArrangement = Arrangement.spacedBy(8.dp),
                            ) {
                                Icon(
                                    imageVector = ZhishuIcons.Warning,
                                    contentDescription = null,
                                    tint = bento.warningText,
                                    modifier = Modifier.size(16.dp),
                                )
                                Text(
                                    text = "检测到 ${conflicts.size} 场正式日程存在时段重叠，写入系统日历前请留意核对。",
                                    style = MaterialTheme.typography.bodySmall,
                                    color = bento.warningText,
                                )
                            }
                        }
                    }
                }
            }

            // Inline error banner when refresh fails with cached items
            val inlineError = state.errorMessage
            if (inlineError != null && state.status == ScheduleStatus.READY) {
                item(key = "inline_error") {
                    Surface(
                        modifier = Modifier
                            .fillMaxWidth()
                            .padding(horizontal = gutter),
                        shape = RoundedCornerShape(14.dp),
                        color = MaterialTheme.colorScheme.errorContainer,
                        border = BorderStroke(BentoDimens.BorderWidth, bento.danger.copy(alpha = 0.35f)),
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
                            TextButton(
                                onClick = onRefresh,
                                modifier = Modifier.heightIn(min = BentoDimens.MinTouchTarget),
                            ) {
                                Text("重试", style = MaterialTheme.typography.labelMedium)
                            }
                        }
                    }
                }
            }

            // Main content states
            when (state.status) {
                ScheduleStatus.LOADING -> {
                    item(key = "skeleton") {
                        ScheduleLoadingSkeleton(modifier = Modifier.padding(horizontal = gutter))
                    }
                }

                ScheduleStatus.UNCONFIGURED -> {
                    item(key = "unconfigured") {
                        BentoEmptyState(
                            kind = EmptyIllustrationKind.RELAY_UNCONFIGURED,
                            title = "尚未配置个人 Relay",
                            description = "配置 Relay 地址与 API Token 后，即可查看桌面端群秘书提取的正式日程与准备事项，并一键写入系统日历。",
                            primaryActionLabel = "前往连接设置",
                            onPrimaryAction = onNavigateToSettings,
                            modifier = Modifier.padding(horizontal = gutter),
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
                            modifier = Modifier.padding(horizontal = gutter),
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
                            onPrimaryAction = onRefresh,
                            secondaryActionLabel = "检查连接设置",
                            onSecondaryAction = onNavigateToSettings,
                            modifier = Modifier.padding(horizontal = gutter),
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
                                onPrimaryAction = onRefresh,
                                modifier = Modifier.padding(horizontal = gutter),
                            )
                        }
                    } else if (visible.isEmpty()) {
                        item(key = "empty_filter") {
                            BentoEmptyState(
                                kind = EmptyIllustrationKind.SCHEDULE_EMPTY,
                                title = "当前分组下暂无日程",
                                description = "点击下方按钮可切回查看全部 ${state.items.size} 条记录。",
                                primaryActionLabel = "查看全部日程",
                                onPrimaryAction = { onSelectFilter(ScheduleKindFilter.ALL) },
                                modifier = Modifier.padding(horizontal = gutter),
                            )
                        }
                    } else {
                        items(
                            items = visible,
                            key = { it.id },
                        ) { item ->
                            ScheduleBentoCard(
                                item = item,
                                overlaps = conflicts[item.id].orEmpty(),
                                compact = expanded,
                                selected = expanded && item.id == activeItemId,
                                isExportingIcs = state.isExportingIcs,
                                onClick = onCardClick?.let { click -> { click(item) } },
                                onAddToCalendar = { onAddToCalendar(item) },
                                onExportSingleIcs = { onExportSingleIcs(item) },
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
private fun ScheduleSummaryTile(
    label: String,
    value: String,
    caption: String,
    dotColor: Color,
    selected: Boolean,
    onClick: () -> Unit,
    modifier: Modifier = Modifier,
) {
    val bento = BentoTheme.colors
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
        modifier = modifier,
        containerColor = containerColor,
        borderColor = borderColor,
        borderWidth = if (selected) 1.dp else BentoDimens.BorderWidth,
        contentPadding = PaddingValues(14.dp),
        onClick = onClick,
    ) {
        Row(
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(6.dp),
        ) {
            Box(
                modifier = Modifier
                    .size(6.dp)
                    .background(dotColor, CircleShape),
            )
            Text(
                text = label,
                style = MaterialTheme.typography.labelMedium,
                color = if (selected) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.onSurfaceVariant,
                maxLines = 1,
            )
        }
        Spacer(modifier = Modifier.height(6.dp))
        Text(
            text = value,
            style = tabularSubMetricStyle(),
            color = MaterialTheme.colorScheme.onSurface,
            maxLines = 1,
        )
        Spacer(modifier = Modifier.height(2.dp))
        Text(
            text = caption,
            style = MaterialTheme.typography.labelSmall,
            color = bento.textMuted,
            maxLines = 1,
            overflow = TextOverflow.Ellipsis,
        )
    }
}

@Composable
private fun ScheduleBentoCard(
    item: ScheduleItem,
    overlaps: List<ScheduleItem>,
    compact: Boolean,
    selected: Boolean,
    isExportingIcs: Boolean,
    onClick: (() -> Unit)?,
    onAddToCalendar: () -> Unit,
    onExportSingleIcs: () -> Unit,
    modifier: Modifier = Modifier,
) {
    val bento = BentoTheme.colors
    val isPrep = item.isPrepTask
    val hasConflict = overlaps.isNotEmpty()

    val containerColor = when {
        !selected -> MaterialTheme.colorScheme.surface
        bento.isDark -> bento.raised
        else -> MaterialTheme.colorScheme.primaryContainer.copy(alpha = 0.45f)
    }
    val borderColor = when {
        selected -> MaterialTheme.colorScheme.primary.copy(alpha = 0.55f)
        hasConflict -> bento.warning.copy(alpha = 0.45f)
        else -> bento.hairline
    }
    val borderWidth = if (selected) 1.dp else BentoDimens.BorderWidth
    val timeDisplay = formatScheduleTimeRange(item)

    BentoCard(
        modifier = modifier.fillMaxWidth(),
        containerColor = containerColor,
        borderColor = borderColor,
        borderWidth = borderWidth,
        contentPadding = PaddingValues(16.dp),
        onClick = onClick,
    ) {
        // Top row: quiet kind capsule + source group + conflict indicator
        Row(
            modifier = Modifier.fillMaxWidth(),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            if (isPrep) {
                QuietPill(
                    label = "准备事项",
                    icon = ZhishuIcons.TaskCheck,
                    contentColor = MaterialTheme.colorScheme.onSurfaceVariant,
                    bordered = true,
                )
            } else {
                QuietPill(
                    label = "正式日程",
                    dotColor = MaterialTheme.colorScheme.primary,
                    contentColor = MaterialTheme.colorScheme.onSurfaceVariant,
                    bordered = true,
                )
            }

            if (item.sourceGroup.isNotBlank()) {
                QuietPill(
                    label = item.sourceGroup.trim(),
                    modifier = Modifier.weight(1f, fill = false),
                )
            }

            if (hasConflict) {
                QuietPill(
                    label = "冲突 · ${overlaps.size}",
                    dotColor = bento.warning,
                    contentColor = bento.warningText,
                )
            }
        }

        Spacer(modifier = Modifier.height(10.dp))

        // Title
        Text(
            text = item.title.ifBlank { "未命名日程" },
            style = MaterialTheme.typography.titleMedium,
            color = MaterialTheme.colorScheme.onSurface,
            maxLines = if (compact) 2 else Int.MAX_VALUE,
            overflow = TextOverflow.Ellipsis,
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
                tint = if (isPrep) MaterialTheme.colorScheme.onSurfaceVariant else MaterialTheme.colorScheme.primary,
            )
            Text(
                text = timeDisplay,
                style = tabularCodeStyle().copy(
                    fontWeight = FontWeight.SemiBold.forTheme(bento.isDark),
                ),
                color = if (isPrep) MaterialTheme.colorScheme.onSurfaceVariant else MaterialTheme.colorScheme.primary,
                maxLines = 1,
                overflow = TextOverflow.Ellipsis,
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
                    maxLines = if (compact) 1 else 2,
                    overflow = TextOverflow.Ellipsis,
                )
            }
        }

        // In single-column mode, show conflict names, notes, and direct actions right inside the card.
        if (!compact) {
            if (hasConflict) {
                Spacer(modifier = Modifier.height(10.dp))
                Surface(
                    modifier = Modifier.fillMaxWidth(),
                    shape = RoundedCornerShape(10.dp),
                    color = bento.insetSurface,
                    border = BorderStroke(BentoDimens.BorderWidth, bento.warning.copy(alpha = 0.4f)),
                ) {
                    Row(
                        modifier = Modifier.padding(horizontal = 10.dp, vertical = 8.dp),
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(6.dp),
                    ) {
                        Icon(
                            imageVector = ZhishuIcons.Warning,
                            contentDescription = null,
                            modifier = Modifier.size(14.dp),
                            tint = bento.warningText,
                        )
                        val names = overlaps.joinToString("、") { it.title.ifBlank { "未命名日程" } }
                        Text(
                            text = "与「$names」时段重叠",
                            style = MaterialTheme.typography.bodySmall,
                            color = bento.warningText,
                        )
                    }
                }
            }

            if (item.notes.isNotBlank()) {
                Spacer(modifier = Modifier.height(10.dp))
                Box(
                    modifier = Modifier
                        .fillMaxWidth()
                        .clip(RoundedCornerShape(10.dp))
                        .background(bento.insetSurface)
                        .padding(horizontal = 12.dp, vertical = 10.dp),
                ) {
                    Text(
                        text = item.notes.trim(),
                        style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                    )
                }
            }

            Spacer(modifier = Modifier.height(12.dp))
            HorizontalDivider(thickness = BentoDimens.BorderWidth, color = bento.hairline)
            Spacer(modifier = Modifier.height(8.dp))

            Row(
                modifier = Modifier.fillMaxWidth(),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(8.dp),
            ) {
                TextButton(
                    onClick = onExportSingleIcs,
                    enabled = !isExportingIcs,
                    modifier = Modifier.heightIn(min = BentoDimens.MinTouchTarget),
                    shape = RoundedCornerShape(12.dp),
                ) {
                    Icon(
                        imageVector = ZhishuIcons.ExportFile,
                        contentDescription = null,
                        modifier = Modifier.size(16.dp),
                        tint = MaterialTheme.colorScheme.onSurfaceVariant,
                    )
                    Spacer(modifier = Modifier.width(6.dp))
                    Text(
                        text = "导出 .ics",
                        style = MaterialTheme.typography.labelMedium,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                    )
                }

                Spacer(modifier = Modifier.weight(1f))

                OutlinedButton(
                    onClick = onAddToCalendar,
                    modifier = Modifier.heightIn(min = BentoDimens.MinTouchTarget),
                    shape = RoundedCornerShape(12.dp),
                    border = BorderStroke(BentoDimens.BorderWidth, bento.hairlineStrong),
                    contentPadding = PaddingValues(horizontal = 14.dp, vertical = 10.dp),
                ) {
                    Icon(
                        imageVector = ZhishuIcons.CalendarAdd,
                        contentDescription = null,
                        modifier = Modifier.size(16.dp),
                        tint = MaterialTheme.colorScheme.primary,
                    )
                    Spacer(modifier = Modifier.width(6.dp))
                    Text(
                        text = "写入系统日历",
                        style = MaterialTheme.typography.labelLarge,
                        color = MaterialTheme.colorScheme.primary,
                    )
                }
            }
        }
    }
}

/**
 * Wide-screen right pane (>= 840dp, e.g. Xiaomi Pad 6 Pro landscape): focused schedule inspector
 * with conflict jump links, system calendar write, and single-item .ics export.
 */
@Composable
private fun ScheduleDetailPane(
    item: ScheduleItem?,
    overlaps: List<ScheduleItem>,
    isExportingIcs: Boolean,
    onFocusItem: (String) -> Unit,
    onAddToCalendar: (ScheduleItem) -> Unit,
    onExportSingleIcs: (ScheduleItem) -> Unit,
    onCopySummary: (ScheduleItem) -> Unit,
    modifier: Modifier = Modifier,
) {
    val bento = BentoTheme.colors
    Box(
        modifier = modifier
            .background(MaterialTheme.colorScheme.surface)
            .statusBarsPadding(),
    ) {
        if (item == null) {
            Column(
                modifier = Modifier.fillMaxSize(),
                horizontalAlignment = Alignment.CenterHorizontally,
                verticalArrangement = Arrangement.Center,
            ) {
                Icon(
                    imageVector = ZhishuIcons.CalendarDays,
                    contentDescription = null,
                    modifier = Modifier.size(36.dp),
                    tint = bento.textMuted,
                )
                Spacer(modifier = Modifier.height(12.dp))
                Text(
                    text = "从左侧选择一条日程查看详情与导出",
                    style = MaterialTheme.typography.bodyMedium,
                    color = bento.textMuted,
                )
            }
        } else {
            val isPrep = item.isPrepTask
            val timeDisplay = formatScheduleTimeRange(item)
            val zoneLabel = remember { ZoneId.systemDefault().id }

            Box(
                modifier = Modifier
                    .fillMaxSize()
                    .verticalScroll(rememberScrollState()),
                contentAlignment = Alignment.TopCenter,
            ) {
                Column(
                    modifier = Modifier
                        .widthIn(max = BentoDimens.ReadingMaxWidth)
                        .fillMaxWidth()
                        .padding(horizontal = 28.dp, vertical = 24.dp)
                        .navigationBarsPadding(),
                ) {
                    // Metadata capsules
                    Row(
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(8.dp),
                    ) {
                        if (isPrep) {
                            QuietPill(
                                label = "准备事项",
                                icon = ZhishuIcons.TaskCheck,
                                contentColor = MaterialTheme.colorScheme.onSurfaceVariant,
                                bordered = true,
                            )
                        } else {
                            QuietPill(
                                label = "正式日程",
                                dotColor = MaterialTheme.colorScheme.primary,
                                contentColor = MaterialTheme.colorScheme.onSurfaceVariant,
                                bordered = true,
                            )
                        }

                        if (item.sourceGroup.isNotBlank()) {
                            QuietPill(label = item.sourceGroup.trim())
                        }

                        if (overlaps.isNotEmpty()) {
                            QuietPill(
                                label = "时间冲突 · ${overlaps.size}",
                                dotColor = bento.warning,
                                contentColor = bento.warningText,
                            )
                        }
                    }

                    Spacer(modifier = Modifier.height(14.dp))

                    Text(
                        text = item.title.ifBlank { "未命名日程" },
                        style = MaterialTheme.typography.headlineSmall,
                        color = MaterialTheme.colorScheme.onSurface,
                    )

                    Spacer(modifier = Modifier.height(16.dp))

                    // Time & Location Bento inset block
                    Surface(
                        modifier = Modifier.fillMaxWidth(),
                        shape = RoundedCornerShape(14.dp),
                        color = bento.insetSurface,
                        border = BorderStroke(BentoDimens.BorderWidth, bento.hairline),
                    ) {
                        Column(
                            modifier = Modifier.padding(16.dp),
                            verticalArrangement = Arrangement.spacedBy(12.dp),
                        ) {
                            Row(
                                verticalAlignment = Alignment.CenterVertically,
                                horizontalArrangement = Arrangement.spacedBy(10.dp),
                            ) {
                                Icon(
                                    imageVector = ZhishuIcons.Clock,
                                    contentDescription = null,
                                    modifier = Modifier.size(18.dp),
                                    tint = if (isPrep) MaterialTheme.colorScheme.onSurfaceVariant else MaterialTheme.colorScheme.primary,
                                )
                                Column {
                                    Text(
                                        text = timeDisplay,
                                        style = tabularCodeStyle().copy(
                                            fontWeight = FontWeight.SemiBold.forTheme(bento.isDark),
                                        ),
                                        color = MaterialTheme.colorScheme.onSurface,
                                    )
                                    Text(
                                        text = "设备时区 $zoneLabel",
                                        style = MaterialTheme.typography.labelSmall,
                                        color = bento.textMuted,
                                    )
                                }
                            }

                            if (item.location.isNotBlank()) {
                                HorizontalDivider(thickness = BentoDimens.BorderWidth, color = bento.hairline)
                                Row(
                                    verticalAlignment = Alignment.CenterVertically,
                                    horizontalArrangement = Arrangement.spacedBy(10.dp),
                                ) {
                                    Icon(
                                        imageVector = ZhishuIcons.PinLocation,
                                        contentDescription = null,
                                        modifier = Modifier.size(18.dp),
                                        tint = bento.textMuted,
                                    )
                                    Text(
                                        text = item.location.trim(),
                                        style = MaterialTheme.typography.bodyMedium,
                                        color = MaterialTheme.colorScheme.onSurface,
                                    )
                                }
                            }
                        }
                    }

                    // Conflict breakdown with one-tap jump to conflicting item
                    if (overlaps.isNotEmpty()) {
                        Spacer(modifier = Modifier.height(14.dp))
                        Surface(
                            modifier = Modifier.fillMaxWidth(),
                            shape = RoundedCornerShape(14.dp),
                            color = bento.insetSurface,
                            border = BorderStroke(BentoDimens.BorderWidth, bento.warning.copy(alpha = 0.45f)),
                        ) {
                            Column(modifier = Modifier.padding(14.dp)) {
                                Row(
                                    verticalAlignment = Alignment.CenterVertically,
                                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                                ) {
                                    Icon(
                                        imageVector = ZhishuIcons.Warning,
                                        contentDescription = null,
                                        modifier = Modifier.size(16.dp),
                                        tint = bento.warningText,
                                    )
                                    Text(
                                        text = "以下 ${overlaps.size} 场日程与本条目时段重叠",
                                        style = MaterialTheme.typography.labelLarge,
                                        color = bento.warningText,
                                    )
                                }
                                Spacer(modifier = Modifier.height(6.dp))
                                overlaps.forEach { other ->
                                    Row(
                                        modifier = Modifier
                                            .fillMaxWidth()
                                            .heightIn(min = BentoDimens.MinTouchTarget)
                                            .clip(RoundedCornerShape(10.dp))
                                            .clickable { onFocusItem(other.id) }
                                            .padding(horizontal = 8.dp, vertical = 8.dp),
                                        verticalAlignment = Alignment.CenterVertically,
                                        horizontalArrangement = Arrangement.spacedBy(8.dp),
                                    ) {
                                        Column(modifier = Modifier.weight(1f)) {
                                            Text(
                                                text = other.title.ifBlank { "未命名日程" },
                                                style = MaterialTheme.typography.titleSmall,
                                                color = MaterialTheme.colorScheme.onSurface,
                                                maxLines = 1,
                                                overflow = TextOverflow.Ellipsis,
                                            )
                                            Text(
                                                text = formatScheduleTimeRange(other),
                                                style = tabularCodeStyle(),
                                                color = bento.textMuted,
                                                maxLines = 1,
                                            )
                                        }
                                        Icon(
                                            imageVector = ZhishuIcons.ChevronRight,
                                            contentDescription = "查看冲突日程",
                                            modifier = Modifier.size(16.dp),
                                            tint = bento.textMuted,
                                        )
                                    }
                                }
                            }
                        }
                    }

                    // Evidence / Notes
                    if (item.notes.isNotBlank()) {
                        Spacer(modifier = Modifier.height(14.dp))
                        Surface(
                            modifier = Modifier.fillMaxWidth(),
                            shape = RoundedCornerShape(14.dp),
                            color = bento.insetSurface,
                            border = BorderStroke(BentoDimens.BorderWidth, bento.hairline),
                        ) {
                            Column(modifier = Modifier.padding(16.dp)) {
                                Text(
                                    text = "备注与原文摘录",
                                    style = MaterialTheme.typography.labelMedium,
                                    color = bento.textMuted,
                                )
                                Spacer(modifier = Modifier.height(6.dp))
                                Text(
                                    text = item.notes.trim(),
                                    style = MaterialTheme.typography.bodyLarge,
                                    color = MaterialTheme.colorScheme.onSurface,
                                )
                            }
                        }
                    }

                    Spacer(modifier = Modifier.height(20.dp))
                    HorizontalDivider(thickness = BentoDimens.BorderWidth, color = bento.hairline)
                    Spacer(modifier = Modifier.height(16.dp))

                    // Primary action row
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.spacedBy(10.dp),
                    ) {
                        Button(
                            onClick = { onAddToCalendar(item) },
                            modifier = Modifier
                                .weight(1f)
                                .height(BentoDimens.MinTouchTarget),
                            shape = RoundedCornerShape(12.dp),
                            colors = ButtonDefaults.buttonColors(
                                containerColor = MaterialTheme.colorScheme.primary,
                                contentColor = MaterialTheme.colorScheme.onPrimary,
                            ),
                        ) {
                            Icon(
                                imageVector = ZhishuIcons.CalendarAdd,
                                contentDescription = null,
                                modifier = Modifier.size(18.dp),
                            )
                            Spacer(modifier = Modifier.width(6.dp))
                            Text(text = "写入系统日历", style = MaterialTheme.typography.labelLarge)
                        }

                        OutlinedButton(
                            onClick = { onExportSingleIcs(item) },
                            enabled = !isExportingIcs,
                            modifier = Modifier.height(BentoDimens.MinTouchTarget),
                            shape = RoundedCornerShape(12.dp),
                            border = BorderStroke(BentoDimens.BorderWidth, bento.hairlineStrong),
                        ) {
                            Icon(
                                imageVector = ZhishuIcons.ExportFile,
                                contentDescription = null,
                                modifier = Modifier.size(17.dp),
                            )
                            Spacer(modifier = Modifier.width(6.dp))
                            Text(text = "导出此条 .ics", style = MaterialTheme.typography.labelLarge)
                        }
                    }

                    Spacer(modifier = Modifier.height(8.dp))

                    TextButton(
                        onClick = { onCopySummary(item) },
                        modifier = Modifier.heightIn(min = BentoDimens.MinTouchTarget),
                        shape = RoundedCornerShape(12.dp),
                    ) {
                        Icon(
                            imageVector = ZhishuIcons.CopyText,
                            contentDescription = null,
                            modifier = Modifier.size(17.dp),
                        )
                        Spacer(modifier = Modifier.width(6.dp))
                        Text(text = "复制日程摘要", style = MaterialTheme.typography.labelLarge)
                    }

                    Spacer(modifier = Modifier.height(4.dp))
                    Text(
                        text = if (isPrep) {
                            "写入系统日历将创建本机截止提醒，不申请日历运行时权限，也不回写云端。"
                        } else {
                            "无需申请日历运行时权限，直接通过系统日历或 .ics 文件完成导入，不回写云端。"
                        },
                        style = MaterialTheme.typography.bodySmall,
                        color = bento.textMuted,
                    )
                }
            }
        }
    }
}

private fun formatScheduleTimeRange(item: ScheduleItem): String {
    return if (item.isPrepTask) {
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
}

private fun buildScheduleSummaryText(item: ScheduleItem): String = buildString {
    appendLine(item.title.ifBlank { "未命名日程" })
    appendLine("时间：${formatScheduleTimeRange(item)}")
    if (item.location.isNotBlank()) {
        appendLine("地点：${item.location.trim()}")
    }
    if (item.sourceGroup.isNotBlank()) {
        appendLine("来源：${item.sourceGroup.trim()}")
    }
    if (item.notes.isNotBlank()) {
        append("备注：${item.notes.trim()}")
    }
}.trim()

private fun shareIcsFile(
    context: Context,
    uri: Uri,
    subject: String,
    chooserTitle: String,
    onShowMessage: (String) -> Unit,
) {
    val shareIntent = Intent(Intent.ACTION_SEND).apply {
        type = "text/calendar"
        putExtra(Intent.EXTRA_STREAM, uri)
        putExtra(Intent.EXTRA_SUBJECT, subject)
        addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
    }
    runCatching {
        context.startActivity(Intent.createChooser(shareIntent, chooserTitle))
    }.onFailure {
        onShowMessage("未找到可接收 .ics 文件的应用")
    }
}
