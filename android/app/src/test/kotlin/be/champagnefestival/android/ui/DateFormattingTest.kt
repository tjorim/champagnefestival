package be.champagnefestival.android.ui

import java.time.ZoneId
import java.util.Locale
import org.junit.Assert.assertEquals
import org.junit.Test

class DateFormattingTest {
    @Test
    fun `timestamps are shown in the local time zone`() {
        assertEquals(
            "3 Oct 16:05",
            formatTimestamp("2026-10-03T14:05:09.123456Z", Locale.ENGLISH, ZoneId.of("Europe/Brussels"))
        )
    }

    @Test
    fun `edition month follows the locale`() {
        assertEquals("Oktober 2026", formatEditionMonth("october", 2026, Locale.forLanguageTag("nl")))
    }

    @Test
    fun `event times lose their seconds`() {
        assertEquals("18:30", formatEventTime("18:30:00"))
        assertEquals("18:30", formatEventTime("18:30"))
    }

    @Test
    fun `unexpected values are shown as received`() {
        assertEquals("soon", formatTimestamp("soon"))
        assertEquals("soon", formatEventDate("soon"))
        assertEquals("soon", formatEventTime("soon"))
        assertEquals("Soon 2026", formatEditionMonth("soon", 2026, Locale.ENGLISH))
    }
}
