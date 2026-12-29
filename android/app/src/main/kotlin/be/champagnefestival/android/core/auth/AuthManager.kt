package be.champagnefestival.android.core.auth

import android.app.Activity
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import be.champagnefestival.android.BuildConfig
import be.champagnefestival.android.core.storage.ApiBaseUrlOverrideStore
import be.champagnefestival.android.core.storage.SecureSessionStore
import dagger.hilt.android.qualifiers.ApplicationContext
import javax.inject.Inject
import javax.inject.Singleton
import kotlin.coroutines.resume
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.suspendCancellableCoroutine
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext
import net.openid.appauth.AppAuthConfiguration
import net.openid.appauth.AuthState
import net.openid.appauth.AuthorizationException
import net.openid.appauth.AuthorizationRequest
import net.openid.appauth.AuthorizationResponse
import net.openid.appauth.AuthorizationService
import net.openid.appauth.AuthorizationServiceConfiguration
import net.openid.appauth.EndSessionRequest
import net.openid.appauth.ResponseTypeValues

@Singleton
class AuthManager
@Inject
constructor(
    @ApplicationContext private val context: Context,
    private val secureSessionStore: SecureSessionStore,
    private val apiBaseUrlOverrideStore: ApiBaseUrlOverrideStore,
    private val oidcConfig: OidcConfig,
    private val oidcDiscovery: OidcServiceConfigurationDiscovery
) {
    // Looks up the installed browsers, which only a sign-in, refresh or sign-out needs.
    private val authService by lazy {
        AuthorizationService(
            context,
            AppAuthConfiguration.Builder().setConnectionBuilder(OidcConnectionBuilder).build()
        )
    }
    private val refreshMutex = Mutex()
    private val configMutex = Mutex()
    private var cachedConfiguration: Pair<String, AuthorizationServiceConfiguration>? = null

    // Decrypting takes about 100 ms, so the app starts this early on a background thread ([restoreSession]).
    private val restoredState by lazy {
        secureSessionStore.readAuthStateJson()?.let { json ->
            runCatching { AuthState.jsonDeserialize(json) }.getOrNull()
        } ?: AuthState()
    }

    @Volatile
    private var newState: AuthState? = null

    private var authState: AuthState
        get() = newState ?: restoredState
        set(value) {
            newState = value
        }

    private val _loggedIn by lazy { MutableStateFlow(authState.accessToken) }
    val loggedIn: StateFlow<String?> get() = _loggedIn.asStateFlow()

    private val _loginError = MutableStateFlow<Throwable?>(null)

    /** Why the last sign-in failed after the browser returned, or null. */
    val loginError: StateFlow<Throwable?> = _loginError.asStateFlow()

    /** Reads the stored session. Whoever asks for the session before this is done waits for it. */
    fun restoreSession() {
        _loggedIn.value
    }

    suspend fun startLogin(activity: Activity): Result<Unit> {
        _loginError.value = null
        val configuration = runCatching { fetchConfiguration() }.getOrElse { return Result.failure(it) }
        val request =
            AuthorizationRequest
                .Builder(
                    configuration,
                    oidcConfig.clientId,
                    ResponseTypeValues.CODE,
                    oidcConfig.redirectUri
                ).setScope(oidcConfig.scope)
                .build()

        return withContext(Dispatchers.Main) {
            val completionIntent =
                Intent(activity, activity::class.java).apply {
                    flags = Intent.FLAG_ACTIVITY_SINGLE_TOP or Intent.FLAG_ACTIVITY_CLEAR_TOP
                }
            val cancelIntent =
                Intent(activity, activity::class.java).apply {
                    action = "be.champagnefestival.android.AUTH_CANCELLED"
                    flags = Intent.FLAG_ACTIVITY_SINGLE_TOP or Intent.FLAG_ACTIVITY_CLEAR_TOP
                }
            // Throws when the device has no usable browser.
            runCatching {
                authService.performAuthorizationRequest(
                    request,
                    PendingIntent.getActivity(
                        activity,
                        1001,
                        completionIntent,
                        PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_MUTABLE
                    ),
                    PendingIntent.getActivity(
                        activity,
                        1002,
                        cancelIntent,
                        PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_MUTABLE
                    )
                )
            }
        }
    }

    /**
     * Exchanges the stored refresh token for a new access token via AppAuth's own
     * [AuthState] bookkeeping. Used by
     * [be.champagnefestival.android.core.network.TokenAuthenticator] to recover from an
     * expired access token without forcing the user to sign in again mid-shift.
     *
     * The session only ends when the provider refuses the refresh token. A failure to reach
     * the provider keeps it, so a network blip at the venue does not sign the volunteer out.
     */
    suspend fun getFreshAccessToken(): String? = refreshMutex.withLock {
        suspendCancellableCoroutine { continuation ->
            // The server just refused this access token, whatever its own expiry time says.
            authState.needsTokenRefresh = true
            authState.performActionWithFreshTokens(authService) { accessToken, _, exception ->
                if (exception != null || accessToken.isNullOrBlank()) {
                    val refused = exception?.type == AuthorizationException.TYPE_OAUTH_TOKEN_ERROR
                    if (refused || authState.refreshToken == null) clearState()
                    continuation.resume(null)
                    return@performActionWithFreshTokens
                }
                persistState(authState)
                continuation.resume(accessToken)
            }
        }
    }

    suspend fun handleAuthResponse(intent: Intent) {
        // The activity can be recreated with an intent whose code was already exchanged.
        if (authState.isAuthorized) return
        exchangeAuthResponse(intent).onFailure { _loginError.value = it }
    }

    private suspend fun exchangeAuthResponse(intent: Intent): Result<Unit> {
        if (intent.action == "be.champagnefestival.android.AUTH_CANCELLED") {
            return Result.success(Unit)
        }
        val response = AuthorizationResponse.fromIntent(intent)
        val exception = AuthorizationException.fromIntent(intent)
        if (response == null && exception == null) {
            return Result.success(Unit)
        }
        if (exception != null) {
            return Result.failure(exception)
        }

        return suspendCancellableCoroutine { continuation ->
            authService.performTokenRequest(response!!.createTokenExchangeRequest()) {
                    tokenResponse,
                    tokenException
                ->
                if (tokenException != null) {
                    continuation.resume(Result.failure(tokenException))
                } else if (tokenResponse == null) {
                    continuation.resume(Result.failure(IllegalStateException("Token exchange failed.")))
                } else {
                    val newState = AuthState(response, null).apply { update(tokenResponse, tokenException) }
                    persistState(newState)
                    continuation.resume(Result.success(Unit))
                }
            }
        }
    }

    fun getAccessToken(): String? = authState.accessToken

    /**
     * Builds the provider end-session intent, or null when there is nothing to end
     * remotely (no end-session endpoint, or discovery/build failed). Deliberately leaves
     * local state intact: the caller launches this intent and only clears state via
     * [completeLogout] once that launch has returned control to the app. Clearing state
     * here (as the previous implementation did, immediately after `startActivity`, which
     * returns as soon as the browser is merely requested to open) would report the app as
     * signed out before the user has even seen the end-session screen — if that flow is
     * then cancelled or fails, the provider session can stay alive while the app already
     * believes it's logged out, and the next sign-in then silently succeeds via SSO.
     */
    suspend fun buildLogoutIntent(): Intent? {
        val stateToEnd = authState
        return runCatching {
            val configuration = fetchConfiguration()
            if (configuration.endSessionEndpoint == null) return@runCatching null
            val builder =
                EndSessionRequest
                    .Builder(configuration)
                    .setPostLogoutRedirectUri(oidcConfig.redirectUri)
            stateToEnd.idToken?.let(builder::setIdTokenHint)
            authService.getEndSessionRequestIntent(builder.build())
        }.onFailure { exception ->
            if (exception is CancellationException) throw exception
        }.getOrNull()
    }

    /**
     * Clears local session state. Call once the intent from [buildLogoutIntent] has been
     * launched and returned control to the app — whatever the outcome, completed or
     * cancelled — or immediately when [buildLogoutIntent] returned null and there was
     * nothing to launch. Never call this before that round trip has had a chance to run;
     * see [buildLogoutIntent] for why the ordering matters.
     */
    fun completeLogout() {
        clearState()
    }

    /**
     * OIDC discovery only needs to happen once per process; the issuer's configuration
     * does not change at runtime. Cache it so login and every token refresh don't each
     * pay for a round trip to the discovery endpoint.
     */
    private suspend fun fetchConfiguration(): AuthorizationServiceConfiguration {
        val apiBaseUrl = apiBaseUrlOverrideStore.override.value ?: BuildConfig.API_BASE_URL
        cachedConfiguration?.takeIf { it.first == apiBaseUrl }?.let { return it.second }
        return configMutex.withLock {
            cachedConfiguration?.takeIf { it.first == apiBaseUrl }?.second
                ?: oidcDiscovery.fetch(apiBaseUrl).also { cachedConfiguration = apiBaseUrl to it }
        }
    }

    private fun persistState(state: AuthState) {
        authState = state
        secureSessionStore.writeAuthStateJson(state.jsonSerializeString())
        _loggedIn.value = state.accessToken
    }

    private fun clearState() {
        authState = AuthState()
        secureSessionStore.clear()
        _loggedIn.value = null
    }
}
