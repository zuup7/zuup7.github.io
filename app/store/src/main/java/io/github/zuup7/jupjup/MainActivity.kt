package io.github.zuup7.jupjup

import android.Manifest
import android.annotation.SuppressLint
import android.app.Activity
import android.content.Intent
import android.content.pm.PackageManager
import android.content.res.Configuration
import android.graphics.Color
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.webkit.WebChromeClient
import android.webkit.WebResourceRequest
import android.webkit.WebView
import android.webkit.WebViewClient
import org.json.JSONObject
import java.lang.ref.WeakReference

/**
 * 줍줍스토어 앱 화면. 웹 스토어(zuup7.github.io)를 그대로 띄우고,
 * 웹이 못 하는 일(바로 설치, 설치된 버전 확인, 업데이트 알림)만 JJApp 브리지로 해 준다.
 */
class MainActivity : Activity() {
    lateinit var web: WebView
        private set

    @SuppressLint("SetJavaScriptEnabled")
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        current = WeakReference(this)
        web = WebView(this)
        web.setBackgroundColor(if (night()) Color.rgb(0x12, 0x13, 0x15) else Color.WHITE)
        setContentView(web)
        with(web.settings) {
            javaScriptEnabled = true
            domStorageEnabled = true
            mediaPlaybackRequiresUserGesture = false
            setSupportMultipleWindows(false)
            userAgentString = "$userAgentString JupjupApp/${BuildConfig.VERSION_NAME}"
        }
        web.addJavascriptInterface(Bridge(this), "JJApp")
        web.webChromeClient = WebChromeClient()
        web.webViewClient = object : WebViewClient() {
            override fun shouldOverrideUrlLoading(view: WebView, request: WebResourceRequest): Boolean {
                if (!request.isForMainFrame) return false
                val u = request.url
                if (u.scheme == "https" && u.host == Store.HOST && Store.isStorePath(u.path)) return false
                if (u.scheme == "blob" || u.scheme == "about" || u.scheme == "data") return false
                outside(u)
                return true
            }
        }
        web.setDownloadListener { url, _, _, _, _ ->
            val u = Uri.parse(url)
            if (u.scheme == "https" || u.scheme == "http") outside(u)
        }
        askNotificationsOnce()
        UpdateJob.schedule(this)
        load(intent)
    }

    private fun outside(u: Uri) {
        try {
            startActivity(Intent(Intent.ACTION_VIEW, u))
        } catch (_: Exception) {
        }
    }

    /** 링크로 들어왔으면 키를 기억하고, 알림에서 왔으면 그 앱 화면을 연다. */
    private fun load(i: Intent?) {
        Store.keyFrom(i?.data)?.let { Prefs.setKey(this, it) }
        val open = i?.getStringExtra(EXTRA_OPEN)
        val key = Prefs.key(this)
        val q = if (open != null) "?open=" + Uri.encode(open.ifEmpty { "updates" }) else ""
        web.loadUrl("https://${Store.HOST}/$q" + (if (key != null) "#$key" else ""))
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        setIntent(intent)
        val key = Store.keyFrom(intent.data)
        if (key != null && key != Prefs.key(this)) {
            load(intent)
            return
        }
        intent.getStringExtra(EXTRA_OPEN)?.let { js("window.jjOpen && jjOpen(${JSONObject.quote(it.ifEmpty { "updates" })})") }
    }

    override fun onResume() {
        super.onResume()
        current = WeakReference(this)
        resumed = true
        // 앱을 나가 있는 동안 설치 준비가 끝났으면 지금 설치 창을 띄운다(백그라운드에서는 창을 못 띄운다).
        pending?.let {
            pending = null
            try {
                startActivity(it)
            } catch (_: Exception) {
            }
        }
        js("window.jjNative && jjNative('resume', '', '', 0, '')")
    }

    override fun onPause() {
        resumed = false
        super.onPause()
    }

    @Deprecated("targetSdk 34 에서는 이걸로 뒤로 가기를 받는다")
    override fun onBackPressed() {
        if (web.canGoBack()) web.goBack() else @Suppress("DEPRECATION") super.onBackPressed()
    }

    private fun askNotificationsOnce() {
        if (Build.VERSION.SDK_INT < 33 || Prefs.askedNotify(this)) return
        if (checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) == PackageManager.PERMISSION_GRANTED) return
        Prefs.setAskedNotify(this)
        requestPermissions(arrayOf(Manifest.permission.POST_NOTIFICATIONS), 1)
    }

    private fun night() =
        (resources.configuration.uiMode and Configuration.UI_MODE_NIGHT_MASK) == Configuration.UI_MODE_NIGHT_YES

    fun js(code: String) = runOnUiThread { web.evaluateJavascript(code, null) }

    override fun onDestroy() {
        if (current?.get() === this) current = null
        web.destroy()
        super.onDestroy()
    }

    companion object {
        const val EXTRA_OPEN = "open"

        @Volatile
        var current: WeakReference<MainActivity>? = null

        @Volatile
        private var resumed = false

        @Volatile
        private var pending: Intent? = null

        /** 안드로이드 설치 창을 띄운다. 앱이 화면에 없으면 돌아왔을 때 띄운다. 바로 띄웠으면 true. */
        fun confirm(i: Intent): Boolean {
            val a = current?.get()
            if (a != null && resumed) {
                a.runOnUiThread {
                    try {
                        a.startActivity(i)
                    } catch (_: Exception) {
                        pending = i
                    }
                }
                return true
            }
            pending = i
            return false
        }

        /** 웹 스토어에 설치 진행 상황을 알린다. window.jjNative(type, id, state, p, msg) */
        fun send(type: String, id: String, state: String, p: Double, msg: String = "") {
            val a = current?.get() ?: return
            val q = JSONObject::quote
            a.js("window.jjNative && jjNative(${q(type)}, ${q(id)}, ${q(state)}, $p, ${q(msg)})")
        }
    }
}
