package be.champagnefestival.android.feature.tables

import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import be.champagnefestival.android.data.model.CheckInGuestOut
import be.champagnefestival.android.data.model.OrderItem
import be.champagnefestival.android.data.model.TableOccupancy
import be.champagnefestival.android.data.model.TableOrders
import be.champagnefestival.android.data.model.VenuePlanLayout
import be.champagnefestival.android.data.model.VenuePlanRoom
import be.champagnefestival.android.data.model.VenuePlanTable
import be.champagnefestival.android.data.model.occupancy
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

class TablesTest {
    private fun table(id: String, x: Double = 0.0, y: Double = 0.0, rotation: Int = 0, seats: Int = 0) =
        VenuePlanTable(id, id, capacity = 8, x = x, y = y, rotation = rotation, occupied_seats = seats)

    private fun layout(id: String, eventId: String, vararg tables: VenuePlanTable, room: VenuePlanRoom? = null) =
        VenuePlanLayout(id, eventId, eventId, label = "", room = room, tables = tables.toList(), areas = emptyList())

    @Test
    fun `tables sort the way people count them`() {
        assertEquals(listOf("Bar", "S1", "T2", "T10"), listOf("T10", "Bar", "T2", "S1").sortedWith(tableNameOrder))
    }

    @Test
    fun `opens the layout of the table, else of the event, else the first`() {
        val layouts = listOf(layout("a", "fri", table("t1")), layout("b", "sat", table("t2")))

        assertEquals("b", layouts.initial("t2", "fri")?.id)
        assertEquals("b", layouts.initial("gone", "sat")?.id)
        assertEquals("a", layouts.initial(null, null)?.id)
        assertNull(emptyList<VenuePlanLayout>().initial("t1", "fri"))
    }

    @Test
    fun `a small room still has the minimum canvas of the coordinate contract`() {
        assertEquals(Size(280f, 180f), layout("a", "fri", room = VenuePlanRoom("r", "r", 5.0, 4.0)).canvasSize())
        assertEquals(Size(560f, 280f), layout("a", "fri", room = VenuePlanRoom("r", "r", 20.0, 10.0)).canvasSize())
    }

    @Test
    fun `a tap finds the table, also when it is turned`() {
        val room = VenuePlanRoom("r", "r", 20.0, 10.0)
        // 64 x 40 at (280, 140): upright it covers x 280-344 and y 140-180, turned x 292-332 and y 128-192.
        val upright = layout("a", "fri", table("t1", 50.0, 50.0), room = room)
        val turned = layout("a", "fri", table("t1", 50.0, 50.0, rotation = 90), room = room)

        assertEquals("t1", upright.tableAt(Offset(284f, 160f))?.id)
        assertNull(upright.tableAt(Offset(312f, 188f)))
        assertEquals("t1", turned.tableAt(Offset(312f, 188f))?.id)
        assertNull(turned.tableAt(Offset(284f, 160f)))
    }

    @Test
    fun `occupancy follows the seats, and a private table is full`() {
        assertEquals(TableOccupancy.FREE, table("t").occupancy)
        assertEquals(TableOccupancy.PARTLY, table("t", seats = 3).occupancy)
        assertEquals(TableOccupancy.FULL, table("t", seats = 8).occupancy)
        assertEquals(TableOccupancy.FULL, table("t", seats = 3).copy(exclusive = true).occupancy)
        assertEquals(TableOccupancy.OVER_CAPACITY, table("t", seats = 9).occupancy)
    }

    @Test
    fun `adds up what the table still has to get`() {
        fun guest(id: String, status: String, vararg items: OrderItem) = CheckInGuestOut(
            id = id,
            name = id,
            event_id = "fri",
            event_title = "fri",
            guest_count = 2,
            order_items = items.toList(),
            status = status,
            checked_in = false,
            strap_issued = false
        )
        val brut =
            OrderItem("p1", "Fles Brut", name_en = "Bottle", quantity = 3, price = 1.0, category = "c")
        val orders =
            TableOrders(
                "t1",
                "T1",
                listOf(
                    guest("a", "confirmed", brut.copy(delivered_quantity = 1)),
                    guest("b", "confirmed", brut, brut.copy(product_id = "p2", delivered_quantity = 3)),
                    guest("c", "cancelled", brut)
                )
            )

        assertEquals(listOf("Bottle" to 5), orders.toHandOver("en"))
        // No French translation: the Dutch name.
        assertEquals(listOf("Fles Brut" to 5), orders.toHandOver("fr"))
    }
}
