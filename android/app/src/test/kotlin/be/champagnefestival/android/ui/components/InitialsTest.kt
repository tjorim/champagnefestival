package be.champagnefestival.android.ui.components

import org.junit.Assert.assertEquals
import org.junit.Test

class InitialsTest {
    @Test
    fun `takes the first and the last word`() {
        assertEquals("JD", initials("jane van der doe"))
        assertEquals("É", initials(" Élise "))
        assertEquals("", initials(" "))
        // One character outside the basic plane is two UTF-16 units.
        assertEquals("😀D", initials("😀x Doe"))
    }
}
