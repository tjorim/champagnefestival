package be.champagnefestival.android.feature.registration

import be.champagnefestival.android.data.model.CheckInGuestOut
import be.champagnefestival.android.data.model.CheckInOut
import be.champagnefestival.android.data.model.DeliveryUpdate
import be.champagnefestival.android.data.model.OrderItem
import be.champagnefestival.android.data.model.VolunteerRegistrationUpdate
import be.champagnefestival.android.data.repository.ApiErrorReason
import be.champagnefestival.android.data.repository.ApiException
import be.champagnefestival.android.data.repository.CheckInRepository
import be.champagnefestival.android.ui.UiState
import io.mockk.coEvery
import io.mockk.coVerify
import io.mockk.mockk
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.test.StandardTestDispatcher
import kotlinx.coroutines.test.resetMain
import kotlinx.coroutines.test.runTest
import kotlinx.coroutines.test.setMain
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test

@OptIn(ExperimentalCoroutinesApi::class)
class RegistrationDetailViewModelTest {
    private val dispatcher = StandardTestDispatcher()
    private val repository = mockk<CheckInRepository>()
    private val registration =
        CheckInGuestOut(
            id = "reg-1",
            name = "Jane Doe",
            event_id = "event-1",
            event_title = "Friday Tasting",
            guest_count = 2,
            order_items = listOf(OrderItem("p1", "Glass", quantity = 2, price = 5.0, category = "glass")),
            status = "confirmed",
            checked_in = false,
            strap_issued = false
        )
    private val checkedIn = registration.copy(checked_in = true, strap_issued = true)

    @Before
    fun setUp() {
        Dispatchers.setMain(dispatcher)
        coEvery { repository.getRegistration("reg-1", "jwt") } returns Result.success(registration)
    }

    @After
    fun tearDown() {
        Dispatchers.resetMain()
    }

    private fun loadedViewModel(authToken: String? = "jwt", token: String? = null) =
        RegistrationDetailViewModel(repository, { authToken }, "reg-1", token)
            .also { dispatcher.scheduler.advanceUntilIdle() }

    @Test
    fun `a guest found by name is checked in with the volunteer session`() = runTest(dispatcher) {
        coEvery { repository.checkInAsVolunteer("reg-1", "jwt") } returns
            Result.success(CheckInOut(checkedIn, already_checked_in = false))
        val viewModel = loadedViewModel()
        assertEquals(UiState.Success(registration), viewModel.uiState.value)

        viewModel.checkIn()
        dispatcher.scheduler.advanceUntilIdle()

        assertEquals(UiState.Success(checkedIn), viewModel.uiState.value)
        assertFalse(viewModel.isSaving.value)
    }

    @Test
    fun `a QR token reads the registration without a session`() = runTest(dispatcher) {
        coEvery { repository.lookupRegistration("reg-1", "qr") } returns Result.success(registration)

        val viewModel = loadedViewModel(authToken = null, token = "qr")

        assertEquals(UiState.Success(registration), viewModel.uiState.value)
    }

    @Test
    fun `a delivery sends the absolute count of only that item`() = runTest(dispatcher) {
        coEvery { repository.updateRegistration(any(), any(), any()) } returns Result.success(registration)
        val viewModel = loadedViewModel()

        viewModel.setDelivered("p1", 1)
        dispatcher.scheduler.advanceUntilIdle()

        val update = VolunteerRegistrationUpdate(order_items = listOf(DeliveryUpdate("p1", 1)))
        coVerify(exactly = 1) { repository.updateRegistration("reg-1", update, "jwt") }
    }

    @Test
    fun `a second write waits for the first`() = runTest(dispatcher) {
        coEvery { repository.updateRegistration(any(), any(), any()) } returns Result.success(registration)
        val viewModel = loadedViewModel()

        viewModel.setDelivered("p1", 1)
        assertTrue(viewModel.isSaving.value)
        viewModel.setDelivered("p1", 1)
        dispatcher.scheduler.advanceUntilIdle()

        coVerify(exactly = 1) { repository.updateRegistration(any(), any(), any()) }
    }

    @Test
    fun `a failed write is reported and the server state is read again`() = runTest(dispatcher) {
        val viewModel = loadedViewModel()
        coEvery { repository.updateRegistration(any(), any(), any()) } returns
            Result.failure(ApiException("timeout", ApiErrorReason.NETWORK_UNAVAILABLE))
        coEvery { repository.getRegistration("reg-1", "jwt") } returns Result.success(checkedIn)

        viewModel.issueStrap()
        dispatcher.scheduler.advanceUntilIdle()

        assertEquals(ApiErrorReason.NETWORK_UNAVAILABLE, viewModel.actionError.value)
        assertEquals(UiState.Success(checkedIn), viewModel.uiState.value)
        viewModel.clearActionError()
        assertNull(viewModel.actionError.value)
    }

    @Test
    fun `the result screen only closes by itself when nothing is left to do`() {
        val done = checkedIn.copy(order_items = emptyList())

        assertTrue(CheckInUiState.CheckInSuccess(done, alreadyCheckedIn = false).returnsToScanner())
        assertFalse(CheckInUiState.CheckInSuccess(done, alreadyCheckedIn = true).returnsToScanner())
        assertFalse(CheckInUiState.CheckInSuccess(checkedIn, alreadyCheckedIn = false).returnsToScanner())
        assertFalse(
            CheckInUiState.CheckInSuccess(done.copy(notes = "Wheelchair"), alreadyCheckedIn = false).returnsToScanner()
        )
    }
}
