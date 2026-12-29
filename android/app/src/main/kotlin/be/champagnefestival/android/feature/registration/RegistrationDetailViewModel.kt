package be.champagnefestival.android.feature.registration

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import be.champagnefestival.android.data.model.CheckInGuestOut
import be.champagnefestival.android.data.model.DeliveryUpdate
import be.champagnefestival.android.data.model.VolunteerRegistrationUpdate
import be.champagnefestival.android.data.repository.ApiErrorReason
import be.champagnefestival.android.data.repository.ApiException
import be.champagnefestival.android.data.repository.CheckInRepository
import be.champagnefestival.android.data.repository.toApiErrorReason
import be.champagnefestival.android.ui.UiState
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.launch

/**
 * One guest's registration. With a [token] it is read through the QR endpoint; without one, through the
 * signed-in volunteer's own access. Check-in, wristband and deliveries always use the volunteer's access.
 */
class RegistrationDetailViewModel(
    private val repository: CheckInRepository,
    private val authTokenProvider: () -> String?,
    private val id: String,
    private val token: String? = null
) : ViewModel() {
    private val _uiState = MutableStateFlow<UiState<CheckInGuestOut>>(UiState.Loading)
    val uiState: StateFlow<UiState<CheckInGuestOut>> = _uiState.asStateFlow()

    private val _isSaving = MutableStateFlow(false)
    val isSaving: StateFlow<Boolean> = _isSaving.asStateFlow()

    /** Why the last action failed. The registration itself stays on screen. */
    private val _actionError = MutableStateFlow<ApiErrorReason?>(null)
    val actionError: StateFlow<ApiErrorReason?> = _actionError.asStateFlow()

    init {
        loadRegistration()
    }

    fun loadRegistration() {
        _uiState.value = UiState.Loading
        viewModelScope.launch { fetch().show() }
    }

    fun checkIn() = save { authToken ->
        repository.checkInAsVolunteer(id = id, authToken = authToken).map { it.registration }
    }

    fun issueStrap() = update(VolunteerRegistrationUpdate(strap_issued = true))

    fun setDelivered(productId: String, deliveredQuantity: Int) =
        update(VolunteerRegistrationUpdate(order_items = listOf(DeliveryUpdate(productId, deliveredQuantity))))

    fun clearActionError() {
        _actionError.value = null
    }

    private fun update(update: VolunteerRegistrationUpdate) = save { authToken ->
        repository.updateRegistration(id = id, update = update, authToken = authToken)
    }

    private fun save(action: suspend (String) -> Result<CheckInGuestOut>) {
        // One write at a time: each sends an absolute value based on what is on screen.
        if (_isSaving.value) return
        _isSaving.value = true
        _actionError.value = null
        viewModelScope.launch {
            withAuthToken(action)
                .onSuccess { _uiState.value = UiState.Success(it) }
                .onFailure { error ->
                    _actionError.value = error.toApiErrorReason()
                    // The write may have arrived even though its answer did not: show what the server has.
                    fetch().onSuccess { _uiState.value = UiState.Success(it) }
                }
            _isSaving.value = false
        }
    }

    private suspend fun fetch(): Result<CheckInGuestOut> = if (token != null) {
        repository.lookupRegistration(id = id, token = token)
    } else {
        withAuthToken { authToken -> repository.getRegistration(id = id, authToken = authToken) }
    }

    private suspend fun withAuthToken(action: suspend (String) -> Result<CheckInGuestOut>): Result<CheckInGuestOut> {
        val authToken = authTokenProvider()
        if (authToken.isNullOrBlank()) {
            return Result.failure(ApiException("Not signed in.", ApiErrorReason.SESSION_EXPIRED))
        }
        return action(authToken)
    }

    private fun Result<CheckInGuestOut>.show() {
        _uiState.value = fold(onSuccess = { UiState.Success(it) }, onFailure = { UiState.Error(it.toApiErrorReason()) })
    }
}
