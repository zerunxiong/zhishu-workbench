package cn.zhishu.knowledge.ui.settings

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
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
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.FilledTonalButton
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.OutlinedTextFieldDefaults
import androidx.compose.material3.SegmentedButton
import androidx.compose.material3.SegmentedButtonDefaults
import androidx.compose.material3.SingleChoiceSegmentedButtonRow
import androidx.compose.material3.Surface
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.text.input.VisualTransformation
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import cn.zhishu.knowledge.core.model.RelayMode
import cn.zhishu.knowledge.core.model.ThemeMode
import cn.zhishu.knowledge.core.network.RelayHealth
import cn.zhishu.knowledge.ui.components.BentoCard
import cn.zhishu.knowledge.ui.components.QuietPill
import cn.zhishu.knowledge.ui.components.ZhishuIcons
import cn.zhishu.knowledge.ui.theme.BentoDimens
import cn.zhishu.knowledge.ui.theme.BentoTheme
import cn.zhishu.knowledge.ui.theme.ZhishuWindow
import cn.zhishu.knowledge.ui.theme.tabularCodeStyle

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun SettingsScreen(
    viewModel: SettingsViewModel,
    onShowMessage: (String) -> Unit,
    modifier: Modifier = Modifier,
) {
    val state by viewModel.uiState.collectAsStateWithLifecycle()
    val bento = BentoTheme.colors
    val widthClass = ZhishuWindow.widthClass
    val gutter = if (widthClass.usesRail) BentoDimens.ScreenHorizontalWide else BentoDimens.ScreenHorizontal

    Box(
        modifier = modifier.fillMaxSize(),
        contentAlignment = Alignment.TopCenter,
    ) {
        LazyColumn(
            modifier = Modifier
                .widthIn(max = BentoDimens.SettingsMaxWidth)
                .fillMaxSize()
                .statusBarsPadding()
                .navigationBarsPadding(),
            contentPadding = PaddingValues(
                start = gutter,
                end = gutter,
                top = 12.dp,
                bottom = 32.dp,
            ),
            verticalArrangement = Arrangement.spacedBy(BentoDimens.GridGap),
        ) {
            // Header
            item(key = "header") {
                Column(modifier = Modifier.fillMaxWidth()) {
                    Text(
                        text = "连接设置",
                        style = MaterialTheme.typography.headlineMedium,
                        color = MaterialTheme.colorScheme.onBackground,
                    )
                    Text(
                        text = "管理中继模式、Keystore 鉴权凭证、主题外观与本地缓存",
                        style = MaterialTheme.typography.bodySmall,
                        color = bento.textMuted,
                        modifier = Modifier.padding(top = 2.dp),
                    )
                }
            }

            // 1. Relay Mode selector Bento card
            item(key = "relay_mode") {
                BentoCard(modifier = Modifier.fillMaxWidth()) {
                    Text(
                        text = "中继传输模式",
                        style = MaterialTheme.typography.titleMedium,
                        color = MaterialTheme.colorScheme.onSurface,
                    )
                    Text(
                        text = "切换模式不会丢失本机草稿；未开放的服务端模式会明确标注。",
                        style = MaterialTheme.typography.bodySmall,
                        color = bento.textMuted,
                        modifier = Modifier.padding(top = 2.dp),
                    )
                    Spacer(modifier = Modifier.height(12.dp))

                    Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            horizontalArrangement = Arrangement.spacedBy(8.dp),
                        ) {
                            RelayModeOptionCard(
                                title = "Cloudflare",
                                subtitle = "个人 Workers 中继",
                                badge = "当前可用",
                                badgeTone = ModeBadgeTone.READY,
                                selected = state.selectedMode == RelayMode.CLOUDFLARE,
                                onClick = { viewModel.onSelectRelayMode(RelayMode.CLOUDFLARE) },
                                modifier = Modifier.weight(1f),
                            )
                            RelayModeOptionCard(
                                title = "借用中继 (E2EE)",
                                subtitle = "端到端加密信封",
                                badge = "E2EE",
                                badgeTone = ModeBadgeTone.ACCENT,
                                selected = state.selectedMode == RelayMode.BORROWED,
                                onClick = { viewModel.onSelectRelayMode(RelayMode.BORROWED) },
                                modifier = Modifier.weight(1f),
                            )
                        }
                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            horizontalArrangement = Arrangement.spacedBy(8.dp),
                        ) {
                            RelayModeOptionCard(
                                title = "局域网 LAN",
                                subtitle = "同 Wi-Fi 桌面直连",
                                badge = "服务端未开放",
                                badgeTone = ModeBadgeTone.UNAVAILABLE,
                                selected = state.selectedMode == RelayMode.LAN_DIRECT,
                                onClick = { viewModel.onSelectRelayMode(RelayMode.LAN_DIRECT) },
                                modifier = Modifier.weight(1f),
                            )
                            RelayModeOptionCard(
                                title = "商业云",
                                subtitle = "官方多租户托管",
                                badge = "服务端未开放",
                                badgeTone = ModeBadgeTone.UNAVAILABLE,
                                selected = state.selectedMode == RelayMode.COMMERCIAL_CLOUD,
                                onClick = { viewModel.onSelectRelayMode(RelayMode.COMMERCIAL_CLOUD) },
                                modifier = Modifier.weight(1f),
                            )
                        }
                    }

                    // Honest status note for selected mode
                    if (state.isSelectedModeUnavailable) {
                        Spacer(modifier = Modifier.height(12.dp))
                        Surface(
                            modifier = Modifier.fillMaxWidth(),
                            shape = RoundedCornerShape(12.dp),
                            color = bento.insetSurface,
                            border = BorderStroke(BentoDimens.BorderWidth, bento.warning.copy(alpha = 0.45f)),
                        ) {
                            Row(
                                modifier = Modifier.padding(12.dp),
                                verticalAlignment = Alignment.CenterVertically,
                                horizontalArrangement = Arrangement.spacedBy(8.dp),
                            ) {
                                Icon(
                                    imageVector = ZhishuIcons.Warning,
                                    contentDescription = null,
                                    tint = bento.warningText,
                                    modifier = Modifier.size(18.dp),
                                )
                                Text(
                                    text = "服务端未开放：当前版本尚未部署该后端接口，仅保留传输抽象占位。请使用 Cloudflare 个人中继进行同步。",
                                    style = MaterialTheme.typography.bodySmall,
                                    color = bento.warningText,
                                )
                            }
                        }
                    } else if (state.selectedMode == RelayMode.BORROWED) {
                        Spacer(modifier = Modifier.height(12.dp))
                        Surface(
                            modifier = Modifier.fillMaxWidth(),
                            shape = RoundedCornerShape(12.dp),
                            color = bento.insetSurface,
                            border = BorderStroke(BentoDimens.BorderWidth, bento.hairline),
                        ) {
                            Text(
                                text = "说明：借用中继采用端到端加密保护正文内容，但流量时间、密文长度等元数据仍可能对中继节点可见；需配合支持 E2EE 信封的节点使用。",
                                style = MaterialTheme.typography.bodySmall,
                                color = MaterialTheme.colorScheme.onSurfaceVariant,
                                modifier = Modifier.padding(12.dp),
                            )
                        }
                    }
                }
            }

            // 2. Relay URL & Token Credentials card
            item(key = "credentials") {
                BentoCard(modifier = Modifier.fillMaxWidth()) {
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.SpaceBetween,
                    ) {
                        Text(
                            text = "Relay 地址与凭证",
                            style = MaterialTheme.typography.titleMedium,
                            color = MaterialTheme.colorScheme.onSurface,
                        )
                        QuietPill(
                            label = "Keystore 加密",
                            icon = ZhishuIcons.ShieldLock,
                            contentColor = bento.successText,
                            bordered = true,
                        )
                    }

                    Spacer(modifier = Modifier.height(12.dp))

                    // One-tap pairing code import from Desktop Settings
                    var pairingInput by remember { mutableStateOf("") }
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.spacedBy(8.dp),
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        OutlinedTextField(
                            value = pairingInput,
                            onValueChange = { pairingInput = it },
                            modifier = Modifier.weight(1f),
                            singleLine = true,
                            shape = RoundedCornerShape(12.dp),
                            label = { Text("一键配对码（zhishu://pair）") },
                            placeholder = { Text("粘贴桌面端配对码自动填入") },
                        )
                        FilledTonalButton(
                            onClick = {
                                viewModel.importPairingUri(pairingInput) { msg ->
                                    if (msg.contains("已保存")) pairingInput = ""
                                    onShowMessage(msg)
                                }
                            },
                            enabled = pairingInput.isNotBlank(),
                            shape = RoundedCornerShape(12.dp),
                        ) {
                            Text("导入")
                        }
                    }

                    Spacer(modifier = Modifier.height(12.dp))

                    // Relay Base URL
                    OutlinedTextField(
                        value = state.baseUrlInput,
                        onValueChange = viewModel::onBaseUrlChanged,
                        modifier = Modifier.fillMaxWidth(),
                        singleLine = true,
                        enabled = !state.isSelectedModeUnavailable,
                        isError = state.baseUrlError != null,
                        shape = RoundedCornerShape(12.dp),
                        label = { Text("Relay 基础地址 (HTTPS)") },
                        placeholder = { Text("https://relay.example.workers.dev") },
                        supportingText = {
                            Text(
                                text = state.baseUrlError ?: "只填域名根地址，勿包含 /api 后缀或查询参数",
                                style = MaterialTheme.typography.bodySmall,
                            )
                        },
                        keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Uri),
                        colors = settingsTextFieldColors(),
                    )

                    Spacer(modifier = Modifier.height(10.dp))

                    // API Token secure input
                    OutlinedTextField(
                        value = state.tokenInput,
                        onValueChange = viewModel::onTokenChanged,
                        modifier = Modifier.fillMaxWidth(),
                        singleLine = true,
                        enabled = !state.isSelectedModeUnavailable,
                        shape = RoundedCornerShape(12.dp),
                        label = {
                            Text(if (state.hasStoredToken) "更新 API Token（留空则保留原密钥）" else "API Token")
                        },
                        placeholder = {
                            Text(if (state.hasStoredToken) "••••••••••••（已受 Keystore 保护）" else "输入 Bearer API Token")
                        },
                        visualTransformation = if (state.tokenVisible) {
                            VisualTransformation.None
                        } else {
                            PasswordVisualTransformation()
                        },
                        trailingIcon = {
                            IconButton(onClick = viewModel::toggleTokenVisibility) {
                                Icon(
                                    imageVector = if (state.tokenVisible) ZhishuIcons.EyeOff else ZhishuIcons.EyeOpen,
                                    contentDescription = if (state.tokenVisible) "隐藏密钥" else "显示密钥",
                                    modifier = Modifier.size(19.dp),
                                )
                            }
                        },
                        supportingText = {
                            Text(
                                text = if (state.hasStoredToken) {
                                    "已在本机 Android Keystore 安全保存密钥；留空点击保存不会覆盖原有密钥。"
                                } else {
                                    "密钥经 Android Keystore AES-GCM 加密落盘，不会写入明文日志或导出文件。"
                                },
                                style = MaterialTheme.typography.bodySmall,
                            )
                        },
                        keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Password),
                        colors = settingsTextFieldColors(),
                    )

                    Spacer(modifier = Modifier.height(14.dp))

                    // Save & Test Connection buttons (>= 48dp touch height)
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.spacedBy(10.dp),
                    ) {
                        OutlinedButton(
                            onClick = { viewModel.testConnection(onShowMessage) },
                            enabled = !state.isTestingConnection && !state.isSaving && !state.isSelectedModeUnavailable,
                            modifier = Modifier
                                .weight(1f)
                                .height(BentoDimens.MinTouchTarget),
                            shape = RoundedCornerShape(12.dp),
                            border = BorderStroke(BentoDimens.BorderWidth, bento.hairlineStrong),
                        ) {
                            if (state.isTestingConnection) {
                                CircularProgressIndicator(
                                    modifier = Modifier.size(16.dp),
                                    strokeWidth = 2.dp,
                                )
                                Spacer(modifier = Modifier.width(6.dp))
                                Text("检测中…", style = MaterialTheme.typography.labelLarge)
                            } else {
                                Text("测试连接", style = MaterialTheme.typography.labelLarge)
                            }
                        }

                        Button(
                            onClick = { viewModel.saveConfig(onShowMessage) },
                            enabled = !state.isSaving && !state.isTestingConnection,
                            modifier = Modifier
                                .weight(1f)
                                .height(BentoDimens.MinTouchTarget),
                            shape = RoundedCornerShape(12.dp),
                            colors = ButtonDefaults.buttonColors(
                                containerColor = MaterialTheme.colorScheme.primary,
                                contentColor = MaterialTheme.colorScheme.onPrimary,
                            ),
                        ) {
                            if (state.isSaving) {
                                CircularProgressIndicator(
                                    modifier = Modifier.size(16.dp),
                                    strokeWidth = 2.dp,
                                    color = MaterialTheme.colorScheme.onPrimary,
                                )
                                Spacer(modifier = Modifier.width(6.dp))
                                Text("保存中…", style = MaterialTheme.typography.labelLarge)
                            } else {
                                Text("保存配置", style = MaterialTheme.typography.labelLarge)
                            }
                        }
                    }

                    // Health test result card
                    if (state.lastHealthResult != null || state.healthError != null) {
                        Spacer(modifier = Modifier.height(12.dp))
                        HealthResultBanner(
                            health = state.lastHealthResult,
                            errorText = state.healthError,
                        )
                    }
                }
            }

            // 3. Appearance & Content Preferences Bento card
            item(key = "appearance") {
                BentoCard(modifier = Modifier.fillMaxWidth()) {
                    Text(
                        text = "外观与内容偏好",
                        style = MaterialTheme.typography.titleMedium,
                        color = MaterialTheme.colorScheme.onSurface,
                    )
                    Spacer(modifier = Modifier.height(12.dp))

                    Text(
                        text = "视觉主题",
                        style = MaterialTheme.typography.labelLarge,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                    )
                    Spacer(modifier = Modifier.height(8.dp))

                    val themeOptions = listOf(
                        ThemeMode.FOLLOW_SYSTEM to "跟随系统",
                        ThemeMode.LIGHT to "浅色",
                        ThemeMode.DARK to "深色",
                    )
                    SingleChoiceSegmentedButtonRow(
                        modifier = Modifier
                            .fillMaxWidth()
                            .heightIn(min = BentoDimens.MinTouchTarget),
                    ) {
                        themeOptions.forEachIndexed { index, (mode, label) ->
                            SegmentedButton(
                                selected = state.themeMode == mode,
                                onClick = { viewModel.selectThemeMode(mode) },
                                modifier = Modifier.heightIn(min = BentoDimens.MinTouchTarget),
                                shape = SegmentedButtonDefaults.itemShape(
                                    index = index,
                                    count = themeOptions.size,
                                ),
                                border = BorderStroke(BentoDimens.BorderWidth, bento.hairlineStrong),
                                colors = SegmentedButtonDefaults.colors(
                                    activeContainerColor = MaterialTheme.colorScheme.primaryContainer,
                                    activeContentColor = MaterialTheme.colorScheme.onPrimaryContainer,
                                    inactiveContainerColor = MaterialTheme.colorScheme.surface,
                                    inactiveContentColor = MaterialTheme.colorScheme.onSurfaceVariant,
                                ),
                                label = {
                                    Text(
                                        text = label,
                                        style = MaterialTheme.typography.labelMedium,
                                        maxLines = 1,
                                    )
                                },
                            )
                        }
                    }

                    Spacer(modifier = Modifier.height(14.dp))
                    HorizontalDivider(thickness = BentoDimens.BorderWidth, color = bento.hairline)
                    Spacer(modifier = Modifier.height(12.dp))

                    Row(
                        modifier = Modifier
                            .fillMaxWidth()
                            .heightIn(min = BentoDimens.MinTouchTarget),
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(12.dp),
                    ) {
                        Column(modifier = Modifier.weight(1f)) {
                            Text(
                                text = "默认隔离娱乐休闲预览",
                                style = MaterialTheme.typography.titleSmall,
                                color = MaterialTheme.colorScheme.onSurface,
                            )
                            Text(
                                text = "开启后在「今日知枢」自动降噪隐藏「娱乐与休闲预览」类目，不删除原数据。",
                                style = MaterialTheme.typography.bodySmall,
                                color = bento.textMuted,
                            )
                        }
                        Switch(
                            checked = state.hideEntertainment,
                            onCheckedChange = viewModel::setHideEntertainment,
                        )
                    }
                }
            }

            // 4. Local Cache & Device Info Bento card
            item(key = "maintenance") {
                BentoCard(modifier = Modifier.fillMaxWidth()) {
                    Text(
                        text = "缓存与本机安全",
                        style = MaterialTheme.typography.titleMedium,
                        color = MaterialTheme.colorScheme.onSurface,
                    )
                    Spacer(modifier = Modifier.height(12.dp))

                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.SpaceBetween,
                    ) {
                        Column(modifier = Modifier.weight(1f)) {
                            Text(
                                text = "图片缓存",
                                style = MaterialTheme.typography.titleSmall,
                                color = MaterialTheme.colorScheme.onSurface,
                            )
                            Text(
                                text = "清理 Coil 内存与磁盘缩略图缓存，不影响待上传队列。",
                                style = MaterialTheme.typography.bodySmall,
                                color = bento.textMuted,
                            )
                        }
                        Spacer(modifier = Modifier.width(12.dp))
                        OutlinedButton(
                            onClick = { viewModel.clearImageCache(onShowMessage) },
                            enabled = !state.isClearingCache,
                            modifier = Modifier.heightIn(min = BentoDimens.MinTouchTarget),
                            shape = RoundedCornerShape(12.dp),
                            border = BorderStroke(BentoDimens.BorderWidth, bento.hairlineStrong),
                        ) {
                            if (state.isClearingCache) {
                                CircularProgressIndicator(
                                    modifier = Modifier.size(15.dp),
                                    strokeWidth = 2.dp,
                                )
                            } else {
                                Icon(
                                    imageVector = ZhishuIcons.Trash,
                                    contentDescription = null,
                                    modifier = Modifier.size(16.dp),
                                )
                            }
                            Spacer(modifier = Modifier.width(6.dp))
                            Text("清理缓存", style = MaterialTheme.typography.labelMedium)
                        }
                    }

                    Spacer(modifier = Modifier.height(14.dp))
                    HorizontalDivider(thickness = BentoDimens.BorderWidth, color = bento.hairline)
                    Spacer(modifier = Modifier.height(12.dp))

                    if (state.deviceId.isNotBlank()) {
                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            horizontalArrangement = Arrangement.SpaceBetween,
                            verticalAlignment = Alignment.CenterVertically,
                        ) {
                            Text(
                                text = "设备随机标识 (X-Device-Id)",
                                style = MaterialTheme.typography.bodySmall,
                                color = bento.textMuted,
                            )
                            Text(
                                text = state.deviceId.take(14),
                                style = tabularCodeStyle(),
                                color = MaterialTheme.colorScheme.onSurfaceVariant,
                            )
                        }
                        Spacer(modifier = Modifier.height(8.dp))
                    }

                    Text(
                        text = "提示：Keystore 密钥仅绑定当前设备且不可导出；卸载应用会同时删除本机未上传草稿与密钥，请确保重要内容已同步。",
                        style = MaterialTheme.typography.bodySmall,
                        color = bento.textMuted,
                    )
                }
            }
        }
    }
}

