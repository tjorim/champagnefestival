package be.champagnefestival.android.core.network

import be.champagnefestival.android.BuildConfig
import be.champagnefestival.android.core.auth.AuthManager
import be.champagnefestival.android.core.storage.ApiBaseUrlOverrideStore
import be.champagnefestival.android.data.api.ChampagneApiService
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.flow.StateFlow
import okhttp3.OkHttpClient
import okhttp3.logging.HttpLoggingInterceptor

class NetworkModule(
    apiBaseUrlOverrideStore: ApiBaseUrlOverrideStore,
    authManager: AuthManager,
    isOnline: StateFlow<Boolean>,
    applicationScope: CoroutineScope
) {
    private val client =
        OkHttpClient
            .Builder()
            .apply {
                certificatePinner(CertificatePinnerProvider.forCurrentBuild())
                authenticator(TokenAuthenticator(authManager))
            }.addInterceptor(
                DynamicBaseUrlInterceptor {
                    apiBaseUrlOverrideStore.currentOverrideBlocking() ?: BuildConfig.API_BASE_URL
                }
            ).addInterceptor(
                HttpLoggingInterceptor().apply {
                    // Search terms are guest names, so a shipped app must not write addresses to the device log.
                    level =
                        if (BuildConfig.DEBUG) HttpLoggingInterceptor.Level.BODY else HttpLoggingInterceptor.Level.NONE
                }
            ).build()

    val apiService: ChampagneApiService = ApiServiceFactory.create(BuildConfig.API_BASE_URL, client)

    val liveUpdates =
        LiveUpdates(
            client = client,
            streamUrl = "${BuildConfig.API_BASE_URL.trimEnd('/')}/api/live/stream",
            isOnline = isOnline,
            authTokenProvider = authManager::getAccessToken,
            scope = applicationScope
        )
}
