package be.champagnefestival.android.feature.edition

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.QrCodeScanner
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.material3.TopAppBar
import androidx.compose.material3.pulltorefresh.PullToRefreshBox
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.semantics.clearAndSetSemantics
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.LifecycleResumeEffect
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import be.champagnefestival.android.R
import be.champagnefestival.android.data.model.EditionOut
import be.champagnefestival.android.data.model.EventCheckInStats
import be.champagnefestival.android.data.model.EventSummary
import be.champagnefestival.android.ui.UiState
import be.champagnefestival.android.ui.components.AppCard
import be.champagnefestival.android.ui.components.ErrorContent
import be.champagnefestival.android.ui.components.LiveRefreshEffect
import be.champagnefestival.android.ui.components.LoadingContent
import be.champagnefestival.android.ui.components.toStringRes
import be.champagnefestival.android.ui.formatEditionMonth
import be.champagnefestival.android.ui.formatEventDate
import be.champagnefestival.android.ui.formatEventTime
import be.champagnefestival.android.ui.theme.ColorWhite
import be.champagnefestival.android.ui.theme.HeroEnd
import be.champagnefestival.android.ui.theme.HeroStart
import be.champagnefestival.android.ui.theme.MidnightNavy
import be.champagnefestival.android.ui.theme.SlateMist
import be.champagnefestival.android.ui.theme.SparklingAmber
import be.champagnefestival.android.ui.theme.WarmCream
import kotlinx.coroutines.flow.Flow

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun ActiveEditionScreen(
    viewModel: ActiveEditionViewModel,
    liveChanges: Flow<Unit>,
    onOpenScan: () -> Unit,
    onOpenEvent: (String) -> Unit
) {
    val uiState by viewModel.uiState.collectAsStateWithLifecycle()
    val checkInStats by viewModel.checkInStats.collectAsStateWithLifecycle()
    val isRefreshing by viewModel.isRefreshing.collectAsStateWithLifecycle()

    LifecycleResumeEffect(viewModel) {
        viewModel.refresh()
        onPauseOrDispose { }
    }
    LiveRefreshEffect(liveChanges, viewModel::refreshStats)

    Scaffold(
        topBar = {
            TopAppBar(
                title = {
                    val edition = (uiState as? UiState.Success)?.data
                    Text(edition?.let { editionTitle(it) } ?: stringResource(R.string.app_name))
                }
            )
        }
    ) { padding ->
        when (val state = uiState) {
            UiState.Loading -> LoadingContent(modifier = Modifier.padding(padding))
            is UiState.Error ->
                ErrorContent(
                    message = stringResource(state.reason.toStringRes()),
                    onRetry = viewModel::loadActiveEdition,
                    modifier = Modifier.padding(padding)
                )
            is UiState.Success ->
                PullToRefreshBox(
                    isRefreshing = isRefreshing,
                    onRefresh = viewModel::pullToRefresh,
                    modifier = Modifier.padding(padding)
                ) {
                    EditionContent(state.data, checkInStats, onOpenScan, onOpenEvent)
                }
        }
    }
}

@Composable
private fun EditionContent(
    edition: EditionOut,
    checkInStats: Map<String, EventCheckInStats>,
    onOpenScan: () -> Unit,
    onOpenEvent: (String) -> Unit
) {
    val current = edition.events.currentEvent()
    LazyColumn(
        modifier = Modifier.fillMaxSize(),
        contentPadding = PaddingValues(16.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp)
    ) {
        if (current == null) {
            item { Text(stringResource(R.string.edition_no_events)) }
            return@LazyColumn
        }
        item(key = "hero") { CurrentEventCard(current, checkInStats[current.id], onOpenScan) }
        item(key = "program") {
            Text(
                stringResource(R.string.edition_program_title),
                style = MaterialTheme.typography.titleLarge,
                modifier = Modifier.padding(top = 12.dp)
            )
        }
        items(edition.events, key = { it.id }) { event ->
            EventCard(event, checkInStats[event.id], onClick = { onOpenEvent(event.id) })
        }
    }
}