@Composable
private fun settingsTextFieldColors() = OutlinedTextFieldDefaults.colors(
    focusedBorderColor = MaterialTheme.colorScheme.primary,
    unfocusedBorderColor = BentoTheme.colors.hairlineStrong,
    focusedContainerColor = BentoTheme.colors.insetSurface.copy(alpha = 0.5f),
    unfocusedContainerColor = BentoTheme.colors.insetSurface.copy(alpha = 0.5f),
)

private enum class ModeBadgeTone {
    READY,
    ACCENT,
    UNAVAILABLE,
}

@Composable
private fun RelayModeOptionCard(
    title: String,
    subtitle: String,
    badge: String,
    badgeTone: ModeBadgeTone,
    selected: Boolean,
    onClick: () -> Unit,
    modifier: Modifier = Modifier,
) {
    val bento = BentoTheme.colors
    val dotColor = when (badgeTone) {
        ModeBadgeTone.READY -> bento.success
        ModeBadgeTone.ACCENT -> MaterialTheme.colorScheme.primary
        ModeBadgeTone.UNAVAILABLE -> null
    }
    val badgeTextColor = when (badgeTone) {
        ModeBadgeTone.READY -> bento.successText
        ModeBadgeTone.ACCENT -> MaterialTheme.colorScheme.primary
        ModeBadgeTone.UNAVAILABLE -> bento.textMuted
    }
    val borderColor = if (selected) {
        MaterialTheme.colorScheme.primary.copy(alpha = 0.6f)
    } else {
        bento.hairline
    }
    val containerColor = when {
        !selected -> MaterialTheme.colorScheme.surface
        bento.isDark -> bento.raised
        else -> MaterialTheme.colorScheme.primaryContainer.copy(alpha = 0.45f)
    }

    BentoCard(
        modifier = modifier.heightIn(min = 96.dp),
        shape = RoundedCornerShape(14.dp),
        containerColor = containerColor,
        borderColor = borderColor,
        borderWidth = if (selected) 1.dp else BentoDimens.BorderWidth,
        contentPadding = PaddingValues(12.dp),
        onClick = onClick,
    ) {
        QuietPill(
            label = badge,
            dotColor = dotColor,
            contentColor = badgeTextColor,
            bordered = badgeTone == ModeBadgeTone.UNAVAILABLE,
        )
        Spacer(modifier = Modifier.height(8.dp))
        Text(
            text = title,
            style = MaterialTheme.typography.titleSmall,
            color = MaterialTheme.colorScheme.onSurface,
            maxLines = 1,
            overflow = TextOverflow.Ellipsis,
        )
        Text(
            text = subtitle,
            style = MaterialTheme.typography.bodySmall,
            color = bento.textMuted,
            maxLines = 1,
            overflow = TextOverflow.Ellipsis,
        )
    }
}

