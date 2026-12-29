package be.champagnefestival.android.feature.lookup

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import be.champagnefestival.android.data.model.CheckInGuestOut
import be.champagnefestival.android.data.repository.ApiErrorReason
import be.champagnefestival.android.data.repository.CheckInRepository
import be.champagnefestival.android.data.repository.toApiErrorReason
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.launch

sealed class GuestLookupUiState {
    data object Idle : GuestLookupUiState()

    data object Loading : GuestLookupUiState()

    data class Success(val registrations: List<CheckInGuestOut>) : GuestLookupUiState()

    data class Error(val reason: ApiErrorReason) : GuestLookupUiState()
}

class GuestLookupViewModel(private val repository: CheckInRepository, private val authTokenProvider: () -> String?) :
    ViewModel() {
    private val _uiState = MutableStateFlow<GuestLookupUiState>(GuestLookupUiState.Idle)
    val uiState: StateFlow<GuestLookupUiState> = _uiState.asStateFlow()

    private var searchJob: Job? = null

    private var lastQuery = ""

    fun search(query: String) {
        searchJob?.cancel()
        lastQuery = query
        if (query.isBlank()) {
            _uiState.value = GuestLookupUiState.Idle
            return
        }
        searchJob =
            viewModelScope.launch {
                delay(300)
                _uiState.value = GuestLookupUiState.Loading
                runSearch(query)
            }
    }

    /** Repeats the current search without hiding its results. */
    fun refresh() {
        if (_uiState.value !is GuestLookupUiState.Success) return
        searchJob?.cancel()
        searchJob = viewModelScope.launch { runSearch(lastQuery) }
    }

    private suspend fun runSearch(query: String) {
        val authToken = authTokenProvider()
        if (authToken.isNullOrBlank()) {
            _uiState.value = GuestLookupUiState.Error(ApiErrorReason.SESSION_EXPIRED)
            return
        }

        repository
            .searchRegistrations(query = query, eventId = null, authToken = authToken)
            .onSuccess { _uiState.value = GuestLookupUiState.Success(it) }
            .onFailure { _uiState.value = GuestLookupUiState.Error(it.toApiErrorReason()) }
    }
}
