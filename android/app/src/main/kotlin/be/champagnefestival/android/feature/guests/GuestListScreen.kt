package be.champagnefestival.android.feature.guests

import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.consumeWindowInsets
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.ArrowDropDown
import androidx.compose.material.icons.filled.Clear
import androidx.compose.material.icons.filled.Search
import androidx.compose.material.icons.outlined.PersonSearch
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.FilterChip
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TextField
import androidx.compose.material3.TextFieldDefaults
import androidx.compose.material3.TopAppBar
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.derivedStateOf
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalSoftwareKeyboardController
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import be.champagnefestival.android.R
import be.champagnefestival.android.data.model.EventSummary
import be.champagnefestival.android.data.repository.GuestFilter
import be.champagnefestival.android.data.repository.GuestShow
import be.champagnefestival.android.ui.components.ErrorContent
import be.champagnefestival.android.ui.components.GuestRow
import be.champagnefestival.android.ui.components.LiveRefreshEffect
import be.champagnefestival.android.ui.components.LoadingContent
import be.champagnefestival.android.ui.components.MessageContent
import be.champagnefestival.android.ui.components.toStringRes
import kotlinx.coroutines.flow.Flow

/** All guests, by name. [events] are the choices of the event filter. */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun GuestListScreen(
    viewModel: GuestListViewModel,
    events: List<EventSummary>,
    liveChanges: Flow<Unit>,
    onOpenGuest: (String) -> Unit
) {
    val uiState by viewModel.uiState.collectAsStateWithLifecycle()
    LiveRefreshEffect(liveChanges, viewModel::refresh)

    Scaffold(topBar = { TopAppBar(title = { Text(stringResource(R.string.guests_title)) }) }) { padding ->
        Column(modifier = Modifier.fillMaxSize().padding(padding).consumeWindowInsets(padding).imePadding()) {
            SearchField(query = viewModel.query, onQueryChange = viewModel::search)
            GuestFilters(uiState.filter, events, viewModel::setEvent, viewModel::setShow)
            Box(modifier = Modifier.fillMaxWidth().height(4.dp)) {
                if (uiState.isLoading && uiState.guests != null) {
                    LinearProgressIndicator(modifier = Modifier.fillMaxWidth())
                }
            }
            val guests = uiState.guests
            val error = uiState.error
            when {
                guests == null && error != null && !uiState.isLoading ->
                    ErrorContent(stringResource(error.toStringRes()), onRetry = viewModel::retry)
                guests == null -> LoadingContent()
                guests.isEmpty() && uiState.hasMore && error == null -> {
                    LaunchedEffect(uiState.isLoading) { viewModel.loadMore() }
                    LoadingContent()
                }
                guests.isEmpty() -> {
                    val searchesOneEvent = uiState.filter.eventId != null && uiState.filter.query.isNotBlank()
                    MessageContent(
                        message = stringResource(R.string.guests_empty),
                        icon = Icons.Outlined.PersonSearch,
                        actionLabel = stringResource(R.string.guests_search_all_events).takeIf { searchesOneEvent },
                        onAction = { viewModel.setEvent(null) }
                    )
                }
                else -> {
                    val eventTitles = remember(events) { events.associate { it.id to it.title } }
                    if (error != null) StaleGuestsNotice(stringResource(error.toStringRes()), viewModel::retry)
                    GuestList(uiState, eventTitles, onLoadMore = viewModel::loadMore, onOpenGuest = onOpenGuest)
                }
            }
        }
    }
}

/** The guests below are from before the failure. */
@Composable
private fun StaleGuestsNotice(message: String, onRetry: () -> Unit) {
    Row(modifier = Modifier.padding(horizontal = 16.dp), verticalAlignment = Alignment.CenterVertically) {
        Text(
            message,
            color = MaterialTheme.colorScheme.error,
            style = MaterialTheme.typography.bodyMedium,
            modifier = Modifier.weight(1f)
        )
        TextButton(onClick = onRetry) { Text(stringResource(R.string.retry_button)) }
    }
}

