package be.champagnefestival.android.core.network

import java.io.IOException
import java.util.concurrent.TimeUnit
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.channels.awaitClose
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.SharedFlow
import kotlinx.coroutines.flow.SharingStarted
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.callbackFlow
import kotlinx.coroutines.flow.catch
import kotlinx.coroutines.flow.conflate
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.flow.flow
import kotlinx.coroutines.flow.shareIn
import kotlinx.coroutines.flow.transform
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.Response
import okhttp3.sse.EventSource
import okhttp3.sse.EventSourceListener
import okhttp3.sse.EventSources

/**
 * Tells screens that something changed on the server (a check-in, a delivery, a moved table), so they
 * can fetch again. The stream carries no guest data. It is open only while a screen collects [changes].
 *
 * Changes arrive at most once per [minGapMillis]: at a busy entrance every check-in is an event, and the
 * server's request limit is shared by all phones behind the venue's connection.
 */
class LiveUpdates(
    client: OkHttpClient,
    private val streamUrl: String,
    private val isOnline: StateFlow<Boolean>,
    private val authTokenProvider: () -> String?,
    scope: CoroutineScope,
    private val minGapMillis: Long = 10_000
) {
    // The server sends a heartbeat every 15 seconds; twice that without one means the connection is gone.
    private val sources =
        EventSources.createFactory(client.newBuilder().readTimeout(HEARTBEAT_TIMEOUT_SECONDS, TimeUnit.SECONDS).build())

    val changes: SharedFlow<Unit> =
        invalidations()
            .conflate()
            .transform {
                emit(it)
                delay(minGapMillis)
            }.shareIn(scope, SharingStarted.WhileSubscribed(stopTimeoutMillis = 5_000))

    private fun invalidations(): Flow<Unit> = flow {
        val backoff = BackoffPolicy(initialDelayMillis = 2_000, maxDelayMillis = 60_000)
        var delayMillis = backoff.initialDelayMillis
        var wasConnected = false
        while (true) {
            isOnline.first { it }
            authTokenProvider()?.let { token ->
                stream(token).catch { if (it !is IOException) throw it }.collect { type ->
                    delayMillis = backoff.initialDelayMillis
                    // Changes made while the stream was down were missed, so a new connection counts as one.
                    if (type == "invalidate" || wasConnected) emit(Unit)
                    wasConnected = true
                }
            }
            delay(delayMillis)
            delayMillis = (delayMillis * backoff.factor).toLong().coerceAtMost(backoff.maxDelayMillis)
        }
    }

    /** The type of each server event, until the connection ends. */
    private fun stream(token: String): Flow<String> = callbackFlow {
        val request = Request.Builder().url(streamUrl).header("Authorization", "Bearer $token").build()
        val source =
            sources.newEventSource(
                request,
                object : EventSourceListener() {
                    override fun onEvent(eventSource: EventSource, id: String?, type: String?, data: String) {
                        trySend(type.orEmpty())
                    }

                    override fun onClosed(eventSource: EventSource) {
                        close()
                    }

                    override fun onFailure(eventSource: EventSource, t: Throwable?, response: Response?) {
                        close(IOException(t))
                    }
                }
            )
        awaitClose { source.cancel() }
    }

    private companion object {
        const val HEARTBEAT_TIMEOUT_SECONDS = 35L
    }
}
