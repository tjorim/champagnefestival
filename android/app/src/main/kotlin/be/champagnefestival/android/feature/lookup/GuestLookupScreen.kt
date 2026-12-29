package be.champagnefestival.android.feature.lookup

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material3.Card
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.material3.TopAppBar
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.LifecycleResumeEffect
import be.champagnefestival.android.R
import be.champagnefestival.android.data.model.CheckInGuestOut
import be.champagnefestival.android.data.model.pendingQuantity
import be.champagnefestival.android.ui.components.ErrorContent
import be.champagnefestival.android.ui.components.LoadingContent
import be.champagnefestival.android.ui.components.toStringRes

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun GuestLookupScreen(viewModel: GuestLookupViewModel, onBack: () -> Unit, onOpenGuest: (String) -> Unit) {
    // Results shown before opening a guest are stale once that guest is checked in.
    LifecycleResumeEffect(viewModel) {
        viewModel.refresh()
        onPauseOrDispose { }
    }

    val uiState by viewModel.uiState.collectAsState()
    var query by rememberSaveable { mutableStateOf("") }

    Scaffold(
        topBar = {
            TopAppBar(
                title = { Text(stringResource(R.string.lookup_title)) },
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
        Column(
            modifier = Modifier.fillMaxSize().padding(padding).padding(16.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp)
        ) {
            OutlinedTextField(
                value = query,
                onValueChange = {
                    query = it
                    viewModel.search(query)
                },
                modifier = Modifier.fillMaxWidth(),
                label = { Text(stringResource(R.string.search_guest_label)) },
                singleLine = true
            )
            when (val state = uiState) {
                GuestLookupUiState.Idle -> Text(stringResource(R.string.search_guest_idle_message))
                GuestLookupUiState.Loading -> LoadingContent(modifier = Modifier.weight(1f))
                is GuestLookupUiState.Error ->
                    ErrorContent(message = stringResource(state.reason.toStringRes()), onRetry = {
                        viewModel.search(query)
                    }, modifier = Modifier.weight(1f))
                is GuestLookupUiState.Success ->
                    LookupResults(
                        registrations = state.registrations,
                        padding = PaddingValues(vertical = 8.dp),
                        onOpenGuest = onOpenGuest
                    )
            }
        }
    }
}

@Composable
private fun LookupResults(registrations: List<CheckInGuestOut>, padding: PaddingValues, onOpenGuest: (String) -> Unit) {
    if (registrations.isEmpty()) {
        Text(stringResource(R.string.lookup_no_results))
        return
    }

    val checkedInCount = registrations.count { it.checked_in }
    val undeliveredItems =
        registrations.sumOf { registration ->
            registration.order_items.sumOf { it.pendingQuantity }
        }

    Card(modifier = Modifier.fillMaxWidth().padding(bottom = 8.dp)) {
        Column(modifier = Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
            Text(stringResource(R.string.lookup_summary_title))
            Text(stringResource(R.string.lookup_summary_guests_format, registrations.size))
            Text(stringResource(R.string.lookup_summary_checked_in_format, checkedInCount))
            Text(stringResource(R.string.lookup_summary_undelivered_format, undeliveredItems))
        }
    }

    LazyColumn(contentPadding = padding, verticalArrangement = Arrangement.spacedBy(12.dp)) {
        items(registrations, key = { it.id }) { registration ->
            Card(onClick = { onOpenGuest(registration.id) }, modifier = Modifier.fillMaxWidth()) {
                Column(modifier = Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                    Text(registration.name, style = MaterialTheme.typography.titleMedium)
                    Text(registration.event_title)
                    Text(
                        stringResource(
                            R.string.registration_table_format,
                            registration.table_name ?: stringResource(R.string.registration_table_unassigned)
                        )
                    )
                    Text(stringResource(R.string.lookup_guest_count_format, registration.guest_count))
                    Text(
                        if (registration.checked_in) {
                            stringResource(R.string.registration_checked_in_label)
                        } else {
                            stringResource(R.string.registration_pending_checkin_label)
                        }
                    )
                    if (registration.order_items.isNotEmpty()) {
                        val pendingItems = registration.order_items.sumOf { it.pendingQuantity }
                        Text(
                            if (pendingItems == 0) {
                                stringResource(R.string.registration_all_delivered_label)
                            } else {
                                stringResource(R.string.registration_pending_delivery_format, pendingItems)
                            }
                        )
                    }
                }
            }
        }
    }
}
