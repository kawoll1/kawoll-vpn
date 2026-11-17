plugins {
    id("com.android.application")
}

android {
    namespace = "pro.kawoll.vpn"
    compileSdk = 36

    defaultConfig {
        applicationId = "pro.kawoll.vpn"
        minSdk = 26
        targetSdk = 36
        versionCode = 14
        versionName = "0.4.1"
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }

    packaging {
        jniLibs.useLegacyPackaging = true
        resources.excludes += "META-INF/versions/9/OSGI-INF/MANIFEST.MF"
    }
}

dependencies {
    implementation("androidx.core:core:1.17.0")
    implementation("com.zaneschepke:amneziawg-android:2.3.7")
}
