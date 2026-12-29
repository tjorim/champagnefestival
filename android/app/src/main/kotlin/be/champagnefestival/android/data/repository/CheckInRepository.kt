package be.champagnefestival.android.data.repository

import be.champagnefestival.android.data.api.ChampagneApiService
import be.champagnefestival.android.data.model.CheckInGuestOut
import be.champagnefestival.android.data.model.CheckInLookupRequest
import be.champagnefestival.android.data.model.CheckInOut
import be.champagnefestival.android.data.model.CheckInRequest
import be.champagnefestival.android.data.model.VolunteerCheckInRequest
import be.champagnefestival.android.data.model.VolunteerRegistrationUpdate
import retrofit2.HttpException

interface CheckInRepository {
    suspend fun lookupRegistration(id: String, token: String): Result<CheckInGuestOut>

    suspend fun submitCheckIn(id: String, token: String): Result<CheckInOut>

    suspend fun searchRegistrations(query: String, eventId: String?, authToken: String): Result<List<CheckInGuestOut>>

    /** Loads one registration for a signed-in volunteer who has no QR token for it. */
    suspend fun getRegistration(id: String, authToken: String): Result<CheckInGuestOut>

    suspend fun checkInAsVolunteer(id: String, authToken: String): Result<CheckInOut>

    suspend fun updateRegistration(
        id: String,
        update: VolunteerRegistrationUpdate,
        authToken: String
    ): Result<CheckInGuestOut>
}

class DefaultCheckInRepository(private val apiService: ChampagneApiService) : CheckInRepository {
    override suspend fun lookupRegistration(id: String, token: String): Result<CheckInGuestOut> =
        runApiCall(mapHttpException = ::mapAuthAwareException) {
            apiService.lookupCheckIn(id = id, body = CheckInLookupRequest(token))
        }

    override suspend fun submitCheckIn(id: String, token: String): Result<CheckInOut> =
        runApiCall(mapHttpException = ::mapAuthAwareException) {
            apiService.submitCheckIn(id = id, body = CheckInRequest(token = token))
        }

    override suspend fun searchRegistrations(
        query: String,
        eventId: String?,
        authToken: String
    ): Result<List<CheckInGuestOut>> = runApiCall(mapHttpException = ::mapVolunteerException) {
        apiService.searchRegistrations(
            auth = bearer(authToken),
            query = query.takeIf { it.isNotBlank() },
            eventId = eventId?.takeIf { it.isNotBlank() }
        )
    }

    // There is no volunteer endpoint for a single registration; the search matches on the ID.
    override suspend fun getRegistration(id: String, authToken: String): Result<CheckInGuestOut> =
        searchRegistrations(query = id, eventId = null, authToken = authToken).mapCatching { matches ->
            matches.firstOrNull { it.id == id }
                ?: throw ApiException("Registration not found.", ApiErrorReason.REGISTRATION_NOT_FOUND)
        }

    override suspend fun checkInAsVolunteer(id: String, authToken: String): Result<CheckInOut> =
        runApiCall(mapHttpException = ::mapVolunteerException) {
            apiService.checkInAsVolunteer(auth = bearer(authToken), id = id, body = VolunteerCheckInRequest())
        }

    override suspend fun updateRegistration(
        id: String,
        update: VolunteerRegistrationUpdate,
        authToken: String
    ): Result<CheckInGuestOut> = runApiCall(mapHttpException = ::mapVolunteerException, maxAttempts = 1) {
        apiService.updateRegistration(auth = bearer(authToken), id = id, body = update)
    }

    /** QR endpoints: a 401 means the scanned token is wrong. */
    private fun mapAuthAwareException(exception: HttpException): Exception = if (exception.code() == 401) {
        UnauthorizedException()
    } else {
        mapRegistrationException(exception)
    }

    /** Signed-in endpoints: a 401 means the volunteer's own session ended. */
    private fun mapVolunteerException(exception: HttpException): Exception = when (exception.code()) {
        401 -> ApiException(exception.message(), ApiErrorReason.SESSION_EXPIRED, exception)
        403 -> ApiException(exception.message(), ApiErrorReason.FORBIDDEN, exception)
        else -> mapRegistrationException(exception)
    }

    private fun mapRegistrationException(exception: HttpException): Exception {
        val reason =
            when (exception.code()) {
                404 -> ApiErrorReason.REGISTRATION_NOT_FOUND
                409 -> ApiErrorReason.REGISTRATION_CANCELLED
                else -> ApiErrorReason.SERVER_ERROR
            }
        return ApiException(exception.message(), reason, exception)
    }
}

private fun bearer(token: String): String = "Bearer $token"
