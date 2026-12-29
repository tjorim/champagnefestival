package be.champagnefestival.android.ui.components

import androidx.compose.material3.MaterialTheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color
import be.champagnefestival.android.ui.theme.statusColors

enum class StatusTone { NEUTRAL, SUCCESS, WARNING, ERROR }

/** The container color of a tone and the color of the text on it. */
@Composable
fun StatusTone.colors(): Pair<Color, Color> = with(MaterialTheme) {
    when (this@colors) {
        StatusTone.NEUTRAL -> colorScheme.surfaceContainerHigh to colorScheme.onSurfaceVariant
        StatusTone.SUCCESS -> statusColors.successContainer to statusColors.onSuccessContainer
        StatusTone.WARNING -> statusColors.warningContainer to statusColors.onWarningContainer
        StatusTone.ERROR -> colorScheme.errorContainer to colorScheme.onErrorContainer
    }
}
