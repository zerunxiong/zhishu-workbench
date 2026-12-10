package cn.zhishu.knowledge.core.crypto

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable

@Serializable
data class E2eeEnvelope(
    @SerialName("schema_version") val schemaVersion: Int = 1,
    @SerialName("capture_id") val captureId: String,
    @SerialName("created_at") val createdAt: String,
    @SerialName("expires_at") val expiresAt: String,
    val enc: String = Aes256GcmE2eeCipher.ALGORITHM_NAME,
    val kdf: String = Aes256GcmE2eeCipher.KDF_NAME,
    @SerialName("key_id") val keyId: String,
    val nonce: String,
    val aad: String,
    val ciphertext: String,
)

interface E2eeCipher {
    val algorithm: String

    fun encrypt(
        plaintext: ByteArray,
        pairingSecret: String,
        deviceId: String,
        captureId: String,
        kind: String,
        createdAt: String,
        expiresAt: String,
    ): E2eeEnvelope

    fun decrypt(
        envelope: E2eeEnvelope,
        pairingSecret: String,
    ): ByteArray
}
