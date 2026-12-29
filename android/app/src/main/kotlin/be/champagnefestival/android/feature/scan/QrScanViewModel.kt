package be.champagnefestival.android.feature.scan

import androidx.lifecycle.ViewModel
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow

class QrScanViewModel(private val clock: () -> Long = System::currentTimeMillis) : ViewModel() {
    private val _errorMessage = MutableStateFlow<String?>(null)
    val errorMessage: StateFlow<String?> = _errorMessage.asStateFlow()

    private var lastInvalidPayload: String? = null
    private var lastAcceptedPayload: String? = null
    private var lastAcceptedSeenAtMillis = 0L

    fun reportError(message: String) {
        _errorMessage.value = message
    }

    /** The scanner is back on screen, possibly still pointed at the code it just accepted. */
    fun onScannerShown() {
        lastAcceptedSeenAtMillis = clock()
    }

    /**
     * Returns the registration in [rawValue], or null when there is nothing to act on. A code that was
     * just accepted is ignored until it has been out of view for [RESCAN_GAP_MILLIS]; otherwise the same
     * guest would be checked in again each time the result screen returns to the scanner.
     */
    fun parseQrPayload(rawValue: String, invalidPayloadMessage: String): CheckInQrPayload? {
        if (rawValue == lastAcceptedPayload) {
            val now = clock()
            val stillInView = now - lastAcceptedSeenAtMillis < RESCAN_GAP_MILLIS
            lastAcceptedSeenAtMillis = now
            if (stillInView) return null
        }
        val payload = CheckInQrPayload.parse(rawValue)
        if (payload != null) {
            _errorMessage.value = null
            lastInvalidPayload = null
            lastAcceptedPayload = rawValue
            lastAcceptedSeenAtMillis = clock()
        } else if (lastInvalidPayload != rawValue) {
            lastInvalidPayload = rawValue
            _errorMessage.value = invalidPayloadMessage
        }
        return payload
    }

    fun clearError() {
        _errorMessage.value = null
    }

    companion object {
        const val RESCAN_GAP_MILLIS = 3_000L
    }
}
