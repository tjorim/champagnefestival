package be.champagnefestival.android.data.api

import be.champagnefestival.android.data.model.CheckInGuestOut
import be.champagnefestival.android.data.model.CheckInLookupRequest
import be.champagnefestival.android.data.model.CheckInOut
import be.champagnefestival.android.data.model.CheckInRequest
import be.champagnefestival.android.data.model.EditionOut
import be.champagnefestival.android.data.model.EventCheckInStats
import be.champagnefestival.android.data.model.EventSummary
import be.champagnefestival.android.data.model.TableOrders
import be.champagnefestival.android.data.model.VenuePlan
import be.champagnefestival.android.data.model.VolunteerCheckInRequest
import be.champagnefestival.android.data.model.VolunteerRegistrationUpdate
import retrofit2.http.Body
import retrofit2.http.GET
import retrofit2.http.Header
import retrofit2.http.POST
import retrofit2.http.PUT
import retrofit2.http.Path
import retrofit2.http.Query

interface ChampagneApiService {
    // Without a type: volunteers also work at the Bourse and the capsule exchange, unlike the website's home page.
    @GET("api/editions/active")
    suspend fun getActiveEdition(@Query("locale") locale: String? = null): EditionOut

    @GET("api/events")
    suspend fun getEvents(
        @Header("Authorization") auth: String,
        @Query("edition_id") editionId: String? = null
    ): List<EventSummary>

    @GET("api/events/checkin-stats")
    suspend fun getCheckInStats(
        @Header("Authorization") auth: String,
        @Query("edition_id") editionId: String? = null
    ): List<EventCheckInStats>

    @POST("api/check-in/{id}/lookup")
    suspend fun lookupCheckIn(@Path("id") id: String, @Body body: CheckInLookupRequest): CheckInGuestOut

    @POST("api/check-in/{id}")
    suspend fun submitCheckIn(@Path("id") id: String, @Body body: CheckInRequest): CheckInOut

    @Suppress("LongParameterList") // One per query parameter.
    @GET("api/volunteer/registrations")
    suspend fun searchRegistrations(
        @Header("Authorization") auth: String,
        @Query("q") query: String?,
        @Query("event_id") eventId: String?,
        @Query("delivery_state") deliveryState: String?,
        @Query("awaiting_check_in") awaitingCheckIn: Boolean?,
        @Query("page") page: Int,
        @Query("limit") limit: Int
    ): List<CheckInGuestOut>

    @GET("api/volunteer/table-orders")
    suspend fun getTableOrders(@Header("Authorization") auth: String, @Query("table_id") tableId: String): TableOrders

    @GET("api/venue-plan/{editionId}")
    suspend fun getVenuePlan(@Header("Authorization") auth: String, @Path("editionId") editionId: String): VenuePlan

    @POST("api/volunteer/registrations/{id}/check-in")
    suspend fun checkInAsVolunteer(
        @Header("Authorization") auth: String,
        @Path("id") id: String,
        @Body body: VolunteerCheckInRequest
    ): CheckInOut

    @PUT("api/volunteer/registrations/{id}")
    suspend fun updateRegistration(
        @Header("Authorization") auth: String,
        @Path("id") id: String,
        @Body body: VolunteerRegistrationUpdate
    ): CheckInGuestOut
}
