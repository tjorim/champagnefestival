package be.champagnefestival.android.ui

import java.time.DateTimeException
import java.time.LocalDate
import java.time.LocalTime
import java.time.Month
import java.time.OffsetDateTime
import java.time.ZoneId
import java.time.format.DateTimeFormatter
import java.time.format.FormatStyle
import java.time.format.TextStyle
import java.util.Locale

// The API sends ISO dates, times and English month names. Each function falls back to the
// value as received, so an unexpected format is still readable.

fun formatEventDate(isoDate: String, locale: Locale = Locale.getDefault()): String = orRaw(isoDate) {
    LocalDate.parse(isoDate).format(DateTimeFormatter.ofLocalizedDate(FormatStyle.FULL).withLocale(locale))
}

fun formatEventTime(isoTime: String): String =
    orRaw(isoTime) { LocalTime.parse(isoTime).format(DateTimeFormatter.ofPattern("HH:mm")) }

fun formatTimestamp(
    isoTimestamp: String,
    locale: Locale = Locale.getDefault(),
    zone: ZoneId = ZoneId.systemDefault()
): String = orRaw(isoTimestamp) {
    OffsetDateTime
        .parse(isoTimestamp)
        .atZoneSameInstant(zone)
        .format(DateTimeFormatter.ofPattern("d MMM HH:mm", locale))
}

fun formatEditionMonth(month: String, year: Int, locale: Locale = Locale.getDefault()): String {
    val name = Month.entries.firstOrNull { it.name.equals(month, ignoreCase = true) }
        ?.getDisplayName(TextStyle.FULL_STANDALONE, locale) ?: month
    return "${name.replaceFirstChar { it.titlecase(locale) }} $year"
}

private inline fun orRaw(raw: String, format: () -> String): String = try {
    format()
} catch (_: DateTimeException) {
    raw
}
