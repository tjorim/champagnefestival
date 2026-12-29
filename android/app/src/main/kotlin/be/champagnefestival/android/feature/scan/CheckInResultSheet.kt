package be.champagnefestival.android.feature.scan

import androidx.activity.compose.BackHandler
import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.slideInVertically
import androidx.compose.animation.slideOutVertically
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.CheckCircle
import androidx.compose.material.icons.filled.CloudOff
import androidx.compose.material.icons.filled.Error
import androidx.compose.material.icons.filled.Warning
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.Icon
import androidx.compose.material3.LocalContentColor
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.res.pluralStringResource
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import be.champagnefestival.android.R
import be.champagnefestival.android.data.model.localizedName
import be.champagnefestival.android.data.model.pendingItems
import be.champagnefestival.android.data.model.pendingQuantity
import be.champagnefestival.android.feature.registration.CheckInUiState
import be.champagnefestival.android.ui.appLanguage
import be.champagnefestival.android.ui.components.StampChip
import be.champagnefestival.android.ui.components.StatusTone
import be.champagnefestival.android.ui.components.colors
import be.champagnefestival.android.ui.components.tableLabel
import be.champagnefestival.android.ui.components.toStringRes
import be.champagnefestival.android.ui.formatTimestamp
import kotlinx.coroutines.delay

private const val AUTO_CLOSE_DELAY_MILLIS = 1500L

/**
 * The outcome of a check-in, over the camera so that the next guest can be scanned right after it. When
 * there is nothing left to do for the guest it closes by itself. It stays open when staff have to act: an
 * earlier check-in, items or a reward to hand over, or notes to read.
 */
@Composable
fun CheckInResultSheet(
    state: CheckInUiState,
    eventTitles: Map<String, String>,
    onDone: () -> Unit,
    onRetry: () -> Unit,
    onOpenGuest: (String) -> Unit,
    modifier: Modifier = Modifier
) {
    val isOpen = state != CheckInUiState.Idle
    // Kept while the sheet slides away, when there is no result any more.
    var shown by remember { mutableStateOf(state) }
    if (isOpen) shown = state

    BackHandler(enabled = isOpen, onBack = onDone)
    LaunchedEffect(state) {
        if (state.closesByItself()) {
            delay(AUTO_CLOSE_DELAY_MILLIS)
            onDone()
        }
    }

    Box(modifier = modifier.fillMaxSize(), contentAlignment = Alignment.BottomCenter) {
        AnimatedVisibility(isOpen, enter = fadeIn(), exit = fadeOut()) {
            Box(
                Modifier.fillMaxSize().background(Color.Black.copy(alpha = 0.55f)).clickable(
                    interactionSource = null,
                    indication = null,
                    enabled = state != CheckInUiState.Loading,
                    onClickLabel = stringResource(R.string.checkin_continue_button),
                    onClick = onDone
                )
            )
        }
        AnimatedVisibility(isOpen, enter = slideInVertically { it }, exit = slideOutVertically { it }) {
            ResultContent(shown, eventTitles, onDone, onRetry, onOpenGuest)
        }
    }
}

@Composable
private fun ResultContent(
    state: CheckInUiState,
    eventTitles: Map<String, String>,
    onDone: () -> Unit,
    onRetry: () -> Unit,
    onOpenGuest: (String) -> Unit
) {
    val tone = state.tone()
    val (container, content) = tone.colors()
    Surface(
        color = container,
        contentColor = content,
        shape = RoundedCornerShape(topStart = 28.dp, topEnd = 28.dp),
        modifier = Modifier.widthIn(max = 640.dp).fillMaxWidth()
    ) {
        Column(
            modifier =
            Modifier
                .verticalScroll(rememberScrollState())
                .padding(24.dp)
                .semantics { liveRegion = LiveRegionMode.Assertive },
            verticalArrangement = Arrangement.spacedBy(8.dp),
            horizontalAlignment = Alignment.CenterHorizontally
        ) {
            when (state) {
                CheckInUiState.Idle, CheckInUiState.Loading -> {
                    CircularProgressIndicator(color = content, modifier = Modifier.padding(24.dp).size(48.dp))
                    TextButton(
                        onClick = onDone,
                        colors = ButtonDefaults.textButtonColors(contentColor = content)
                    ) { Text(stringResource(R.string.scan_manual_entry_cancel)) }
                }
                CheckInUiState.Queued -> {
                    Headline(Icons.Default.CloudOff, stringResource(R.string.checkin_queued_title))
                    Text(stringResource(R.string.checkin_queued_subtitle), textAlign = TextAlign.Center)
                    MainAction(stringResource(R.string.checkin_continue_button), content, container, onDone)
                }
                is CheckInUiState.Error -> {
                    Headline(Icons.Default.Error, stringResource(R.string.checkin_failed_title))
                    Text(stringResource(state.reason.toStringRes()), textAlign = TextAlign.Center)
                    MainAction(stringResource(R.string.retry_button), content, container, onRetry)
                    TextButton(
                        onClick = onDone,
                        colors = ButtonDefaults.textButtonColors(contentColor = content)
                    ) { Text(stringResource(R.string.checkin_continue_button)) }
                }
                is CheckInUiState.Success -> {
                    GuestResult(state, eventTitles)
                    MainAction(stringResource(R.string.checkin_continue_button), content, container, onDone)
                    TextButton(
                        onClick = { onOpenGuest(state.registration.id) },
                        colors = ButtonDefaults.textButtonColors(contentColor = content)
                    ) { Text(stringResource(R.string.checkin_open_guest_button)) }
                }
            }
        }
    }
}

