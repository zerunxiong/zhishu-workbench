package cn.zhishu.knowledge.ui

import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.material3.Badge
import androidx.compose.material3.BadgedBox
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.NavigationBar
import androidx.compose.material3.NavigationBarItem
import androidx.compose.material3.NavigationBarItemDefaults
import androidx.compose.material3.NavigationRail
import androidx.compose.material3.NavigationRailDefaults
import androidx.compose.material3.NavigationRailItem
import androidx.compose.material3.NavigationRailItemDefaults
import androidx.compose.material3.Scaffold
import androidx.compose.material3.SnackbarDuration
import androidx.compose.material3.SnackbarHostState
import androidx.compose.material3.SnackbarResult
import androidx.compose.material3.Text
import androidx.compose.material3.VerticalDivider
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.getValue
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.navigation.NavDestination
import androidx.navigation.NavDestination.Companion.hierarchy
import androidx.navigation.compose.currentBackStackEntryAsState
import androidx.navigation.compose.rememberNavController
import cn.zhishu.knowledge.ZhishuApplication
import cn.zhishu.knowledge.ui.components.ZhishuIcons
import cn.zhishu.knowledge.ui.components.ZhishuSnackbarHost
import cn.zhishu.knowledge.ui.navigation.ZhishuDestination
import cn.zhishu.knowledge.ui.navigation.ZhishuNavHost
import cn.zhishu.knowledge.ui.navigation.navigateToTab
import cn.zhishu.knowledge.ui.theme.BentoDimens
import cn.zhishu.knowledge.ui.theme.BentoTheme
import cn.zhishu.knowledge.ui.theme.LocalZhishuWidthClass
import cn.zhishu.knowledge.ui.theme.ZhishuWidthClass
import cn.zhishu.knowledge.ui.theme.forTheme
import kotlinx.coroutines.launch

@Composable
fun ZhishuApp(
    modifier: Modifier = Modifier,
) {
    val context = LocalContext.current
    val container = remember(context) {
        (context.applicationContext as ZhishuApplication).container
    }
    val navController = rememberNavController()
    val backStackEntry by navController.currentBackStackEntryAsState()
    val currentDestination = backStackEntry?.destination
    val pendingCount by container.captures.observePendingCount()
        .collectAsStateWithLifecycle(initialValue = 0)

    val snackbarHostState = remember { SnackbarHostState() }
    val coroutineScope = rememberCoroutineScope()

    val showMessage: (String) -> Unit = remember(snackbarHostState, coroutineScope) {
        { message ->
            coroutineScope.launch {
                snackbarHostState.currentSnackbarData?.dismiss()
                snackbarHostState.showSnackbar(
                    message = message,
                    duration = SnackbarDuration.Short,
                )
            }
        }
    }

    val showUndo: (String, () -> Unit) -> Unit = remember(snackbarHostState, coroutineScope) {
        { message, onUndo ->
            coroutineScope.launch {
                snackbarHostState.currentSnackbarData?.dismiss()
                val result = snackbarHostState.showSnackbar(
                    message = message,
                    actionLabel = "撤销",
                    duration = SnackbarDuration.Short,
                )
                if (result == SnackbarResult.ActionPerformed) {
                    onUndo()
                }
            }
        }
    }

    val bento = BentoTheme.colors

    BoxWithConstraints(modifier = modifier.fillMaxSize()) {
        val widthClass = ZhishuWidthClass.fromWidthDp(maxWidth.value)

        CompositionLocalProvider(LocalZhishuWidthClass provides widthClass) {
            if (widthClass.usesRail) {
                // Tablet / wide window (>= 600dp, incl. Xiaomi Pad 6 Pro portrait & landscape):
                // persistent left NavigationRail + 1dp hairline + full-height workspace
                Row(modifier = Modifier.fillMaxSize()) {
                    ZhishuNavigationRail(
                        currentDestination = currentDestination,
                        pendingCount = pendingCount,
                        onSelect = { navController.navigateToTab(it) },
                    )
                    VerticalDivider(
                        modifier = Modifier.fillMaxHeight(),
                        thickness = BentoDimens.DividerWidth,
                        color = bento.hairline,
                    )
                    Scaffold(
                        modifier = Modifier
                            .weight(1f)
                            .fillMaxHeight(),
                        containerColor = MaterialTheme.colorScheme.background,
                        contentColor = MaterialTheme.colorScheme.onBackground,
                        contentWindowInsets = WindowInsets(0, 0, 0, 0),
                        snackbarHost = {
                            ZhishuSnackbarHost(
                                hostState = snackbarHostState,
                                modifier = Modifier.navigationBarsPadding(),
                            )
                        },
                    ) { innerPadding ->
                        ZhishuNavHost(
                            navController = navController,
                            container = container,
                            onShowMessage = showMessage,
                            onShowUndo = showUndo,
                            modifier = Modifier
                                .fillMaxSize()
                                .padding(innerPadding),
                        )
                    }
                }
            } else {
                // Compact phone window (< 600dp): crisp bottom NavigationBar
                Scaffold(
                    modifier = Modifier.fillMaxSize(),
                    containerColor = MaterialTheme.colorScheme.background,
                    contentColor = MaterialTheme.colorScheme.onBackground,
                    contentWindowInsets = WindowInsets(0, 0, 0, 0),
                    snackbarHost = { ZhishuSnackbarHost(hostState = snackbarHostState) },
                    bottomBar = {
                        ZhishuNavigationBar(
                            currentDestination = currentDestination,
                            pendingCount = pendingCount,
                            onSelect = { navController.navigateToTab(it) },
                        )
                    },
                ) { innerPadding ->
                    ZhishuNavHost(
                        navController = navController,
                        container = container,
                        onShowMessage = showMessage,
                        onShowUndo = showUndo,
                        modifier = Modifier
                            .fillMaxSize()
                            .padding(innerPadding),
                    )
                }
            }
        }
    }
}

