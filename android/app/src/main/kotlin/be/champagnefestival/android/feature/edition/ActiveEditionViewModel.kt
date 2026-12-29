package be.champagnefestival.android.feature.edition

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import be.champagnefestival.android.data.model.EditionOut
import be.champagnefestival.android.data.model.EventCheckInStats
import be.champagnefestival.android.data.repository.ApiErrorReason
import be.champagnefestival.android.data.repository.EditionRepository
import be.champagnefestival.android.data.repository.toApiErrorReason
import be.champagnefestival.android.ui.UiState
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.launch

class ActiveEditionViewModel(private val repository: EditionRepository, private val authTokenProvider: () -> String?) :
    ViewModel() {
    private val _uiState = MutableStateFlow<UiState<EditionOut>>(UiState.Loading)
    val uiState: StateFlow<UiState<EditionOut>> = _uiState.asStateFlow()

    private val _checkInStats = MutableStateFlow<Map<String, EventCheckInStats>>(emptyMap())
    val checkInStats: StateFlow<Map<String, EventCheckInStats>> = _checkInStats.asStateFlow()

    private val _isRefreshing = MutableStateFlow(false)
    val isRefreshing: StateFlow<Boolean> = _isRefreshing.asStateFlow()

    init {
        loadActiveEdition()
    }

    /** Reloads without clearing the screen, so the check-in counts are current after a scan session. */
    fun refresh() {
        if (_uiState.value !is UiState.Loading) load()
    }

    /** A change on the server concerns the counts, not the program. */
    fun refreshStats() {
        (_uiState.value as? UiState.Success)?.let { loadCheckInStats(it.data.id) }
    }

    /** [refresh] on request of the user, who should see that it runs. */
    fun pullToRefresh() {
        _isRefreshing.value = true
        load()
    }

    fun loadActiveEdition() {
        _uiState.value = UiState.Loading
        _checkInStats.value = emptyMap()
        load()
    }

    private fun load() {
        viewModelScope.launch {
            repository
                .getActiveEdition()
                .onSuccess { edition ->
                    _uiState.value = UiState.Success(edition)
                    loadCheckInStats(edition.id)
                }.onFailure {
                    val reason = it.toApiErrorReason()
                    // Keep showing the programme when only a refresh fails.
                    if (_uiState.value !is UiState.Success || reason == ApiErrorReason.NOT_FOUND) {
                        _uiState.value = UiState.Error(reason)
                    }
                }
            _isRefreshing.value = false
        }
    }

    /**
     * Live check-in progress per event, e.g. for a "142 / 300 checked in" display. Best-effort:
     * failures are swallowed rather than surfaced, since this is supplementary information and
     * shouldn't block the rest of the edition screen from working.
     */
    private fun loadCheckInStats(editionId: String) {
        val authToken = authTokenProvider() ?: return
        viewModelScope.launch {
            repository
                .getCheckInStats(editionId = editionId, authToken = authToken)
                .onSuccess { stats -> _checkInStats.value = stats.associateBy { it.event_id } }
        }
    }
}
