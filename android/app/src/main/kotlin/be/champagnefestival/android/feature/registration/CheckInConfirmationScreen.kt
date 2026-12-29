package be.champagnefestival.android.feature.registration

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.filled.CheckCircle
import androidx.compose.material.icons.filled.CloudOff
import androidx.compose.material.icons.filled.Warning
import androidx.compose.material3.Button
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TopAppBar
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.unit.dp
import be.champagnefestival.android.R
import be.champagnefestival.android.data.model.pendingQuantity
import be.champagnefestival.android.data.repository.ApiErrorReason
import be.champagnefestival.android.feature.scan.CheckInQrPayload
import be.champagnefestival.android.ui.components.ErrorContent
import be.champagnefestival.android.ui.components.LoadingContent
import be.champagnefestival.android.ui.components.toStringRes
import be.champagnefestival.android.ui.formatTimestamp
import kotlinx.coroutines.delay

private const val AUTO_RETURN_DELAY_MILLIS = 1500L

/**
 * Shows the outcome of a check-in. When there is nothing left to do for the guest it returns to the
 * scanner by itself, so the common busy-line case doesn't need an extra tap between guests. It stays
 * open when staff have to act: an earlier check-in, items to hand over, or notes to read.
 */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun CheckInConfirmationScreen(
    guest: CheckInQrPayload,
    viewModel: CheckInViewModel,
    onBack: () -> Unit,
    onDone: () -> Unit,
    onOpenGuest: () -> Unit
) {
    val uiState by viewModel.uiState.collectAsState()

    val submit = { viewModel.submitCheckIn(id = guest.registrationId, token = guest.token) }

    LaunchedEffect(guest) { submit() }

    LaunchedEffect(uiState) {
        if (uiState.returnsToScanner()) {
            delay(AUTO_RETURN_DELAY_MILLIS)
            onDone()
        }
    }

    Scaffold(
        topBar = {
            TopAppBar(
                title = { Text(stringResource(R.string.checkin_result_title)) },
                navigationIcon = {
                    IconButton(onClick = onBack) {
                        Icon(
                            Icons.AutoMirrored.Filled.ArrowBack,
                            contentDescription = stringResource(R.string.back_content_description)
                        )
                    }
                }
            )
        }
    ) { padding ->
        when (val state = uiState) {
            CheckInUiState.Loading -> LoadingContent(modifier = Modifier.padding(padding))
            is CheckInUiState.Error ->
                ErrorContent(
                    message = stringResource(state.reason.toStringRes()),
                    onRetry = submit,
                    modifier = Modifier.padding(padding)
                )
            CheckInUiState.Unauthorized ->
                ErrorContent(
                    message = stringResource(ApiErrorReason.UNAUTHORIZED.toStringRes()),
                    onRetry = submit,
                    modifier = Modifier.padding(padding)
                )
            is CheckInUiState.RegistrationLoaded -> LoadingContent(modifier = Modifier.padding(padding))
            CheckInUiState.Queued -> QueuedContent(onDone = onDone, modifier = Modifier.padding(padding))
            is CheckInUiState.CheckInSuccess ->
                CheckInSuccessContent(
                    state = state,
                    onDone = onDone,
                    onOpenGuest = onOpenGuest,
                    modifier = Modifier.padding(padding)
                )
        }
    }
}

@Composable
private fun QueuedContent(onDone: () -> Unit, modifier: Modifier = Modifier) {
    Column(
        modifier =
        Modifier
            .fillMaxSize()
            .background(MaterialTheme.colorScheme.secondaryContainer)
            .then(modifier)
            .padding(24.dp),
        verticalArrangement = Arrangement.Center,
        horizontalAlignment = Alignment.CenterHorizontally
    ) {
        Icon(
            imageVector = Icons.Default.CloudOff,
            contentDescription = null,
            modifier = Modifier.size(96.dp),
            tint = MaterialTheme.colorScheme.onSecondaryContainer
        )
        Text(
            text = stringResource(R.string.checkin_queued_title),
            style = MaterialTheme.typography.headlineMedium,
            modifier = Modifier.padding(top = 16.dp)
        )
        Text(
            text = stringResource(R.string.checkin_queued_subtitle),
            modifier = Modifier.padding(top = 8.dp)
        )
        Button(onClick = onDone, modifier = Modifier.padding(top = 24.dp)) {
            Text(stringResource(R.string.checkin_continue_button))
        }
    }
}

@Composable
private fun CheckInSuccessContent(
    state: CheckInUiState.CheckInSuccess,
    onDone: () -> Unit,
    onOpenGuest: () -> Unit,
    modifier: Modifier = Modifier
) {
    val registration = state.registration
    val containerColor = if (state.alreadyCheckedIn) {
        MaterialTheme.colorScheme.tertiaryContainer
    } else {
        MaterialTheme.colorScheme.primaryContainer
    }
    Column(
        modifier =
        Modifier
            .fillMaxSize()
            .background(containerColor)
            .then(modifier)
            .verticalScroll(rememberScrollState())
            .padding(24.dp),
        verticalArrangement = Arrangement.Center,
        horizontalAlignment = Alignment.CenterHorizontally
    ) {
        Icon(
            imageVector = if (state.alreadyCheckedIn) Icons.Default.Warning else Icons.Default.CheckCircle,
            contentDescription = null,
            modifier = Modifier.size(96.dp),
            tint = if (state.alreadyCheckedIn) {
                MaterialTheme.colorScheme.onTertiaryContainer
            } else {
                MaterialTheme.colorScheme.onPrimaryContainer
            }
        )
        Text(
            text = if (state.alreadyCheckedIn) {
                stringResource(R.string.checkin_already_in_title)
            } else {
                stringResource(R.string.checkin_complete_title)
            },
            style = MaterialTheme.typography.headlineMedium,
            modifier = Modifier.padding(top = 16.dp)
        )
        Text(
            registration.name,
            style = MaterialTheme.typography.titleLarge,
            modifier = Modifier.padding(top = 8.dp)
        )
        Text(registration.event_title)
        Text(
            stringResource(
                R.string.registration_table_format,
                registration.table_name ?: stringResource(R.string.registration_table_unassigned)
            ),
            style = MaterialTheme.typography.titleMedium,
            modifier = Modifier.padding(top = 8.dp)
        )
        Text(stringResource(R.string.registration_party_size_format, registration.guest_count))
        registration.order_items.filter { it.pendingQuantity > 0 }.forEach { item ->
            Text(stringResource(R.string.checkin_pending_item_format, item.pendingQuantity, item.name))
        }
        if (registration.notes.isNotBlank()) {
            Text(stringResource(R.string.registration_notes_format, registration.notes))
        }
        Text(
            text = registration.checked_in_at?.let { formatTimestamp(it) }
                ?: stringResource(R.string.checkin_just_now_fallback),
            modifier = Modifier.padding(top = 8.dp)
        )
        Button(onClick = onDone, modifier = Modifier.padding(top = 24.dp)) {
            Text(stringResource(R.string.checkin_continue_button))
        }
        TextButton(onClick = onOpenGuest) {
            Text(stringResource(R.string.registration_detail_title))
        }
    }
}

internal fun CheckInUiState.returnsToScanner(): Boolean = when (this) {
    CheckInUiState.Queued -> true
    is CheckInUiState.CheckInSuccess ->
        !alreadyCheckedIn && registration.notes.isBlank() && registration.order_items.all { it.pendingQuantity == 0 }
    else -> false
}