@Composable
private fun ZhishuNavigationRail(
    currentDestination: NavDestination?,
    pendingCount: Int,
    onSelect: (ZhishuDestination) -> Unit,
) {
    val bento = BentoTheme.colors
    val railContainer = if (bento.isDark) bento.raised else MaterialTheme.colorScheme.surface

    NavigationRail(
        containerColor = railContainer,
        contentColor = MaterialTheme.colorScheme.onSurface,
        windowInsets = NavigationRailDefaults.windowInsets,
        header = {
            Box(
                modifier = Modifier
                    .padding(top = 12.dp, bottom = 12.dp)
                    .size(44.dp),
                contentAlignment = Alignment.Center,
            ) {
                Icon(
                    imageVector = ZhishuIcons.LogoMark,
                    contentDescription = "知枢",
                    modifier = Modifier.size(26.dp),
                    tint = MaterialTheme.colorScheme.primary,
                )
            }
        },
    ) {
        Spacer(modifier = Modifier.height(4.dp))
        ZhishuDestination.entries.forEach { destination ->
            val selected = currentDestination?.hierarchy?.any {
                it.route == destination.route
            } == true

            NavigationRailItem(
                selected = selected,
                onClick = { onSelect(destination) },
                icon = {
                    DestinationIcon(
                        destination = destination,
                        pendingCount = pendingCount,
                    )
                },
                label = {
                    Text(
                        text = destination.label,
                        style = MaterialTheme.typography.labelSmall.copy(
                            fontWeight = (if (selected) FontWeight.SemiBold else FontWeight.Medium)
                                .forTheme(bento.isDark),
                        ),
                        maxLines = 1,
                    )
                },
                colors = NavigationRailItemDefaults.colors(
                    selectedIconColor = MaterialTheme.colorScheme.primary,
                    selectedTextColor = MaterialTheme.colorScheme.primary,
                    indicatorColor = MaterialTheme.colorScheme.primaryContainer,
                    unselectedIconColor = bento.textMuted,
                    unselectedTextColor = bento.textMuted,
                ),
            )
            Spacer(modifier = Modifier.height(6.dp))
        }
    }
}

@Composable
private fun ZhishuNavigationBar(
    currentDestination: NavDestination?,
    pendingCount: Int,
    onSelect: (ZhishuDestination) -> Unit,
) {
    val bento = BentoTheme.colors
    Column {
        HorizontalDivider(thickness = BentoDimens.BorderWidth, color = bento.hairline)
        NavigationBar(
            containerColor = MaterialTheme.colorScheme.surface,
            contentColor = MaterialTheme.colorScheme.onSurface,
            tonalElevation = 0.dp,
        ) {
            ZhishuDestination.entries.forEach { destination ->
                val selected = currentDestination?.hierarchy?.any {
                    it.route == destination.route
                } == true

                NavigationBarItem(
                    selected = selected,
                    onClick = { onSelect(destination) },
                    icon = {
                        DestinationIcon(
                            destination = destination,
                            pendingCount = pendingCount,
                        )
                    },
                    label = {
                        Text(
                            text = destination.label,
                            style = MaterialTheme.typography.labelSmall.copy(
                                fontWeight = (if (selected) FontWeight.SemiBold else FontWeight.Medium)
                                    .forTheme(bento.isDark),
                            ),
                            maxLines = 1,
                        )
                    },
                    colors = NavigationBarItemDefaults.colors(
                        selectedIconColor = MaterialTheme.colorScheme.primary,
                        selectedTextColor = MaterialTheme.colorScheme.primary,
                        indicatorColor = MaterialTheme.colorScheme.primaryContainer,
                        unselectedIconColor = bento.textMuted,
                        unselectedTextColor = bento.textMuted,
                    ),
                )
            }
        }
    }
}

@Composable
private fun DestinationIcon(
    destination: ZhishuDestination,
    pendingCount: Int,
) {
    if (destination == ZhishuDestination.CAPTURE && pendingCount > 0) {
        BadgedBox(
            badge = {
                Badge(
                    containerColor = MaterialTheme.colorScheme.primary,
                    contentColor = MaterialTheme.colorScheme.onPrimary,
                ) {
                    Text(
                        text = if (pendingCount > 99) "99+" else pendingCount.toString(),
                        style = MaterialTheme.typography.labelSmall,
                    )
                }
            },
        ) {
            Icon(
                imageVector = destination.icon,
                contentDescription = destination.label,
                modifier = Modifier.size(22.dp),
            )
        }
    } else {
        Icon(
            imageVector = destination.icon,
            contentDescription = destination.label,
            modifier = Modifier.size(22.dp),
        )
    }
}