@Composable
private fun GuestList(
    uiState: GuestListUiState,
    eventTitles: Map<String, String>,
    onLoadMore: () -> Unit,
    onOpenGuest: (String) -> Unit
) {
    val listState = rememberLazyListState()
    val nearEnd by remember {
        derivedStateOf {
            val info = listState.layoutInfo
            (info.visibleItemsInfo.lastOrNull()?.index ?: 0) >= info.totalItemsCount - LOAD_AHEAD
        }
    }
    LaunchedEffect(nearEnd, uiState.isLoading) { if (nearEnd && !uiState.isLoading) onLoadMore() }
    LaunchedEffect(uiState.filter) { listState.scrollToItem(0) }

    LazyColumn(
        state = listState,
        modifier = Modifier.fillMaxSize(),
        contentPadding = PaddingValues(start = 16.dp, end = 16.dp, top = 4.dp, bottom = 16.dp),
        verticalArrangement = Arrangement.spacedBy(8.dp)
    ) {
        items(uiState.guests.orEmpty(), key = { it.id }, contentType = { "guest" }) { guest ->
            GuestRow(
                guest = guest,
                onClick = { onOpenGuest(guest.id) },
                eventTitle =
                (eventTitles[guest.event_id] ?: guest.event_title).takeIf { uiState.filter.eventId == null },
                modifier = Modifier.animateItem()
            )
        }
    }
}

@Composable
private fun SearchField(query: String, onQueryChange: (String) -> Unit) {
    val keyboard = LocalSoftwareKeyboardController.current
    TextField(
        value = query,
        onValueChange = onQueryChange,
        placeholder = { Text(stringResource(R.string.guests_search_hint)) },
        leadingIcon = { Icon(Icons.Default.Search, contentDescription = null) },
        trailingIcon = {
            if (query.isNotEmpty()) {
                IconButton(onClick = { onQueryChange("") }) {
                    Icon(Icons.Default.Clear, contentDescription = stringResource(R.string.guests_search_clear))
                }
            }
        },
        singleLine = true,
        shape = CircleShape,
        colors =
        TextFieldDefaults.colors(
            focusedContainerColor = MaterialTheme.colorScheme.surfaceContainerHigh,
            unfocusedContainerColor = MaterialTheme.colorScheme.surfaceContainerHigh,
            focusedIndicatorColor = Color.Transparent,
            unfocusedIndicatorColor = Color.Transparent
        ),
        keyboardOptions = KeyboardOptions(imeAction = ImeAction.Search),
        keyboardActions = KeyboardActions(onSearch = { keyboard?.hide() }),
        modifier = Modifier.fillMaxWidth().padding(horizontal = 16.dp)
    )
}

@Composable
private fun GuestFilters(
    filter: GuestFilter,
    events: List<EventSummary>,
    onEvent: (String?) -> Unit,
    onShow: (GuestShow) -> Unit
) {
    Row(
        modifier = Modifier.horizontalScroll(rememberScrollState()).padding(horizontal = 16.dp, vertical = 4.dp),
        horizontalArrangement = Arrangement.spacedBy(8.dp),
        verticalAlignment = Alignment.CenterVertically
    ) {
        if (events.isNotEmpty()) EventFilter(filter.eventId, events, onEvent)
        ShowFilter(GuestShow.AWAITING_CHECK_IN, R.string.guests_filter_awaiting, filter.show, onShow)
        ShowFilter(GuestShow.TO_HAND_OVER, R.string.guests_filter_to_hand_over, filter.show, onShow)
    }
}

@Composable
private fun EventFilter(eventId: String?, events: List<EventSummary>, onEvent: (String?) -> Unit) {
    var expanded by remember { mutableStateOf(false) }
    val allEvents = stringResource(R.string.guests_all_events)
    Box {
        FilterChip(
            selected = eventId != null,
            onClick = { expanded = true },
            label = { Text(events.firstOrNull { it.id == eventId }?.title ?: allEvents) },
            trailingIcon = { Icon(Icons.Default.ArrowDropDown, contentDescription = null) }
        )
        DropdownMenu(expanded = expanded, onDismissRequest = { expanded = false }) {
            (listOf(null to allEvents) + events.map { it.id to it.title }).forEach { (id, title) ->
                DropdownMenuItem(
                    text = { Text(title) },
                    onClick = {
                        expanded = false
                        onEvent(id)
                    }
                )
            }
        }
    }
}

@Composable
private fun ShowFilter(value: GuestShow, label: Int, selected: GuestShow, onShow: (GuestShow) -> Unit) {
    FilterChip(
        selected = selected == value,
        onClick = { onShow(if (selected == value) GuestShow.ALL else value) },
        label = { Text(stringResource(label)) }
    )
}

/** Fetch the next page when this many guests are left below the screen. */
private const val LOAD_AHEAD = 10
