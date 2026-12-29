package be.champagnefestival.android.data.model

import kotlinx.serialization.Serializable

// Positions follow docs/floor-plan-coordinates.md: x and y are percentages of the room's canvas,
// measured at the top-left corner, and rotation is clockwise around the center.

@Serializable
data class VenuePlan(val edition_id: String, val layouts: List<VenuePlanLayout>)

@Serializable
data class VenuePlanLayout(
    val id: String,
    val event_id: String,
    val event_title: String,
    val date: String? = null,
    val label: String,
    val room: VenuePlanRoom? = null,
    val tables: List<VenuePlanTable>,
    val areas: List<VenuePlanArea>
)

@Serializable
data class VenuePlanRoom(val id: String, val name: String, val width_m: Double, val length_m: Double)

@Serializable
data class VenuePlanTable(
    val id: String,
    val name: String,
    val capacity: Int,
    val x: Double,
    val y: Double,
    val rotation: Int,
    val occupied_seats: Int,
    val exclusive: Boolean = false
)

@Serializable
data class VenuePlanArea(
    val id: String,
    val label: String,
    val x: Double,
    val y: Double,
    val rotation: Int,
    val width_m: Double,
    val length_m: Double
)

enum class TableOccupancy { FREE, PARTLY, FULL, OVER_CAPACITY }

val VenuePlanTable.occupancy: TableOccupancy
    get() = when {
        occupied_seats > capacity -> TableOccupancy.OVER_CAPACITY
        exclusive || occupied_seats == capacity -> TableOccupancy.FULL
        occupied_seats > 0 -> TableOccupancy.PARTLY
        else -> TableOccupancy.FREE
    }

val VenuePlanLayout.roomName: String
    get() = room?.name ?: label
