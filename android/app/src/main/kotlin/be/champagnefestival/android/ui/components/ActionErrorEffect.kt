package be.champagnefestival.android.ui.components

import androidx.compose.material3.SnackbarHostState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.ui.res.stringResource
import be.champagnefestival.android.data.repository.ApiErrorReason

/** Shows why an action failed, once, while the content stays on screen. */
@Composable
fun ActionErrorEffect(error: ApiErrorReason?, snackbarHostState: SnackbarHostState, onShown: () -> Unit) {
    val message = error?.let { stringResource(it.toStringRes()) } ?: return
    LaunchedEffect(message) {
        snackbarHostState.showSnackbar(message)
        onShown()
    }
}
