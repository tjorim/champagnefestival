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
    ApiErrorReason.STAMP_REWARD_PENDING -> R.string.error_stamp_reward_pending
    ApiErrorReason.STAMP_CARD_NOT_SET_UP -> R.string.error_stamp_card_not_set_up
    ApiErrorReason.NOT_FOUND -> R.string.error_no_active_edition
    ApiErrorReason.TABLE_NOT_FOUND -> R.string.error_table_not_found
    ApiErrorReason.RATE_LIMITED -> R.string.error_rate_limited
    ApiErrorReason.SERVER_ERROR -> R.string.error_server
    ApiErrorReason.UNKNOWN -> R.string.error_unknown
}
