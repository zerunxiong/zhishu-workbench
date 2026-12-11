package cn.zhishu.knowledge.ui.components

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.PathEffect
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import cn.zhishu.knowledge.ui.theme.BentoTheme

enum class EmptyIllustrationKind {
    BENTO_EMPTY,
    RELAY_UNCONFIGURED,
    NETWORK_ERROR,
    SCHEDULE_EMPTY,
    CAPTURE_EMPTY,
}

/**
 * Editorial empty/error state card with custom geometric Compose Canvas artwork
 * and clear, honest next-step guidance.
 */
@Composable
fun BentoEmptyState(
    kind: EmptyIllustrationKind,
    title: String,
    description: String,
    modifier: Modifier = Modifier,
    primaryActionLabel: String? = null,
    onPrimaryAction: (() -> Unit)? = null,
    secondaryActionLabel: String? = null,
    onSecondaryAction: (() -> Unit)? = null,
) {
    BentoCard(
        modifier = modifier.fillMaxWidth(),
        contentPadding = PaddingValues(horizontal = 24.dp, vertical = 32.dp),
    ) {
        Column(
            modifier = Modifier.fillMaxWidth(),
            horizontalAlignment = Alignment.CenterHorizontally,
            verticalArrangement = Arrangement.Center,
        ) {
            GeometricIllustration(kind = kind, modifier = Modifier.size(92.dp))
            Spacer(modifier = Modifier.height(16.dp))
            Text(
                text = title,
                style = MaterialTheme.typography.titleMedium,
                color = MaterialTheme.colorScheme.onSurface,
                textAlign = TextAlign.Center,
            )
            Spacer(modifier = Modifier.height(6.dp))
            Text(
                text = description,
                style = MaterialTheme.typography.bodyMedium,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
                textAlign = TextAlign.Center,
            )

            if (primaryActionLabel != null && onPrimaryAction != null) {
                Spacer(modifier = Modifier.height(18.dp))
                Button(
                    onClick = onPrimaryAction,
                    shape = RoundedCornerShape(12.dp),
                    colors = ButtonDefaults.buttonColors(
                        containerColor = MaterialTheme.colorScheme.primary,
                        contentColor = MaterialTheme.colorScheme.onPrimary,
                    ),
                ) {
                    Text(
                        text = primaryActionLabel,
                        style = MaterialTheme.typography.labelLarge,
                    )
                }
            }

            if (secondaryActionLabel != null && onSecondaryAction != null) {
                Spacer(modifier = Modifier.height(8.dp))
                OutlinedButton(
                    onClick = onSecondaryAction,
                    shape = RoundedCornerShape(12.dp),
                ) {
                    Text(
                        text = secondaryActionLabel,
                        style = MaterialTheme.typography.labelLarge,
                    )
                }
            }
        }
    }
}