@Composable
private fun GuestResult(state: CheckInUiState.Success, eventTitles: Map<String, String>) {
    val guest = state.registration
    Headline(
        icon = if (state.alreadyCheckedIn) Icons.Default.Warning else Icons.Default.CheckCircle,
        text = stringResource(
            if (state.alreadyCheckedIn) R.string.checkin_already_in_title else R.string.checkin_complete_title
        )
    )
    Text(guest.name, style = MaterialTheme.typography.headlineMedium, textAlign = TextAlign.Center)
    Text(
        listOf(
            guest.tableLabel(),
            pluralStringResource(R.plurals.guest_count, guest.guest_count, guest.guest_count)
        ).joinToString(" · "),
        style = MaterialTheme.typography.titleMedium,
        textAlign = TextAlign.Center
    )
    if (state.alreadyCheckedIn) {
        guest.checked_in_at?.let {
            Text(stringResource(R.string.checkin_first_time_format, formatTimestamp(it)))
        }
    }
    Text(eventTitles[guest.event_id] ?: guest.event_title, style = MaterialTheme.typography.bodyMedium)
    state.stampProgress?.let { StampChip(it) }
    if (guest.pendingItems > 0 || guest.notes.isNotBlank()) {
        Surface(
            shape = MaterialTheme.shapes.small,
            color = MaterialTheme.colorScheme.surface,
            contentColor = MaterialTheme.colorScheme.onSurface,
            modifier = Modifier.fillMaxWidth()
        ) {
            Column(modifier = Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                if (guest.notes.isNotBlank()) Text(guest.notes, style = MaterialTheme.typography.bodyLarge)
                if (guest.pendingItems > 0) {
                    Text(stringResource(R.string.table_to_hand_over), style = MaterialTheme.typography.titleSmall)
                    val language = appLanguage()
                    guest.order_items.filter { it.pendingQuantity > 0 }.forEach { item ->
                        Text(
                            stringResource(
                                R.string.order_line_format,
                                item.pendingQuantity,
                                item.localizedName(language)
                            )
                        )
                    }
                }
            }
        }
    }
}

@Composable
private fun Headline(icon: ImageVector, text: String) {
    Icon(icon, contentDescription = null, modifier = Modifier.size(56.dp), tint = LocalContentColor.current)
    Text(text, style = MaterialTheme.typography.titleMedium, textAlign = TextAlign.Center)
}

@Composable
private fun MainAction(text: String, container: Color, content: Color, onClick: () -> Unit) {
    Button(
        onClick = onClick,
        colors = ButtonDefaults.buttonColors(containerColor = container, contentColor = content),
        contentPadding = PaddingValues(16.dp),
        modifier = Modifier.fillMaxWidth().padding(top = 12.dp)
    ) { Text(text, style = MaterialTheme.typography.titleMedium) }
}

private fun CheckInUiState.tone(): StatusTone = when (this) {
    CheckInUiState.Idle, CheckInUiState.Loading, CheckInUiState.Queued -> StatusTone.NEUTRAL
    is CheckInUiState.Success -> if (alreadyCheckedIn) StatusTone.WARNING else StatusTone.SUCCESS
    is CheckInUiState.Error -> StatusTone.ERROR
}

internal fun CheckInUiState.closesByItself(): Boolean = when (this) {
    CheckInUiState.Queued -> true
    is CheckInUiState.Success ->
        !alreadyCheckedIn &&
            stampProgress?.reward_earned != true &&
            registration.notes.isBlank() &&
            registration.pendingItems == 0
    else -> false
}
