plugins {
    id("com.android.application")
    id("kotlin-android")
    // The Flutter Gradle Plugin must be applied after the Android and Kotlin Gradle plugins.
    id("dev.flutter.flutter-gradle-plugin")
}

kotlin {
    compilerOptions {
        jvmTarget.set(org.jetbrains.kotlin.gradle.dsl.JvmTarget.JVM_17)
    }
}

android {
    namespace = "com.arminichi.dishstash"
    compileSdk = 37
    ndkVersion = flutter.ndkVersion

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }

    defaultConfig {
        applicationId = "com.arminichi.dishstash"
        minSdk = maxOf(24, flutter.minSdkVersion) // the video player needs Android 7 or newer
        targetSdk = flutter.targetSdkVersion
        versionCode = flutter.versionCode
        versionName = flutter.versionName
    }

    // The app's own release key, opened by the build from its encrypted copy (.github/scripts/release-key.sh).
    // Without it (a build on a computer of your own) the debug key signs instead.
    val releaseKey = System.getenv("DISHSTASH_KEYSTORE")?.let { file(it) }?.takeIf { it.exists() }
    signingConfigs {
        create("release") {
            if (releaseKey != null) {
                storeFile = releaseKey
                storeType = "PKCS12"
                storePassword = System.getenv("SIGNING_PASSPHRASE")
                keyAlias = "dishstash"
                keyPassword = System.getenv("SIGNING_PASSPHRASE")
            }
        }
    }

    buildTypes {
        release {
            signingConfig = signingConfigs.getByName(if (releaseKey != null) "release" else "debug")
        }
    }
}

flutter {
    source = "../.."
}
