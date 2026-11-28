package io.github.zuup7.jupjup

import android.app.PendingIntent
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.pm.PackageInstaller
import android.content.pm.PackageManager
import android.os.Build
import org.json.JSONObject
import java.io.File
import java.io.IOException
import java.security.MessageDigest
import java.util.concurrent.ConcurrentHashMap

/**
 * 앱 설치: 조각을 받아 풀고 → 원본 해시를 확인하고 → PackageInstaller 세션으로 넘긴다.
 * 안드로이드가 설치 확인 창(처음엔 이 출처 허용, Play 프로텍트 포함)을 띄우고, 결과는 InstallReceiver 로 온다.
 */
object Installer {
    /** 앱 id → 세션 번호. 받는 중이면 0. */
    private val busy = ConcurrentHashMap<String, Int>()
    private val ID_RE = Regex("^[\\w-]{1,64}$")
    private val PKG_RE = Regex("^[A-Za-z][\\w]*(\\.[A-Za-z][\\w]*)+$")

    private fun file(ctx: Context, id: String) = File(ctx.cacheDir, "install-$id.apk")

    fun start(ctx: Context, job: JSONObject) {
        val id = job.optString("id")
        if (!ID_RE.matches(id)) return
        val app = ctx.applicationContext
        val prev = busy.putIfAbsent(id, 0)
        if (prev != null) {
            if (prev == 0) return // 아직 받는 중
            // 설치 창이 떴는데 대답이 안 온 채로 다시 눌렀다: 예전 세션은 버리고 새로 한다.
            if (!busy.replace(id, prev, 0)) return
            try {
                app.packageManager.packageInstaller.abandonSession(prev)
            } catch (_: Exception) {
            }
        }
        Thread {
            try {
                val secret = Prefs.key(app) ?: throw IOException("nokey")
                val key = Crypto.key(secret)
                val parts = job.getJSONArray("parts")
                var total = 0L
                for (i in 0 until parts.length()) total += parts.getJSONObject(i).optLong("n", 0)
                val out = file(app, id)
                val md = MessageDigest.getInstance("SHA-256")
                var got = 0L
                var last = -1
                out.outputStream().use { o ->
                    for (i in 0 until parts.length()) {
                        val src = parts.getJSONObject(i).getString("src")
                        if (!Store.validPart(src)) throw IOException("format")
                        val blob = Store.get(src) { n ->
                            got += n
                            val pct = if (total > 0) (got * 100 / total).toInt().coerceIn(0, 99) else 0
                            if (pct != last) {
                                last = pct
                                MainActivity.send("install", id, "progress", pct / 100.0)
                            }
                        }
                        val plain = Crypto.open(key, blob, src)
                        md.update(plain)
                        o.write(plain)
                    }
                }
                val want = job.optString("sha256")
                if (want.isNotEmpty() && Crypto.hex(md.digest()) != want) throw IOException("hash")
                MainActivity.send("install", id, "installing", 1.0)
                commit(app, id, job.optString("package"), out)
            } catch (e: Exception) {
                busy.remove(id, 0)
                file(app, id).delete()
                MainActivity.send("install", id, "fail", 0.0, reason(e))
            }
        }.start()
    }

    private fun commit(ctx: Context, id: String, pkg: String, apk: File) {
        val pi = ctx.packageManager.packageInstaller
        val params = PackageInstaller.SessionParams(PackageInstaller.SessionParams.MODE_FULL_INSTALL)
        params.setSize(apk.length())
        // 카탈로그에 적힌 패키지와 다른 파일이면 안드로이드가 설치를 거절한다.
        if (PKG_RE.matches(pkg)) params.setAppPackageName(pkg)
        params.setInstallReason(PackageManager.INSTALL_REASON_USER)
        if (Build.VERSION.SDK_INT >= 31) params.setRequireUserAction(PackageInstaller.SessionParams.USER_ACTION_NOT_REQUIRED)
        val sid = pi.createSession(params)
        try {
            pi.openSession(sid).use { s ->
                s.openWrite("base.apk", 0, apk.length()).use { o ->
                    apk.inputStream().use { it.copyTo(o) }
                    s.fsync(o)
                }
                apk.delete()
                busy[id] = sid
                val i = Intent(ctx, InstallReceiver::class.java)
                    .setAction("io.github.zuup7.jupjup.INSTALL")
                    .putExtra("id", id)
                    .putExtra("sid", sid)
                val flags = PendingIntent.FLAG_UPDATE_CURRENT or
                    (if (Build.VERSION.SDK_INT >= 31) PendingIntent.FLAG_MUTABLE else 0)
                s.commit(PendingIntent.getBroadcast(ctx, sid, i, flags).intentSender)
            }
        } catch (e: Exception) {
            try {
                pi.abandonSession(sid)
            } catch (_: Exception) {
            }
            throw e
        }
    }

