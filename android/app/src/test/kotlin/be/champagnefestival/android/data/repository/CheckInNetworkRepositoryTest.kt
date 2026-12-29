package be.champagnefestival.android.data.repository

import be.champagnefestival.android.core.network.ApiServiceFactory
import be.champagnefestival.android.data.model.VolunteerRegistrationUpdate
import kotlinx.coroutines.test.runTest
import mockwebserver3.MockResponse
import mockwebserver3.MockWebServer
import okhttp3.OkHttpClient
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test

class CheckInNetworkRepositoryTest {
    private lateinit var server: MockWebServer
    private lateinit var repository: DefaultCheckInRepository

    @Before
    fun setUp() {
        server = MockWebServer()
        server.start()
        val apiService =
            ApiServiceFactory.create(
                baseUrl = server.url("/").toString(),
                client = OkHttpClient()
            )
        repository = DefaultCheckInRepository(apiService)
    }

    @After
    fun tearDown() {
        server.close()
    }

    @Test
    fun `lookupRegistration posts token and decodes registration`() = runTest {
        server.enqueue(MockResponse.Builder().body(sampleRegistrationJson()).build())

        val result = repository.lookupRegistration("reg-1", "qr-token")

        assertTrue(result.isSuccess)
        assertEquals("Jane Doe", result.getOrNull()?.name)
        assertEquals(2, result.getOrNull()?.guest_count)

        val request = server.takeRequest()
        assertEquals("POST", request.method)
        assertEquals("/api/check-in/reg-1/lookup", request.url.encodedPath)
        assertEquals("{\"token\":\"qr-token\"}", request.body?.utf8())
    }

    @Test
    fun `searchRegistrations sends bearer auth and query filters`() = runTest {
        server.enqueue(MockResponse.Builder().body("[${sampleRegistrationJson()}]").build())

        val result =
            repository.searchRegistrations(
                filter = GuestFilter(query = "jane", eventId = "event-1", show = GuestShow.AWAITING_CHECK_IN),
                authToken = "access-token",
                page = 2
            )

        assertTrue(result.isSuccess)
        assertEquals(1, result.getOrNull()?.size)

        val request = server.takeRequest()
        assertEquals("GET", request.method)
        assertEquals("Bearer access-token", request.headers["Authorization"])
        assertEquals("jane", request.url.queryParameter("q"))
        assertEquals("event-1", request.url.queryParameter("event_id"))
        assertEquals("true", request.url.queryParameter("awaiting_check_in"))
        assertEquals(null, request.url.queryParameter("delivery_state"))
        assertEquals("2", request.url.queryParameter("page"))
        assertEquals(GUEST_PAGE_SIZE.toString(), request.url.queryParameter("limit"))
    }

    @Test
    fun `submitCheckIn maps server errors to repository failure`() = runTest {
        server.enqueue(
            MockResponse
                .Builder()
                .code(500)
                .body("{\"detail\":\"boom\"}")
                .build()
        )

        val result = repository.submitCheckIn("reg-1", "qr-token")

        assertTrue(result.isFailure)
        assertTrue(result.exceptionOrNull() is ApiException)
    }

    @Test
    fun `volunteer check-in uses the session instead of a QR token`() = runTest {
        server.enqueue(
            MockResponse
                .Builder()
                .body("{\"registration\":${sampleRegistrationJson()},\"already_checked_in\":false}")
                .build()
        )

        val result = repository.checkInAsVolunteer("reg-1", "access-token")

        assertTrue(result.isSuccess)
        val request = server.takeRequest()
        assertEquals("POST", request.method)
        assertEquals("/api/volunteer/registrations/reg-1/check-in", request.url.encodedPath)
        assertEquals("Bearer access-token", request.headers["Authorization"])
    }

    @Test
    fun `updateRegistration sends only the changed fields`() = runTest {
        server.enqueue(MockResponse.Builder().body(sampleRegistrationJson()).build())

        repository.updateRegistration("reg-1", VolunteerRegistrationUpdate(strap_issued = true), "access-token")

        val request = server.takeRequest()
        assertEquals("PUT", request.method)
        assertEquals("/api/volunteer/registrations/reg-1", request.url.encodedPath)
        assertEquals("{\"strap_issued\":true}", request.body?.utf8())
    }

    @Test
    fun `getRegistration returns only the exact registration`() = runTest {
        server.enqueue(MockResponse.Builder().body("[${sampleRegistrationJson()}]").build())
        server.enqueue(MockResponse.Builder().body("[${sampleRegistrationJson()}]").build())

        assertEquals("reg-1", repository.getRegistration("reg-1", "access-token").getOrNull()?.id)
        assertEquals(
            ApiErrorReason.REGISTRATION_NOT_FOUND,
            repository.getRegistration("reg", "access-token").exceptionOrNull()?.toApiErrorReason()
        )
    }

    @Test
    fun `refusals name their cause`() = runTest {
        suspend fun reasonFor(code: Int, body: String = "", call: suspend () -> Result<*>): ApiErrorReason? {
            server.enqueue(MockResponse.Builder().code(code).body(body).build())
            return call().exceptionOrNull()?.toApiErrorReason()
        }

        assertEquals(ApiErrorReason.UNAUTHORIZED, reasonFor(401) { repository.submitCheckIn("reg-1", "qr") })
        assertEquals(ApiErrorReason.REGISTRATION_CANCELLED, reasonFor(409) { repository.submitCheckIn("reg-1", "qr") })
        assertEquals(ApiErrorReason.SESSION_EXPIRED, reasonFor(401) { repository.checkInAsVolunteer("reg-1", "jwt") })
        assertEquals(ApiErrorReason.FORBIDDEN, reasonFor(403) { repository.checkInAsVolunteer("reg-1", "jwt") })

        val reward = """{"detail":"Hand out the reward.","code":"stamp_reward_pending"}"""
        val cardType = """{"detail":"Configure a type.","code":"stamp_card_type_not_configured"}"""
        assertEquals(
            ApiErrorReason.STAMP_REWARD_PENDING,
            reasonFor(409, reward) { repository.submitCheckIn("reg-1", "qr") }
        )
        assertEquals(
            ApiErrorReason.STAMP_CARD_NOT_SET_UP,
            reasonFor(409, cardType) { repository.checkInAsVolunteer("reg-1", "jwt") }
        )
    }

    private fun sampleRegistrationJson(): String =
        """
        {
          "id":"reg-1",
          "name":"Jane Doe",
          "event_id":"event-1",
          "event_title":"Friday Tasting",
          "guest_count":2,
          "status":"confirmed",
          "checked_in":false,
          "strap_issued":false
        }
        """.trimIndent()
}
