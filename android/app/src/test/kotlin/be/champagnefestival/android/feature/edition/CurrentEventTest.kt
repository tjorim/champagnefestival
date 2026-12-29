package be.champagnefestival.android.feature.edition

import be.champagnefestival.android.data.model.EventSummary
import java.time.LocalDateTime
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

class CurrentEventTest {
    private fun event(id: String, date: String, start: String) = EventSummary(
        id = id,
        edition_id = "ed",
        title = id,
        date = date,
        start_time = start,
        category = "tasting",
        registration_required = true,
        published = true
    )

    private val events =
        listOf(
            event("sat-evening", "2027-03-20", "19:00:00"),
            event("fri", "2027-03-19", "18:00"),
            event("sat-noon", "2027-03-20", "11:00")
        )

    private fun at(time: String) = events.currentEvent(LocalDateTime.parse(time))?.id

    @Test
    fun `picks today's event that started last`() {
        assertEquals("sat-noon", at("2027-03-20T09:00"))
        assertEquals("sat-noon", at("2027-03-20T18:59"))
        assertEquals("sat-evening", at("2027-03-20T19:00"))
    }

    @Test
    fun `an evening lasts past midnight`() {
        assertEquals("fri", at("2027-03-20T02:00"))
        assertEquals("sat-evening", at("2027-03-21T01:30"))
    }

    @Test
    fun `picks the next event before the festival and the last one after it`() {
        assertEquals("fri", at("2027-01-01T12:00"))
        assertEquals("sat-evening", at("2027-04-01T12:00"))
        assertNull(emptyList<EventSummary>().currentEvent())
    }
}
