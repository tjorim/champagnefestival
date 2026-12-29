package be.champagnefestival.android.feature.tables

import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.List
import androidx.compose.material.icons.filled.Map
import androidx.compose.material.icons.outlined.TableRestaurant
import androidx.compose.material3.Button
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.FilterChip
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.material3.TopAppBar
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import be.champagnefestival.android.R
import be.champagnefestival.android.data.model.EditionOut
import be.champagnefestival.android.data.model.TableOccupancy
import be.champagnefestival.android.data.model.VenuePlanLayout
import be.champagnefestival.android.data.model.VenuePlanTable
import be.champagnefestival.android.data.model.occupancy
import be.champagnefestival.android.data.model.roomName
import be.champagnefestival.android.feature.edition.currentEvent
import be.champagnefestival.android.ui.UiState
import be.champagnefestival.android.ui.components.AppCard
import be.champagnefestival.android.ui.components.BackButton
import be.champagnefestival.android.ui.components.ErrorContent
import be.champagnefestival.android.ui.components.LiveRefreshEffect
import be.champagnefestival.android.ui.components.LoadingContent
import be.champagnefestival.android.ui.components.MessageContent
import be.champagnefestival.android.ui.components.StatusChip
import be.champagnefestival.android.ui.components.toStringRes
import kotlinx.coroutines.flow.Flow

/** The floor plan. Opened for one table ([focusTableId]) it starts there and has a way back ([onBack]). */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun TablesScreen(
    viewModel: TablesViewModel,
    edition: UiState<EditionOut>,
    liveChanges: Flow<Unit>,
    onRetryEdition: () -> Unit,
    onOpenTable: (String) -> Unit,
    focusTableId: String? = null,
    onBack: (() -> Unit)? = null
) {
    val uiState by viewModel.uiState.collectAsStateWithLifecycle()
    var showList by rememberSaveable { mutableStateOf(false) }
    val editionId = (edition as? UiState.Success)?.data?.id
    if (editionId != null) LiveRefreshEffect(liveChanges) { viewModel.load(editionId) }

    Scaffold(
        topBar = {
            TopAppBar(
                title = { Text(stringResource(R.string.tables_title)) },
                navigationIcon = { onBack?.let { BackButton(it) } },
                actions = {
                    IconButton(onClick = { showList = !showList }) {
                        Icon(
                            if (showList) Icons.Default.Map else Icons.AutoMirrored.Filled.List,
                            contentDescription =
                            stringResource(if (showList) R.string.tables_show_map else R.string.tables_show_list)
                        )
                    }
                }
            )
        }
    ) { padding ->
        val modifier = Modifier.padding(padding)
        val state = uiState
        when {
            edition is UiState.Error ->
                ErrorContent(stringResource(edition.reason.toStringRes()), onRetryEdition, modifier)
            edition !is UiState.Success || state is UiState.Loading -> LoadingContent(modifier)
            state is UiState.Error ->
                ErrorContent(
                    stringResource(state.reason.toStringRes()),
                    onRetry = { viewModel.load(edition.data.id) },
                    modifier = modifier
                )
            state is UiState.Success -> {
                val currentEventId = remember(edition) { edition.data.events.currentEvent()?.id }
                // The plan has Dutch titles only; the program has them in the language of the device.
                val titles = remember(edition) { edition.data.events.associate { it.id to it.title } }
                PlanContent(state.data.layouts, titles, currentEventId, focusTableId, showList, onOpenTable, modifier)
            }
        }
    }
}

