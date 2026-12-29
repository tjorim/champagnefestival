package be.champagnefestival.android.feature.registration

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.filled.Add
import androidx.compose.material.icons.filled.Remove
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Scaffold
import androidx.compose.material3.SnackbarHost
import androidx.compose.material3.SnackbarHostState
import androidx.compose.material3.Text
import androidx.compose.material3.TopAppBar
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.unit.dp
import be.champagnefestival.android.R
import be.champagnefestival.android.data.model.CheckInGuestOut
import be.champagnefestival.android.data.model.OrderItem
import be.champagnefestival.android.data.model.pendingQuantity
import be.champagnefestival.android.ui.UiState
import be.champagnefestival.android.ui.components.ErrorContent
import be.champagnefestival.android.ui.components.LoadingContent
import be.champagnefestival.android.ui.components.toStringRes

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun RegistrationDetailScreen(viewModel: RegistrationDetailViewModel, onBack: () -> Unit, onCheckIn: () -> Unit) {
    val uiState by viewModel.uiState.collectAsState()

    val isSaving by viewModel.isSaving.collectAsState()
    val actionError by viewModel.actionError.collectAsState()
    val actionErrorMessage = actionError?.let { stringResource(it.toStringRes()) }
    val snackbarHostState = remember { SnackbarHostState() }

    LaunchedEffect(actionErrorMessage) {
        actionErrorMessage?.let {
            snackbarHostState.showSnackbar(it)
            viewModel.clearActionError()
        }
    }

    Scaffold(
        topBar = {
            TopAppBar(
                title = { Text(stringResource(R.string.registration_detail_title)) },
                navigationIcon = {
                    IconButton(onClick = onBack) {
                        Icon(
                            Icons.AutoMirrored.Filled.ArrowBack,
                            contentDescription = stringResource(R.string.back_content_description)
                        )
                    }
                }
            )
        },
        snackbarHost = { SnackbarHost(snackbarHostState) }
    ) { padding ->
        when (val state = uiState) {
            UiState.Loading -> LoadingContent(modifier = Modifier.padding(padding))
            is UiState.Error ->
                ErrorContent(message = stringResource(state.reason.toStringRes()), onRetry = {
                    viewModel.loadRegistration()
                }, modifier = Modifier.padding(padding))
            is UiState.Success ->
                RegistrationContent(
                    registration = state.data,
                    isSaving = isSaving,
                    onCheckIn = onCheckIn,
                    viewModel = viewModel,
                    modifier = Modifier.padding(padding)
                )
        }
    }
}

@Composable
private fun RegistrationContent(
    registration: CheckInGuestOut,
    viewModel: RegistrationDetailViewModel,
    isSaving: Boolean,
    onCheckIn: () -> Unit,
    modifier: Modifier = Modifier
) {
    val canUpdate = !isSaving && registration.status != "cancelled"
    LazyColumn(
        modifier = modifier.fillMaxSize(),
        contentPadding = PaddingValues(bottom = 16.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp)
    ) {
        item {
            Card(modifier = Modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 12.dp)) {
                Column(modifier = Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Text(registration.name, style = MaterialTheme.typography.headlineSmall)
                    Text(registration.event_title, style = MaterialTheme.typography.titleMedium)
                    Text(
                        stringResource(
                            R.string.registration_table_format,
                            registration.table_name ?: stringResource(R.string.registration_table_unassigned)
                        )
                    )
                    Text(stringResource(R.string.registration_party_size_format, registration.guest_count))
                    Text(
                        stringResource(
                            R.string.registration_status_format,
                            registration.status.replaceFirstChar(Char::titlecase)
                        )
                    )
                    Text(
                        if (registration.checked_in) {
                            stringResource(R.string.registration_checked_in_label)
                        } else {
                            stringResource(R.string.registration_not_checked_in_label)
                        }
                    )
                    Text(
                        if (registration.strap_issued) {
                            stringResource(R.string.registration_strap_issued_label)
                        } else {
                            stringResource(R.string.registration_strap_not_issued_label)
                        }
                    )
                    if (registration.notes.isNotBlank()) {
                        Text(stringResource(R.string.registration_notes_format, registration.notes))
                    }
                    if (!registration.checked_in) {
                        Button(onClick = onCheckIn, enabled = canUpdate, modifier = Modifier.fillMaxWidth()) {
                            Text(stringResource(R.string.registration_check_in_button))
                        }
                    } else if (!registration.strap_issued) {
                        Button(
                            onClick = viewModel::issueStrap,
                            enabled = canUpdate,
                            modifier = Modifier.fillMaxWidth()
                        ) {
                            Text(stringResource(R.string.registration_issue_strap_button))
                        }
                    }
                }
            }
        }
        if (registration.order_items.isEmpty()) {
            item {
                Card(modifier = Modifier.fillMaxWidth().padding(horizontal = 16.dp)) {
                    Text(stringResource(R.string.registration_no_order_items), modifier = Modifier.padding(16.dp))
                }
            }
        } else {
            item {
                Text(
                    text = stringResource(R.string.registration_order_items_title),
                    modifier = Modifier.padding(horizontal = 16.dp),
                    style = MaterialTheme.typography.titleMedium
                )
            }
            items(registration.order_items, key = { it.product_id }) { item ->
                Card(modifier = Modifier.fillMaxWidth().padding(horizontal = 16.dp)) {
                    Column(modifier = Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                        Text(item.name, style = MaterialTheme.typography.titleMedium)
                        DeliveryStepper(
                            item = item,
                            enabled = canUpdate,
                            onSetDelivered = { delivered -> viewModel.setDelivered(item.product_id, delivered) }
                        )
                    }
                }
            }
        }
    }
}

@Composable
private fun DeliveryStepper(item: OrderItem, enabled: Boolean, onSetDelivered: (Int) -> Unit) {
    Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.fillMaxWidth()) {
        Text(
            stringResource(R.string.registration_order_item_delivered_format, item.delivered_quantity, item.quantity),
            color = if (item.pendingQuantity == 0) {
                MaterialTheme.colorScheme.onSurfaceVariant
            } else {
                MaterialTheme.colorScheme.error
            },
            modifier = Modifier.weight(1f)
        )
        IconButton(
            onClick = { onSetDelivered(item.delivered_quantity - 1) },
            enabled = enabled && item.delivered_quantity > 0
        ) {
            Icon(
                Icons.Default.Remove,
                contentDescription = stringResource(R.string.registration_deliver_less_description, item.name)
            )
        }
        IconButton(
            onClick = { onSetDelivered(item.delivered_quantity + 1) },
            enabled = enabled && item.pendingQuantity > 0
        ) {
            Icon(
                Icons.Default.Add,
                contentDescription = stringResource(R.string.registration_deliver_more_description, item.name)
            )
        }
    }
}
