package be.champagnefestival.android.ui.theme

import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Shapes
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.Immutable
import androidx.compose.runtime.staticCompositionLocalOf
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.unit.dp

private val LightColors =
    lightColorScheme(
        primary = DeepGold,
        onPrimary = ColorWhite,
        primaryContainer = PaleGold,
        onPrimaryContainer = Color(0xFF2B2000),
        secondary = WarmBrown,
        onSecondary = ColorWhite,
        secondaryContainer = Sand300,
        onSecondaryContainer = Ink,
        tertiary = WarmBrown,
        onTertiary = ColorWhite,
        tertiaryContainer = Color(0xFFFFDDB3),
        onTertiaryContainer = Color(0xFF3A2300),
        background = WarmCream,
        onBackground = Ink,
        surface = WarmCream,
        onSurface = Ink,
        surfaceVariant = Sand200,
        onSurfaceVariant = WarmGray,
        surfaceContainerLowest = ColorWhite,
        surfaceContainerLow = ColorWhite,
        surfaceContainer = Sand100,
        surfaceContainerHigh = Sand200,
        surfaceContainerHighest = Sand300,
        outline = SandOutline,
        outlineVariant = SandOutlineVariant,
        error = ErrorRed
    )

private val DarkColors =
    darkColorScheme(
        primary = SparklingAmber,
        onPrimary = MidnightNavy,
        primaryContainer = DarkGold,
        onPrimaryContainer = PaleGold,
        secondary = ChampagneGold,
        onSecondary = MidnightNavy,
        secondaryContainer = Night300,
        onSecondaryContainer = WarmCream,
        tertiary = SparklingAmber,
        onTertiary = MidnightNavy,
        tertiaryContainer = Color(0xFF6B3F00),
        onTertiaryContainer = Color(0xFFFFDDB3),
        background = MidnightNavy,
        onBackground = WarmCream,
        surface = MidnightNavy,
        onSurface = WarmCream,
        surfaceVariant = Night200,
        onSurfaceVariant = SlateMist,
        surfaceContainerLowest = Night100,
        surfaceContainerLow = Night100,
        surfaceContainer = Night100,
        surfaceContainerHigh = Night200,
        surfaceContainerHighest = Night300,
        outline = NightOutline,
        outlineVariant = NightOutlineVariant,
        error = LightRed
    )

/** Colors for what Material has no role for: done and needs attention. Error comes from Material. */
@Immutable
data class StatusColors(
    val success: Color,
    val successContainer: Color,
    val onSuccessContainer: Color,
    val warning: Color,
    val warningContainer: Color,
    val onWarningContainer: Color
)

private val LightStatusColors =
    StatusColors(
        success = Color(0xFF1F6B3A),
        successContainer = Color(0xFFD3F0DB),
        onSuccessContainer = Color(0xFF0B3D1E),
        warning = Color(0xFF8A4B00),
        warningContainer = Color(0xFFFFE2BF),
        onWarningContainer = Color(0xFF4A2800)
    )

private val DarkStatusColors =
    StatusColors(
        success = Color(0xFF7FD69A),
        successContainer = Color(0xFF17402A),
        onSuccessContainer = Color(0xFFC9F2D5),
        warning = Color(0xFFFFB866),
        warningContainer = Color(0xFF523007),
        onWarningContainer = Color(0xFFFFDDB3)
    )

private val LocalStatusColors = staticCompositionLocalOf { LightStatusColors }

val MaterialTheme.statusColors: StatusColors
    @Composable get() = LocalStatusColors.current

private val AppShapes =
    Shapes(
        small = RoundedCornerShape(12.dp),
        medium = RoundedCornerShape(20.dp),
        large = RoundedCornerShape(28.dp)
    )

@Composable
fun ChampagneFestivalTheme(darkTheme: Boolean = isSystemInDarkTheme(), content: @Composable () -> Unit) {
    CompositionLocalProvider(LocalStatusColors provides if (darkTheme) DarkStatusColors else LightStatusColors) {
        MaterialTheme(
            colorScheme = if (darkTheme) DarkColors else LightColors,
            shapes = AppShapes,
            typography = AppTypography,
            content = content
        )
    }
}
