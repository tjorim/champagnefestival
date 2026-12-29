package be.champagnefestival.android.ui

import androidx.compose.runtime.Composable
import androidx.compose.ui.res.stringResource
import be.champagnefestival.android.R

/** The language the interface is shown in, for content the server sends in several languages. */
@Composable
fun appLanguage(): String = stringResource(R.string.content_language)
