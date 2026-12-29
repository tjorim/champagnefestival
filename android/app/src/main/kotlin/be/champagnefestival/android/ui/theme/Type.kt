package be.champagnefestival.android.ui.theme

import androidx.compose.material3.Typography
import androidx.compose.ui.text.font.Font
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import be.champagnefestival.android.R

/** Fraunces, the display face of the festival's website, for titles and names. Everything else is the system font. */
private val Fraunces = FontFamily(Font(R.font.fraunces_semibold, FontWeight.SemiBold))

val AppTypography =
    Typography().run {
        copy(
            displaySmall = displaySmall.copy(fontFamily = Fraunces, fontWeight = FontWeight.SemiBold),
            headlineLarge = headlineLarge.copy(fontFamily = Fraunces, fontWeight = FontWeight.SemiBold),
            headlineMedium = headlineMedium.copy(fontFamily = Fraunces, fontWeight = FontWeight.SemiBold),
            headlineSmall = headlineSmall.copy(fontFamily = Fraunces, fontWeight = FontWeight.SemiBold),
            titleLarge = titleLarge.copy(fontFamily = Fraunces, fontWeight = FontWeight.SemiBold)
        )
    }
