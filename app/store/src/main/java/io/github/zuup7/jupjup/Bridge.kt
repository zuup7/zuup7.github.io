package io.github.zuup7.jupjup

import android.app.NotificationManager
import android.content.Intent
import android.provider.Settings
import android.webkit.JavascriptInterface
import org.json.JSONObject

/** 웹 스토어가 window.JJApp 으로 부르는 기능. 브리지 함수는 웹뷰의 백그라운드 스레드에서 불린다. */
class Bridge(private val act: MainActivity) {

    @JavascriptInterface
    fun version(): Int = BuildConfig.VERSION_CODE

    /** 깔려 있으면 버전 코드, 없으면 -1. */
    @JavascriptInterface
    fun installed(pkg: String?): Long = Store.installedCode(act, pkg)

    /** 웹이 링크 키를 알려 준다. 업데이트 확인에 쓴다. */
    @JavascriptInterface
    fun setKey(k: String?) {
        if (Crypto.validKey(k) && k != Prefs.key(act)) Prefs.setKey(act, k!!)
    }

    /** {id, package, sha256, parts:[{src,n}]} 를 받아서 받고, 풀고, 확인하고, 설치 창을 띄운다. */
    @JavascriptInterface
    fun install(json: String?) {
        val job = try {
            JSONObject(json ?: "")
        } catch (e: Exception) {
            return
        }
        Installer.start(act, job)
    }

    @JavascriptInterface
    fun open(pkg: String?): Boolean {
        val i = pkg?.let { act.packageManager.getLaunchIntentForPackage(it) } ?: return false
        act.runOnUiThread { act.startActivity(i) }
        return true
    }

    /** 업데이트 알림을 받을 수 있는지(알림이 꺼져 있으면 false). */
    @JavascriptInterface
    fun notifyOn(): Boolean {
        val nm = act.getSystemService(NotificationManager::class.java) ?: return false
        if (!nm.areNotificationsEnabled()) return false
        val ch = nm.getNotificationChannel("updates")
        return ch == null || ch.importance != NotificationManager.IMPORTANCE_NONE
    }

    /** 이 앱의 알림 설정 화면을 연다. */
    @JavascriptInterface
    fun notifySettings() {
        val i = Intent(Settings.ACTION_APP_NOTIFICATION_SETTINGS).putExtra(Settings.EXTRA_APP_PACKAGE, act.packageName)
        act.runOnUiThread {
            try {
                act.startActivity(i)
            } catch (_: Exception) {
            }
        }
    }

    @JavascriptInterface
    fun share(text: String?) {
        if (text.isNullOrEmpty()) return
        val send = Intent(Intent.ACTION_SEND).setType("text/plain").putExtra(Intent.EXTRA_TEXT, text)
        act.runOnUiThread { act.startActivity(Intent.createChooser(send, null)) }
    }
}
