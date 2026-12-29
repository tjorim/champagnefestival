package be.champagnefestival.android.core.session

import be.champagnefestival.android.core.network.ConnectivityObserver
import be.champagnefestival.android.core.storage.PendingCheckInStore
import be.champagnefestival.android.data.repository.ApiErrorReason
import be.champagnefestival.android.data.repository.CheckInRepository
import be.champagnefestival.android.data.repository.toApiErrorReason
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.collectLatest
import kotlinx.coroutines.flow.combine
import kotlinx.coroutines.flow.distinctUntilChanged
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch

/**
 * Drains [PendingCheckInStore] while the device is online, so a check-in saved while the server
 * was out of reach gets submitted without staff needing to rescan the code. Keeps retrying
 * at [RETRY_INTERVAL_MILLIS], because a server outage does not show up as lost connectivity.
 */
class CheckInSyncManager(
    connectivityObserver: ConnectivityObserver,
    private val pendingCheckInStore: PendingCheckInStore,
    private val checkInRepository: CheckInRepository,
    applicationScope: CoroutineScope
) {
    private val _refusedCount = MutableStateFlow(0)

    /** Saved check-ins the server refused for good, until staff acknowledge them. */
    val refusedCount: StateFlow<Int> = _refusedCount.asStateFlow()

    init {
        applicationScope.launch {
            combine(connectivityObserver.isOnline, pendingCheckInStore.pending) { isOnline, pending ->
                isOnline && pending.isNotEmpty()
            }.distinctUntilChanged()
                .collectLatest { hasWork ->
                    while (hasWork) {
                        syncPending()
                        delay(RETRY_INTERVAL_MILLIS)
                    }
                }
        }
    }

    fun acknowledgeRefused() {
        _refusedCount.value = 0
    }

    suspend fun syncPending() {
        pendingCheckInStore.pending.value.forEach { item ->
            checkInRepository.submitCheckIn(id = item.id, token = item.token).fold(
                onSuccess = { pendingCheckInStore.remove(item.id) },
                onFailure = { error ->
                    // Retrying can't succeed for these, but staff let the guest in, so tell them.
                    if (error.toApiErrorReason() in PERMANENT_FAILURES) {
                        _refusedCount.update { it + 1 }
                        pendingCheckInStore.remove(item.id)
                    }
                }
            )
        }
    }

    companion object {
        const val RETRY_INTERVAL_MILLIS = 30_000L

        private val PERMANENT_FAILURES =
            setOf(
                ApiErrorReason.UNAUTHORIZED,
                ApiErrorReason.REGISTRATION_CANCELLED,
                ApiErrorReason.REGISTRATION_NOT_FOUND
            )
    }
}
