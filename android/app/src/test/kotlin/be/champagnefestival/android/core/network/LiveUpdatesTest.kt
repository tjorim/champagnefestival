package be.champagnefestival.android.core.network

import java.util.concurrent.TimeUnit
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.cancel
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.flow.take
import kotlinx.coroutines.flow.toList
import kotlinx.coroutines.runBlocking
import kotlinx.coroutines.withTimeout
import kotlinx.coroutines.withTimeoutOrNull
import mockwebserver3.MockResponse
import mockwebserver3.MockWebServer
import okhttp3.OkHttpClient
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Before
import org.junit.Test

class LiveUpdatesTest {
    private val server = MockWebServer()
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.IO)
    private val ready = "event: ready\ndata: {\"ok\":true}\n\n"
    private val invalidate = "event: invalidate\ndata: {}\n\n"

    @Before
    fun setUp() = server.start()

    @After
    fun tearDown() {
        scope.cancel()
        server.close()
    }

    private fun updates(isOnline: Boolean = true) = LiveUpdates(
        client = OkHttpClient(),
        streamUrl = server.url("/api/live/stream").toString(),
        isOnline = MutableStateFlow(isOnline),
        authTokenProvider = { "jwt" },
        scope = scope,
        minGapMillis = 10
    )

    private fun stream(body: String) =
        MockResponse.Builder().addHeader("Content-Type", "text/event-stream").body(body).build()

    @Test
    fun `an invalidation is a change, and so is a new connection after a lost one`() = runBlocking {
        server.enqueue(stream(ready + ": keepalive\n\n" + invalidate))
        server.enqueue(stream(ready))

        val changes = withTimeout(10_000) { updates().changes.take(2).toList() }

        assertEquals(2, changes.size)
        assertEquals("Bearer jwt", server.takeRequest(1, TimeUnit.SECONDS)?.headers?.get("Authorization"))
        assertEquals(2, server.requestCount)
    }

    @Test
    fun `the first connection is not a change`() = runBlocking {
        server.enqueue(stream(ready))

        assertNull(withTimeoutOrNull(1_000) { updates().changes.first() })
    }

    @Test
    fun `nothing is requested while offline`() = runBlocking {
        withTimeoutOrNull(300) { updates(isOnline = false).changes.first() }

        assertEquals(0, server.requestCount)
    }
}
