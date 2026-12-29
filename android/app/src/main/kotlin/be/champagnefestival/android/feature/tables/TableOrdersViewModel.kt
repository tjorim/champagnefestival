package be.champagnefestival.android.feature.tables

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import be.champagnefestival.android.data.model.CheckInGuestOut
import be.champagnefestival.android.data.model.DeliveryUpdate
import be.champagnefestival.android.data.model.TableOrders
import be.champagnefestival.android.data.model.VolunteerRegistrationUpdate
import be.champagnefestival.android.data.model.isCancelled
import be.champagnefestival.android.data.model.localizedName
import be.champagnefestival.android.data.model.pendingQuantity
import be.champagnefestival.android.data.repository.ApiErrorReason
import be.champagnefestival.android.data.repository.CheckInRepository
import be.champagnefestival.android.data.repository.TableRepository
import be.champagnefestival.android.data.repository.toApiErrorReason
import be.champagnefestival.android.ui.UiState
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.launch

/** What the guests at one table ordered, for staff who serve it. */
class TableOrdersViewModel(
    private val tableRepository: TableRepository,
    private val checkInRepository: CheckInRepository,
    private val authTokenProvider: () -> String?,
    private val tableId: String
) : ViewModel() {
    private val _uiState = MutableStateFlow<UiState<TableOrders>>(UiState.Loading)
    val uiState: StateFlow<UiState<TableOrders>> = _uiState.asStateFlow()

    private val _isSaving = MutableStateFlow(false)
    val isSaving: StateFlow<Boolean> = _isSaving.asStateFlow()

    /** Why the last delivery was not saved. The orders stay on screen. */
    private val _actionError = MutableStateFlow<ApiErrorReason?>(null)
    val actionError: StateFlow<ApiErrorReason?> = _actionError.asStateFlow()

    fun retry() {
        _uiState.value = UiState.Loading
        refresh()
    }

    fun refresh() {
        if (!_isSaving.value) viewModelScope.launch { fetch() }
    }

    fun deliverAll(guest: CheckInGuestOut) {
        if (_isSaving.value) return
        _isSaving.value = true
        _actionError.value = null
        viewModelScope.launch {
            val update =
                VolunteerRegistrationUpdate(
                    order_items = guest.order_items.map { DeliveryUpdate(it.product_id, it.quantity) }
                )
            checkInRepository
                .updateRegistration(id = guest.id, update = update, authToken = authTokenProvider().orEmpty())
                .onFailure { _actionError.value = it.toApiErrorReason() }
            // Also after a failure: the write may have arrived even though its answer did not.
            fetch()
            _isSaving.value = false
        }
    }

    fun clearActionError() {
        _actionError.value = null
    }

    private suspend fun fetch() {
        tableRepository
            .getTableOrders(tableId = tableId, authToken = authTokenProvider().orEmpty())
            .onSuccess { _uiState.value = UiState.Success(it) }
            .onFailure {
                if (_uiState.value !is UiState.Success) _uiState.value = UiState.Error(it.toApiErrorReason())
            }
    }
}

/** What still has to go to the table, added up over its guests: product name and number of units. */
internal fun TableOrders.toHandOver(language: String): List<Pair<String, Int>> = registrations
    .filterNot { it.isCancelled }
    .flatMap { it.order_items }
    .filter { it.pendingQuantity > 0 }
    .groupBy { it.product_id }
    .values
    .map { items -> items.first().localizedName(language) to items.sumOf { it.pendingQuantity } }
