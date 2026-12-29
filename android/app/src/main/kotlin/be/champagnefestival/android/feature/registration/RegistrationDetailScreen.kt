package be.champagnefestival.android.feature.registration

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.IntrinsicSize
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.outlined.StickyNote2
import androidx.compose.material.icons.filled.Add
import androidx.compose.material.icons.filled.Check
import androidx.compose.material.icons.filled.Remove
import androidx.compose.material3.Button
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.FilledTonalButton
import androidx.compose.material3.FilledTonalIconButton
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Scaffold
import androidx.compose.material3.SnackbarHost
import androidx.compose.material3.SnackbarHostState
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TopAppBar
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.res.pluralStringResource
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import be.champagnefestival.android.R
import be.champagnefestival.android.data.model.CheckInGuestOut
import be.champagnefestival.android.data.model.OrderItem
import be.champagnefestival.android.data.model.StampProgress
import be.champagnefestival.android.data.model.isCancelled
import be.champagnefestival.android.data.model.localizedName
import be.champagnefestival.android.data.model.pendingItems
import be.champagnefestival.android.data.model.pendingQuantity
import be.champagnefestival.android.ui.UiState
import be.champagnefestival.android.ui.appLanguage
import be.champagnefestival.android.ui.components.ActionErrorEffect
import be.champagnefestival.android.ui.components.AppCard
import be.champagnefestival.android.ui.components.BackButton
import be.champagnefestival.android.ui.components.ErrorContent
import be.champagnefestival.android.ui.components.LiveRefreshEffect
import be.champagnefestival.android.ui.components.LoadingContent
import be.champagnefestival.android.ui.components.StampChip
import be.champagnefestival.android.ui.components.StatusChip
import be.champagnefestival.android.ui.components.StatusTone
import be.champagnefestival.android.ui.components.colors
import be.champagnefestival.android.ui.components.toStringRes
import be.champagnefestival.android.ui.formatTimestamp
import kotlinx.coroutines.flow.Flow

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun RegistrationDetailScreen(
    viewModel: RegistrationDetailViewModel,
    eventTitles: Map<String, String>,
    liveChanges: Flow<Unit>,
    onBack: () -> Unit,
    onOpenTable: (String) -> Unit
) {
    val uiState by viewModel.uiState.collectAsStateWithLifecycle()
    val isSaving by viewModel.isSaving.collectAsStateWithLifecycle()
    val stampProgress by viewModel.stampProgress.collectAsStateWithLifecycle()
    val actionError by viewModel.actionError.collectAsStateWithLifecycle()
    val snackbarHostState = remember { SnackbarHostState() }
    ActionErrorEffect(actionError, snackbarHostState, viewModel::clearActionError)
    LiveRefreshEffect(liveChanges, viewModel::refresh)
    val guest = (uiState as? UiState.Success)?.data

    Scaffold(
        topBar = {
            TopAppBar(
                title = { Text(stringResource(R.string.registration_detail_title)) },
                navigationIcon = { BackButton(onBack) }
            )
        },
        bottomBar = {
            if (guest != null) MainAction(guest, isSaving, viewModel::checkIn, viewModel::issueStrap)
        },
        snackbarHost = { SnackbarHost(snackbarHostState) }
    ) { padding ->
        val modifier = Modifier.padding(padding)
        when (val state = uiState) {
            UiState.Loading -> LoadingContent(modifier)
            is UiState.Error ->
                ErrorContent(stringResource(state.reason.toStringRes()), viewModel::loadRegistration, modifier)
            is UiState.Success ->
                LazyColumn(
                    modifier = modifier.fillMaxSize(),
                    contentPadding = PaddingValues(16.dp),
                    verticalArrangement = Arrangement.spacedBy(16.dp)
                ) {
                    item(key = "guest") {
                        GuestHeader(
                            state.data,
                            eventTitles[state.data.event_id] ?: state.data.event_title,
                            stampProgress
                        )
                    }
                    item(key = "facts") { GuestFacts(state.data, onOpenTable) }
                    if (state.data.notes.isNotBlank()) item(key = "notes") { GuestNotes(state.data.notes) }
                    item(key = "order") {
                        OrderCard(
                            guest = state.data,
                            canUpdate = !isSaving && !state.data.isCancelled,
                            onSetDelivered = viewModel::setDelivered,
                            onDeliverAll = { viewModel.deliverAll(state.data.order_items) }
                        )
                    }
                }
        }
    }
}

