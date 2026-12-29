package be.champagnefestival.android.app

import android.net.Uri
import androidx.compose.animation.core.tween
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.consumeWindowInsets
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.text.TextAutoSize
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.CalendarToday
import androidx.compose.material.icons.filled.People
import androidx.compose.material.icons.filled.QrCodeScanner
import androidx.compose.material.icons.filled.Settings
import androidx.compose.material.icons.filled.TableRestaurant
import androidx.compose.material3.Icon
import androidx.compose.material3.LocalTextStyle
import androidx.compose.material3.NavigationBar
import androidx.compose.material3.NavigationBarItem
import androidx.compose.material3.NavigationRail
import androidx.compose.material3.NavigationRailItem
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.remember
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.platform.LocalWindowInfo
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.lifecycle.viewmodel.compose.viewModel
import androidx.navigation.NavBackStackEntry
import androidx.navigation.NavController
import androidx.navigation.NavGraphBuilder
import androidx.navigation.NavHostController
import androidx.navigation.compose.NavHost
import androidx.navigation.compose.composable
import androidx.navigation.compose.currentBackStackEntryAsState
import androidx.navigation.compose.rememberNavController
import be.champagnefestival.android.ChampagneFestivalApp
import be.champagnefestival.android.R
import be.champagnefestival.android.core.di.simpleFactory
import be.champagnefestival.android.feature.edition.ActiveEditionScreen
import be.champagnefestival.android.feature.edition.ActiveEditionViewModel
import be.champagnefestival.android.feature.edition.currentEvent
import be.champagnefestival.android.feature.guests.GuestListScreen
import be.champagnefestival.android.feature.guests.GuestListViewModel
import be.champagnefestival.android.feature.login.LoginScreen
import be.champagnefestival.android.feature.login.LoginViewModel
import be.champagnefestival.android.feature.registration.CheckInViewModel
import be.champagnefestival.android.feature.registration.RegistrationDetailScreen
import be.champagnefestival.android.feature.registration.RegistrationDetailViewModel
import be.champagnefestival.android.feature.scan.QrScanScreen
import be.champagnefestival.android.feature.scan.QrScanViewModel
import be.champagnefestival.android.feature.settings.SettingsScreen
import be.champagnefestival.android.feature.settings.SettingsViewModel
import be.champagnefestival.android.feature.tables.TableOrdersScreen
import be.champagnefestival.android.feature.tables.TableOrdersViewModel
import be.champagnefestival.android.feature.tables.TablesScreen
import be.champagnefestival.android.feature.tables.TablesViewModel
import be.champagnefestival.android.ui.UiState

private object Routes {
    const val Login = "login"
    const val Edition = "edition"
    const val Guests = "guests"
    const val Scan = "scan"
    const val Tables = "tables"
    const val Settings = "settings"
    const val Registration = "registration/{id}/{token}"
    const val Guest = "guest/{id}"
    const val Table = "table/{id}"
    const val Plan = "plan/{id}"

    /** Screens that show nothing useful without a signed-in volunteer. */
    val NeedSession = setOf(Edition, Guests, Tables, Guest, Table, Plan)
}

private enum class Tab(val route: String, val label: Int, val icon: ImageVector) {
    Edition(Routes.Edition, R.string.nav_today_label, Icons.Default.CalendarToday),
    Guests(Routes.Guests, R.string.nav_guests_label, Icons.Default.People),
    Scan(Routes.Scan, R.string.nav_scan_label, Icons.Default.QrCodeScanner),
    Tables(Routes.Tables, R.string.nav_tables_label, Icons.Default.TableRestaurant),
    Settings(Routes.Settings, R.string.nav_settings_label, Icons.Default.Settings)
}

private const val FADE_MILLIS = 150
private val WIDE_SCREEN = 600.dp

@Composable
fun NavGraph(app: ChampagneFestivalApp, modifier: Modifier = Modifier) {
    val navController = rememberNavController()
    // Fixed for this graph: a changed start destination would rebuild it and drop the back stack.
    val startDestination =
        remember { if (!app.authManager.getAccessToken().isNullOrBlank()) Routes.Edition else Routes.Login }
    val session by app.authManager.loggedIn.collectAsStateWithLifecycle()
    val isSignedIn = !session.isNullOrBlank()
    val currentRoute = navController.currentBackStackEntryAsState().value?.destination?.route

    // The session can end mid-shift (revoked, or expired refresh token): ask for a new sign-in
    // instead of leaving staff on a screen where every request fails.
    LaunchedEffect(session, currentRoute) {
        if (!isSignedIn && currentRoute in Routes.NeedSession) navController.restartAt(Routes.Login)
    }

    // Shared by the tabs that need the program, so switching between them does not fetch it again.
    val editionViewModel: ActiveEditionViewModel =
        viewModel(
            factory = simpleFactory { ActiveEditionViewModel(app.editionRepository, app.authManager::getAccessToken) }
        )

    // The sign-in screen opens the settings too; the other tabs are of no use there.
    val currentTab = Tab.entries.firstOrNull { it.route == currentRoute }?.takeIf { isSignedIn }
    val isWide = LocalWindowInfo.current.containerDpSize.width >= WIDE_SCREEN
    Row(modifier = modifier) {
        if (currentTab != null && isWide) TabRail(currentTab, navController::openTab)
        Scaffold(
            contentWindowInsets = WindowInsets(0),
            bottomBar = { if (currentTab != null && !isWide) TabBar(currentTab, navController::openTab) },
            modifier = Modifier.weight(1f)
        ) { padding ->
            NavHost(
                navController = navController,
                startDestination = startDestination,
                enterTransition = { fadeIn(tween(FADE_MILLIS)) },
                exitTransition = { fadeOut(tween(FADE_MILLIS)) },
                modifier = Modifier.padding(padding).consumeWindowInsets(padding)
            ) {
                signInAndSettings(app, navController)
                tabs(app, navController, editionViewModel)
                details(app, navController, editionViewModel)
            }
        }
    }
}

