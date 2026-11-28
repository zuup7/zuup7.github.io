package io.github.zuup7.jupjup

import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File
import javax.xml.parsers.DocumentBuilderFactory

/**
 * JobScheduler는 조건이 안 맞으면 schedule()에서 예외를 던진다. 앱을 켤 때 작업을 등록하니,
 * 여기서 빠진 게 있으면 앱이 켜지자마자 꺼진다.
 */
class ManifestTest {
    private val ns = "http://schemas.android.com/apk/res/android"
    private val doc = DocumentBuilderFactory.newInstance().apply { isNamespaceAware = true }
        .newDocumentBuilder().parse(File("src/main/AndroidManifest.xml"))
    private val job = File("src/main/java/io/github/zuup7/jupjup/UpdateJob.kt").readText()

    private fun permissions(): Set<String> {
        val nodes = doc.getElementsByTagName("uses-permission")
        return (0 until nodes.length).map { (nodes.item(it) as org.w3c.dom.Element).getAttributeNS(ns, "name") }.toSet()
    }

    /** 안드로이드 14(targetSdk 34)부터 네트워크 조건이 있는 작업은 ACCESS_NETWORK_STATE가 없으면 SecurityException. */
    @Test
    fun networkJobDeclaresNetworkState() {
        if (job.contains("setRequiredNetwork")) {
            assertTrue("ACCESS_NETWORK_STATE 권한이 없어요", "android.permission.ACCESS_NETWORK_STATE" in permissions())
        }
    }

    /** 폰을 껐다 켜도 남는 작업은 RECEIVE_BOOT_COMPLETED가 없으면 IllegalArgumentException. */
    @Test
    fun persistedJobDeclaresBoot() {
        if (job.contains("setPersisted(true)")) {
            assertTrue("RECEIVE_BOOT_COMPLETED 권한이 없어요", "android.permission.RECEIVE_BOOT_COMPLETED" in permissions())
        }
    }

    /** JobService는 BIND_JOB_SERVICE로 막혀 있어야 등록된다. */
    @Test
    fun jobServiceRequiresBindPermission() {
        val services = doc.getElementsByTagName("service")
        val s = (0 until services.length).map { services.item(it) as org.w3c.dom.Element }
            .first { it.getAttributeNS(ns, "name") == ".UpdateJob" }
        assertTrue(s.getAttributeNS(ns, "permission") == "android.permission.BIND_JOB_SERVICE")
    }
}
