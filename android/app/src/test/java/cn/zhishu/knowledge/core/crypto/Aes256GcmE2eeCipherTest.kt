package cn.zhishu.knowledge.core.crypto

import java.nio.charset.StandardCharsets
import java.util.Base64
import javax.crypto.AEADBadTagException
import org.junit.Assert.assertArrayEquals
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotEquals
import org.junit.Assert.assertThrows
import org.junit.Assert.assertTrue
import org.junit.Test

class Aes256GcmE2eeCipherTest {

    private val cipher = Aes256GcmE2eeCipher()
    private val validSecret = "test-pairing-secret-0123456789-abcdef"

    @Test
    fun `encrypt and decrypt roundtrip preserves UTF-8 payload and binds metadata`() {
        val plaintext = """{"kind":"link","text":"知枢 E2EE 测试笔记","url":"https://example.com"}"""
            .toByteArray(StandardCharsets.UTF_8)

        val envelope = cipher.encrypt(
            plaintext = plaintext,
            pairingSecret = validSecret,
            deviceId = "device-uuid-001",
            captureId = "capture-uuid-001",
            kind = "link",
            createdAt = "2026-12-10T10:00:00Z",
            expiresAt = "2026-12-11T10:00:00Z",
        )

        assertEquals(1, envelope.schemaVersion)
        assertEquals("aes-256-gcm", envelope.enc)
        assertEquals("pairing-v1", envelope.kdf)
        assertEquals(16, envelope.keyId.length)
        assertEquals(12, Base64.getDecoder().decode(envelope.nonce).size)
        assertTrue(envelope.aad.contains("capture=capture-uuid-001"))
        assertTrue(envelope.aad.contains("expires=2026-12-11T10:00:00Z"))

        val decrypted = cipher.decrypt(envelope, validSecret)
        assertArrayEquals(plaintext, decrypted)
    }

    @Test
    fun `encrypt generates fresh random nonce every time`() {
        val plaintext = "identical payload".toByteArray(StandardCharsets.UTF_8)

        val env1 = cipher.encrypt(
            plaintext = plaintext,
            pairingSecret = validSecret,
            deviceId = "dev-1",
            captureId = "cap-1",
            kind = "text",
            createdAt = "2026-12-10T10:00:00Z",
            expiresAt = "2026-12-11T10:00:00Z",
        )
        val env2 = cipher.encrypt(
            plaintext = plaintext,
            pairingSecret = validSecret,
            deviceId = "dev-1",
            captureId = "cap-1",
            kind = "text",
            createdAt = "2026-12-10T10:00:00Z",
            expiresAt = "2026-12-11T10:00:00Z",
        )

        assertNotEquals(env1.nonce, env2.nonce)
        assertNotEquals(env1.ciphertext, env2.ciphertext)
    }

    @Test
    fun `decrypt fails authentication when AAD is tampered`() {
        val envelope = cipher.encrypt(
            plaintext = "secret message".toByteArray(StandardCharsets.UTF_8),
            pairingSecret = validSecret,
            deviceId = "dev-1",
            captureId = "cap-1",
            kind = "text",
            createdAt = "2026-12-10T10:00:00Z",
            expiresAt = "2026-12-11T10:00:00Z",
        )

        val tamperedAad = envelope.copy(
            aad = envelope.aad.replace("device=dev-1", "device=evil-dev"),
        )
        assertThrows(AEADBadTagException::class.java) {
            cipher.decrypt(tamperedAad, validSecret)
        }
    }

    @Test
    fun `decrypt fails authentication when ciphertext bit is flipped`() {
        val envelope = cipher.encrypt(
            plaintext = "secret message".toByteArray(StandardCharsets.UTF_8),
            pairingSecret = validSecret,
            deviceId = "dev-1",
            captureId = "cap-1",
            kind = "text",
            createdAt = "2026-12-10T10:00:00Z",
            expiresAt = "2026-12-11T10:00:00Z",
        )

        val rawBytes = Base64.getDecoder().decode(envelope.ciphertext)
        rawBytes[0] = (rawBytes[0].toInt() xor 0x01).toByte()
        val tampered = envelope.copy(ciphertext = Base64.getEncoder().encodeToString(rawBytes))

        assertThrows(AEADBadTagException::class.java) {
            cipher.decrypt(tampered, validSecret)
        }
    }

    @Test
    fun `decrypt refuses plaintext downgrade enc=none`() {
        val envelope = cipher.encrypt(
            plaintext = "secret message".toByteArray(StandardCharsets.UTF_8),
            pairingSecret = validSecret,
            deviceId = "dev-1",
            captureId = "cap-1",
            kind = "text",
            createdAt = "2026-12-10T10:00:00Z",
            expiresAt = "2026-12-11T10:00:00Z",
        )

        val downgraded = envelope.copy(enc = "none")
        assertThrows(SecurityException::class.java) {
            cipher.decrypt(downgraded, validSecret)
        }
    }

    @Test
    fun `decrypt fails with wrong pairing secret and encrypt rejects blank secret`() {
        val envelope = cipher.encrypt(
            plaintext = "secret message".toByteArray(StandardCharsets.UTF_8),
            pairingSecret = validSecret,
            deviceId = "dev-1",
            captureId = "cap-1",
            kind = "text",
            createdAt = "2026-12-10T10:00:00Z",
            expiresAt = "2026-12-11T10:00:00Z",
        )

        assertThrows(SecurityException::class.java) {
            cipher.decrypt(envelope, "another-different-pairing-secret-9999")
        }

        assertThrows(SecurityException::class.java) {
            cipher.encrypt(
                plaintext = "x".toByteArray(StandardCharsets.UTF_8),
                pairingSecret = "",
                deviceId = "dev-1",
                captureId = "cap-1",
                kind = "text",
                createdAt = "2026-12-10T10:00:00Z",
                expiresAt = "2026-12-11T10:00:00Z",
            )
        }
    }
}
