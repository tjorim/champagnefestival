package be.champagnefestival.android.feature.tables

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.gestures.detectTransformGestures
import androidx.compose.material3.MaterialTheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clipToBounds
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Rect
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.PathEffect
import androidx.compose.ui.graphics.drawscope.DrawScope
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.drawscope.rotate
import androidx.compose.ui.graphics.drawscope.withTransform
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.layout.onSizeChanged
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.TextLayoutResult
import androidx.compose.ui.text.TextMeasurer
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.drawText
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.rememberTextMeasurer
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.Constraints
import androidx.compose.ui.unit.Density
import androidx.compose.ui.unit.sp
import be.champagnefestival.android.data.model.TableOccupancy
import be.champagnefestival.android.data.model.VenuePlanArea
import be.champagnefestival.android.data.model.VenuePlanLayout
import be.champagnefestival.android.data.model.VenuePlanTable
import be.champagnefestival.android.data.model.occupancy
import be.champagnefestival.android.ui.components.StatusTone
import be.champagnefestival.android.ui.components.colors
import kotlin.math.cos
import kotlin.math.max
import kotlin.math.min
import kotlin.math.roundToInt
import kotlin.math.sin

// The canvas of docs/floor-plan-coordinates.md, in its own pixels ("units" here).
private const val UNITS_PER_METER = 28f
private const val MIN_CANVAS_WIDTH = 280f
private const val MIN_CANVAS_HEIGHT = 180f
private const val MIN_AREA_WIDTH = 40f
private const val MIN_AREA_HEIGHT = 24f

// The plan does not carry the size of a table, so every table gets the size its name needs.
private val TABLE_SIZE = Size(64f, 40f)
private const val MAX_ZOOM = 6f

internal fun VenuePlanLayout.canvasSize(): Size = Size(
    max(MIN_CANVAS_WIDTH, (room?.width_m ?: 20.0).toFloat() * UNITS_PER_METER),
    max(MIN_CANVAS_HEIGHT, (room?.length_m ?: 15.0).toFloat() * UNITS_PER_METER)
)

private fun VenuePlanTable.bounds(canvas: Size): Rect =
    Rect(Offset(canvas.width * x.toFloat() / 100, canvas.height * y.toFloat() / 100), TABLE_SIZE)

private fun VenuePlanArea.bounds(canvas: Size): Rect = Rect(
    Offset(canvas.width * x.toFloat() / 100, canvas.height * y.toFloat() / 100),
    Size(
        max(MIN_AREA_WIDTH, width_m.toFloat() * UNITS_PER_METER),
        max(MIN_AREA_HEIGHT, length_m.toFloat() * UNITS_PER_METER)
    )
)

/** The table at [point] of the layout's canvas, taking its rotation into account. */
internal fun VenuePlanLayout.tableAt(point: Offset): VenuePlanTable? = tables.lastOrNull { table ->
    val bounds = table.bounds(canvasSize())
    val angle = Math.toRadians(-table.rotation.toDouble())
    val fromCenter = point - bounds.center
    val unrotated =
        Offset(
            (fromCenter.x * cos(angle) - fromCenter.y * sin(angle)).toFloat(),
            (fromCenter.x * sin(angle) + fromCenter.y * cos(angle)).toFloat()
        )
    bounds.contains(bounds.center + unrotated)
}

internal val TableOccupancy.tone: StatusTone
    get() = when (this) {
        TableOccupancy.FREE -> StatusTone.NEUTRAL
        TableOccupancy.PARTLY -> StatusTone.SUCCESS
        TableOccupancy.FULL -> StatusTone.WARNING
        TableOccupancy.OVER_CAPACITY -> StatusTone.ERROR
    }

/**
 * The room as a drawing that can be moved and zoomed. It is one picture to a screen reader
 * ([contentDescription] points to the list, which has the same tables in words).
 */
