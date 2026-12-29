package be.champagnefestival.android.feature.scan

import android.Manifest
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.net.Uri
import android.os.VibrationEffect
import android.os.Vibrator
import android.provider.Settings
import android.util.Log
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.camera.core.Camera
import androidx.camera.core.CameraSelector
import androidx.camera.core.ExperimentalGetImage
import androidx.camera.core.FocusMeteringAction
import androidx.camera.core.ImageAnalysis
import androidx.camera.core.Preview
import androidx.camera.lifecycle.ProcessCameraProvider
import androidx.camera.view.PreviewView
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.filled.FlashOff
import androidx.compose.material.icons.filled.FlashOn
import androidx.compose.material.icons.filled.Keyboard
import androidx.compose.material.icons.filled.Search
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Scaffold
import androidx.compose.material3.SnackbarHost
import androidx.compose.material3.SnackbarHostState
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TopAppBar
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalView
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.unit.dp
import androidx.compose.ui.viewinterop.AndroidView
import androidx.core.content.ContextCompat
import androidx.lifecycle.compose.LifecycleResumeEffect
import androidx.lifecycle.compose.LocalLifecycleOwner
import be.champagnefestival.android.R
import be.champagnefestival.android.core.findActivity
import be.champagnefestival.android.ui.theme.SparklingAmber
import com.google.mlkit.vision.barcode.BarcodeScanner
import com.google.mlkit.vision.barcode.BarcodeScanning
import com.google.mlkit.vision.barcode.common.Barcode
import com.google.mlkit.vision.common.InputImage
import java.util.concurrent.Executors
import java.util.concurrent.TimeUnit

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun QrScanScreen(
    viewModel: QrScanViewModel,
    onBack: () -> Unit,
    onRegistrationScanned: (String, String) -> Unit,
    onManualEntrySubmitted: (String, String) -> Unit,
    onOpenLookup: () -> Unit
) {
    val context = LocalContext.current
    val view = LocalView.current
    val lifecycleOwner = LocalLifecycleOwner.current
    val errorMessage by viewModel.errorMessage.collectAsState()
    val invalidQrMessage = stringResource(R.string.scan_invalid_qr_message)
    val cameraStartErrorMessage = stringResource(R.string.scan_camera_start_error)
    val snackbarHostState = remember { SnackbarHostState() }
    var cameraPermissionGranted by remember {
        mutableStateOf(context.hasCameraPermission())
    }
    var permissionBlocked by remember { mutableStateOf(false) }
    var hasNavigated by remember { mutableStateOf(false) }
    var camera by remember { mutableStateOf<Camera?>(null) }
    var previewView by remember { mutableStateOf<PreviewView?>(null) }
    var showManualEntry by remember { mutableStateOf(false) }
    val cameraExecutor = remember { Executors.newSingleThreadExecutor() }
    val scanner = remember { BarcodeScanning.getClient() }
    val permissionLauncher =
        rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) { granted ->
            cameraPermissionGranted = granted
            // Android stops showing its dialog after repeated refusals; only the app settings help then.
            val activity = context.findActivity()
            permissionBlocked =
                !granted &&
                activity?.shouldShowRequestPermissionRationale(Manifest.permission.CAMERA) == false
        }

    LaunchedEffect(Unit) {
        viewModel.onScannerShown()
        if (!cameraPermissionGranted) permissionLauncher.launch(Manifest.permission.CAMERA)
    }

    LifecycleResumeEffect(Unit) {
        // Permission may have been granted in the system settings meanwhile.
        cameraPermissionGranted = context.hasCameraPermission()
        onPauseOrDispose { }
    }

    DisposableEffect(Unit) {
        view.keepScreenOn = true
        onDispose {
            view.keepScreenOn = false
            scanner.close()
            cameraExecutor.shutdown()
        }
    }

    LaunchedEffect(errorMessage) {
        errorMessage?.let {
            context.vibrateError()
            snackbarHostState.showSnackbar(it)
            viewModel.clearError()
        }
    }

    Scaffold(
        topBar = {
            TopAppBar(
                title = { Text(stringResource(R.string.scan_title)) },
                navigationIcon = {
                    IconButton(onClick = onBack) {
                        Icon(
                            Icons.AutoMirrored.Filled.ArrowBack,
                            contentDescription = stringResource(R.string.back_content_description)
                        )
                    }
                },
                actions = {
                    IconButton(onClick = onOpenLookup) {
                        Icon(Icons.Default.Search, contentDescription = stringResource(R.string.lookup_title))
                    }
                    IconButton(onClick = { showManualEntry = true }) {
                        Icon(
                            Icons.Default.Keyboard,
                            contentDescription = stringResource(R.string.scan_manual_entry_button)
                        )
                    }
                    camera?.takeIf { it.cameraInfo.hasFlashUnit() }?.let { TorchButton(it) }
                }
            )
        },
        snackbarHost = { SnackbarHost(snackbarHostState) }
    ) { padding ->
        if (!cameraPermissionGranted) {
            CameraPermissionContent(
                permissionBlocked = permissionBlocked,
                onRequestPermission = { permissionLauncher.launch(Manifest.permission.CAMERA) },
                onOpenLookup = onOpenLookup,
                modifier = Modifier.padding(padding)
            )
        } else {
            Box(
                modifier =
                Modifier
                    .fillMaxSize()
                    .padding(padding)
                    .pointerInput(camera, previewView) {
                        detectTapGestures { offset ->
                            val boundCamera = camera
                            val boundPreviewView = previewView
                            if (boundCamera != null && boundPreviewView != null) {
                                val meteringPoint =
                                    boundPreviewView.meteringPointFactory.createPoint(offset.x, offset.y)
                                val meteringFlags = FocusMeteringAction.FLAG_AF or FocusMeteringAction.FLAG_AE
                                val action =
                                    FocusMeteringAction
                                        .Builder(meteringPoint, meteringFlags)
                                        .setAutoCancelDuration(3, TimeUnit.SECONDS)
                                        .build()
                                boundCamera.cameraControl.startFocusAndMetering(action)
                            }
                        }
                    }
            ) {
                AndroidView(
                    modifier = Modifier.fillMaxSize(),
                    factory = { previewContext ->
                        PreviewView(previewContext).apply {
                            implementationMode = PreviewView.ImplementationMode.COMPATIBLE
                            scaleType = PreviewView.ScaleType.FILL_CENTER
                            previewView = this
                            bindCamera(
                                lifecycleOwner = lifecycleOwner,
                                scanner = scanner,
                                executor = cameraExecutor,
                                callbacks =
                                CameraBindCallbacks(
                                    onCameraBound = { boundCamera -> camera = boundCamera },
                                    onQrDetected = { rawValue ->
                                        if (!hasNavigated) {
                                            val parsed = viewModel.parseQrPayload(rawValue, invalidQrMessage)
                                            if (parsed != null) {
                                                hasNavigated = true
                                                context.vibrateSuccess()
                                                onRegistrationScanned(parsed.registrationId, parsed.token)
                                            }
                                        }
                                    },
                                    onError = { throwable ->
                                        Log.w("QrScanScreen", "Camera scanner failed", throwable)
                                        viewModel.reportError(cameraStartErrorMessage)
                                    }
                                )
                            )
                        }
                    }
                )
                Box(
                    modifier =
                    Modifier
                        .align(Alignment.Center)
                        .fillMaxWidth(0.7f)
                        .height(220.dp)
                        .border(3.dp, SparklingAmber, RoundedCornerShape(20.dp))
                        .background(Color.Transparent)
                )
                Text(
                    text = stringResource(R.string.scan_frame_instruction),
                    modifier =
                    Modifier
                        .align(Alignment.BottomCenter)
                        .padding(24.dp)
                        .background(MaterialTheme.colorScheme.surface.copy(alpha = 0.9f), RoundedCornerShape(12.dp))
                        .padding(horizontal = 16.dp, vertical = 10.dp)
                )
            }
        }
    }

    if (showManualEntry) {
        ManualEntryDialog(
            onDismiss = { showManualEntry = false },
            onSubmit = { registrationId, token ->
                showManualEntry = false
                hasNavigated = true
                onManualEntrySubmitted(registrationId, token)
            }
        )
    }
}

