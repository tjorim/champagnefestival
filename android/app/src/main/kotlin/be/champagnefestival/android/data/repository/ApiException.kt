package be.champagnefestival.android.data.repository

import be.champagnefestival.android.core.network.retryWithBackoff
import java.io.IOException
import javax.net.ssl.SSLPeerUnverifiedException
import kotlinx.coroutines.CancellationException
import net.openid.appauth.AuthorizationException
import retrofit2.HttpException

enum class ApiErrorReason {
    NETWORK_UNAVAILABLE,
    CERTIFICATE_UNTRUSTED,
    UNAUTHORIZED,
    SESSION_EXPIRED,
    FORBIDDEN,
    REGISTRATION_CANCELLED,
    REGISTRATION_NOT_FOUND,
    STAMP_REWARD_PENDING,
    STAMP_CARD_NOT_SET_UP,
    TABLE_NOT_FOUND,
    NOT_FOUND,
    RATE_LIMITED,
    SERVER_ERROR,
    UNKNOWN
}

class ApiException(message: String, val reason: ApiErrorReason, cause: Throwable? = null) : Exception(message, cause)

class UnauthorizedException : Exception("You are not authorized to perform this action.")

/** Signed-in endpoints: a 401 means the volunteer's own session ended. */
fun mapVolunteerException(exception: HttpException): Exception {
    val reason =
        when (exception.code()) {
            401 -> ApiErrorReason.SESSION_EXPIRED
            403 -> ApiErrorReason.FORBIDDEN
            404 -> ApiErrorReason.NOT_FOUND
            429 -> ApiErrorReason.RATE_LIMITED
            else -> ApiErrorReason.SERVER_ERROR
        }
    return ApiException(exception.message(), reason, exception)
}

/**
 * Classifies any failure surfaced by a repository call, whether it was wrapped by
 * [runApiCall] into an [ApiException] or bubbled up unwrapped (e.g. from [AuthManager]'s
 * OIDC calls), so UI layers can map it to a localized message without inspecting raw
 * exception messages.
 */
fun Throwable.toApiErrorReason(): ApiErrorReason = when (this) {
    is UnauthorizedException -> ApiErrorReason.UNAUTHORIZED
    is ApiException -> reason
    is SSLPeerUnverifiedException -> ApiErrorReason.CERTIFICATE_UNTRUSTED
    is IOException -> ApiErrorReason.NETWORK_UNAVAILABLE
    // AppAuth wraps a failed connection to the sign-in server.
    is AuthorizationException ->
        if (cause is IOException) ApiErrorReason.NETWORK_UNAVAILABLE else ApiErrorReason.UNKNOWN
    else -> ApiErrorReason.UNKNOWN
}

suspend fun <T> runApiCall(
    mapHttpException: (HttpException) -> Exception = {
        ApiException(it.message(), ApiErrorReason.SERVER_ERROR, it)
    },
    // Writes that are not retry safe (docs/retry-safety.md) pass 1.
    maxAttempts: Int = 3,
    block: suspend () -> T
): Result<T> = try {
    Result.success(retryWithBackoff(maxAttempts = maxAttempts) { block() })
} catch (exception: HttpException) {
    Result.failure(mapHttpException(exception))
} catch (exception: SSLPeerUnverifiedException) {
    Result.failure(
        ApiException(
            "The server's certificate could not be verified. Please update the app.",
            ApiErrorReason.CERTIFICATE_UNTRUSTED,
            exception
        )
    )
} catch (exception: IOException) {
    Result.failure(
        ApiException(
            "Unable to reach the server. Check your connection and try again.",
            ApiErrorReason.NETWORK_UNAVAILABLE,
            exception
        )
    )
} catch (exception: CancellationException) {
    throw exception
} catch (exception: Exception) {
    Result.failure(ApiException(exception.message ?: "Something went wrong.", ApiErrorReason.UNKNOWN, exception))
}
