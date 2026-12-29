package be.champagnefestival.android.data.repository

import be.champagnefestival.android.data.api.ChampagneApiService
import be.champagnefestival.android.data.model.CheckInGuestOut
import be.champagnefestival.android.data.model.CheckInLookupRequest
import be.champagnefestival.android.data.model.CheckInOut
import be.champagnefestival.android.data.model.CheckInRequest
import be.champagnefestival.android.data.model.VolunteerCheckInRequest
import be.champagnefestival.android.data.model.VolunteerRegistrationUpdate
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.Json
import retrofit2.HttpException

interface CheckInRepository {
    suspend fun lookupRegistration(id: String, token: String): Result<CheckInGuestOut>

    suspend fun submitCheckIn(id: String, token: String): Result<CheckInOut>

    /** One page of guests, in name order or by best match; a page shorter than [GUEST_PAGE_SIZE] is the last. */
    suspend fun searchRegistrations(
        filter: GuestFilter,
        authToken: String,
        page: Int = 1
    ): Result<List<CheckInGuestOut>>

    /** Loads one registration for a signed-in volunteer who has no QR token for it. */
    suspend fun getRegistration(id: String, authToken: String): Result<CheckInGuestOut>

    suspend fun checkInAsVolunteer(id: String, authToken: String): Result<CheckInOut>

    suspend fun updateRegistration(
        id: String,
        update: VolunteerRegistrationUpdate,
        authToken: String
    ): Result<CheckInGuestOut>
}

const val GUEST_PAGE_SIZE = 50

enum class GuestShow { ALL, AWAITING_CHECK_IN, TO_HAND_OVER }

data class GuestFilter(val query: String = "", val eventId: String? = null, val show: GuestShow = GuestShow.ALL)

@Serializable
private data class ErrorBody(val code: String? = null)

private val errorJson = Json { ignoreUnknownKeys = true }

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
        filter: GuestFilter,
        authToken: String,
        page: Int
    ): Result<List<CheckInGuestOut>> = runApiCall(mapHttpException = ::mapVolunteerRegistrationException) {
        apiService.searchRegistrations(
            auth = bearer(authToken),
            query = filter.query.takeIf { it.isNotBlank() },
            eventId = filter.eventId,
            deliveryState = "pending".takeIf { filter.show == GuestShow.TO_HAND_OVER },
            awaitingCheckIn = true.takeIf { filter.show == GuestShow.AWAITING_CHECK_IN },
            page = page,
            limit = GUEST_PAGE_SIZE
        )
    }

    // There is no volunteer endpoint for a single registration; the search matches on the ID.
    override suspend fun getRegistration(id: String, authToken: String): Result<CheckInGuestOut> =
        searchRegistrations(GuestFilter(query = id), authToken).mapCatching { matches ->
            matches.firstOrNull { it.id == id }
                ?: throw ApiException("Registration not found.", ApiErrorReason.REGISTRATION_NOT_FOUND)
        }

    override suspend fun checkInAsVolunteer(id: String, authToken: String): Result<CheckInOut> =
        runApiCall(mapHttpException = ::mapVolunteerRegistrationException) {
            apiService.checkInAsVolunteer(auth = bearer(authToken), id = id, body = VolunteerCheckInRequest())
        }

    override suspend fun updateRegistration(
        id: String,
        update: VolunteerRegistrationUpdate,
        authToken: String
    ): Result<CheckInGuestOut> = runApiCall(mapHttpException = ::mapVolunteerRegistrationException, maxAttempts = 1) {
        apiService.updateRegistration(auth = bearer(authToken), id = id, body = update)
    }

    /** QR endpoints: a 401 means the scanned token is wrong. */
    private fun mapAuthAwareException(exception: HttpException): Exception = if (exception.code() == 401) {
        UnauthorizedException()
    } else {
        mapRegistrationException(exception)
    }

    private fun mapVolunteerRegistrationException(exception: HttpException): Exception = when (exception.code()) {
        404, 409 -> mapRegistrationException(exception)
        else -> mapVolunteerException(exception)
    }

    /** A check-in can also be refused because of the guest's stamp card, which staff can solve. */
    private fun conflictReason(exception: HttpException): ApiErrorReason {
        val body = exception.response()?.errorBody()?.string().orEmpty()
        val code = runCatching { errorJson.decodeFromString<ErrorBody>(body).code }.getOrNull()
        return when (code) {
            "stamp_reward_pending" -> ApiErrorReason.STAMP_REWARD_PENDING
            "stamp_card_type_not_configured", "stamp_card_type_unavailable" -> ApiErrorReason.STAMP_CARD_NOT_SET_UP
            else -> ApiErrorReason.REGISTRATION_CANCELLED
        }
    }

    private fun mapRegistrationException(exception: HttpException): Exception {
        val reason =
            when (exception.code()) {
                404 -> ApiErrorReason.REGISTRATION_NOT_FOUND
                409 -> conflictReason(exception)
                429 -> ApiErrorReason.RATE_LIMITED
                else -> ApiErrorReason.SERVER_ERROR
            }
        return ApiException(exception.message(), reason, exception)
    }
}

internal fun bearer(token: String): String = "Bearer $token"
