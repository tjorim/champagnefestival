package be.champagnefestival.android.feature.scan

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

class CheckInQrPayloadTest {
    @Test
    fun `reads id and token from the check-in link`() {
        assertEquals(
            CheckInQrPayload("reg-1", "secret"),
            CheckInQrPayload.parse("https://champagnefestival.tjor.im/check-in?id=reg-1#token=secret")
        )
    }

    @Test
    fun `decodes escaped values and accepts a base path and extra parameters`() {
        assertEquals(
            CheckInQrPayload("reg/1", "a+b=c"),
            CheckInQrPayload.parse("https://example.test/preview/check-in?lang=nl&id=reg%2F1#x=1&token=a%2Bb%3Dc")
        )
    }

    @Test
    fun `rejects codes that are not a check-in link`() {
        listOf(
            "https://example.test/events?id=reg-1#token=secret",
            "https://example.test/check-in?id=reg-1",
            "https://example.test/check-in#token=secret",
            "https://example.test/check-in?id=#token=secret",
            "WIFI:S:guest;T:WPA;P:password;;",
            "not a link",
            ""
        ).forEach { assertNull(it, CheckInQrPayload.parse(it)) }
    }
}
