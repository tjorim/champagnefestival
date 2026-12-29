package be.champagnefestival.android.feature.guests

import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import be.champagnefestival.android.data.model.CheckInGuestOut
import be.champagnefestival.android.data.repository.ApiErrorReason
import be.champagnefestival.android.data.repository.CheckInRepository
import be.champagnefestival.android.data.repository.GUEST_PAGE_SIZE
import be.champagnefestival.android.data.repository.GuestFilter
import be.champagnefestival.android.data.repository.GuestShow
import be.champagnefestival.android.data.repository.toApiErrorReason
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch

data class GuestListUiState(
    val filter: GuestFilter = GuestFilter(),
    /** Null until there is an answer. The previous guests stay while new ones load. */
    val guests: List<CheckInGuestOut>? = null,
    val isLoading: Boolean = true,
    val hasMore: Boolean = false,
    val error: ApiErrorReason? = null
)

class GuestListViewModel(private val repository: CheckInRepository, private val authTokenProvider: () -> String?) :
    ViewModel() {
    private val _uiState = MutableStateFlow(GuestListUiState())
    val uiState: StateFlow<GuestListUiState> = _uiState.asStateFlow()

    /** The search field's text. Snapshot state, because a flow can lag behind fast typing and drop letters. */
    var query by mutableStateOf("")
        private set

    private var job: Job? = null
    private var pages = 1
    private var isStarted = false
    private var shownFilter: GuestFilter? = null

    /** Shows the guests of [eventId] first. Later calls keep the filter that staff chose. */
    fun start(eventId: String?) {
        if (isStarted) return
        isStarted = true
        changeFilter { it.copy(eventId = eventId) }
    }

    /** Shows all guests of one event, whatever was searched for before. */
    fun showEvent(eventId: String) {
        isStarted = true
        query = ""
        changeFilter { GuestFilter(eventId = eventId) }
    }

    fun search(text: String) {
        query = text
        changeFilter(debounceMillis = 300) { it.copy(query = text) }
    }

    fun setEvent(eventId: String?) = changeFilter { it.copy(eventId = eventId) }

    fun setShow(show: GuestShow) = changeFilter { it.copy(show = show) }

    /** Repeats the current search without hiding its results. */
    fun refresh() {
        // A running load is newer than what prompted this one.
        if (isStarted && job?.isActive != true) load()
    }

    fun retry() = load()

    fun loadMore() {
        // After a failure staff decide when to try again.
        if (!_uiState.value.hasMore || _uiState.value.error != null || job?.isActive == true) return
        pages++
        load(firstPage = pages)
    }

    private fun changeFilter(debounceMillis: Long = 0, change: (GuestFilter) -> GuestFilter) {
        _uiState.update { it.copy(filter = change(it.filter)) }
        pages = 1
        load(debounceMillis = debounceMillis)
    }

    /** Loads from [firstPage] up to the last page that is on screen. */
    private fun load(debounceMillis: Long = 0, firstPage: Int = 1) {
        job?.cancel()
        _uiState.update { it.copy(isLoading = true) }
        job =
            viewModelScope.launch {
                delay(debounceMillis)
                val filter = _uiState.value.filter
                val kept = if (firstPage > 1) _uiState.value.guests.orEmpty() else emptyList()
                fetchPages(filter, firstPage..pages)
                    .onSuccess { (guests, hasMore) ->
                        shownFilter = filter
                        _uiState.update {
                            it.copy(
                                // A guest can move to the next page while staff scroll.
                                guests = (kept + guests).distinctBy(CheckInGuestOut::id),
                                hasMore = hasMore,
                                isLoading = false,
                                error = null
                            )
                        }
                    }.onFailure { error ->
                        if (firstPage > 1) pages = firstPage - 1
                        _uiState.update {
                            it.copy(
                                // Guests of an earlier search must not pass for the answer to this one.
                                guests = it.guests.takeIf { shownFilter == filter },
                                isLoading = false,
                                error = error.toApiErrorReason()
                            )
                        }
                    }
            }
    }

    private suspend fun fetchPages(filter: GuestFilter, range: IntRange): Result<Pair<List<CheckInGuestOut>, Boolean>> {
        val guests = mutableListOf<CheckInGuestOut>()
        var hasMore = true
        for (page in range) {
            val rows =
                repository
                    .searchRegistrations(filter, authTokenProvider().orEmpty(), page)
                    .getOrElse { return Result.failure(it) }
            // A server from before this filter ignores it and sends everyone.
            guests += if (filter.show == GuestShow.AWAITING_CHECK_IN) rows.filterNot { it.checked_in } else rows
            hasMore = rows.size == GUEST_PAGE_SIZE
            if (!hasMore) break
        }
        return Result.success(guests to hasMore)
    }
}
