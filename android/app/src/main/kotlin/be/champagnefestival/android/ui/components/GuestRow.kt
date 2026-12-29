package be.champagnefestival.android.ui.components

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Check
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.res.pluralStringResource
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import be.champagnefestival.android.R
import be.champagnefestival.android.data.model.CheckInGuestOut
import be.champagnefestival.android.data.model.isCancelled
import be.champagnefestival.android.data.model.pendingItems

/** One guest in a list. [eventTitle] is for lists that mix events; [footer] adds to the same card. */
@Composable
fun GuestRow(
    guest: CheckInGuestOut,
    onClick: () -> Unit,
    modifier: Modifier = Modifier,
    showTable: Boolean = true,
    eventTitle: String? = null,
    footer: (@Composable ColumnScope.() -> Unit)? = null
) {
    // The name matters most: with large text the status goes below it instead of taking its room.
    val largeText = LocalDensity.current.fontScale > 1.2f
    AppCard(onClick = onClick, modifier = modifier.fillMaxWidth()) {
        Row(
            modifier = Modifier.padding(12.dp),
            horizontalArrangement = Arrangement.spacedBy(12.dp),
            verticalAlignment = Alignment.CenterVertically
        ) {
            GuestAvatar(guest)
            Column(modifier = Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(2.dp)) {
                Text(
                    guest.name,
                    style = MaterialTheme.typography.titleMedium,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis
                )
                Text(
                    listOfNotNull(
                        guest.tableLabel().takeIf { showTable },
                        pluralStringResource(R.plurals.guest_count, guest.guest_count, guest.guest_count),
                        eventTitle
                    ).joinToString(" · "),
                    style = MaterialTheme.typography.bodyMedium,
                    color = MaterialTheme.colorScheme.onSurfaceVariant
                )
                if (largeText) GuestStatus(guest)
            }
            if (!largeText) GuestStatus(guest)
        }
        footer?.invoke(this)
    }
}

@Composable
private fun GuestStatus(guest: CheckInGuestOut) {
    if (guest.isCancelled) {
        StatusChip(stringResource(R.string.registration_status_cancelled), StatusTone.ERROR)
    } else if (guest.pendingItems > 0) {
        StatusChip(stringResource(R.string.guest_items_to_hand_over_format, guest.pendingItems), StatusTone.WARNING)
    }
}

@Composable
fun CheckInGuestOut.tableLabel(): String = table_name?.let { stringResource(R.string.table_name_format, it) }
    ?: stringResource(R.string.registration_table_unassigned)

/** The guest's initials, or a check mark once they are in. */
@Composable
private fun GuestAvatar(guest: CheckInGuestOut) {
    val (container, content) = (if (guest.checked_in) StatusTone.SUCCESS else StatusTone.NEUTRAL).colors()
    Surface(shape = CircleShape, color = container, contentColor = content, modifier = Modifier.size(44.dp)) {
        Box(contentAlignment = Alignment.Center) {
            if (guest.checked_in) {
                Icon(Icons.Default.Check, contentDescription = stringResource(R.string.registration_checked_in_label))
            } else {
                Text(initials(guest.name), style = MaterialTheme.typography.titleSmall)
            }
        }
    }
}

internal fun initials(name: String): String {
    val words = name.trim().split(Regex("\\s+")).filter { it.isNotEmpty() }
    return listOfNotNull(words.firstOrNull(), words.drop(1).lastOrNull())
        .joinToString("") { it.substring(0, it.offsetByCodePoints(0, 1)).uppercase() }
}
