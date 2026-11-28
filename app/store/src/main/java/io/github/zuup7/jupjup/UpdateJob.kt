package io.github.zuup7.jupjup

import android.Manifest
import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.job.JobInfo
import android.app.job.JobParameters
import android.app.job.JobScheduler
import android.app.job.JobService
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Build
import android.util.Log

/**
 * 6시간쯤마다 카탈로그를 받아서, 깔려 있는 앱보다 새 버전이 올라왔으면 알림을 띄운다.
 * 같은 앱의 같은 버전은 한 번만 알린다.
 */
class UpdateJob : JobService() {
    override fun onStartJob(params: JobParameters): Boolean {
        Thread {
            try {
                check(applicationContext)
            } catch (_: Exception) {
            }
            jobFinished(params, false)
        }.start()
        return true
    }

    override fun onStopJob(params: JobParameters) = true

    companion object {
        private const val JOB_ID = 7
        private const val CHANNEL = "updates"

        /** 앱을 켤 때 부른다. 업데이트 알림은 덤이라, 폰마다 다른 제한으로 등록이 안 돼도 앱은 켜져야 한다. */
        fun schedule(ctx: Context) {
            try {
                val js = ctx.getSystemService(JobScheduler::class.java) ?: return
                if (js.allPendingJobs.any { it.id == JOB_ID }) return
                val job = JobInfo.Builder(JOB_ID, ComponentName(ctx, UpdateJob::class.java))
                    .setRequiredNetworkType(JobInfo.NETWORK_TYPE_ANY)
                    .setPeriodic(6 * 60 * 60 * 1000L, 60 * 60 * 1000L)
                    .setPersisted(true)
                    .build()
                js.schedule(job)
            } catch (e: Exception) {
                Log.w("jupjup", "업데이트 확인 작업을 등록하지 못했어요", e)
            }
        }

        private class Update(val id: String, val name: String, val version: String, val mark: String)

        fun check(ctx: Context) {
            val secret = Prefs.key(ctx) ?: return
            val apps = Store.catalog(secret).optJSONArray("apps") ?: return
            val list = mutableListOf<Update>()
            for (i in 0 until apps.length()) {
                val a = apps.getJSONObject(i)
                if (a.optString("type") == "web" || !a.has("file")) continue
                val pkg = a.optString("package")
                val code = a.optLong("code", 0)
                if (pkg.isEmpty() || code <= 0) continue
                val have = Store.installedCode(ctx, pkg)
                if (have <= 0 || have >= code) continue
                list += Update(a.optString("id"), a.optString("name", pkg), a.optString("version"), "$pkg:$code")
            }
            // 이미 알린 버전만 남아 있으면 조용히 넘어간다. 기억은 지금 밀린 것만 남긴다.
            val seen = Prefs.notified(ctx).split(',').toSet()
            val fresh = list.any { it.mark !in seen }
            Prefs.setNotified(ctx, list.joinToString(",") { it.mark })
            if (fresh) notify(ctx, list)
        }

        private fun notify(ctx: Context, list: List<Update>) {
            if (Build.VERSION.SDK_INT >= 33 &&
                ctx.checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED
            ) return
            val nm = ctx.getSystemService(NotificationManager::class.java) ?: return
            nm.createNotificationChannel(
                NotificationChannel(CHANNEL, "업데이트 알림", NotificationManager.IMPORTANCE_DEFAULT).apply {
                    description = "깔아 둔 앱의 새 버전이 올라오면 알려 줘요"
                }
            )
            val tap = Intent(ctx, MainActivity::class.java)
                .putExtra(MainActivity.EXTRA_OPEN, if (list.size == 1) list[0].id else "")
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_CLEAR_TOP)
            val pi = PendingIntent.getActivity(ctx, 0, tap, PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE)
            val title = if (list.size == 1) "${list[0].name} 새 버전이 나왔어요" else "업데이트할 앱이 ${list.size}개 있어요"
            val text = list.joinToString(", ") { "${it.name} ${it.version}".trim() }
            val n = Notification.Builder(ctx, CHANNEL)
                .setSmallIcon(R.drawable.ic_stat_jupjup)
                .setColor(0xFFEF5420.toInt())
                .setContentTitle(title)
                .setContentText(text)
                .setStyle(Notification.BigTextStyle().bigText("$text\n눌러서 바로 업데이트하세요."))
                .setContentIntent(pi)
                .setAutoCancel(true)
                .build()
            nm.notify(1, n)
        }
    }
}
