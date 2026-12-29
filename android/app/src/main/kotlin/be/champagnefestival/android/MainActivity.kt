package be.champagnefestival.android

import android.os.Bundle
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.consumeWindowInsets
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.statusBars
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.material3.MaterialTheme
import androidx.compose.runtime.getValue
import androidx.compose.ui.Modifier
import androidx.core.splashscreen.SplashScreen.Companion.installSplashScreen
import androidx.fragment.app.FragmentActivity
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.lifecycle.lifecycleScope
import be.champagnefestival.android.app.NavGraph
import be.champagnefestival.android.feature.lock.BiometricGate
import be.champagnefestival.android.ui.components.ConnectivityBanner
import be.champagnefestival.android.ui.components.PendingSyncBanner
import be.champagnefestival.android.ui.components.RefusedCheckInsBanner
import be.champagnefestival.android.ui.theme.ChampagneFestivalTheme
import kotlinx.coroutines.launch

class MainActivity : FragmentActivity() {
    private val app: ChampagneFestivalApp
        get() = application as ChampagneFestivalApp

    override fun onCreate(savedInstanceState: Bundle?) {
        val splashScreen = installSplashScreen()
        // The lock setting is read from disk; until then it is unknown which screen to show.
        splashScreen.setKeepOnScreenCondition { app.biometricLockController.lockEnabledFlow.value == null }
        enableEdgeToEdge()
        super.onCreate(savedInstanceState)
        lifecycleScope.launch {
            app.authManager.handleAuthResponse(intent)
        }
        setContent {
            ChampagneFestivalTheme {
                BiometricGate(app = app) {
                    val isOnline by app.connectivityObserver.isOnline.collectAsStateWithLifecycle()
                    val pendingCheckIns by app.pendingCheckInStore.pending.collectAsStateWithLifecycle()
                    val refusedCheckIns by app.checkInSyncManager.refusedCount.collectAsStateWithLifecycle()
                    val hasBanner = !isOnline || pendingCheckIns.isNotEmpty() || refusedCheckIns > 0
                    val background = MaterialTheme.colorScheme.background
                    Column(modifier = Modifier.fillMaxSize().background(background)) {
                        // The app draws behind the status bar, so the banners have to stay clear of it
                        // and the screens below them must not leave room for it a second time.
                        Column(modifier = if (hasBanner) Modifier.statusBarsPadding() else Modifier) {
                            if (!isOnline) {
                                ConnectivityBanner()
                            }
                            if (pendingCheckIns.isNotEmpty()) {
                                PendingSyncBanner(count = pendingCheckIns.size)
                            }
                            if (refusedCheckIns > 0) {
                                RefusedCheckInsBanner(
                                    count = refusedCheckIns,
                                    onDismiss = app.checkInSyncManager::acknowledgeRefused
                                )
                            }
                        }
                        NavGraph(
                            app = app,
                            modifier =
                            Modifier
                                .weight(1f)
                                .then(
                                    if (hasBanner) Modifier.consumeWindowInsets(WindowInsets.statusBars) else Modifier
                                )
                        )
                    }
                }
            }
        }
    }

    override fun onNewIntent(intent: android.content.Intent) {
        super.onNewIntent(intent)
        setIntent(intent)
        lifecycleScope.launch {
            app.authManager.handleAuthResponse(intent)
        }
    }
}
