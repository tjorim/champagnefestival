package be.champagnefestival.android.feature.edition

import be.champagnefestival.android.data.model.EventSummary
import java.time.LocalDateTime
import java.time.LocalTime

/** Until this hour a night still belongs to the evening before, so a party that ends at 02:00 stays current. */
private const val NIGHT_ENDS_AT_HOUR = 5L

/**
 * The event staff are most likely working at: today's, preferring the last one that has started, else the
 * next one to come, else the last of the edition.
 */
fun List<EventSummary>.currentEvent(now: LocalDateTime = LocalDateTime.now()): EventSummary? {
    val ordered = sortedWith(compareBy({ it.date }, { it.start_time }))
    val today = now.minusHours(NIGHT_ENDS_AT_HOUR).toLocalDate().toString()
    val todays = ordered.filter { it.date == today }
    return todays.lastOrNull { now.toLocalDate().toString() > today || it.hasStarted(now.toLocalTime()) }
        ?: todays.firstOrNull()
        ?: ordered.firstOrNull { it.date > today }
        ?: ordered.lastOrNull()
}

// ISO times of equal length compare in time order; the API may add seconds.
private fun EventSummary.hasStarted(time: LocalTime): Boolean = start_time.take(5) <= time.toString().take(5)