@Composable
private fun GeometricIllustration(
    kind: EmptyIllustrationKind,
    modifier: Modifier = Modifier,
) {
    val primary = MaterialTheme.colorScheme.primary
    val primarySoft = MaterialTheme.colorScheme.primaryContainer
    val violet = MaterialTheme.colorScheme.onSurfaceVariant
    val violetSoft = BentoTheme.colors.insetSurface
    val mint = BentoTheme.colors.success
    val amber = BentoTheme.colors.warning
    val error = MaterialTheme.colorScheme.error
    val hairline = BentoTheme.colors.hairlineStrong
    val surface = MaterialTheme.colorScheme.surface

    Canvas(modifier = modifier) {
        val w = size.width
        val h = size.height
        val stroke = Stroke(width = 2.dp.toPx(), cap = StrokeCap.Round)
        val dashed = Stroke(
            width = 1.8.dp.toPx(),
            cap = StrokeCap.Round,
            pathEffect = PathEffect.dashPathEffect(floatArrayOf(10f, 8f), 0f),
        )

        when (kind) {
            EmptyIllustrationKind.BENTO_EMPTY -> {
                drawRoundRect(
                    color = primarySoft,
                    topLeft = Offset(w * 0.08f, h * 0.14f),
                    size = Size(w * 0.44f, h * 0.42f),
                    cornerRadius = CornerRadius(12.dp.toPx()),
                )
                drawRoundRect(
                    color = primary,
                    topLeft = Offset(w * 0.08f, h * 0.14f),
                    size = Size(w * 0.44f, h * 0.42f),
                    cornerRadius = CornerRadius(12.dp.toPx()),
                    style = stroke,
                )
                drawRoundRect(
                    color = violetSoft,
                    topLeft = Offset(w * 0.58f, h * 0.14f),
                    size = Size(w * 0.34f, h * 0.72f),
                    cornerRadius = CornerRadius(12.dp.toPx()),
                )
                drawRoundRect(
                    color = violet,
                    topLeft = Offset(w * 0.58f, h * 0.14f),
                    size = Size(w * 0.34f, h * 0.72f),
                    cornerRadius = CornerRadius(12.dp.toPx()),
                    style = stroke,
                )
                drawRoundRect(
                    color = hairline,
                    topLeft = Offset(w * 0.08f, h * 0.62f),
                    size = Size(w * 0.44f, h * 0.24f),
                    cornerRadius = CornerRadius(10.dp.toPx()),
                    style = dashed,
                )
            }

            EmptyIllustrationKind.RELAY_UNCONFIGURED -> {
                // Left node (phone) and right node (cloud relay) connected by dashed link
                drawRoundRect(
                    color = primarySoft,
                    topLeft = Offset(w * 0.08f, h * 0.24f),
                    size = Size(w * 0.28f, h * 0.52f),
                    cornerRadius = CornerRadius(9.dp.toPx()),
                )
                drawRoundRect(
                    color = primary,
                    topLeft = Offset(w * 0.08f, h * 0.24f),
                    size = Size(w * 0.28f, h * 0.52f),
                    cornerRadius = CornerRadius(9.dp.toPx()),
                    style = stroke,
                )
                drawCircle(
                    color = violetSoft,
                    radius = w * 0.18f,
                    center = Offset(w * 0.75f, h * 0.5f),
                )
                drawCircle(
                    color = violet,
                    radius = w * 0.18f,
                    center = Offset(w * 0.75f, h * 0.5f),
                    style = stroke,
                )
                drawLine(
                    color = hairline,
                    start = Offset(w * 0.38f, h * 0.5f),
                    end = Offset(w * 0.56f, h * 0.5f),
                    strokeWidth = 2.dp.toPx(),
                    pathEffect = PathEffect.dashPathEffect(floatArrayOf(8f, 6f), 0f),
                )
                drawCircle(
                    color = amber,
                    radius = 4.dp.toPx(),
                    center = Offset(w * 0.47f, h * 0.5f),
                )
            }

            EmptyIllustrationKind.NETWORK_ERROR -> {
                drawCircle(
                    color = error.copy(alpha = 0.12f),
                    radius = w * 0.36f,
                    center = Offset(w * 0.5f, h * 0.5f),
                )
                drawCircle(
                    color = error,
                    radius = w * 0.36f,
                    center = Offset(w * 0.5f, h * 0.5f),
                    style = dashed,
                )
                drawLine(
                    color = error,
                    start = Offset(w * 0.5f, h * 0.32f),
                    end = Offset(w * 0.5f, h * 0.54f),
                    strokeWidth = 3.dp.toPx(),
                    cap = StrokeCap.Round,
                )
                drawCircle(
                    color = error,
                    radius = 2.5.dp.toPx(),
                    center = Offset(w * 0.5f, h * 0.65f),
                )
            }

            EmptyIllustrationKind.SCHEDULE_EMPTY -> {
                drawRoundRect(
                    color = surface,
                    topLeft = Offset(w * 0.14f, h * 0.2f),
                    size = Size(w * 0.72f, h * 0.66f),
                    cornerRadius = CornerRadius(12.dp.toPx()),
                )
                drawRoundRect(
                    color = primarySoft,
                    topLeft = Offset(w * 0.14f, h * 0.2f),
                    size = Size(w * 0.72f, h * 0.2f),
                    cornerRadius = CornerRadius(12.dp.toPx()),
                )
                drawRoundRect(
                    color = primary,
                    topLeft = Offset(w * 0.14f, h * 0.2f),
                    size = Size(w * 0.72f, h * 0.66f),
                    cornerRadius = CornerRadius(12.dp.toPx()),
                    style = stroke,
                )
                drawLine(
                    color = primary,
                    start = Offset(w * 0.34f, h * 0.12f),
                    end = Offset(w * 0.34f, h * 0.26f),
                    strokeWidth = 2.5.dp.toPx(),
                    cap = StrokeCap.Round,
                )
                drawLine(
                    color = primary,
                    start = Offset(w * 0.66f, h * 0.12f),
                    end = Offset(w * 0.66f, h * 0.26f),
                    strokeWidth = 2.5.dp.toPx(),
                    cap = StrokeCap.Round,
                )
                drawCircle(
                    color = mint,
                    radius = 5.dp.toPx(),
                    center = Offset(w * 0.35f, h * 0.58f),
                )
                drawLine(
                    color = hairline,
                    start = Offset(w * 0.46f, h * 0.58f),
                    end = Offset(w * 0.72f, h * 0.58f),
                    strokeWidth = 2.5.dp.toPx(),
                    cap = StrokeCap.Round,
                )
                drawLine(
                    color = hairline,
                    start = Offset(w * 0.32f, h * 0.72f),
                    end = Offset(w * 0.62f, h * 0.72f),
                    strokeWidth = 2.5.dp.toPx(),
                    cap = StrokeCap.Round,
                )
            }

            EmptyIllustrationKind.CAPTURE_EMPTY -> {
                drawRoundRect(
                    color = primarySoft,
                    topLeft = Offset(w * 0.16f, h * 0.24f),
                    size = Size(w * 0.68f, h * 0.58f),
                    cornerRadius = CornerRadius(14.dp.toPx()),
                )
                drawRoundRect(
                    color = primary,
                    topLeft = Offset(w * 0.16f, h * 0.24f),
                    size = Size(w * 0.68f, h * 0.58f),
                    cornerRadius = CornerRadius(14.dp.toPx()),
                    style = stroke,
                )
                drawLine(
                    color = violet,
                    start = Offset(w * 0.5f, h * 0.12f),
                    end = Offset(w * 0.5f, h * 0.54f),
                    strokeWidth = 2.5.dp.toPx(),
                    cap = StrokeCap.Round,
                )
                drawLine(
                    color = violet,
                    start = Offset(w * 0.38f, h * 0.42f),
                    end = Offset(w * 0.5f, h * 0.54f),
                    strokeWidth = 2.5.dp.toPx(),
                    cap = StrokeCap.Round,
                )
                drawLine(
                    color = violet,
                    start = Offset(w * 0.62f, h * 0.42f),
                    end = Offset(w * 0.5f, h * 0.54f),
                    strokeWidth = 2.5.dp.toPx(),
                    cap = StrokeCap.Round,
                )
                drawCircle(
                    color = Color.Transparent,
                    radius = 1f,
                    center = Offset.Zero,
                )
            }
        }
    }
}
