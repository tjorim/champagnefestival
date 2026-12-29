package be.champagnefestival.android.core.auth

import android.net.Uri
import be.champagnefestival.android.BuildConfig
import java.net.HttpURLConnection
import java.net.URL
import java.util.concurrent.TimeUnit
import net.openid.appauth.connectivity.ConnectionBuilder
import net.openid.appauth.connectivity.DefaultConnectionBuilder

/**
 * AppAuth's default builder refuses plain HTTP, which makes sign-in against a local OIDC
 * provider impossible. Debug and benchmark builds allow it, and only for the development hosts that
 * [OidcServiceConfigurationDiscovery] and the debug network security config already accept.
 */
object OidcConnectionBuilder : ConnectionBuilder {
    private val TIMEOUT_MILLIS = TimeUnit.SECONDS.toMillis(15).toInt()

    override fun openConnection(uri: Uri): HttpURLConnection {
        if (!BuildConfig.ALLOW_LOCAL_HTTP || uri.scheme != "http" || uri.host !in CLEARTEXT_DEV_HOSTS) {
            return DefaultConnectionBuilder.INSTANCE.openConnection(uri)
        }
        return (URL(uri.toString()).openConnection() as HttpURLConnection).apply {
            connectTimeout = TIMEOUT_MILLIS
            readTimeout = TIMEOUT_MILLIS
            instanceFollowRedirects = false
        }
    }
}
