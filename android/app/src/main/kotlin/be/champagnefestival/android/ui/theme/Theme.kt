package be.champagnefestival.android.ui.theme

import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable

private val LightColors =
    lightColorScheme(
        primary = DeepGold,
        onPrimary = ColorWhite,
        primaryContainer = PaleGold,
        onPrimaryContainer = MidnightNavy,
        secondary = WarmBrown,
        onSecondary = ColorWhite,
        secondaryContainer = PaleSand,
        onSecondaryContainer = MidnightNavy,
        tertiary = WarmBrown,
        onTertiary = ColorWhite,
        tertiaryContainer = PaleAmber,
        onTertiaryContainer = MidnightNavy,
        background = WarmCream,
        onBackground = MidnightNavy,
        surface = ColorWhite,
        onSurface = DeepCharcoal,
        onSurfaceVariant = WarmGray,
        surfaceContainer = SoftSand,
        surfaceContainerHigh = SoftSand,
        surfaceContainerHighest = PaleSand,
        error = ErrorRed
    )

private val DarkColors =
    darkColorScheme(
        primary = SparklingAmber,
        onPrimary = MidnightNavy,
        primaryContainer = DarkGold,
        onPrimaryContainer = WarmCream,
        secondary = ChampagneGold,
        onSecondary = MidnightNavy,
        secondaryContainer = NightSlate,
        onSecondaryContainer = WarmCream,
        tertiary = SparklingAmber,
        onTertiary = MidnightNavy,
        tertiaryContainer = DarkAmber,
        onTertiaryContainer = WarmCream,
        background = MidnightNavy,
        onBackground = WarmCream,
        surface = DeepCharcoal,
        onSurface = WarmCream,
        onSurfaceVariant = SlateMist,
        surfaceContainer = DeepCharcoal,
        surfaceContainerHigh = NightSlate,
        surfaceContainerHighest = NightSlate,
        error = LightRed
    )

@Composable
fun ChampagneFestivalTheme(darkTheme: Boolean = isSystemInDarkTheme(), content: @Composable () -> Unit) {
    MaterialTheme(
        colorScheme = if (darkTheme) DarkColors else LightColors,
        typography = AppTypography,
        content = content
    )
}
