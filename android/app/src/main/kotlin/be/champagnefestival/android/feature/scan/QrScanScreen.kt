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
import androidx.camera.core.resolutionselector.ResolutionSelector
import androidx.camera.core.resolutionselector.ResolutionStrategy
import androidx.camera.lifecycle.ProcessCameraProvider
import androidx.camera.view.PreviewView
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.FlashOff
import androidx.compose.material.icons.filled.FlashOn
import androidx.compose.material.icons.filled.Keyboard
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
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Rect
import androidx.compose.ui.geometry.RoundRect
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.ClipOp
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.drawscope.clipPath
import androidx.compose.ui.graphics.drawscope.rotate
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalView
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.viewinterop.AndroidView
import androidx.core.content.ContextCompat
import androidx.lifecycle.compose.LifecycleResumeEffect
import androidx.lifecycle.compose.LocalLifecycleOwner
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import be.champagnefestival.android.R
import be.champagnefestival.android.core.findActivity
import be.champagnefestival.android.feature.registration.CheckInUiState
import be.champagnefestival.android.feature.registration.CheckInViewModel
import be.champagnefestival.android.ui.theme.SparklingAmber
import be.champagnefestival.android.ui.theme.WarmCream
import com.google.mlkit.vision.barcode.BarcodeScanner
import com.google.mlkit.vision.barcode.BarcodeScannerOptions
import com.google.mlkit.vision.barcode.BarcodeScanning
import com.google.mlkit.vision.barcode.common.Barcode
import com.google.mlkit.vision.common.InputImage
import java.util.concurrent.Executors
import java.util.concurrent.TimeUnit

/**
 * The camera stays on between guests: the result of a check-in slides over it, and closing that is all it
 * takes to scan the next code.
 */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun QrScanScreen(
    viewModel: QrScanViewModel,
    checkInViewModel: CheckInViewModel,
    eventTitles: Map<String, String>,
    onManualEntrySubmitted: (String, String) -> Unit,
    onOpenGuest: (String) -> Unit,
    onOpenLookup: () -> Unit
) {
    val context = LocalContext.current
    val errorMessage by viewModel.errorMessage.collectAsStateWithLifecycle()
    val checkInState by checkInViewModel.uiState.collectAsStateWithLifecycle()
    val cameraStartErrorMessage = stringResource(R.string.scan_camera_start_error)
    val invalidQrMessage = stringResource(R.string.scan_invalid_qr_message)
    val snackbarHostState = remember { SnackbarHostState() }
    var cameraPermissionGranted by remember { mutableStateOf(context.hasCameraPermission()) }
    var permissionBlocked by remember { mutableStateOf(false) }
    var camera by remember { mutableStateOf<Camera?>(null) }
    var showManualEntry by remember { mutableStateOf(false) }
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

    LaunchedEffect(errorMessage) {
        errorMessage?.let {
            context.vibrateError()
            snackbarHostState.showSnackbar(it)
            viewModel.clearError()
        }
    }

    LaunchedEffect(checkInState) {
        val state = checkInState
        // Felt without looking at the screen: this guest needs attention.
        if (state is CheckInUiState.Error || (state is CheckInUiState.Success && state.alreadyCheckedIn)) {
            context.vibrateError()
        }
    }

    val dismissResult = {
        viewModel.onScannerShown()
        checkInViewModel.dismiss()
    }

    Box(modifier = Modifier.fillMaxSize()) {
        Scaffold(
            topBar = {
                TopAppBar(
                    title = { Text(stringResource(R.string.scan_title)) },
                    actions = {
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
            if (cameraPermissionGranted) {
                ScannerView(
                    camera = camera,
                    onCameraBound = { camera = it },
                    onQrDetected = { rawValue ->
                        if (checkInViewModel.uiState.value == CheckInUiState.Idle && !showManualEntry) {
                            viewModel.parseQrPayload(rawValue, invalidQrMessage)?.let { guest ->
                                context.vibrateSuccess()
                                checkInViewModel.checkIn(guest)
                            }
                        }
                    },
                    onError = { throwable ->
                        Log.w("QrScanScreen", "Camera scanner failed", throwable)
                        viewModel.reportError(cameraStartErrorMessage)
                    },
                    modifier = Modifier.padding(padding)
                )
            } else {
                CameraPermissionContent(
                    permissionBlocked = permissionBlocked,
                    onRequestPermission = { permissionLauncher.launch(Manifest.permission.CAMERA) },
                    onOpenLookup = onOpenLookup,
                    modifier = Modifier.padding(padding)
                )
            }
        }
        CheckInResultSheet(
            state = checkInState,
            eventTitles = eventTitles,
            onDone = dismissResult,
            onRetry = checkInViewModel::retry,
            onOpenGuest = { id ->
                dismissResult()
                onOpenGuest(id)
            }
        )
    }

    if (showManualEntry) {
        ManualEntryDialog(
            onDismiss = { showManualEntry = false },
            onSubmit = { registrationId, token ->
                showManualEntry = false
                onManualEntrySubmitted(registrationId, token)
            }
        )
    }
}

/** The camera picture with the frame to aim with. A tap focuses. */
@Composable
private fun ScannerView(
    camera: Camera?,
    onCameraBound: (Camera) -> Unit,
    onQrDetected: (String) -> Unit,
    onError: (Throwable) -> Unit,
    modifier: Modifier = Modifier
) {
    val view = LocalView.current
    val lifecycleOwner = LocalLifecycleOwner.current
    val cameraExecutor = remember { Executors.newSingleThreadExecutor() }
    val scanner =
        remember {
            // Looking for one kind of code is faster than looking for all of them.
            BarcodeScanning.getClient(
                BarcodeScannerOptions.Builder().setBarcodeFormats(Barcode.FORMAT_QR_CODE).build()
            )
        }
    var previewView by remember { mutableStateOf<PreviewView?>(null) }
    // The camera is bound once, so it must not hold on to the callbacks of the first composition.
    val currentOnQrDetected by rememberUpdatedState(onQrDetected)
    val currentOnError by rememberUpdatedState(onError)

    DisposableEffect(Unit) {
        view.keepScreenOn = true
        onDispose {
            view.keepScreenOn = false
            scanner.close()
            cameraExecutor.shutdown()
        }
    }

    Box(
        modifier =
        modifier
            .fillMaxSize()
            .pointerInput(camera, previewView) {
                detectTapGestures { offset -> previewView?.let { camera?.focusOn(it, offset) } }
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
                            onCameraBound = onCameraBound,
                            onQrDetected = { currentOnQrDetected(it) },
                            onError = { currentOnError(it) }
                        )
                    )
                }
            }
        )
        ScanFrame(modifier = Modifier.fillMaxSize())
        Text(
            text = stringResource(R.string.scan_frame_instruction),
            color = WarmCream,
            style = MaterialTheme.typography.titleMedium,
            textAlign = TextAlign.Center,
            modifier = Modifier.align(Alignment.BottomCenter).fillMaxWidth().padding(24.dp)
        )
    }
}

