package cn.zhishu.knowledge.ui.navigation

import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.Add
import androidx.compose.material.icons.rounded.DateRange
import androidx.compose.material.icons.rounded.Settings
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.lifecycle.viewmodel.compose.viewModel
import androidx.navigation.NavGraph.Companion.findStartDestination
import androidx.navigation.NavHostController
import androidx.navigation.compose.NavHost
import androidx.navigation.compose.composable
import cn.zhishu.knowledge.AppContainer
import cn.zhishu.knowledge.ui.capture.CaptureScreen
import cn.zhishu.knowledge.ui.capture.CaptureViewModel
import cn.zhishu.knowledge.ui.components.ZhishuIcons
import cn.zhishu.knowledge.ui.feed.FeedScreen
import cn.zhishu.knowledge.ui.feed.FeedViewModel
import cn.zhishu.knowledge.ui.schedule.ScheduleScreen
import cn.zhishu.knowledge.ui.schedule.ScheduleViewModel
import cn.zhishu.knowledge.ui.settings.SettingsScreen
import cn.zhishu.knowledge.ui.settings.SettingsViewModel

enum class ZhishuDestination(
    val route: String,
    val label: String,
) {
    FEED("feed", "今日 Bento"),
    CAPTURE("capture", "快录投递"),
    SCHEDULE("schedule", "群日程"),
    SETTINGS("settings", "连接设置"),
    ;

    val icon: ImageVector
        get() = when (this) {
            FEED -> ZhishuIcons.BentoGrid
            CAPTURE -> Icons.Rounded.Add
            SCHEDULE -> Icons.Rounded.DateRange
            SETTINGS -> Icons.Rounded.Settings
        }
}

fun NavHostController.navigateToTab(destination: ZhishuDestination) {
    navigate(destination.route) {
        popUpTo(graph.findStartDestination().id) {
            saveState = true
        }
        launchSingleTop = true
        restoreState = true
    }
}

@Composable
fun ZhishuNavHost(
    navController: NavHostController,
    container: AppContainer,
    onShowMessage: (String) -> Unit,
    modifier: Modifier = Modifier,
) {
    val feedViewModel: FeedViewModel = viewModel(factory = FeedViewModel.factory(container))
    val captureViewModel: CaptureViewModel = viewModel(factory = CaptureViewModel.factory(container))
    val scheduleViewModel: ScheduleViewModel = viewModel(factory = ScheduleViewModel.factory(container))
    val settingsViewModel: SettingsViewModel = viewModel(factory = SettingsViewModel.factory(container))

    NavHost(
        navController = navController,
        startDestination = ZhishuDestination.FEED.route,
        modifier = modifier,
    ) {
        composable(ZhishuDestination.FEED.route) {
            FeedScreen(
                viewModel = feedViewModel,
                imageLoader = container.imageLoader,
                onNavigateToCapture = { navController.navigateToTab(ZhishuDestination.CAPTURE) },
                onNavigateToSchedule = { navController.navigateToTab(ZhishuDestination.SCHEDULE) },
                onNavigateToSettings = { navController.navigateToTab(ZhishuDestination.SETTINGS) },
                onShowMessage = onShowMessage,
            )
        }

        composable(ZhishuDestination.CAPTURE.route) {
            CaptureScreen(
                viewModel = captureViewModel,
                imageLoader = container.imageLoader,
                onNavigateToSettings = { navController.navigateToTab(ZhishuDestination.SETTINGS) },
                onShowMessage = onShowMessage,
            )
        }

        composable(ZhishuDestination.SCHEDULE.route) {
            ScheduleScreen(
                viewModel = scheduleViewModel,
                onNavigateToSettings = { navController.navigateToTab(ZhishuDestination.SETTINGS) },
                onShowMessage = onShowMessage,
            )
        }

        composable(ZhishuDestination.SETTINGS.route) {
            SettingsScreen(
                viewModel = settingsViewModel,
                onShowMessage = onShowMessage,
            )
        }
    }
}
