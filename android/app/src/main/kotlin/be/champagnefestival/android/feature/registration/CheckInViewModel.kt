package be.champagnefestival.android.feature.registration

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import be.champagnefestival.android.core.network.ConnectivityObserver
import be.champagnefestival.android.core.storage.PendingCheckInStore
import be.champagnefestival.android.data.model.CheckInGuestOut
import be.champagnefestival.android.data.model.PendingCheckIn
import be.champagnefestival.android.data.model.StampProgress
import be.champagnefestival.android.data.repository.ApiErrorReason
import be.champagnefestival.android.data.repository.CheckInRepository
import be.champagnefestival.android.data.repository.toApiErrorReason
import be.champagnefestival.android.feature.scan.CheckInQrPayload
import kotlinx.coroutines.Job
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.launch

sealed class CheckInUiState {
    /** Ready for the next guest. */
    data object Idle : CheckInUiState()

    data object Loading : CheckInUiState()

    data class Success(
        val registration: CheckInGuestOut,
        val alreadyCheckedIn: Boolean,
        val stampProgress: StampProgress? = null
    ) : CheckInUiState()

    /** Saved locally because the device is offline; will submit automatically once reconnected. */
    data object Queued : CheckInUiState()

    data class Error(val reason: ApiErrorReason) : CheckInUiState()
}

/** Checks in one scanned guest after the other. */
class CheckInViewModel(
    private val repository: CheckInRepository,
    private val connectivityObserver: ConnectivityObserver,
    private val pendingCheckInStore: PendingCheckInStore
) : ViewModel() {
    private val _uiState = MutableStateFlow<CheckInUiState>(CheckInUiState.Idle)
    val uiState: StateFlow<CheckInUiState> = _uiState.asStateFlow()

    private var guest: CheckInQrPayload? = null
    private var job: Job? = null

    /** Does nothing while the previous guest is still on screen. */
    fun checkIn(guest: CheckInQrPayload) {
        if (_uiState.value != CheckInUiState.Idle) return
        this.guest = guest
        submit(guest)
    }

    fun retry() {
        if (_uiState.value is CheckInUiState.Error) guest?.let(::submit)
    }

    fun dismiss() {
        job?.cancel()
        _uiState.value = CheckInUiState.Idle
    }

    private fun submit(guest: CheckInQrPayload) {
        _uiState.value = CheckInUiState.Loading
        job =
            viewModelScope.launch {
                if (!connectivityObserver.isOnline.value) {
                    queueOffline(guest)
                    return@launch
                }
                repository
                    .submitCheckIn(id = guest.registrationId, token = guest.token)
                    .onSuccess {
                        _uiState.value =
                            CheckInUiState.Success(it.registration, it.already_checked_in, it.stamp_progress)
                    }.onFailure { error ->
                        val reason = error.toApiErrorReason()
                        if (reason == ApiErrorReason.NETWORK_UNAVAILABLE) {
                            queueOffline(guest)
                        } else {
                            _uiState.value = CheckInUiState.Error(reason)
                        }
                    }
            }
    }

    private suspend fun queueOffline(guest: CheckInQrPayload) {
        pendingCheckInStore.enqueue(
            PendingCheckIn(
                id = guest.registrationId,
                token = guest.token,
                queuedAtEpochMillis = System.currentTimeMillis()
            )
        )
        _uiState.value = CheckInUiState.Queued
    }
}