/** Dims everything around a square and marks its corners. */
@Composable
private fun ScanFrame(modifier: Modifier = Modifier) {
    Canvas(modifier = modifier) {
        val side = size.minDimension * 0.7f
        val radius = 28.dp.toPx()
        val frame = Rect(Offset((size.width - side) / 2, (size.height - side) / 2), Size(side, side))
        val hole = Path().apply { addRoundRect(RoundRect(frame, CornerRadius(radius))) }
        clipPath(hole, ClipOp.Difference) { drawRect(Color.Black.copy(alpha = 0.5f)) }
        val arm = side * 0.16f
        val corner =
            Path().apply {
                moveTo(frame.left, frame.top + radius + arm)
                lineTo(frame.left, frame.top + radius)
                quadraticTo(frame.left, frame.top, frame.left + radius, frame.top)
                lineTo(frame.left + radius + arm, frame.top)
            }
        repeat(4) { quarter ->
            rotate(90f * quarter, frame.center) {
                drawPath(corner, SparklingAmber, style = Stroke(5.dp.toPx(), cap = StrokeCap.Round))
            }
        }
    }
}

private fun Camera.focusOn(previewView: PreviewView, offset: Offset) {
    val point = previewView.meteringPointFactory.createPoint(offset.x, offset.y)
    val action =
        FocusMeteringAction
            .Builder(point, FocusMeteringAction.FLAG_AF or FocusMeteringAction.FLAG_AE)
            .setAutoCancelDuration(3, TimeUnit.SECONDS)
            .build()
    cameraControl.startFocusAndMetering(action)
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
        Text(
            stringResource(R.string.scan_camera_permission_rationale),
            style = MaterialTheme.typography.bodyLarge,
            textAlign = TextAlign.Center
        )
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
            Text(stringResource(R.string.scan_find_by_name))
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

/** Enough detail for a code on a phone held at arm's length; the default of 640 x 480 needs it closer. */
private val ANALYSIS_RESOLUTION =
    ResolutionSelector
        .Builder()
        .setResolutionStrategy(
            ResolutionStrategy(
                android.util.Size(1280, 720),
                ResolutionStrategy.FALLBACK_RULE_CLOSEST_HIGHER_THEN_LOWER
            )
        ).build()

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
                        .setResolutionSelector(ANALYSIS_RESOLUTION)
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
                                        barcodes.firstNotNullOfOrNull { it.rawValue }?.let(callbacks.onQrDetected)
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