@Composable
internal fun FloorPlan(
    layout: VenuePlanLayout,
    selectedTableId: String?,
    focusTableId: String?,
    onSelect: (VenuePlanTable?) -> Unit,
    contentDescription: String,
    modifier: Modifier = Modifier
) {
    val canvas = remember(layout) { layout.canvasSize() }
    var viewport by remember { mutableStateOf(Size.Zero) }
    var zoom by remember(layout.id) { mutableFloatStateOf(1f) }
    var pan by remember(layout.id) { mutableStateOf(Offset.Zero) }
    val currentOnSelect by rememberUpdatedState(onSelect)
    val currentLayout by rememberUpdatedState(layout)

    /** Scale that shows the whole room. */
    fun fit() = min(viewport.width / canvas.width, viewport.height / canvas.height)

    fun origin() = Offset(
        (viewport.width - canvas.width * fit() * zoom) / 2,
        (viewport.height - canvas.height * fit() * zoom) / 2
    ) + pan

    /** Keeps the room in view: it can move as far as it is larger than the screen. */
    fun limit(offset: Offset): Offset {
        val slackX = max(0f, (canvas.width * fit() * zoom - viewport.width) / 2)
        val slackY = max(0f, (canvas.height * fit() * zoom - viewport.height) / 2)
        return Offset(offset.x.coerceIn(-slackX, slackX), offset.y.coerceIn(-slackY, slackY))
    }

    // A table that was chosen elsewhere may be too small to find in the whole room.
    LaunchedEffect(layout.id, viewport != Size.Zero) {
        val table = layout.tables.firstOrNull { it.id == focusTableId } ?: return@LaunchedEffect
        if (viewport == Size.Zero) return@LaunchedEffect
        zoom = 2f
        val center = table.bounds(canvas).center
        pan = limit(Offset(canvas.width / 2 - center.x, canvas.height / 2 - center.y) * (fit() * zoom))
    }

    val painter = rememberFloorPlanPainter()
    Canvas(
        modifier =
        modifier
            .clipToBounds()
            .onSizeChanged { viewport = Size(it.width.toFloat(), it.height.toFloat()) }
            .semantics { this.contentDescription = contentDescription }
            .pointerInput(layout.id) {
                detectTransformGestures { centroid, drag, gestureZoom, _ ->
                    val before = (centroid - origin()) / (fit() * zoom)
                    zoom = (zoom * gestureZoom).coerceIn(1f, MAX_ZOOM)
                    // The point under the fingers stays under them.
                    val moved = centroid - (origin() + before * (fit() * zoom))
                    pan = limit(pan + moved + drag)
                }
            }.pointerInput(layout.id) {
                detectTapGestures { tap ->
                    currentOnSelect(currentLayout.tableAt((tap - origin()) / (fit() * zoom)))
                }
            }
    ) {
        withTransform({
            translate(origin().x, origin().y)
            scale(fit() * zoom, fit() * zoom, Offset.Zero)
        }) {
            painter.draw(this, layout, canvas, selectedTableId)
        }
    }
}

@Composable
private fun rememberFloorPlanPainter(): FloorPlanPainter {
    val measurer = rememberTextMeasurer(cacheSize = 128)
    val colors = MaterialTheme.colorScheme
    val tones = StatusTone.entries.associateWith { it.colors() }
    return remember(measurer, colors, tones) {
        FloorPlanPainter(
            measurer = measurer,
            floor = colors.surfaceContainerLowest,
            wall = colors.outline,
            area = colors.surfaceContainerHighest,
            areaText = colors.onSurfaceVariant,
            selected = colors.primary to colors.onPrimary,
            tones = tones
        )
    }
}

@Suppress("LongParameterList") // The colors, read once outside the drawing.
private class FloorPlanPainter(
    private val measurer: TextMeasurer,
    private val floor: Color,
    private val wall: Color,
    private val area: Color,
    private val areaText: Color,
    private val selected: Pair<Color, Color>,
    private val tones: Map<StatusTone, Pair<Color, Color>>
) {
    fun draw(scope: DrawScope, layout: VenuePlanLayout, canvas: Size, selectedTableId: String?) = with(scope) {
        drawRoundRect(floor, size = canvas, cornerRadius = CornerRadius(10f))
        drawRoundRect(wall, size = canvas, cornerRadius = CornerRadius(10f), style = Stroke(2f))
        layout.areas.forEach { item ->
            val bounds = item.bounds(canvas)
            rotate(item.rotation.toFloat(), bounds.center) {
                drawRoundRect(area, bounds.topLeft, bounds.size, CornerRadius(6f))
                drawRoundRect(
                    wall,
                    bounds.topLeft,
                    bounds.size,
                    CornerRadius(6f),
                    Stroke(1f, pathEffect = PathEffect.dashPathEffect(floatArrayOf(5f, 4f)))
                )
                drawCentered(measure(item.label, 16f, areaText, bounds.width), bounds.center)
            }
        }
        layout.tables.forEach { drawTable(it, canvas, it.id == selectedTableId) }
    }

    private fun DrawScope.drawTable(table: VenuePlanTable, canvas: Size, isSelected: Boolean) {
        val bounds = table.bounds(canvas)
        val (container, content) = if (isSelected) selected else tones.getValue(table.occupancy.tone)
        rotate(table.rotation.toFloat(), bounds.center) {
            drawRoundRect(container, bounds.topLeft, bounds.size, CornerRadius(8f))
            drawRoundRect(content, bounds.topLeft, bounds.size, CornerRadius(8f), Stroke(1.5f))
            drawCentered(
                measure(table.name, 18f, content, bounds.width, FontWeight.Bold),
                bounds.center - Offset(0f, 8f)
            )
            drawCentered(
                measure("${table.occupied_seats}/${table.capacity}", 13f, content, bounds.width),
                bounds.center + Offset(0f, 10f)
            )
        }
    }

    // Text is laid out in canvas units, so it grows with the plan and not with the font setting.
    private fun measure(text: String, size: Float, color: Color, maxWidth: Float, weight: FontWeight? = null) =
        measurer.measure(
            text = text,
            style = TextStyle(color = color, fontSize = size.sp, fontWeight = weight),
            overflow = TextOverflow.Ellipsis,
            maxLines = 1,
            constraints = Constraints(maxWidth = (maxWidth - 4).roundToInt().coerceAtLeast(1)),
            density = Density(1f, 1f)
        )

    private fun DrawScope.drawCentered(text: TextLayoutResult, center: Offset) =
        drawText(text, topLeft = center - Offset(text.size.width / 2f, text.size.height / 2f))
}