@Composable
private fun TorchButton(camera: Camera) {
    var torchOn by remember(camera) { mutableStateOf(false) }
    IconButton(
        onClick = {
            torchOn = !torchOn
            camera.cameraControl.enableTorch(torchOn)
        }
    ) {
        Icon(
            imageVector = if (torchOn) Icons.Default.FlashOn else Icons.Default.FlashOff,
            contentDescription =
            stringResource(if (torchOn) R.string.scan_torch_turn_off else R.string.scan_torch_turn_on)
        )
    }
}

@Composable
private fun CameraPermissionContent(
    permissionBlocked: Boolean,
    onRequestPermission: () -> Unit,
    onOpenLookup: () -> Unit,
    modifier: Modifier = Modifier
) {
    val context = LocalContext.current
    Column(
        modifier = modifier.fillMaxSize().padding(24.dp),
        verticalArrangement = Arrangement.Center,
        horizontalAlignment = Alignment.CenterHorizontally
    ) {
        Text(stringResource(R.string.scan_camera_permission_rationale))
        Button(
            onClick = if (permissionBlocked) context::openAppSettings else onRequestPermission,
            modifier = Modifier.padding(top = 16.dp)
        ) {
            Text(
                stringResource(
                    if (permissionBlocked) R.string.scan_open_settings_button else R.string.scan_grant_camera_button
                )
            )
        }
        TextButton(onClick = onOpenLookup) {
            Text(stringResource(R.string.lookup_title))
        }
    }
}

