package io.github.zuup7.jupjup

import org.junit.Assert.assertArrayEquals
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

class CryptoTest {
    /** RFC 5869 테스트 1 (HKDF-SHA256). */
    @Test
    fun hkdfMatchesRfc5869() {
        val ikm = ByteArray(22) { 0x0b }
        val salt = ByteArray(13) { it.toByte() }
        val info = ByteArray(10) { (0xf0 + it).toByte() }
        assertEquals(
            "3cb25f25faacd57a90434f64d0362f2a2d2d0a90cf1a5a4c5db02d56ecc4c5bf34007208d5b887185865",
            Crypto.hex(Crypto.hkdf(ikm, salt, info, 42))
        )
    }

    /** 진짜 스토어 파일을 푼다. JJ_KEY(링크 키)와 JJ_ROOT(저장소 경로)가 있을 때만 돈다. */
    @Test
    fun opensRealStore() {
        val secret = System.getenv("JJ_KEY") ?: return
        val root = File(System.getenv("JJ_ROOT") ?: return)
        val key = Crypto.key(secret)
        val cat = String(Crypto.open(key, File(root, "d/c.bin").readBytes(), "c"), Charsets.UTF_8)
        assertTrue(cat.contains("\"apps\""))
        val apk = Regex("\"type\": ?\"apk\".*?\"src\": ?\"(d/[0-9a-f]{12}-0\\.bin)\"").find(cat)?.groupValues?.get(1)
            ?: Regex("\"src\": ?\"(d/[0-9a-f]{12}-0\\.bin)\"").find(cat)!!.groupValues[1]
        val part = Crypto.open(key, File(root, apk).readBytes(), apk)
        assertTrue(part.size > 4)
        val zip = byteArrayOf(0x50, 0x4b)
        val gz = byteArrayOf(0x1f, 0x8b.toByte())
        val head = part.copyOfRange(0, 2)
        assertTrue(head.contentEquals(zip) || head.contentEquals(gz) || head[0] == 'R'.code.toByte())
    }

    @Test
    fun rejectsBadKeys() {
        assertTrue(!Crypto.validKey("short"))
        assertTrue(Crypto.validKey("AAAAAAAAAAAAAAAAAAAAAA"))
        assertArrayEquals(ByteArray(0), ByteArray(0))
    }
}
