package cn.zhishu.knowledge.core.crypto

import java.nio.charset.StandardCharsets
import java.security.MessageDigest
import java.security.SecureRandom
import java.util.Base64
import javax.crypto.Cipher
import javax.crypto.Mac
import javax.crypto.spec.GCMParameterSpec
import javax.crypto.spec.SecretKeySpec

/**
 * Zero-trust client-side AES-256-GCM E2EE cipher for Borrowed Relay transport.
 *
 * Security invariants:
 * - Never allows plaintext downgrade (enc must be "aes-256-gcm").
 * - Derives an independent 256-bit key per capture using HKDF-SHA256 from the out-of-band pairing secret.
 * - Uses a fresh 96-bit SecureRandom nonce and 128-bit GCM authentication tag per encryption.
 * - Binds protocol, schema, device, capture, expiry, and kind in AAD so tampering fails authentication.
 */
class Aes256GcmE2eeCipher(
    private val secureRandom: SecureRandom = SecureRandom(),
) : E2eeCipher {

    override val algorithm: String = ALGORITHM_NAME

    override fun encrypt(
        plaintext: ByteArray,
        pairingSecret: String,
        deviceId: String,
        captureId: String,
        kind: String,
        createdAt: String,
        expiresAt: String,
    ): E2eeEnvelope {
        val secretBytes = validatePairingSecret(pairingSecret)
        require(captureId.isNotBlank()) { "captureId must not be blank" }
        require(createdAt.isNotBlank()) { "createdAt must not be blank" }
        require(expiresAt.isNotBlank()) { "expiresAt must not be blank" }

        val aad = buildAad(
            deviceId = deviceId,
            captureId = captureId,
            expiresAt = expiresAt,
            kind = kind,
        )
        val nonce = ByteArray(NONCE_LENGTH_BYTES).also(secureRandom::nextBytes)
        val keyBytes = deriveCaptureKey(secretBytes, captureId)

        val cipher = Cipher.getInstance(CIPHER_TRANSFORMATION)
        cipher.init(
            Cipher.ENCRYPT_MODE,
            SecretKeySpec(keyBytes, KEY_ALGORITHM),
            GCMParameterSpec(TAG_LENGTH_BITS, nonce),
        )
        cipher.updateAAD(aad.toByteArray(StandardCharsets.UTF_8))
        val ciphertextWithTag = cipher.doFinal(plaintext)

        val encoder = Base64.getEncoder()
        return E2eeEnvelope(
            schemaVersion = SCHEMA_VERSION,
            captureId = captureId,
            createdAt = createdAt,
            expiresAt = expiresAt,
            enc = ALGORITHM_NAME,
            kdf = KDF_NAME,
            keyId = computeKeyId(secretBytes),
            nonce = encoder.encodeToString(nonce),
            aad = aad,
            ciphertext = encoder.encodeToString(ciphertextWithTag),
        )
    }

    override fun decrypt(
        envelope: E2eeEnvelope,
        pairingSecret: String,
    ): ByteArray {
        if (envelope.enc != ALGORITHM_NAME) {
            throw SecurityException(
                "Refused insecure or unsupported E2EE algorithm '${envelope.enc}'; required '$ALGORITHM_NAME'",
            )
        }
        if (envelope.schemaVersion != SCHEMA_VERSION) {
            throw SecurityException("Unsupported E2EE schema_version: ${envelope.schemaVersion}")
        }
        if (envelope.kdf != KDF_NAME) {
            throw SecurityException("Unsupported E2EE kdf: ${envelope.kdf}")
        }
        val secretBytes = validatePairingSecret(pairingSecret)
        val expectedKeyId = computeKeyId(secretBytes)
        if (envelope.keyId.isNotBlank() && envelope.keyId != expectedKeyId) {
            throw SecurityException("E2EE key_id mismatch for current pairing secret")
        }

        val decoder = Base64.getDecoder()
        val nonce = decoder.decode(envelope.nonce)
        if (nonce.size != NONCE_LENGTH_BYTES) {
            throw SecurityException("Invalid AES-GCM nonce length: ${nonce.size}")
        }
        val ciphertextWithTag = decoder.decode(envelope.ciphertext)
        if (ciphertextWithTag.size < TAG_LENGTH_BYTES) {
            throw SecurityException("Invalid AES-GCM ciphertext length")
        }

        // Verify AAD metadata still matches envelope header fields before decrypting.
        if (!envelope.aad.contains("capture=${envelope.captureId}") ||
            !envelope.aad.contains("expires=${envelope.expiresAt}")
        ) {
            throw SecurityException("Envelope header fields do not match bound AAD")
        }

        val keyBytes = deriveCaptureKey(secretBytes, envelope.captureId)
        val cipher = Cipher.getInstance(CIPHER_TRANSFORMATION)
        cipher.init(
            Cipher.DECRYPT_MODE,
            SecretKeySpec(keyBytes, KEY_ALGORITHM),
            GCMParameterSpec(TAG_LENGTH_BITS, nonce),
        )
        cipher.updateAAD(envelope.aad.toByteArray(StandardCharsets.UTF_8))
        return cipher.doFinal(ciphertextWithTag)
    }

    internal fun buildAad(
        deviceId: String,
        captureId: String,
        expiresAt: String,
        kind: String,
    ): String {
        val cleanDevice = sanitizeAadField(deviceId.ifBlank { "unknown-device" })
        val cleanCapture = sanitizeAadField(captureId)
        val cleanExpires = sanitizeAadField(expiresAt)
        val cleanKind = sanitizeAadField(kind.ifBlank { "text" })
        return "protocol=$PROTOCOL_VERSION|schema=$SCHEMA_VERSION|device=$cleanDevice|capture=$cleanCapture|expires=$cleanExpires|kind=$cleanKind"
    }

    internal fun deriveCaptureKey(pairingSecret: ByteArray, captureId: String): ByteArray {
        val info = "zhishu-e2ee-v1|capture|$captureId".toByteArray(StandardCharsets.UTF_8)
        return hkdfSha256(
            ikm = pairingSecret,
            salt = HKDF_SALT,
            info = info,
            length = AES_256_KEY_BYTES,
        )
    }

    internal fun computeKeyId(pairingSecret: ByteArray): String {
        val digest = MessageDigest.getInstance("SHA-256").digest(pairingSecret)
        val sb = StringBuilder(16)
        for (i in 0 until 8) {
            sb.append(String.format("%02x", digest[i]))
        }
        return sb.toString()
    }

    private fun validatePairingSecret(pairingSecret: String): ByteArray {
        val trimmed = pairingSecret.trim()
        if (trimmed.isEmpty()) {
            throw SecurityException("缺少借用中继配对密钥，已拒绝联网与明文降级")
        }
        val bytes = trimmed.toByteArray(StandardCharsets.UTF_8)
        if (bytes.size < MIN_PAIRING_SECRET_BYTES) {
            throw SecurityException("借用中继配对密钥长度不足（至少 $MIN_PAIRING_SECRET_BYTES 字节）")
        }
        return bytes
    }

    private fun sanitizeAadField(value: String): String =
        value.replace("|", "_").replace("\r", "").replace("\n", "")

    private fun hkdfSha256(
        ikm: ByteArray,
        salt: ByteArray,
        info: ByteArray,
        length: Int,
    ): ByteArray {
        require(length in 1..(255 * 32)) { "Invalid HKDF output length: $length" }
        val prk = hmacSha256(key = salt, data = ikm)
        val okm = ByteArray(length)
        var t = ByteArray(0)
        var offset = 0
        var counter = 1
        while (offset < length) {
            val mac = Mac.getInstance(HMAC_ALGORITHM)
            mac.init(SecretKeySpec(prk, HMAC_ALGORITHM))
            mac.update(t)
            mac.update(info)
            mac.update(counter.toByte())
            t = mac.doFinal()
            val copyLen = minOf(t.size, length - offset)
            System.arraycopy(t, 0, okm, offset, copyLen)
            offset += copyLen
            counter += 1
        }
        return okm
    }

    private fun hmacSha256(key: ByteArray, data: ByteArray): ByteArray {
        val mac = Mac.getInstance(HMAC_ALGORITHM)
        mac.init(SecretKeySpec(key, HMAC_ALGORITHM))
        return mac.doFinal(data)
    }

    companion object {
        const val PROTOCOL_VERSION = 1
        const val SCHEMA_VERSION = 1
        const val ALGORITHM_NAME = "aes-256-gcm"
        const val KDF_NAME = "pairing-v1"
        private const val KEY_ALGORITHM = "AES"
        private const val CIPHER_TRANSFORMATION = "AES/GCM/NoPadding"
        private const val HMAC_ALGORITHM = "HmacSHA256"
        private const val AES_256_KEY_BYTES = 32
        private const val NONCE_LENGTH_BYTES = 12
        private const val TAG_LENGTH_BYTES = 16
        private const val TAG_LENGTH_BITS = 128
        private const val MIN_PAIRING_SECRET_BYTES = 16
        private val HKDF_SALT = "zhishu-borrowed-relay-hkdf-v1".toByteArray(StandardCharsets.UTF_8)
    }
}
