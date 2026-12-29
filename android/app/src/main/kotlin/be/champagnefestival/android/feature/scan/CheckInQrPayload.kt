package be.champagnefestival.android.feature.scan

import java.net.URI
import java.net.URISyntaxException
import java.net.URLDecoder

/** The registration a guest's QR code points at, and the token that proves it. */
data class CheckInQrPayload(val registrationId: String, val token: String) {
    companion object {
        /**
         * Parses the link in a guest's QR code, `<origin>/check-in?id=<id>#token=<token>`, the way
         * `parseCheckInUrl` in the web app's `CheckInScanner.tsx` does. Returns null for any other code.
         */
        fun parse(rawValue: String): CheckInQrPayload? {
            val uri =
                try {
                    URI(rawValue.trim())
                } catch (_: URISyntaxException) {
                    return null
                }
            if (uri.path?.endsWith("/check-in") != true) return null
            val id = uri.rawQuery.parameter("id") ?: return null
            val token = uri.rawFragment.parameter("token") ?: return null
            return CheckInQrPayload(id, token)
        }

        private fun String?.parameter(name: String): String? = this
            ?.split("&")
            ?.firstOrNull { it.startsWith("$name=") }
            ?.substringAfter("=")
            ?.let { runCatching { URLDecoder.decode(it, "UTF-8") }.getOrNull() }
            ?.takeIf { it.isNotBlank() }
    }
}