@Composable
private fun PlanContent(
    layouts: List<VenuePlanLayout>,
    eventTitles: Map<String, String>,
    currentEventId: String?,
    focusTableId: String?,
    showList: Boolean,
    onOpenTable: (String) -> Unit,
    modifier: Modifier = Modifier
) {
    var layoutId by rememberSaveable { mutableStateOf(layouts.initial(focusTableId, currentEventId)?.id) }
    var selectedId by rememberSaveable { mutableStateOf(focusTableId) }
    // The layout can disappear while the plan is open.
    val layout = layouts.firstOrNull { it.id == layoutId } ?: layouts.initial(null, currentEventId)
    if (layout == null) {
        MessageContent(stringResource(R.string.tables_empty), Icons.Outlined.TableRestaurant, modifier)
        return
    }
    val show = { chosen: VenuePlanLayout? ->
        if (chosen != null) {
            layoutId = chosen.id
            selectedId = null
        }
    }

    Column(modifier = modifier.fillMaxSize()) {
        LayoutChips(
            options = layouts.distinctBy { it.event_id },
            isSelected = { it.event_id == layout.event_id },
            label = { eventTitles[it.event_id] ?: it.event_title },
            onSelect = { choice ->
                val sameDay = layouts.filter { it.event_id == choice.event_id }
                show(sameDay.firstOrNull { it.room?.id == layout.room?.id } ?: sameDay.firstOrNull())
            }
        )
        LayoutChips(
            options = layouts.filter { it.event_id == layout.event_id },
            isSelected = { it.id == layout.id },
            label = { it.roomName },
            onSelect = show
        )
        if (showList) {
            TableList(layout, onOpenTable)
        } else {
            FloorPlan(
                layout = layout,
                selectedTableId = selectedId,
                focusTableId = focusTableId,
                onSelect = { selectedId = it?.id },
                contentDescription = stringResource(R.string.tables_map_description, layout.roomName),
                modifier = Modifier.weight(1f).fillMaxWidth().padding(16.dp)
            )
            val selected = layout.tables.firstOrNull { it.id == selectedId }
            if (selected != null) {
                SelectedTable(selected, onOpenTable)
            } else {
                Text(
                    stringResource(R.string.tables_map_hint),
                    style = MaterialTheme.typography.bodyMedium,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                    modifier = Modifier.align(Alignment.CenterHorizontally).padding(16.dp)
                )
            }
        }
    }
}

/** A row of choices, shown only when there is something to choose. */
@Composable
private fun LayoutChips(
    options: List<VenuePlanLayout>,
    isSelected: (VenuePlanLayout) -> Boolean,
    label: (VenuePlanLayout) -> String,
    onSelect: (VenuePlanLayout) -> Unit
) {
    if (options.size < 2) return
    Row(
        modifier = Modifier.horizontalScroll(rememberScrollState()).padding(horizontal = 16.dp),
        horizontalArrangement = Arrangement.spacedBy(8.dp)
    ) {
        options.forEach { option ->
            FilterChip(
                selected = isSelected(option),
                onClick = { onSelect(option) },
                label = { Text(label(option)) }
            )
        }
    }
}

@Composable
private fun SelectedTable(table: VenuePlanTable, onOpenTable: (String) -> Unit) {
    AppCard(modifier = Modifier.fillMaxWidth().padding(start = 16.dp, end = 16.dp, bottom = 16.dp)) {
        Row(
            modifier = Modifier.padding(16.dp),
            horizontalArrangement = Arrangement.spacedBy(12.dp),
            verticalAlignment = Alignment.CenterVertically
        ) {
            TableSummary(table, Modifier.weight(1f))
            Button(onClick = { onOpenTable(table.id) }) { Text(stringResource(R.string.tables_open_orders)) }
        }
    }
}

@Composable
private fun TableList(layout: VenuePlanLayout, onOpenTable: (String) -> Unit) {
    val tables = remember(layout) { layout.tables.sortedWith(compareBy(tableNameOrder) { it.name }) }
    LazyColumn(
        modifier = Modifier.fillMaxSize(),
        contentPadding = PaddingValues(16.dp),
        verticalArrangement = Arrangement.spacedBy(8.dp)
    ) {
        items(tables, key = { it.id }) { table ->
            AppCard(onClick = { onOpenTable(table.id) }, modifier = Modifier.fillMaxWidth()) {
                TableSummary(table, Modifier.fillMaxWidth().padding(16.dp))
            }
        }
    }
}

@Composable
private fun TableSummary(table: VenuePlanTable, modifier: Modifier = Modifier) {
    Column(modifier = modifier, verticalArrangement = Arrangement.spacedBy(6.dp)) {
        Text(stringResource(R.string.table_name_format, table.name), style = MaterialTheme.typography.titleMedium)
        FlowRow(
            horizontalArrangement = Arrangement.spacedBy(8.dp),
            verticalArrangement = Arrangement.spacedBy(4.dp),
            itemVerticalAlignment = Alignment.CenterVertically
        ) {
            Text(
                stringResource(R.string.table_seats_format, table.occupied_seats, table.capacity),
                style = MaterialTheme.typography.bodyMedium,
                color = MaterialTheme.colorScheme.onSurfaceVariant
            )
            StatusChip(stringResource(table.occupancyLabel()), table.occupancy.tone)
        }
    }
}

private fun VenuePlanTable.occupancyLabel(): Int = when (occupancy) {
    TableOccupancy.FREE -> R.string.table_free
    TableOccupancy.PARTLY -> R.string.table_partly
    TableOccupancy.FULL -> if (exclusive) R.string.table_exclusive else R.string.table_full
    TableOccupancy.OVER_CAPACITY -> R.string.table_over_capacity
}