    /** 이 세션이 지금 그 앱의 설치인지. 다시 눌러서 버린 세션의 결과는 무시한다. */
    fun isCurrent(id: String, sid: Int) = busy[id] == sid

    fun finish(id: String, sid: Int) {
        busy.remove(id, sid)
    }

    private fun reason(e: Exception): String = when (e.message) {
        "nokey" -> "스토어 링크로 한 번 들어와 주세요"
        "hash" -> "파일이 깨졌어요. 다시 눌러 주세요"
        "format" -> "파일이 이상해요. 스토어를 새로 고쳐 주세요"
        else -> if (e is IOException) "받다가 끊겼어요. 인터넷을 확인하고 다시 눌러 주세요" else "설치를 시작하지 못했어요. 다시 눌러 주세요"
    }
}

/** 설치 결과. 사용자 확인이 필요하면 안드로이드 설치 창을 띄운다. */
class InstallReceiver : BroadcastReceiver() {
    override fun onReceive(ctx: Context, intent: Intent) {
        val id = intent.getStringExtra("id") ?: return
        val sid = intent.getIntExtra("sid", -1)
        if (!Installer.isCurrent(id, sid)) return
        when (val status = intent.getIntExtra(PackageInstaller.EXTRA_STATUS, PackageInstaller.STATUS_FAILURE)) {
            PackageInstaller.STATUS_PENDING_USER_ACTION -> {
                val confirm: Intent? = if (Build.VERSION.SDK_INT >= 33) {
                    intent.getParcelableExtra(Intent.EXTRA_INTENT, Intent::class.java)
                } else {
                    @Suppress("DEPRECATION") intent.getParcelableExtra(Intent.EXTRA_INTENT)
                }
                if (confirm == null) {
                    Installer.finish(id, sid)
                    MainActivity.send("install", id, "fail", 0.0, "설치 창을 못 열었어요. 다시 눌러 주세요")
                    return
                }
                confirm.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                val now = MainActivity.confirm(confirm)
                MainActivity.send("install", id, if (now) "confirm" else "wait", 1.0)
            }
            PackageInstaller.STATUS_SUCCESS -> {
                Installer.finish(id, sid)
                MainActivity.send("install", id, "done", 1.0)
            }
            else -> {
                Installer.finish(id, sid)
                val msg = when (status) {
                    PackageInstaller.STATUS_FAILURE_ABORTED -> ""
                    PackageInstaller.STATUS_FAILURE_BLOCKED -> "폰 설정 때문에 막혔어요. 갤럭시는 보안 위험 자동 차단을 꺼 주세요"
                    PackageInstaller.STATUS_FAILURE_CONFLICT -> "깔려 있는 앱이랑 서명이 달라요. 원래 앱을 지우고 다시 설치해 주세요"
                    PackageInstaller.STATUS_FAILURE_INCOMPATIBLE -> "이 폰에는 설치할 수 없는 버전이에요"
                    PackageInstaller.STATUS_FAILURE_STORAGE -> "저장 공간이 모자라요"
                    else -> "설치가 안 됐어요. 다시 눌러 주세요"
                }
                MainActivity.send("install", id, if (status == PackageInstaller.STATUS_FAILURE_ABORTED) "cancel" else "fail", 0.0, msg)
            }
        }
    }
}
