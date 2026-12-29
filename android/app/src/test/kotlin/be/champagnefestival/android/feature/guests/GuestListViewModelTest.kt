package be.champagnefestival.android.feature.guests

import be.champagnefestival.android.data.model.CheckInGuestOut
import be.champagnefestival.android.data.repository.ApiErrorReason
import be.champagnefestival.android.data.repository.ApiException
import be.champagnefestival.android.data.repository.CheckInRepository
import be.champagnefestival.android.data.repository.GUEST_PAGE_SIZE
import be.champagnefestival.android.data.repository.GuestFilter
import be.champagnefestival.android.data.repository.GuestShow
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
class GuestListViewModelTest {
    private val dispatcher = StandardTestDispatcher()
    private val repository = mockk<CheckInRepository>()
    private val offline = Result.failure<List<CheckInGuestOut>>(ApiException("", ApiErrorReason.NETWORK_UNAVAILABLE))
    private lateinit var viewModel: GuestListViewModel

    @Before
    fun setUp() {
        Dispatchers.setMain(dispatcher)
        coEvery { repository.searchRegistrations(any(), any(), any()) } returns Result.success(guests(0, 1))
        viewModel = GuestListViewModel(repository, authTokenProvider = { "jwt" })
    }

    @After
    fun tearDown() {
        Dispatchers.resetMain()
    }

    private fun guests(from: Int, count: Int) = List(count) { index ->
        CheckInGuestOut(
            id = "reg-${from + index}",
            name = "Jane Doe",
            event_id = "event-1",
            event_title = "Friday Tasting",
            guest_count = 2,
            status = "confirmed",
            checked_in = false,
            strap_issued = false
        )
    }

    private fun idle() = dispatcher.scheduler.advanceUntilIdle()

    @Test
    fun `starts with the guests of the current event and keeps a filter staff chose`() = runTest(dispatcher) {
        viewModel.start("event-1")
        idle()
        assertEquals(guests(0, 1), viewModel.uiState.value.guests)

        viewModel.setEvent(null)
        viewModel.start("event-1")
        idle()

        assertNull(viewModel.uiState.value.filter.eventId)
        coVerify(exactly = 1) { repository.searchRegistrations(GuestFilter(eventId = "event-1"), "jwt", 1) }
    }

    @Test
    fun `typing sends one request for the last text`() = runTest(dispatcher) {
        viewModel.start(null)
        idle()
        viewModel.search("J")
        viewModel.search("Ja")
        viewModel.search("Jan")
        idle()

        assertEquals("Jan", viewModel.query)
        coVerify(exactly = 0) { repository.searchRegistrations(GuestFilter(query = "J"), any(), any()) }
        coVerify(exactly = 1) { repository.searchRegistrations(GuestFilter(query = "Jan"), any(), any()) }
    }

    @Test
    fun `a server that ignores the filter does not bring back checked-in guests`() = runTest(dispatcher) {
        val everyone = guests(0, GUEST_PAGE_SIZE).mapIndexed { index, guest -> guest.copy(checked_in = index > 0) }
        coEvery { repository.searchRegistrations(any(), any(), any()) } returns Result.success(everyone)

        viewModel.setShow(GuestShow.AWAITING_CHECK_IN)
        idle()

        assertEquals(guests(0, 1), viewModel.uiState.value.guests)
        assertTrue(viewModel.uiState.value.hasMore)
    }

    @Test
    fun `scrolling adds pages until a short one, and a refresh keeps them all`() = runTest(dispatcher) {
        coEvery { repository.searchRegistrations(any(), any(), 1) } returns Result.success(guests(0, GUEST_PAGE_SIZE))
        // The first guest of this page was on the previous one before somebody was added.
        coEvery { repository.searchRegistrations(any(), any(), 2) } returns
            Result.success(guests(GUEST_PAGE_SIZE - 1, 3))
        viewModel.start(null)
        idle()
        assertTrue(viewModel.uiState.value.hasMore)

        viewModel.loadMore()
        idle()
        assertEquals(GUEST_PAGE_SIZE + 2, viewModel.uiState.value.guests?.size)
        assertFalse(viewModel.uiState.value.hasMore)

        viewModel.loadMore()
        viewModel.refresh()
        idle()
        assertEquals(GUEST_PAGE_SIZE + 2, viewModel.uiState.value.guests?.size)
        coVerify(exactly = 0) { repository.searchRegistrations(any(), any(), 3) }
    }

    @Test
    fun `a failed refresh keeps the guests, a failed new search does not`() = runTest(dispatcher) {
        viewModel.start(null)
        idle()
        coEvery { repository.searchRegistrations(any(), any(), any()) } returns offline

        viewModel.refresh()
        idle()
        assertEquals(guests(0, 1), viewModel.uiState.value.guests)
        assertEquals(ApiErrorReason.NETWORK_UNAVAILABLE, viewModel.uiState.value.error)

        viewModel.setShow(GuestShow.TO_HAND_OVER)
        idle()
        assertNull(viewModel.uiState.value.guests)
    }

    @Test
    fun `a failed next page is not requested again until staff ask`() = runTest(dispatcher) {
        coEvery { repository.searchRegistrations(any(), any(), 1) } returns Result.success(guests(0, GUEST_PAGE_SIZE))
        coEvery { repository.searchRegistrations(any(), any(), 2) } returns offline
        viewModel.start(null)
        idle()

        viewModel.loadMore()
        idle()
        viewModel.loadMore()
        idle()
        coVerify(exactly = 1) { repository.searchRegistrations(any(), any(), 2) }

        viewModel.retry()
        idle()
        assertNull(viewModel.uiState.value.error)
        assertTrue(viewModel.uiState.value.hasMore)
    }
}
