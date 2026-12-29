package be.champagnefestival.android.ui.components

import androidx.annotation.StringRes
import be.champagnefestival.android.R
import be.champagnefestival.android.data.repository.ApiErrorReason

@StringRes
fun ApiErrorReason.toStringRes(): Int = when (this) {
    ApiErrorReason.NETWORK_UNAVAILABLE -> R.string.error_network_unavailable
    ApiErrorReason.CERTIFICATE_UNTRUSTED -> R.string.error_certificate_untrusted
    ApiErrorReason.UNAUTHORIZED -> R.string.error_unauthorized
    ApiErrorReason.SESSION_EXPIRED -> R.string.error_session_expired
    ApiErrorReason.FORBIDDEN -> R.string.error_forbidden
    ApiErrorReason.REGISTRATION_CANCELLED -> R.string.error_registration_cancelled
    ApiErrorReason.REGISTRATION_NOT_FOUND -> R.string.error_registration_not_found
    ApiErrorReason.NOT_FOUND -> R.string.error_no_active_edition
    ApiErrorReason.SERVER_ERROR -> R.string.error_server
    ApiErrorReason.UNKNOWN -> R.string.error_unknown
}
