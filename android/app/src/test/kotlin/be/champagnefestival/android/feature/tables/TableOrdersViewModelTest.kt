package be.champagnefestival.android.feature.tables

import be.champagnefestival.android.data.model.CheckInGuestOut
import be.champagnefestival.android.data.model.DeliveryUpdate
import be.champagnefestival.android.data.model.OrderItem
import be.champagnefestival.android.data.model.TableOrders
import be.champagnefestival.android.data.model.VolunteerRegistrationUpdate
import be.champagnefestival.android.data.repository.ApiErrorReason
import be.champagnefestival.android.data.repository.ApiException
import be.champagnefestival.android.data.repository.CheckInRepository
import be.champagnefestival.android.data.repository.TableRepository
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
import org.junit.Before
import org.junit.Test

@OptIn(ExperimentalCoroutinesApi::class)
class TableOrdersViewModelTest {
    private val dispatcher = StandardTestDispatcher()
    private val tables = mockk<TableRepository>()
    private val checkIns = mockk<CheckInRepository>()
    private val viewModel = TableOrdersViewModel(tables, checkIns, { "jwt" }, "t1")
    private val guest =
        CheckInGuestOut(
            id = "reg-1",
            name = "Jane Doe",
            event_id = "event-1",
            event_title = "Friday Tasting",
            guest_count = 2,
            order_items = listOf(OrderItem("p1", "Glass", quantity = 2, price = 5.0, category = "glass")),
            status = "confirmed",
            checked_in = true,
            strap_issued = true
        )
    private val orders = TableOrders("t1", "T1", listOf(guest))

    @Before
    fun setUp() {
        Dispatchers.setMain(dispatcher)
        coEvery { tables.getTableOrders("t1", "jwt") } returns Result.success(orders)
    }

    @After
    fun tearDown() {
        Dispatchers.resetMain()
    }

    @Test
    fun `handing over a guest's order saves it once and reads the table again`() = runTest(dispatcher) {
        coEvery { checkIns.updateRegistration(any(), any(), any()) } returns Result.success(guest)

        viewModel.deliverAll(guest)
        viewModel.deliverAll(guest)
        dispatcher.scheduler.advanceUntilIdle()

        val update = VolunteerRegistrationUpdate(order_items = listOf(DeliveryUpdate("p1", 2)))
        coVerify(exactly = 1) { checkIns.updateRegistration("reg-1", update, "jwt") }
        assertEquals(UiState.Success(orders), viewModel.uiState.value)
        assertFalse(viewModel.isSaving.value)
    }

    @Test
    fun `a failure keeps the orders on screen`() = runTest(dispatcher) {
        viewModel.refresh()
        dispatcher.scheduler.advanceUntilIdle()
        val failure = Result.failure<Nothing>(ApiException("", ApiErrorReason.NETWORK_UNAVAILABLE))
        coEvery { tables.getTableOrders(any(), any()) } returns failure
        coEvery { checkIns.updateRegistration(any(), any(), any()) } returns failure

        viewModel.deliverAll(guest)
        dispatcher.scheduler.advanceUntilIdle()

        assertEquals(UiState.Success(orders), viewModel.uiState.value)
        assertEquals(ApiErrorReason.NETWORK_UNAVAILABLE, viewModel.actionError.value)
    }
}
