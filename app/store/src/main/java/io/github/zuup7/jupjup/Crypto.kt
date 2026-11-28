package io.github.zuup7.jupjup

import java.security.MessageDigest
import java.util.Base64
import javax.crypto.Cipher
import javax.crypto.Mac
import javax.crypto.spec.GCMParameterSpec
import javax.crypto.spec.SecretKeySpec

/**
 * 웹 스토어(index.html)와 tools/jupjup.py 와 똑같이 푼다.
 * 링크 # 뒤 22글자(16바이트) → HKDF-SHA256(salt "jupjup-store", info "v1") → AES-256-GCM.
 * 파일 모양: 0x01 | iv 12바이트 | 암호문+태그. AAD 는 파일 경로(카탈로그는 "c").
 * 안드로이드 기능을 안 써서 JVM 테스트에서도 그대로 돈다.
 */
object Crypto {
    private val KEY_RE = Regex("^[A-Za-z0-9_-]{22}$")

    fun validKey(k: String?): Boolean = k != null && KEY_RE.matches(k)

    fun key(secret: String): SecretKeySpec {
        require(validKey(secret)) { "key" }
        val ikm = Base64.getUrlDecoder().decode(secret)
        return SecretKeySpec(hkdf(ikm, "jupjup-store".toByteArray(), "v1".toByteArray(), 32), "AES")
    }

    fun hkdf(ikm: ByteArray, salt: ByteArray, info: ByteArray, len: Int): ByteArray {
        val mac = Mac.getInstance("HmacSHA256")
        mac.init(SecretKeySpec(salt, "HmacSHA256"))
        val prk = mac.doFinal(ikm)
        val out = ByteArray(len)
        var prev = ByteArray(0)
        var done = 0
        var i = 1
        while (done < len) {
            mac.init(SecretKeySpec(prk, "HmacSHA256"))
            mac.update(prev)
            mac.update(info)
            mac.update(i.toByte())
            prev = mac.doFinal()
            val n = minOf(prev.size, len - done)
            System.arraycopy(prev, 0, out, done, n)
            done += n
            i++
        }
        return out
    }

    fun open(key: SecretKeySpec, blob: ByteArray, aad: String): ByteArray {
        require(blob.size > 13 && blob[0].toInt() == 1) { "format" }
        val c = Cipher.getInstance("AES/GCM/NoPadding")
        c.init(Cipher.DECRYPT_MODE, key, GCMParameterSpec(128, blob, 1, 12))
        c.updateAAD(aad.toByteArray(Charsets.UTF_8))
        return c.doFinal(blob, 13, blob.size - 13)
    }

    fun hex(b: ByteArray): String = b.joinToString("") { "%02x".format(it) }

    fun sha256(b: ByteArray): String = hex(MessageDigest.getInstance("SHA-256").digest(b))
}
