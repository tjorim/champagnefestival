package be.champagnefestival.android.core.session

import be.champagnefestival.android.core.network.ConnectivityObserver
import be.champagnefestival.android.core.storage.PendingCheckInStore
import be.champagnefestival.android.data.model.CheckInOut
import be.champagnefestival.android.data.model.PendingCheckIn
import be.champagnefestival.android.data.repository.ApiErrorReason
import be.champagnefestival.android.data.repository.ApiException
import be.champagnefestival.android.data.repository.CheckInRepository
import be.champagnefestival.android.data.repository.UnauthorizedException
import io.mockk.coEvery
import io.mockk.coVerify
import io.mockk.every
import io.mockk.mockk
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.test.TestScope
import kotlinx.coroutines.test.advanceTimeBy
import kotlinx.coroutines.test.runCurrent
import kotlinx.coroutines.test.runTest
import org.junit.Assert.assertEquals
import org.junit.Test

@OptIn(ExperimentalCoroutinesApi::class)
class CheckInSyncManagerTest {
    private val online = MutableStateFlow(true)
    private val pending = MutableStateFlow<List<PendingCheckIn>>(emptyList())
    private val item = PendingCheckIn("reg-1", "token", queuedAtEpochMillis = 0)
    private val repository = mockk<CheckInRepository>()
    private val store =
        mockk<PendingCheckInStore> {
            every { pending } returns this@CheckInSyncManagerTest.pending
            coEvery { remove(any()) } answers {
                this@CheckInSyncManagerTest.pending.value =
                    this@CheckInSyncManagerTest.pending.value.filterNot { it.id == firstArg<String>() }
            }
        }

    private fun TestScope.createManager() = CheckInSyncManager(
        mockk<ConnectivityObserver> { every { isOnline } returns online },
        store,
        repository,
        backgroundScope
    ).also { runCurrent() }

    @Test
    fun `check-ins loaded from disk after start are sent while already online`() = runTest {
        coEvery { repository.submitCheckIn(any(), any()) } returns Result.success(mockk<CheckInOut>())
        createManager()

        pending.value = listOf(item)
        runCurrent()

        assertEquals(emptyList<PendingCheckIn>(), pending.value)
    }

    @Test
    fun `a server outage is retried without a connectivity change`() = runTest {
        coEvery { repository.submitCheckIn(any(), any()) } returnsMany listOf(
            Result.failure(ApiException("down", ApiErrorReason.NETWORK_UNAVAILABLE)),
            Result.success(mockk<CheckInOut>())
        )
        pending.value = listOf(item)
        val manager = createManager()
        assertEquals(listOf(item), pending.value)

        advanceTimeBy(CheckInSyncManager.RETRY_INTERVAL_MILLIS + 1)

        assertEquals(emptyList<PendingCheckIn>(), pending.value)
        assertEquals(0, manager.refusedCount.value)
    }

    @Test
    fun `nothing is sent while offline`() = runTest {
        online.value = false
        pending.value = listOf(item)
        createManager()

        coVerify(exactly = 0) { repository.submitCheckIn(any(), any()) }
    }

    @Test
    fun `refused check-ins are dropped and counted until acknowledged`() = runTest {
        coEvery { repository.submitCheckIn("reg-1", any()) } returns Result.failure(UnauthorizedException())
        coEvery { repository.submitCheckIn("reg-2", any()) } returns
            Result.failure(ApiException("cancelled", ApiErrorReason.REGISTRATION_CANCELLED))
        pending.value = listOf(item, item.copy(id = "reg-2"))
        val manager = createManager()

        assertEquals(emptyList<PendingCheckIn>(), pending.value)
        assertEquals(2, manager.refusedCount.value)
        manager.acknowledgeRefused()
        assertEquals(0, manager.refusedCount.value)
    }
}
