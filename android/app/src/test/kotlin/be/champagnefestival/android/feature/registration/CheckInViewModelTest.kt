package be.champagnefestival.android.feature.registration

import app.cash.turbine.test
import be.champagnefestival.android.core.network.ConnectivityObserver
import be.champagnefestival.android.core.storage.PendingCheckInStore
import be.champagnefestival.android.data.model.CheckInGuestOut
import be.champagnefestival.android.data.model.CheckInOut
import be.champagnefestival.android.data.model.PendingCheckIn
import be.champagnefestival.android.data.repository.ApiErrorReason
import be.champagnefestival.android.data.repository.ApiException
import be.champagnefestival.android.data.repository.CheckInRepository
import be.champagnefestival.android.data.repository.UnauthorizedException
import be.champagnefestival.android.feature.scan.CheckInQrPayload
import io.mockk.coEvery
import io.mockk.coVerify
import io.mockk.every
import io.mockk.mockk
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.test.StandardTestDispatcher
import kotlinx.coroutines.test.resetMain
import kotlinx.coroutines.test.runTest
import kotlinx.coroutines.test.setMain
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Before
import org.junit.Test

@OptIn(ExperimentalCoroutinesApi::class)
class CheckInViewModelTest {
    private val dispatcher = StandardTestDispatcher()
    private val repository = mockk<CheckInRepository>()
    private val isOnlineFlow = MutableStateFlow(true)
    private val connectivityObserver =
        mockk<ConnectivityObserver> {
            every { isOnline } returns isOnlineFlow
        }
    private val pendingCheckInStore = mockk<PendingCheckInStore>(relaxed = true)
    private val guest = CheckInQrPayload("reg-1", "token")
    private lateinit var viewModel: CheckInViewModel

    @Before
    fun setUp() {
        Dispatchers.setMain(dispatcher)
        viewModel = CheckInViewModel(repository, connectivityObserver, pendingCheckInStore)
    }

    @After
    fun tearDown() {
        Dispatchers.resetMain()
    }

    @Test
    fun `submit check-in success`() = runTest {
        val registration = sampleRegistration(checkedIn = true)
        coEvery { repository.submitCheckIn("reg-1", "token") } returns
            Result.success(CheckInOut(registration, already_checked_in = false))

        viewModel.uiState.test {
            awaitItem()
            viewModel.checkIn(guest)
            assertEquals(CheckInUiState.Loading, awaitItem())
            dispatcher.scheduler.advanceUntilIdle()
            assertEquals(CheckInUiState.Success(registration, alreadyCheckedIn = false), awaitItem())
        }
    }

    @Test
    fun `submit check-in already checked in state`() = runTest {
        val registration = sampleRegistration(checkedIn = true)
        coEvery { repository.submitCheckIn("reg-1", "token") } returns
            Result.success(CheckInOut(registration, already_checked_in = true))

        viewModel.uiState.test {
            awaitItem()
            viewModel.checkIn(guest)
            assertEquals(CheckInUiState.Loading, awaitItem())
            dispatcher.scheduler.advanceUntilIdle()
            assertEquals(CheckInUiState.Success(registration, alreadyCheckedIn = true), awaitItem())
        }
    }

    @Test
    fun `submit check-in queues locally when offline`() = runTest {
        isOnlineFlow.value = false

        viewModel.uiState.test {
            awaitItem()
            viewModel.checkIn(guest)
            assertEquals(CheckInUiState.Loading, awaitItem())
            dispatcher.scheduler.advanceUntilIdle()
            assertEquals(CheckInUiState.Queued, awaitItem())
        }
        coVerify { pendingCheckInStore.enqueue(match<PendingCheckIn> { it.id == "reg-1" && it.token == "token" }) }
        coVerify(exactly = 0) { repository.submitCheckIn(any(), any()) }
    }

    @Test
    fun `submit check-in queues locally when the network is unreachable mid-request`() = runTest {
        coEvery { repository.submitCheckIn("reg-1", "token") } returns
            Result.failure(ApiException("offline", ApiErrorReason.NETWORK_UNAVAILABLE))

        viewModel.uiState.test {
            awaitItem()
            viewModel.checkIn(guest)
            assertEquals(CheckInUiState.Loading, awaitItem())
            dispatcher.scheduler.advanceUntilIdle()
            assertEquals(CheckInUiState.Queued, awaitItem())
        }
        coVerify { pendingCheckInStore.enqueue(match<PendingCheckIn> { it.id == "reg-1" && it.token == "token" }) }
    }

    @Test
    fun `an invalid code is an error that can be tried again`() = runTest {
        coEvery { repository.submitCheckIn("reg-1", "token") } returns Result.failure(UnauthorizedException())
        viewModel.checkIn(guest)
        dispatcher.scheduler.advanceUntilIdle()
        assertEquals(CheckInUiState.Error(ApiErrorReason.UNAUTHORIZED), viewModel.uiState.value)

        val registration = sampleRegistration(checkedIn = true)
        coEvery { repository.submitCheckIn("reg-1", "token") } returns
            Result.success(CheckInOut(registration, already_checked_in = false))
        viewModel.retry()
        dispatcher.scheduler.advanceUntilIdle()

        assertEquals(CheckInUiState.Success(registration, alreadyCheckedIn = false), viewModel.uiState.value)
    }

    @Test
    fun `the next guest is checked in only after the previous result is dismissed`() = runTest {
        val registration = sampleRegistration(checkedIn = true)
        coEvery { repository.submitCheckIn(any(), any()) } returns
            Result.success(CheckInOut(registration, already_checked_in = false))
        val next = CheckInQrPayload("reg-2", "token-2")
        viewModel.checkIn(guest)
        viewModel.checkIn(next)
        dispatcher.scheduler.advanceUntilIdle()
        coVerify(exactly = 0) { repository.submitCheckIn("reg-2", any()) }

        viewModel.dismiss()
        assertEquals(CheckInUiState.Idle, viewModel.uiState.value)
        viewModel.checkIn(next)
        dispatcher.scheduler.advanceUntilIdle()

        coVerify(exactly = 1) { repository.submitCheckIn("reg-2", "token-2") }
    }

    private fun sampleRegistration(checkedIn: Boolean = false) = CheckInGuestOut(
        id = "reg-1",
        name = "Jane Doe",
        event_id = "event-1",
        event_title = "Friday Tasting",
        guest_count = 2,
        status = "confirmed",
        checked_in = checkedIn,
        strap_issued = checkedIn
    )
}