@Composable
private fun ManualEntryDialog(onDismiss: () -> Unit, onSubmit: (String, String) -> Unit) {
    var registrationId by remember { mutableStateOf("") }
    var token by remember { mutableStateOf("") }

    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text(stringResource(R.string.scan_manual_entry_title)) },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(12.dp)) {
                Text(stringResource(R.string.scan_manual_entry_description))
                OutlinedTextField(
                    value = registrationId,
                    onValueChange = { registrationId = it },
                    label = { Text(stringResource(R.string.scan_manual_entry_id_label)) },
                    singleLine = true,
                    modifier = Modifier.fillMaxWidth()
                )
                OutlinedTextField(
                    value = token,
                    onValueChange = { token = it },
                    label = { Text(stringResource(R.string.scan_manual_entry_token_label)) },
                    singleLine = true,
                    modifier = Modifier.fillMaxWidth()
                )
            }
        },
        confirmButton = {
            TextButton(
                onClick = { onSubmit(registrationId.trim(), token.trim()) },
                enabled = registrationId.isNotBlank() && token.isNotBlank()
            ) {
                Text(stringResource(R.string.scan_manual_entry_submit))
            }
        },
        dismissButton = {
            TextButton(onClick = onDismiss) {
                Text(stringResource(R.string.scan_manual_entry_cancel))
            }
        }
    )
}

private fun Context.hasCameraPermission(): Boolean =
    ContextCompat.checkSelfPermission(this, Manifest.permission.CAMERA) == PackageManager.PERMISSION_GRANTED

private fun Context.openAppSettings() {
    startActivity(Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, Uri.fromParts("package", packageName, null)))
}

private fun Context.vibrateSuccess() {
    val vibrator = getSystemService(Vibrator::class.java) ?: return
    vibrator.vibrate(VibrationEffect.createOneShot(50, VibrationEffect.DEFAULT_AMPLITUDE))
}

private fun Context.vibrateError() {
    val vibrator = getSystemService(Vibrator::class.java) ?: return
    vibrator.vibrate(VibrationEffect.createWaveform(longArrayOf(0, 60, 80, 60), -1))
}

@androidx.annotation.OptIn(ExperimentalGetImage::class)
private fun PreviewView.bindCamera(
    lifecycleOwner: androidx.lifecycle.LifecycleOwner,
    scanner: BarcodeScanner,
    executor: java.util.concurrent.Executor,
    callbacks: CameraBindCallbacks
) {
    val cameraProviderFuture = ProcessCameraProvider.getInstance(context)
    cameraProviderFuture.addListener(
        {
            runCatching {
                val cameraProvider = cameraProviderFuture.get()
                val preview = Preview.Builder().build().also { it.surfaceProvider = surfaceProvider }
                val analysis =
                    ImageAnalysis
                        .Builder()
                        .setBackpressureStrategy(ImageAnalysis.STRATEGY_KEEP_ONLY_LATEST)
                        .build()
                        .also { imageAnalysis ->
                            imageAnalysis.setAnalyzer(executor) { imageProxy ->
                                val mediaImage = imageProxy.image
                                if (mediaImage == null) {
                                    imageProxy.close()
                                    return@setAnalyzer
                                }
                                val image = InputImage.fromMediaImage(mediaImage, imageProxy.imageInfo.rotationDegrees)
                                scanner
                                    .process(image)
                                    .addOnSuccessListener { barcodes ->
                                        barcodes
                                            .firstOrNull { it.format == Barcode.FORMAT_QR_CODE }
                                            ?.rawValue
                                            ?.let(callbacks.onQrDetected)
                                    }.addOnFailureListener(callbacks.onError)
                                    .addOnCompleteListener { imageProxy.close() }
                            }
                        }
                cameraProvider.unbindAll()
                val camera =
                    cameraProvider.bindToLifecycle(
                        lifecycleOwner,
                        // Some tablets only have a front camera.
                        if (cameraProvider.hasCamera(CameraSelector.DEFAULT_BACK_CAMERA)) {
                            CameraSelector.DEFAULT_BACK_CAMERA
                        } else {
                            CameraSelector.DEFAULT_FRONT_CAMERA
                        },
                        preview,
                        analysis
                    )
                callbacks.onCameraBound(camera)
            }.onFailure(callbacks.onError)
        },
        ContextCompat.getMainExecutor(context)
    )
}
