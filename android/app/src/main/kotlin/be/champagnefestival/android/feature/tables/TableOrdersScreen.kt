package be.champagnefestival.android.feature.tables

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.Map
import androidx.compose.material.icons.outlined.TableRestaurant
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.FilledTonalButton
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Scaffold
import androidx.compose.material3.SnackbarHost
import androidx.compose.material3.SnackbarHostState
import androidx.compose.material3.Text
import androidx.compose.material3.TopAppBar
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.remember
import androidx.compose.ui.Modifier
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import be.champagnefestival.android.R
import be.champagnefestival.android.data.model.CheckInGuestOut
import be.champagnefestival.android.data.model.TableOrders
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
import be.champagnefestival.android.ui.components.GuestRow
import be.champagnefestival.android.ui.components.LiveRefreshEffect
import be.champagnefestival.android.ui.components.LoadingContent
import be.champagnefestival.android.ui.components.MessageContent
import be.champagnefestival.android.ui.components.toStringRes
import kotlinx.coroutines.flow.Flow

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun TableOrdersScreen(
    viewModel: TableOrdersViewModel,
    liveChanges: Flow<Unit>,
    onBack: () -> Unit,
    onShowOnPlan: () -> Unit,
    onOpenGuest: (String) -> Unit
) {
    val uiState by viewModel.uiState.collectAsStateWithLifecycle()
    val isSaving by viewModel.isSaving.collectAsStateWithLifecycle()
    val actionError by viewModel.actionError.collectAsStateWithLifecycle()
    val snackbarHostState = remember { SnackbarHostState() }
    ActionErrorEffect(actionError, snackbarHostState, viewModel::clearActionError)
    LiveRefreshEffect(liveChanges, viewModel::refresh)

    Scaffold(
        topBar = {
            TopAppBar(
                title = {
                    (uiState as? UiState.Success)?.let {
                        Text(stringResource(R.string.table_name_format, it.data.table_name))
                    }
                },
                navigationIcon = { BackButton(onBack) },
                actions = {
                    IconButton(onClick = onShowOnPlan) {
                        Icon(Icons.Outlined.Map, contentDescription = stringResource(R.string.table_show_on_plan))
                    }
                }
            )
        },
        snackbarHost = { SnackbarHost(snackbarHostState) }
    ) { padding ->
        val modifier = Modifier.padding(padding)
        when (val state = uiState) {
            UiState.Loading -> LoadingContent(modifier)
            is UiState.Error -> ErrorContent(stringResource(state.reason.toStringRes()), viewModel::retry, modifier)
            is UiState.Success ->
                if (state.data.registrations.isEmpty()) {
                    MessageContent(stringResource(R.string.table_no_guests), Icons.Outlined.TableRestaurant, modifier)
                } else {
                    OrdersContent(state.data, !isSaving, viewModel::deliverAll, onOpenGuest, modifier)
                }
        }
    }
}

@Composable
private fun OrdersContent(
    orders: TableOrders,
    canUpdate: Boolean,
    onDeliverAll: (CheckInGuestOut) -> Unit,
    onOpenGuest: (String) -> Unit,
    modifier: Modifier = Modifier
) {
    val language = appLanguage()
    val toHandOver = remember(orders, language) { orders.toHandOver(language) }
    LazyColumn(
        modifier = modifier.fillMaxSize(),
        contentPadding = PaddingValues(16.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp)
    ) {
        item(key = "summary") {
            AppCard(modifier = Modifier.fillMaxWidth()) {
                Column(modifier = Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Text(
                        stringResource(
                            if (toHandOver.isEmpty()) R.string.table_all_handed_over else R.string.table_to_hand_over
                        ),
                        style = MaterialTheme.typography.titleMedium
                    )
                    toHandOver.forEach { (name, quantity) ->
                        Text(stringResource(R.string.order_line_format, quantity, name))
                    }
                }
            }
        }
        items(orders.registrations, key = { it.id }) { guest ->
            GuestRow(guest, onClick = { onOpenGuest(guest.id) }, showTable = false) {
                if (guest.pendingItems > 0 && !guest.isCancelled) {
                    PendingLines(guest, language)
                    FilledTonalButton(
                        onClick = { onDeliverAll(guest) },
                        enabled = canUpdate,
                        modifier = Modifier.fillMaxWidth().padding(start = 12.dp, end = 12.dp, bottom = 12.dp)
                    ) { Text(stringResource(R.string.order_deliver_all_button)) }
                }
            }
        }
    }
}

@Composable
private fun PendingLines(guest: CheckInGuestOut, language: String) {
    Column(modifier = Modifier.padding(start = 68.dp, end = 16.dp, bottom = 8.dp)) {
        guest.order_items.filter { it.pendingQuantity > 0 }.forEach { item ->
            Text(
                stringResource(R.string.order_line_format, item.pendingQuantity, item.localizedName(language)),
                style = MaterialTheme.typography.bodyMedium
            )
        }
    }
}
