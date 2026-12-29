package be.champagnefestival.android.feature.tables

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import be.champagnefestival.android.data.model.VenuePlan
import be.champagnefestival.android.data.model.VenuePlanLayout
import be.champagnefestival.android.data.repository.TableRepository
import be.champagnefestival.android.data.repository.toApiErrorReason
import be.champagnefestival.android.ui.UiState
import kotlinx.coroutines.Job
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.launch

/** The rooms and tables of an edition. */
class TablesViewModel(private val repository: TableRepository, private val authTokenProvider: () -> String?) :
    ViewModel() {
    private val _uiState = MutableStateFlow<UiState<VenuePlan>>(UiState.Loading)
    val uiState: StateFlow<UiState<VenuePlan>> = _uiState.asStateFlow()

    private var job: Job? = null

    /** Keeps the plan on screen while it loads again, and when that fails. */
    fun load(editionId: String) {
        if (job?.isActive == true) return
        if (_uiState.value is UiState.Error) _uiState.value = UiState.Loading
        job =
            viewModelScope.launch {
                repository
                    .getVenuePlan(editionId = editionId, authToken = authTokenProvider().orEmpty())
                    .onSuccess { _uiState.value = UiState.Success(it) }
                    .onFailure {
                        if (_uiState.value !is UiState.Success) _uiState.value = UiState.Error(it.toApiErrorReason())
                    }
            }
    }
}

/** The layout to open: the one with [tableId], else the first of [eventId], else the first. */
internal fun List<VenuePlanLayout>.initial(tableId: String?, eventId: String?): VenuePlanLayout? =
    firstOrNull { layout -> layout.tables.any { it.id == tableId } }
        ?: firstOrNull { it.event_id == eventId }
        ?: firstOrNull()

/** Table names in the order people count them: T2 comes before T10. */
internal val tableNameOrder: Comparator<String> =
    compareBy<String> { name -> name.takeWhile { !it.isDigit() }.trim().lowercase() }
        .thenBy { name -> name.dropWhile { !it.isDigit() }.takeWhile(Char::isDigit).toBigIntegerOrNull() }
        .thenBy { it }