private fun NavGraphBuilder.signInAndSettings(app: ChampagneFestivalApp, navController: NavHostController) {
    composable(Routes.Login) {
        val viewModel: LoginViewModel = viewModel(factory = simpleFactory { LoginViewModel(app.authManager) })
        LoginScreen(
            viewModel = viewModel,
            onLoggedIn = { navController.restartAt(Routes.Edition) },
            onOpenSettings = { navController.navigate(Routes.Settings) }
        )
    }

    composable(Routes.Settings) {
        val viewModel: SettingsViewModel =
            viewModel(
                factory =
                simpleFactory {
                    SettingsViewModel(app.apiBaseUrlOverrideStore, app.biometricLockPreferencesStore, app.authManager)
                }
            )
        val session by app.authManager.loggedIn.collectAsStateWithLifecycle()
        SettingsScreen(
            viewModel = viewModel,
            isSignedIn = !session.isNullOrBlank(),
            onBack = { navController.popBackStack() },
            onLoggedOut = { navController.restartAt(Routes.Login) }
        )
    }
}

private fun NavGraphBuilder.tabs(
    app: ChampagneFestivalApp,
    navController: NavHostController,
    editionViewModel: ActiveEditionViewModel
) {
    val liveChanges = app.networkModule.liveUpdates.changes

    composable(Routes.Edition) {
        ActiveEditionScreen(
            viewModel = editionViewModel,
            liveChanges = liveChanges,
            onOpenScan = { navController.openTab(Tab.Scan) },
            onOpenEvent = { eventId ->
                navController.openTab(Tab.Guests)
                navController.currentBackStackEntry?.savedStateHandle?.set(EVENT_TO_SHOW, eventId)
            }
        )
    }

    composable(Routes.Guests) { entry ->
        val viewModel: GuestListViewModel =
            viewModel(
                factory = simpleFactory { GuestListViewModel(app.checkInRepository, app.authManager::getAccessToken) }
            )
        val edition by editionViewModel.uiState.collectAsStateWithLifecycle()
        val events = (edition as? UiState.Success)?.data?.events.orEmpty()
        LaunchedEffect(edition) {
            if (edition != UiState.Loading) viewModel.start(events.currentEvent()?.id)
        }
        LaunchedEffect(entry) {
            entry.savedStateHandle.getStateFlow<String?>(EVENT_TO_SHOW, null).collect { eventId ->
                if (eventId != null) {
                    viewModel.showEvent(eventId)
                    entry.savedStateHandle[EVENT_TO_SHOW] = null
                }
            }
        }
        GuestListScreen(
            viewModel = viewModel,
            events = events,
            liveChanges = liveChanges,
            onOpenGuest = navController::openGuest
        )
    }

    composable(Routes.Scan) {
        val viewModel: QrScanViewModel = viewModel(factory = simpleFactory { QrScanViewModel() })
        val checkInViewModel: CheckInViewModel =
            viewModel(
                factory =
                simpleFactory {
                    CheckInViewModel(app.checkInRepository, app.connectivityObserver, app.pendingCheckInStore)
                }
            )
        QrScanScreen(
            viewModel = viewModel,
            checkInViewModel = checkInViewModel,
            eventTitles = editionViewModel.eventTitles(),
            onManualEntrySubmitted = { registrationId, token ->
                // Manual entry is the exception path (damaged/unscannable code), so route
                // through the detail screen for a review step before checking in.
                navController.navigate("registration/${Uri.encode(registrationId)}/${Uri.encode(token)}")
            },
            onOpenGuest = navController::openGuest,
            onOpenLookup = { navController.openTab(Tab.Guests) }
        )
    }

    composable(Routes.Tables) { TablesRoute(app, navController, editionViewModel) }
}

