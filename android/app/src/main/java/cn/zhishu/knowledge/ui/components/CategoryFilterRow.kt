package cn.zhishu.knowledge.ui.components

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.Check
import androidx.compose.material3.FilterChip
import androidx.compose.material3.FilterChipDefaults
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import cn.zhishu.knowledge.core.model.CategoryCatalog
import cn.zhishu.knowledge.ui.theme.BentoDimens
import cn.zhishu.knowledge.ui.theme.BentoTheme

/**
 * Horizontal category filter strip covering the 6 core knowledge categories plus an explicit
 * entertainment isolation toggle chip. Unknown/custom categories remain accessible under "全部".
 */
@Composable
fun CategoryFilterRow(
    selectedCategory: String?,
    hideEntertainment: Boolean,
    onSelectCategory: (String?) -> Unit,
    onToggleHideEntertainment: () -> Unit,
    modifier: Modifier = Modifier,
) {
    val bento = BentoTheme.colors
    val mainCategories = CategoryCatalog.coreCategories.filter {
        it != CategoryCatalog.ENTERTAINMENT_CATEGORY
    }

    LazyRow(
        modifier = modifier,
        contentPadding = PaddingValues(horizontal = BentoDimens.ScreenHorizontal),
        horizontalArrangement = Arrangement.spacedBy(8.dp),
    ) {
        item(key = "all") {
            val selected = selectedCategory == null
            FilterChip(
                selected = selected,
                onClick = { onSelectCategory(null) },
                label = {
                    Text(
                        text = "全部",
                        style = MaterialTheme.typography.labelMedium,
                    )
                },
                leadingIcon = if (selected) {
                    {
                        Icon(
                            imageVector = Icons.Rounded.Check,
                            contentDescription = null,
                            modifier = Modifier.size(16.dp),
                        )
                    }
                } else {
                    null
                },
                shape = RoundedCornerShape(12.dp),
                colors = FilterChipDefaults.filterChipColors(
                    containerColor = MaterialTheme.colorScheme.surface,
                    labelColor = MaterialTheme.colorScheme.onSurfaceVariant,
                    selectedContainerColor = MaterialTheme.colorScheme.primaryContainer,
                    selectedLabelColor = MaterialTheme.colorScheme.onPrimaryContainer,
                    selectedLeadingIconColor = MaterialTheme.colorScheme.onPrimaryContainer,
                ),
                border = FilterChipDefaults.filterChipBorder(
                    enabled = true,
                    selected = selected,
                    borderColor = bento.hairline,
                    selectedBorderColor = MaterialTheme.colorScheme.primary.copy(alpha = 0.4f),
                ),
            )
        }

        items(mainCategories, key = { it }) { category ->
            val selected = selectedCategory == category
            FilterChip(
                selected = selected,
                onClick = { onSelectCategory(if (selected) null else category) },
                label = {
                    Text(
                        text = category,
                        style = MaterialTheme.typography.labelMedium,
                    )
                },
                leadingIcon = if (selected) {
                    {
                        Icon(
                            imageVector = Icons.Rounded.Check,
                            contentDescription = null,
                            modifier = Modifier.size(16.dp),
                        )
                    }
                } else {
                    null
                },
                shape = RoundedCornerShape(12.dp),
                colors = FilterChipDefaults.filterChipColors(
                    containerColor = MaterialTheme.colorScheme.surface,
                    labelColor = MaterialTheme.colorScheme.onSurfaceVariant,
                    selectedContainerColor = MaterialTheme.colorScheme.primaryContainer,
                    selectedLabelColor = MaterialTheme.colorScheme.onPrimaryContainer,
                    selectedLeadingIconColor = MaterialTheme.colorScheme.onPrimaryContainer,
                ),
                border = FilterChipDefaults.filterChipBorder(
                    enabled = true,
                    selected = selected,
                    borderColor = bento.hairline,
                    selectedBorderColor = MaterialTheme.colorScheme.primary.copy(alpha = 0.4f),
                ),
            )
        }

        item(key = "entertainment_toggle") {
            val showingEntertainment = !hideEntertainment
            FilterChip(
                selected = showingEntertainment,
                onClick = onToggleHideEntertainment,
                label = {
                    Text(
                        text = if (hideEntertainment) "已隔离娱乐" else "已含娱乐预览",
                        style = MaterialTheme.typography.labelMedium,
                    )
                },
                leadingIcon = {
                    Icon(
                        imageVector = ZhishuIcons.FilterShield,
                        contentDescription = null,
                        modifier = Modifier.size(15.dp),
                    )
                },
                shape = RoundedCornerShape(12.dp),
                colors = FilterChipDefaults.filterChipColors(
                    containerColor = MaterialTheme.colorScheme.surface,
                    labelColor = bento.textMuted,
                    iconColor = bento.textMuted,
                    selectedContainerColor = bento.aiVioletContainer,
                    selectedLabelColor = bento.onAiVioletContainer,
                    selectedLeadingIconColor = bento.onAiVioletContainer,
                ),
                border = FilterChipDefaults.filterChipBorder(
                    enabled = true,
                    selected = showingEntertainment,
                    borderColor = bento.hairline,
                    selectedBorderColor = bento.aiViolet.copy(alpha = 0.45f),
                ),
            )
        }
    }
}
