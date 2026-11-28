import org.jetbrains.kotlin.gradle.dsl.JvmTarget

plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
}

android {
    namespace = "io.github.zuup7.jupjup"
    compileSdk = 36

    defaultConfig {
        applicationId = "io.github.zuup7.jupjup"
        minSdk = 26
        targetSdk = 34
        versionCode = 2
        versionName = "1.0.1"
    }

    // 서명 키는 저장소의 app/signing.bin(스토어 키로 암호화)에 있다. tools/jupjup.py app-build 가 풀어서 넘겨준다.
    signingConfigs {
        create("release") {
            val ks = System.getenv("JJ_KEYSTORE")
            if (ks != null) {
                storeFile = file(ks)
                storeType = "PKCS12"
                storePassword = System.getenv("JJ_KEYSTORE_PASS")
                keyAlias = "jupjup"
                keyPassword = System.getenv("JJ_KEYSTORE_PASS")
            }
        }
    }

    buildTypes {
        release {
            isMinifyEnabled = false
            signingConfig = signingConfigs.getByName("release")
        }
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }

    buildFeatures {
        buildConfig = true
    }

    lint {
        checkReleaseBuilds = false
        abortOnError = false
    }
}

kotlin {
    compilerOptions {
        jvmTarget.set(JvmTarget.JVM_17)
    }
}

dependencies {
    testImplementation("junit:junit:4.13.2")
}