@Composable
private fun CurrentEventCard(event: EventSummary, stats: EventCheckInStats?, onOpenScan: () -> Unit) {
    Column(
        modifier =
        Modifier
            .fillMaxWidth()
            .clip(MaterialTheme.shapes.large)
            .background(Brush.linearGradient(listOf(HeroStart, HeroEnd)))
            .padding(20.dp),
        verticalArrangement = Arrangement.spacedBy(20.dp)
    ) {
        Row(
            horizontalArrangement = Arrangement.spacedBy(16.dp),
            verticalAlignment = Alignment.CenterVertically
        ) {
            Column(modifier = Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                Text(
                    formatEventDate(event.date),
                    color = SparklingAmber,
                    style = MaterialTheme.typography.labelLarge
                )
                Text(event.title, color = WarmCream, style = MaterialTheme.typography.headlineMedium)
                Text(event.timeRange(), color = SlateMist, style = MaterialTheme.typography.bodyLarge)
            }
            if (stats != null && stats.total > 0) CheckInRing(stats)
        }
        if (stats != null && stats.total > 0) {
            Row(modifier = Modifier.fillMaxWidth()) {
                HeroFigure(stats.checked_in, stringResource(R.string.edition_stat_inside), Modifier.weight(1f))
                HeroFigure(
                    (stats.total - stats.checked_in).coerceAtLeast(0),
                    stringResource(R.string.edition_stat_expected),
                    Modifier.weight(1f)
                )
                HeroFigure(stats.total, stringResource(R.string.edition_stat_total), Modifier.weight(1f))
            }
        }
        Button(
            onClick = onOpenScan,
            colors = ButtonDefaults.buttonColors(containerColor = SparklingAmber, contentColor = MidnightNavy),
            contentPadding = PaddingValues(14.dp),
            modifier = Modifier.fillMaxWidth()
        ) {
            Icon(Icons.Default.QrCodeScanner, contentDescription = null)
            Text(
                stringResource(R.string.edition_scan_button),
                style = MaterialTheme.typography.titleMedium,
                modifier = Modifier.padding(start = 8.dp)
            )
        }
    }
}

/** Decoration: the figures below it say the same in words. */
@Composable
private fun CheckInRing(stats: EventCheckInStats) {
    Box(contentAlignment = Alignment.Center, modifier = Modifier.size(84.dp).clearAndSetSemantics { }) {
        CircularProgressIndicator(
            progress = { stats.progress },
            color = SparklingAmber,
            trackColor = ColorWhite.copy(alpha = 0.15f),
            strokeWidth = 8.dp,
            strokeCap = StrokeCap.Round,
            gapSize = 0.dp,
            modifier = Modifier.fillMaxSize()
        )
        Text(
            "${(stats.progress * 100).toInt()}%",
            color = WarmCream,
            style = MaterialTheme.typography.titleMedium
        )
    }
}

@Composable
private fun HeroFigure(value: Int, label: String, modifier: Modifier = Modifier) {
    Column(modifier = modifier) {
        Text(value.toString(), color = WarmCream, style = MaterialTheme.typography.headlineSmall)
        Text(label, color = SlateMist, style = MaterialTheme.typography.labelMedium)
    }
}

@Composable
private fun EventCard(event: EventSummary, stats: EventCheckInStats?, onClick: () -> Unit) {
    AppCard(onClick = onClick, modifier = Modifier.fillMaxWidth()) {
        Column(modifier = Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
            Text(event.title, style = MaterialTheme.typography.titleMedium)
            Text(
                "${formatEventDate(event.date)} · ${event.timeRange()}",
                style = MaterialTheme.typography.bodyMedium,
                color = MaterialTheme.colorScheme.onSurfaceVariant
            )
            if (stats != null && stats.total > 0) {
                Row(
                    modifier = Modifier.padding(top = 8.dp),
                    horizontalArrangement = Arrangement.spacedBy(12.dp),
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    LinearProgressIndicator(
                        progress = { stats.progress },
                        gapSize = 0.dp,
                        drawStopIndicator = { },
                        modifier = Modifier.weight(1f).clearAndSetSemantics { }
                    )
                    Text(
                        stringResource(R.string.edition_checkin_progress_format, stats.checked_in, stats.total),
                        style = MaterialTheme.typography.labelMedium
                    )
                }
            }
        }
    }
}

private val EventCheckInStats.progress: Float
    get() = (checked_in.toFloat() / total).coerceIn(0f, 1f)

private fun EventSummary.timeRange(): String =
    listOfNotNull(start_time, end_time).joinToString(" – ", transform = ::formatEventTime)

/** The month, and what kind of day it is when it is not the festival. */
@Composable
private fun editionTitle(edition: EditionOut): String {
    val type =
        when (edition.edition_type) {
            "bourse" -> stringResource(R.string.edition_type_bourse)
            "capsule_exchange" -> stringResource(R.string.edition_type_capsule_exchange)
            else -> null
        }
    return listOfNotNull(type, formatEditionMonth(edition.month, edition.year)).joinToString(" · ")
}