private fun NavGraphBuilder.details(
    app: ChampagneFestivalApp,
    navController: NavHostController,
    editionViewModel: ActiveEditionViewModel
) {
    composable(Routes.Guest) { entry ->
        GuestRoute(app, navController, editionViewModel, entry.argument("id"), token = null)
    }

    composable(Routes.Registration) { entry ->
        GuestRoute(app, navController, editionViewModel, entry.argument("id"), entry.argument("token"))
    }

    composable(Routes.Table) { entry ->
        val tableId = entry.argument("id")
        val viewModel: TableOrdersViewModel =
            viewModel(
                factory =
                simpleFactory {
                    TableOrdersViewModel(
                        app.tableRepository,
                        app.checkInRepository,
                        app.authManager::getAccessToken,
                        tableId
                    )
                }
            )
        TableOrdersScreen(
            viewModel = viewModel,
            liveChanges = app.networkModule.liveUpdates.changes,
            onBack = { navController.popBackStack() },
            onShowOnPlan = { navController.navigate("plan/${Uri.encode(tableId)}") },
            onOpenGuest = navController::openGuest
        )
    }

    composable(Routes.Plan) { entry ->
        TablesRoute(app, navController, editionViewModel, focusTableId = entry.argument("id"))
    }
}

/** Titles in the language of the app by event ID; a registration only carries the Dutch one. */
@Composable
private fun ActiveEditionViewModel.eventTitles(): Map<String, String> {
    val edition by uiState.collectAsStateWithLifecycle()
    return remember(edition) { (edition as? UiState.Success)?.data?.events.orEmpty().associate { it.id to it.title } }
}

@Composable
private fun TablesRoute(
    app: ChampagneFestivalApp,
    navController: NavHostController,
    editionViewModel: ActiveEditionViewModel,
    focusTableId: String? = null
) {
    val viewModel: TablesViewModel =
        viewModel(factory = simpleFactory { TablesViewModel(app.tableRepository, app.authManager::getAccessToken) })
    val edition by editionViewModel.uiState.collectAsStateWithLifecycle()
    TablesScreen(
        viewModel = viewModel,
        edition = edition,
        liveChanges = app.networkModule.liveUpdates.changes,
        onRetryEdition = editionViewModel::loadActiveEdition,
        onOpenTable = navController::openTable,
        focusTableId = focusTableId,
        onBack = if (focusTableId == null) null else ({ navController.popBackStack() })
    )
}

@Composable
private fun GuestRoute(
    app: ChampagneFestivalApp,
    navController: NavHostController,
    editionViewModel: ActiveEditionViewModel,
    id: String,
    token: String?
) {
    val viewModel: RegistrationDetailViewModel =
        viewModel(
            factory =
            simpleFactory {
                RegistrationDetailViewModel(app.checkInRepository, app.authManager::getAccessToken, id, token)
            }
        )
    RegistrationDetailScreen(
        viewModel = viewModel,
        eventTitles = editionViewModel.eventTitles(),
        liveChanges = app.networkModule.liveUpdates.changes,
        onBack = { navController.popBackStack() },
        onOpenTable = navController::openTable
    )
}

/** Shrinks to fit, because five tabs leave little room for large text. */
@Composable
private fun TabLabel(tab: Tab) {
    val style = LocalTextStyle.current
    Text(
        stringResource(tab.label),
        maxLines = 1,
        overflow = TextOverflow.Ellipsis,
        autoSize = TextAutoSize.StepBased(minFontSize = 7.sp, maxFontSize = style.fontSize, stepSize = 0.5.sp)
    )
}

@Composable
private fun TabBar(current: Tab, onOpen: (Tab) -> Unit) {
    NavigationBar {
        Tab.entries.forEach { tab ->
            NavigationBarItem(
                selected = tab == current,
                onClick = { onOpen(tab) },
                icon = { Icon(tab.icon, contentDescription = null) },
                label = { TabLabel(tab) }
            )
        }
    }
}

/** Tablets have the room at the side, and the thumb is there too. */
@Composable
private fun TabRail(current: Tab, onOpen: (Tab) -> Unit) {
    NavigationRail {
        Tab.entries.forEach { tab ->
            NavigationRailItem(
                selected = tab == current,
                onClick = { onOpen(tab) },
                icon = { Icon(tab.icon, contentDescription = null) },
                label = { Text(stringResource(tab.label)) }
            )
        }
    }
}

private const val EVENT_TO_SHOW = "eventToShow"

private fun NavBackStackEntry.argument(name: String): String = arguments?.getString(name).orEmpty()

private fun NavController.openGuest(id: String) = navigate("guest/${Uri.encode(id)}")

private fun NavController.openTable(id: String) = navigate("table/${Uri.encode(id)}")

/** Switches to [tab] and restores what it showed before. */
private fun NavController.openTab(tab: Tab) {
    navigate(tab.route) {
        popUpTo(Routes.Edition) { saveState = true }
        launchSingleTop = true
        restoreState = true
    }
}

/** Shows [route] as the only screen on the back stack. */
private fun NavController.restartAt(route: String) {
    navigate(route) {
        popUpTo(graph.id) { inclusive = true }
        launchSingleTop = true
    }
}