@Composable
private fun HealthResultBanner(
    health: RelayHealth?,
    errorText: String?,
) {
    val bento = BentoTheme.colors
    val okHealth = health?.takeIf { it.ok && errorText == null }
    val isOk = okHealth != null

    val bg = if (isOk) bento.insetSurface else MaterialTheme.colorScheme.errorContainer
    val fg = if (isOk) bento.successText else MaterialTheme.colorScheme.onErrorContainer
    val border = if (isOk) bento.success.copy(alpha = 0.45f) else bento.danger.copy(alpha = 0.45f)

    Surface(
        modifier = Modifier.fillMaxWidth(),
        shape = RoundedCornerShape(12.dp),
        color = bg,
        border = BorderStroke(BentoDimens.BorderWidth, border),
    ) {
        Column(
            modifier = Modifier.padding(12.dp),
            verticalArrangement = Arrangement.spacedBy(4.dp),
        ) {
            Row(
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(6.dp),
            ) {
                Icon(
                    imageVector = if (isOk) ZhishuIcons.Check else ZhishuIcons.Warning,
                    contentDescription = null,
                    modifier = Modifier.size(16.dp),
                    tint = fg,
                )
                Text(
                    text = if (isOk) "连接正常 (ok = true)" else "连接测试未通过",
                    style = MaterialTheme.typography.labelLarge,
                    color = fg,
                )
            }

            if (okHealth != null) {
                val meta = buildList {
                    if (okHealth.service.isNotBlank()) add("service: ${okHealth.service}")
                    if (okHealth.serverTs.isNotBlank()) add("ts: ${okHealth.serverTs}")
                }.joinToString(" · ")
                if (meta.isNotEmpty()) {
                    Text(
                        text = meta,
                        style = tabularCodeStyle(),
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                    )
                }
                if (okHealth.message.isNotBlank()) {
                    Text(
                        text = okHealth.message,
                        style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                    )
                }
            } else if (!errorText.isNullOrBlank()) {
                Text(
                    text = errorText,
                    style = MaterialTheme.typography.bodySmall,
                    color = fg,
                )
            }
        }
    }
}
