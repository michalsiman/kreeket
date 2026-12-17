// KREEKET pro Android – webové UI (WebView) + jádro CHIRPu v nativním Pythonu
import java.util.Properties

plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
    id("com.chaquo.python")
}

val repoRoot = rootProject.projectDir.parentFile
val appVersion: String = Regex("""APP_VERSION = "([^"]+)"""")
    .find(File(repoRoot, "chirp/okui/__init__.py").readText())!!.groupValues[1]
val commitCount: Int = providers.exec {
    commandLine("git", "-C", repoRoot.path, "rev-list", "--count", "HEAD")
}.standardOutput.asText.get().trim().toInt()

// podpisový klíč jen lokálně (nikdy v repu ani v CI)
val signProps = Properties().apply {
    val f = File(System.getProperty("user.home"), ".config/kreeket-release/android-signing.properties")
    if (f.exists()) f.inputStream().use { load(it) }
}

android {
    namespace = "cz.ok1sim.kreeket"
    compileSdk = 36

    defaultConfig {
        applicationId = "cz.ok1sim.kreeket"
        minSdk = 26
        targetSdk = 36           // Google Play: nové aplikace od 31. 8. 2026 API 36
        // -PversionCode=… jen pro test aktualizace (test_android.py)
        versionCode = (project.findProperty("versionCode") as String?)?.toInt() ?: commitCount
        versionName = appVersion
        // telefony: arm64-v8a; x86_64 pro emulátor (-Pabis=arm64-v8a zmenší vydání)
        val abis = (project.findProperty("abis") as String? ?: "arm64-v8a,x86_64").split(",")
        ndk { abiFilters += abis }
    }

    // github: APK z GitHub Releases, aktualizuje se sám (Nastavení → Aktualizace)
    // play:   balíček AAB pro Google Play – bez vlastních aktualizací a bez
    //         oprávnění instalovat aplikace (zásady Google Play)
    flavorDimensions += "store"
    productFlavors {
        create("github") {
            dimension = "store"
            buildConfigField("boolean", "SELF_UPDATE", "true")
        }
        create("play") {
            dimension = "store"
            buildConfigField("boolean", "SELF_UPDATE", "false")
        }
    }
    buildFeatures { buildConfig = true }

    signingConfigs {
        if (signProps.getProperty("storeFile") != null) {
            create("release") {
                storeFile = file(signProps.getProperty("storeFile"))
                storePassword = signProps.getProperty("storePassword")
                keyAlias = signProps.getProperty("keyAlias")
                keyPassword = signProps.getProperty("keyPassword")
            }
        }
    }
    buildTypes {
        release {
            isMinifyEnabled = false
            signingConfig = signingConfigs.findByName("release")
        }
    }
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    kotlinOptions { jvmTarget = "17" }
    androidResources {
        // web/blocks.zip apod. nekomprimovat znovu, ať se čtou rychle
        noCompress += listOf("zip", "whl", "json")
    }
}

chaquopy {
    defaultConfig {
        version = "3.12"
        System.getenv("KREEKET_BUILD_PYTHON")?.let { buildPython(it) }
        pip {
            // čistě pythonové závislosti některých ovladačů (jako desktop)
            install("lark")
        }
    }
    sourceSets {
        getByName("main") {
            srcDir("src/main/python-gen")
        }
    }
}

dependencies {
    implementation("androidx.core:core-ktx:1.15.0")
    implementation("androidx.activity:activity-ktx:1.10.1")
    implementation("androidx.webkit:webkit:1.12.1")
    implementation("com.github.mik3y:usb-serial-for-android:3.9.0")
}
