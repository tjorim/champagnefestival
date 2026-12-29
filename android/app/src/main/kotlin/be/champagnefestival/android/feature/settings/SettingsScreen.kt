package be.champagnefestival.android.feature.settings

import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.selection.toggleable
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.ExpandLess
import androidx.compose.material.icons.filled.ExpandMore
import androidx.compose.material.icons.outlined.Dns
import androidx.compose.material.icons.outlined.Info
import androidx.compose.material.icons.outlined.Lock
import androidx.compose.material.icons.outlined.PrivacyTip
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.ListItem
import androidx.compose.material3.ListItemDefaults
import androidx.compose.material3.LocalContentColor
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.material3.TopAppBar
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalUriHandler
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import be.champagnefestival.android.R
import be.champagnefestival.android.ui.UiState
import be.champagnefestival.android.ui.components.AppCard
import be.champagnefestival.android.ui.components.BackButton
import be.champagnefestival.android.ui.components.ErrorContent
import be.champagnefestival.android.ui.components.LoadingContent
import be.champagnefestival.android.ui.components.toStringRes

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun SettingsScreen(viewModel: SettingsViewModel, isSignedIn: Boolean, onBack: () -> Unit, onLoggedOut: () -> Unit) {
    val uiState by viewModel.uiState.collectAsStateWithLifecycle()
    val loggedOut by viewModel.loggedOut.collectAsStateWithLifecycle()

    // Launches the Keycloak end-session intent built by viewModel.logout() and reports
    // back via onLogoutFlowFinished() whenever that activity returns control to the app,
    // whatever the outcome — see AuthManager.buildLogoutIntent for why local state must
    // not be cleared until then.
    val logoutLauncher =
        rememberLauncherForActivityResult(
            contract = ActivityResultContracts.StartActivityForResult()
        ) { viewModel.onLogoutFlowFinished() }

    LaunchedEffect(Unit) {
        viewModel.logoutIntent.collect { intent -> logoutLauncher.launch(intent) }
    }

    LaunchedEffect(loggedOut) {
        if (loggedOut) {
            onLoggedOut()
        }
    }

    Scaffold(
        topBar = {
            TopAppBar(
                title = { Text(stringResource(R.string.settings_title)) },
                // Signed in, this is a tab; from the sign-in screen it is a page on top.
                navigationIcon = { if (!isSignedIn) BackButton(onBack) }
            )
        }
    ) { padding ->
        when (val state = uiState) {
            UiState.Loading -> LoadingContent(modifier = Modifier.padding(padding))
            is UiState.Error -> ErrorContent(
                message = stringResource(state.reason.toStringRes()),
                onRetry = viewModel::loadSettings,
                modifier = Modifier.padding(padding)
            )
            is UiState.Success -> SettingsContent(
                viewModel = viewModel,
                settings = state.data,
                isSignedIn = isSignedIn,
                modifier = Modifier.padding(padding)
            )
        }
    }
}

@Composable
private fun SettingsContent(
    viewModel: SettingsViewModel,
    settings: SettingsUiModel,
    isSignedIn: Boolean,
    modifier: Modifier = Modifier
) {
    val uriHandler = LocalUriHandler.current
    val isLoggingOut by viewModel.isLoggingOut.collectAsStateWithLifecycle()
    Column(
        modifier =
        modifier
            .fillMaxSize()
            .verticalScroll(rememberScrollState())
            .padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(16.dp)
    ) {
        AppCard(modifier = Modifier.fillMaxWidth()) {
            ListItem(
                supportingContent = { Text(stringResource(R.string.settings_biometric_lock_description)) },
                leadingContent = { Icon(Icons.Outlined.Lock, contentDescription = null) },
                trailingContent = { Switch(checked = settings.biometricLockEnabled, onCheckedChange = null) },
                colors = rowColors(),
                modifier =
                Modifier.toggleable(
                    value = settings.biometricLockEnabled,
                    role = Role.Switch,
                    onValueChange = viewModel::setBiometricLockEnabled
                )
            ) { Text(stringResource(R.string.settings_biometric_lock_label)) }
        }
        AppCard(modifier = Modifier.fillMaxWidth()) {
            ServerSettings(viewModel, settings)
            HorizontalDivider(color = MaterialTheme.colorScheme.outlineVariant)
            ListItem(
                leadingContent = { Icon(Icons.Outlined.PrivacyTip, contentDescription = null) },
                colors = rowColors(),
                modifier = Modifier.clickable { uriHandler.openUri(PRIVACY_POLICY_URL) }
            ) { Text(stringResource(R.string.settings_privacy_and_deletion_options)) }
            HorizontalDivider(color = MaterialTheme.colorScheme.outlineVariant)
            ListItem(
                supportingContent = { Text(settings.versionName) },
                leadingContent = { Icon(Icons.Outlined.Info, contentDescription = null) },
                colors = rowColors()
            ) { Text(stringResource(R.string.settings_app_version_label)) }
        }
        if (isSignedIn) {
            OutlinedButton(
                onClick = viewModel::logout,
                enabled = !isLoggingOut,
                contentPadding = PaddingValues(14.dp),
                modifier = Modifier.fillMaxWidth()
            ) {
                if (isLoggingOut) {
                    CircularProgressIndicator(
                        modifier = Modifier.size(16.dp),
                        strokeWidth = 2.dp,
                        color = LocalContentColor.current
                    )
                    Spacer(modifier = Modifier.width(8.dp))
                }
                Text(stringResource(R.string.settings_logout_button))
            }
        }
    }
}

/** Folded away: only needed to test against another server. */
@Composable
private fun ServerSettings(viewModel: SettingsViewModel, settings: SettingsUiModel) {
    var expanded by rememberSaveable { mutableStateOf(false) }
    ListItem(
        supportingContent = { Text(settings.apiBaseUrl) },
        leadingContent = { Icon(Icons.Outlined.Dns, contentDescription = null) },
        trailingContent = {
            Icon(
                if (expanded) Icons.Default.ExpandLess else Icons.Default.ExpandMore,
                contentDescription =
                stringResource(if (expanded) R.string.settings_collapse else R.string.settings_expand)
            )
        },
        colors = rowColors(),
        modifier = Modifier.clickable { expanded = !expanded }
    ) { Text(stringResource(R.string.settings_server_label)) }
    if (expanded) {
        ApiBaseUrlOverrideCard(
            apiBaseUrl = settings.apiBaseUrl,
            defaultApiBaseUrl = settings.defaultApiBaseUrl,
            onSave = viewModel::saveApiBaseUrl,
            onReset = viewModel::resetApiBaseUrl,
            modifier = Modifier.padding(16.dp)
        )
    }
}

@Composable
private fun rowColors() = ListItemDefaults.colors(containerColor = Color.Transparent)

private const val PRIVACY_POLICY_URL = "https://champagnefestival.tjor.im/privacy"
