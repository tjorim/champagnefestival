package be.champagnefestival.android.feature.registration

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import be.champagnefestival.android.data.model.CheckInGuestOut
import be.champagnefestival.android.data.model.DeliveryUpdate
import be.champagnefestival.android.data.model.OrderItem
import be.champagnefestival.android.data.model.StampProgress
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
 * One guest's registration. With a [token] it is read and checked in through the QR endpoints; without one,
 * through the signed-in volunteer's own access. Wristband and deliveries always use the volunteer's access.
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

    /** The guest's loyalty card, known only right after a check-in on this screen. */
    private val _stampProgress = MutableStateFlow<StampProgress?>(null)
    val stampProgress: StateFlow<StampProgress?> = _stampProgress.asStateFlow()

    init {
        loadRegistration()
    }

    fun loadRegistration() {
        _uiState.value = UiState.Loading
        viewModelScope.launch { fetch().show() }
    }

    /** Reloads without clearing the screen, for changes made on another device. */
    fun refresh() {
        if (_uiState.value !is UiState.Success || _isSaving.value) return
        viewModelScope.launch {
            // A write that started meanwhile has a newer answer than this one.
            fetch().onSuccess { if (!_isSaving.value) _uiState.value = UiState.Success(it) }
        }
    }

    fun checkIn() = save {
        val result =
            if (token != null) {
                repository.submitCheckIn(id = id, token = token)
            } else {
                withAuthToken { authToken -> repository.checkInAsVolunteer(id = id, authToken = authToken) }
            }
        result.map {
            _stampProgress.value = it.stamp_progress
            it.registration
        }
    }

    fun issueStrap() = update(VolunteerRegistrationUpdate(strap_issued = true))

    fun setDelivered(productId: String, deliveredQuantity: Int) =
        update(VolunteerRegistrationUpdate(order_items = listOf(DeliveryUpdate(productId, deliveredQuantity))))

    fun deliverAll(items: List<OrderItem>) =
        update(VolunteerRegistrationUpdate(order_items = items.map { DeliveryUpdate(it.product_id, it.quantity) }))

    fun clearActionError() {
        _actionError.value = null
    }

    private fun update(update: VolunteerRegistrationUpdate) = save {
        withAuthToken { authToken -> repository.updateRegistration(id = id, update = update, authToken = authToken) }
    }

    private fun save(action: suspend () -> Result<CheckInGuestOut>) {
        // One write at a time: each sends an absolute value based on what is on screen.
        if (_isSaving.value) return
        _isSaving.value = true
        _actionError.value = null
        viewModelScope.launch {
            action()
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

    private suspend fun <T> withAuthToken(action: suspend (String) -> Result<T>): Result<T> {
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
