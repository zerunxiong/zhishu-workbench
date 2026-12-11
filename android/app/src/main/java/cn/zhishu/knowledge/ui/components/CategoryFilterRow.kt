package cn.zhishu.knowledge.ui.components

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.FilterChip
import androidx.compose.material3.FilterChipDefaults
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.SelectableChipColors
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import cn.zhishu.knowledge.core.model.CategoryCatalog
import cn.zhishu.knowledge.ui.theme.BentoDimens
import cn.zhishu.knowledge.ui.theme.BentoTheme

/**
 * Horizontal category filter strip covering the core knowledge categories plus an explicit
 * entertainment isolation toggle chip. Unknown/custom categories remain accessible under "全部".
 * Chips are quiet: neutral surface + 0.5dp hairline; only the selected one picks up the cobalt tint.
 */
@Composable
fun CategoryFilterRow(
    selectedCategory: String?,
    hideEntertainment: Boolean,
    onSelectCategory: (String?) -> Unit,
    onToggleHideEntertainment: () -> Unit,
    modifier: Modifier = Modifier,
    horizontalPadding: Dp = BentoDimens.ScreenHorizontal,
) {
    val mainCategories = CategoryCatalog.coreCategories.filter {
        it != CategoryCatalog.ENTERTAINMENT_CATEGORY
    }

    LazyRow(
        modifier = modifier,
        contentPadding = PaddingValues(horizontal = horizontalPadding),
        horizontalArrangement = Arrangement.spacedBy(8.dp),
    ) {
        item(key = "all") {
            QuietFilterChip(
                label = "全部",
                selected = selectedCategory == null,
                onClick = { onSelectCategory(null) },
            )
        }

        items(mainCategories, key = { it }) { category ->
            val selected = selectedCategory == category
            QuietFilterChip(
                label = category,
                selected = selected,
                onClick = { onSelectCategory(if (selected) null else category) },
            )
        }

        item(key = "entertainment_toggle") {
            QuietFilterChip(
                label = if (hideEntertainment) "已隔离娱乐" else "已含娱乐预览",
                selected = !hideEntertainment,
                onClick = onToggleHideEntertainment,
                glyphOverride = true,
            )
        }
    }
}

@Composable
fun QuietFilterChip(
    label: String,
    selected: Boolean,
    onClick: () -> Unit,
    modifier: Modifier = Modifier,
    glyphOverride: Boolean = false,
) {
    val bento = BentoTheme.colors
    val colors: SelectableChipColors = FilterChipDefaults.filterChipColors(
        containerColor = MaterialTheme.colorScheme.surface,
        labelColor = MaterialTheme.colorScheme.onSurfaceVariant,
        iconColor = bento.textMuted,
        selectedContainerColor = MaterialTheme.colorScheme.primaryContainer,
        selectedLabelColor = MaterialTheme.colorScheme.onPrimaryContainer,
        selectedLeadingIconColor = MaterialTheme.colorScheme.onPrimaryContainer,
    )
    val leading: (@Composable () -> Unit)? = if (glyphOverride) {
        { Icon(imageVector = ZhishuIcons.FilterShield, contentDescription = null, modifier = Modifier.size(15.dp)) }
    } else if (selected) {
        { Icon(imageVector = ZhishuIcons.Check, contentDescription = null, modifier = Modifier.size(15.dp)) }
    } else {
        null
    }
    FilterChip(
        selected = selected,
        onClick = onClick,
        modifier = modifier,
        label = {
            Text(
                text = label,
                style = MaterialTheme.typography.labelMedium,
            )
        },
        leadingIcon = leading,
        shape = RoundedCornerShape(12.dp),
        colors = colors,
        border = FilterChipDefaults.filterChipBorder(
            enabled = true,
            selected = selected,
            borderColor = bento.hairline,
            selectedBorderColor = MaterialTheme.colorScheme.primary.copy(alpha = 0.35f),
            borderWidth = 0.5.dp,
            selectedBorderWidth = 0.5.dp,
        ),
    )
}
