# Retrofit, OkHttp, kotlinx.serialization and Hilt bring their own rules. After an update or a change here, test
# sign-in and scanning on the "benchmark" build, which is shrunk with these rules (android/README.md,
# "Measuring performance"): a missing rule only shows in a shrunk build.

# AppAuth has no rules of its own, and restores its saved state by name.
-dontwarn net.openid.appauth.**
-keep class net.openid.appauth.** { *; }

# CameraX resolves device-specific workarounds and its config provider via
# reflection; without these rules, R8 shrinking in release builds strips the
# targeted classes and camera binding fails with a null object reference.
-keep class androidx.camera.** { *; }
-dontwarn androidx.camera.**

# ML Kit creates its components by reflection. Without these rules the app
# crashes when the scanner opens.
-keep class com.google.mlkit.** { *; }
-keep class com.google.android.gms.internal.mlkit_vision_barcode.** { *; }
-dontwarn com.google.mlkit.**