/** The one next step for this guest, within reach of the thumb. Nothing when there is none. */
@Composable
private fun MainAction(guest: CheckInGuestOut, isSaving: Boolean, onCheckIn: () -> Unit, onIssueStrap: () -> Unit) {
    val (label, action) =
        when {
            guest.isCancelled -> return
            !guest.checked_in -> R.string.registration_check_in_button to onCheckIn
            !guest.strap_issued -> R.string.registration_issue_strap_button to onIssueStrap
            else -> return
        }
    Surface(color = MaterialTheme.colorScheme.surfaceContainer) {
        Button(
            onClick = action,
            enabled = !isSaving,
            contentPadding = PaddingValues(16.dp),
            modifier = Modifier.fillMaxWidth().navigationBarsPadding().padding(16.dp)
        ) {
            if (isSaving) {
                CircularProgressIndicator(modifier = Modifier.padding(end = 12.dp).height(20.dp), strokeWidth = 2.dp)
            }
            Text(stringResource(label), style = MaterialTheme.typography.titleMedium)
        }
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun GuestHeader(guest: CheckInGuestOut, eventTitle: String, stampProgress: StampProgress?) {
    Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
        Text(guest.name, style = MaterialTheme.typography.headlineLarge)
        Text(
            eventTitle,
            style = MaterialTheme.typography.bodyLarge,
            color = MaterialTheme.colorScheme.onSurfaceVariant
        )
        FlowRow(
            horizontalArrangement = Arrangement.spacedBy(8.dp),
            verticalArrangement = Arrangement.spacedBy(8.dp)
        ) {
            when {
                guest.isCancelled -> StatusChip(
                    stringResource(R.string.registration_status_cancelled),
                    StatusTone.ERROR
                )
                guest.status == "pending" ->
                    StatusChip(stringResource(R.string.registration_status_pending), StatusTone.WARNING)
            }
            if (guest.checked_in) {
                val time = guest.checked_in_at?.let { " · ${formatTimestamp(it)}" }.orEmpty()
                StatusChip(
                    stringResource(R.string.registration_checked_in_label) + time,
                    StatusTone.SUCCESS,
                    icon = Icons.Default.Check
                )
            } else {
                StatusChip(stringResource(R.string.registration_not_checked_in_label), StatusTone.NEUTRAL)
            }
            if (guest.strap_issued) {
                StatusChip(
                    stringResource(R.string.registration_strap_issued_label),
                    StatusTone.SUCCESS,
                    icon = Icons.Default.Check
                )
            } else if (guest.checked_in) {
                StatusChip(stringResource(R.string.registration_strap_not_issued_label), StatusTone.WARNING)
            }
            stampProgress?.let { StampChip(it) }
        }
    }
}

@Composable
private fun GuestFacts(guest: CheckInGuestOut, onOpenTable: (String) -> Unit) {
    val tableId = guest.table_id
    Row(
        modifier = Modifier.fillMaxWidth().height(IntrinsicSize.Min),
        horizontalArrangement = Arrangement.spacedBy(12.dp)
    ) {
        Fact(
            label = stringResource(R.string.registration_table_label),
            value = guest.table_name ?: stringResource(R.string.registration_table_unassigned),
            hint = stringResource(R.string.registration_open_table).takeIf { tableId != null },
            onClick = tableId?.let { { onOpenTable(it) } },
            modifier = Modifier.weight(1f)
        )
        Fact(
            label = stringResource(R.string.registration_party_label),
            value = pluralStringResource(R.plurals.guest_count, guest.guest_count, guest.guest_count),
            modifier = Modifier.weight(1f)
        )
    }
}

@Composable
private fun Fact(
    label: String,
    value: String,
    modifier: Modifier = Modifier,
    hint: String? = null,
    onClick: (() -> Unit)? = null
) {
    AppCard(onClick = onClick, modifier = modifier.fillMaxHeight()) {
        Column(modifier = Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(2.dp)) {
            Text(
                label,
                style = MaterialTheme.typography.labelMedium,
                color = MaterialTheme.colorScheme.onSurfaceVariant
            )
            Text(value, style = MaterialTheme.typography.titleLarge)
            if (hint != null) {
                Text(hint, style = MaterialTheme.typography.labelLarge, color = MaterialTheme.colorScheme.primary)
            }
        }
    }
}

@Composable
private fun GuestNotes(notes: String) {
    val (container, content) = StatusTone.WARNING.colors()
    Surface(color = container, contentColor = content, shape = MaterialTheme.shapes.medium) {
        Row(modifier = Modifier.fillMaxWidth().padding(16.dp), horizontalArrangement = Arrangement.spacedBy(12.dp)) {
            Icon(
                Icons.AutoMirrored.Outlined.StickyNote2,
                contentDescription = stringResource(R.string.registration_notes_label)
            )
            Text(notes, style = MaterialTheme.typography.bodyLarge)
        }
    }
}

@Composable
private fun OrderCard(
    guest: CheckInGuestOut,
    canUpdate: Boolean,
    onSetDelivered: (String, Int) -> Unit,
    onDeliverAll: () -> Unit
) {
    val language = appLanguage()
    AppCard(modifier = Modifier.fillMaxWidth()) {
        Column(modifier = Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
            Text(stringResource(R.string.registration_order_items_title), style = MaterialTheme.typography.titleLarge)
            if (guest.order_items.isEmpty()) {
                Text(
                    stringResource(R.string.registration_no_order_items),
                    color = MaterialTheme.colorScheme.onSurfaceVariant
                )
            }
            guest.order_items.forEachIndexed { index, item ->
                if (index > 0) HorizontalDivider(color = MaterialTheme.colorScheme.outlineVariant)
                OrderLine(item, item.localizedName(language), canUpdate) { onSetDelivered(item.product_id, it) }
            }
            if (guest.pendingItems > 0) {
                FilledTonalButton(onClick = onDeliverAll, enabled = canUpdate, modifier = Modifier.fillMaxWidth()) {
                    Text(stringResource(R.string.order_deliver_all_button))
                }
            }
        }
    }
}

@Composable
private fun OrderLine(item: OrderItem, name: String, enabled: Boolean, onSetDelivered: (Int) -> Unit) {
    Row(
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(4.dp),
        modifier = Modifier.fillMaxWidth()
    ) {
        Column(modifier = Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(4.dp)) {
            Text(name, style = MaterialTheme.typography.titleMedium)
            StatusChip(
                if (item.pendingQuantity == 0) {
                    stringResource(R.string.order_line_done)
                } else {
                    stringResource(R.string.guest_items_to_hand_over_format, item.pendingQuantity)
                },
                if (item.pendingQuantity == 0) StatusTone.SUCCESS else StatusTone.WARNING
            )
        }
        FilledTonalIconButton(
            onClick = { onSetDelivered(item.delivered_quantity - 1) },
            enabled = enabled && item.delivered_quantity > 0
        ) {
            Icon(
                Icons.Default.Remove,
                contentDescription = stringResource(R.string.registration_deliver_less_description, name)
            )
        }
        Text(
            stringResource(R.string.order_delivered_format, item.delivered_quantity, item.quantity),
            style = MaterialTheme.typography.titleMedium,
            textAlign = TextAlign.Center,
            modifier = Modifier.padding(horizontal = 4.dp)
        )
        FilledTonalIconButton(
            onClick = { onSetDelivered(item.delivered_quantity + 1) },
            enabled = enabled && item.pendingQuantity > 0
        ) {
            Icon(
                Icons.Default.Add,
                contentDescription = stringResource(R.string.registration_deliver_more_description, name)
            )
        }
    }
}
