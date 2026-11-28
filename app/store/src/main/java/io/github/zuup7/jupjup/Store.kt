package io.github.zuup7.jupjup

import android.content.Context
import android.content.pm.PackageManager
import android.net.Uri
import android.os.Build
import org.json.JSONObject
import java.io.ByteArrayOutputStream
import java.io.IOException
import java.net.HttpURLConnection
import java.net.URL

/** 스토어 주소, 링크 키, 파일 받기, 설치된 버전 확인. */
object Store {
    const val HOST = "zuup7.github.io"
    private val PART_RE = Regex("^d/[0-9a-f]{12}-\\d+\\.bin$")

    /** https://zuup7.github.io/#키 또는 jupjup://open?k=키 에서 키를 꺼낸다. */
    fun keyFrom(u: Uri?): String? {
        if (u == null) return null
        val k = when (u.scheme) {
            "https" -> if (u.host == HOST && isStorePath(u.path)) u.fragment else null
            "jupjup" -> u.getQueryParameter("k") ?: u.fragment
            else -> null
        }
        return if (Crypto.validKey(k)) k else null
    }

    fun validPart(src: String) = PART_RE.matches(src)

    /** 스토어 화면 주소인지. 같은 호스트의 다른 사이트(zuup7.github.io/저장소이름)는 아니다. */
    fun isStorePath(path: String?) = path.isNullOrEmpty() || path == "/" || path == "/index.html"

    /** 사이트에서 파일을 받는다. onBytes 로 받은 만큼 알려 준다. */
    fun get(path: String, fresh: Boolean = false, onBytes: ((Int) -> Unit)? = null): ByteArray {
        val c = URL("https://$HOST/$path").openConnection() as HttpURLConnection
        c.connectTimeout = 15000
        c.readTimeout = 30000
        if (fresh) {
            c.useCaches = false
            c.setRequestProperty("Cache-Control", "no-cache")
        }
        try {
            if (c.responseCode != 200) throw IOException("HTTP ${c.responseCode}")
            val out = ByteArrayOutputStream(maxOf(c.contentLength, 1 shl 16))
            c.inputStream.use { input ->
                val buf = ByteArray(1 shl 16)
                while (true) {
                    val n = input.read(buf)
                    if (n < 0) break
                    out.write(buf, 0, n)
                    onBytes?.invoke(n)
                }
            }
            return out.toByteArray()
        } finally {
            c.disconnect()
        }
    }

    /** 카탈로그(d/c.bin)를 받아서 푼다. */
    fun catalog(secret: String): JSONObject {
        val blob = get("d/c.bin?t=${System.currentTimeMillis()}", fresh = true)
        return JSONObject(String(Crypto.open(Crypto.key(secret), blob, "c"), Charsets.UTF_8))
    }

    /** 깔려 있으면 버전 코드, 없으면 -1. */
    fun installedCode(ctx: Context, pkg: String?): Long {
        if (pkg.isNullOrEmpty()) return -1
        return try {
            val pi = ctx.packageManager.getPackageInfo(pkg, 0)
            if (Build.VERSION.SDK_INT >= 28) pi.longVersionCode else @Suppress("DEPRECATION") pi.versionCode.toLong()
        } catch (e: PackageManager.NameNotFoundException) {
            -1
        }
    }
}

/** 링크 키와 알림 상태를 기억한다. */
object Prefs {
    private fun sp(c: Context) = c.getSharedPreferences("jj", Context.MODE_PRIVATE)

    fun key(c: Context): String? = sp(c).getString("k", null)?.takeIf { Crypto.validKey(it) }
    fun setKey(c: Context, k: String) = sp(c).edit().putString("k", k).apply()

    fun askedNotify(c: Context) = sp(c).getBoolean("asked", false)
    fun setAskedNotify(c: Context) = sp(c).edit().putBoolean("asked", true).apply()

    fun notified(c: Context): String = sp(c).getString("notified", "") ?: ""
    fun setNotified(c: Context, v: String) = sp(c).edit().putString("notified", v).apply()
}
