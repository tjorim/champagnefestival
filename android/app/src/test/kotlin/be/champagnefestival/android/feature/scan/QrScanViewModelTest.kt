package be.champagnefestival.android.feature.scan

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Test

class QrScanViewModelTest {
    private var now = 0L
    private val viewModel = QrScanViewModel(clock = { now })
    private val code = "https://example.test/check-in?id=reg-1#token=secret"

    @Test
    fun `a code still in view after the result screen is not accepted again`() {
        assertNotNull(viewModel.parseQrPayload(code, "invalid"))

        now = 60_000
        viewModel.onScannerShown()
        repeat(5) {
            now += 1_000
            assertNull(viewModel.parseQrPayload(code, "invalid"))
        }
        assertNull(viewModel.errorMessage.value)
    }

    @Test
    fun `the same code is accepted again after it left the view`() {
        viewModel.parseQrPayload(code, "invalid")
        now += QrScanViewModel.RESCAN_GAP_MILLIS

        assertNotNull(viewModel.parseQrPayload(code, "invalid"))
    }

    @Test
    fun `the next guest is accepted at once`() {
        viewModel.parseQrPayload(code, "invalid")

        assertEquals("reg-2", viewModel.parseQrPayload(code.replace("reg-1", "reg-2"), "invalid")?.registrationId)
    }

    @Test
    fun `an unrelated code is reported once while it stays in view`() {
        assertNull(viewModel.parseQrPayload("hello", "invalid"))
        assertEquals("invalid", viewModel.errorMessage.value)

        viewModel.clearError()
        assertNull(viewModel.parseQrPayload("hello", "invalid"))
        assertNull(viewModel.errorMessage.value)
    }
}
