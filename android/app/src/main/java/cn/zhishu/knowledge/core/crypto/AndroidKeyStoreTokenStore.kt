package cn.zhishu.knowledge.core.crypto

import android.content.Context
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import java.nio.ByteBuffer
import java.nio.charset.StandardCharsets
import java.security.KeyStore
import java.util.Base64
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import javax.crypto.spec.GCMParameterSpec

class AndroidKeyStoreTokenCipher(
    private val keyAlias: String = DEFAULT_KEY_ALIAS,
) : TokenCipher {

    override fun encrypt(plaintext: ByteArray): ByteArray {
        val cipher = Cipher.getInstance(TRANSFORMATION)
        cipher.init(Cipher.ENCRYPT_MODE, getOrCreateSecretKey())
        val iv = cipher.iv
        require(iv.size == IV_LENGTH_BYTES) { "Unexpected Keystore GCM IV length: ${iv.size}" }
        val encrypted = cipher.doFinal(plaintext)
        return ByteBuffer.allocate(1 + iv.size + encrypted.size)
            .put(VERSION_V1)
            .put(iv)
            .put(encrypted)
            .array()
    }

    override fun decrypt(ciphertext: ByteArray): ByteArray {
        require(ciphertext.size > 1 + IV_LENGTH_BYTES + TAG_LENGTH_BYTES) {
            "Corrupted encrypted token payload"
        }
        val version = ciphertext[0]
        require(version == VERSION_V1) { "Unsupported token cipher version: $version" }
        val iv = ciphertext.copyOfRange(1, 1 + IV_LENGTH_BYTES)
        val body = ciphertext.copyOfRange(1 + IV_LENGTH_BYTES, ciphertext.size)
        val cipher = Cipher.getInstance(TRANSFORMATION)
        cipher.init(Cipher.DECRYPT_MODE, getOrCreateSecretKey(), GCMParameterSpec(TAG_LENGTH_BITS, iv))
        return cipher.doFinal(body)
    }

    private fun getOrCreateSecretKey(): SecretKey {
        val keyStore = KeyStore.getInstance(ANDROID_KEYSTORE).apply { load(null) }
        val existing = keyStore.getKey(keyAlias, null) as? SecretKey
        if (existing != null) {
            return existing
        }
        val keyGenerator = KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, ANDROID_KEYSTORE)
        val spec = KeyGenParameterSpec.Builder(
            keyAlias,
            KeyProperties.PURPOSE_ENCRYPT or KeyProperties.PURPOSE_DECRYPT,
        )
            .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
            .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
            .setKeySize(256)
            .setRandomizedEncryptionRequired(true)
            // Keep false so WorkManager background uploads can decrypt the token without lockscreen prompts.
            .setUserAuthenticationRequired(false)
            .build()
        keyGenerator.init(spec)
        return keyGenerator.generateKey()
    }

    companion object {
        private const val ANDROID_KEYSTORE = "AndroidKeyStore"
        private const val DEFAULT_KEY_ALIAS = "cn.zhishu.knowledge.token_master_key_v1"
        private const val TRANSFORMATION = "AES/GCM/NoPadding"
        private const val VERSION_V1: Byte = 1
        private const val IV_LENGTH_BYTES = 12
        private const val TAG_LENGTH_BYTES = 16
        private const val TAG_LENGTH_BITS = 128
    }
}

class AndroidKeyStoreTokenStore(
    context: Context,
    private val cipher: TokenCipher = AndroidKeyStoreTokenCipher(),
) : TokenStore {

    private val prefs = context.applicationContext.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)

    override fun saveToken(token: String) {
        saveSecretValue(KEY_API_TOKEN, token)
    }

    override fun readToken(): String = readSecretValue(KEY_API_TOKEN)

    override fun clearToken() {
        prefs.edit().remove(KEY_API_TOKEN).apply()
    }

    override fun hasToken(): Boolean = readToken().isNotBlank()

    override fun savePairingSecret(secret: String) {
        saveSecretValue(KEY_PAIRING_SECRET, secret)
    }

    override fun readPairingSecret(): String = readSecretValue(KEY_PAIRING_SECRET)

    override fun clearPairingSecret() {
        prefs.edit().remove(KEY_PAIRING_SECRET).apply()
    }

    override fun hasPairingSecret(): Boolean = readPairingSecret().isNotBlank()

    private fun saveSecretValue(key: String, rawValue: String) {
        val trimmed = rawValue.trim()
        if (trimmed.isEmpty()) {
            prefs.edit().remove(key).apply()
            return
        }
        val encrypted = cipher.encrypt(trimmed.toByteArray(StandardCharsets.UTF_8))
        val encoded = Base64.getEncoder().encodeToString(encrypted)
        prefs.edit().putString(key, encoded).apply()
    }

    private fun readSecretValue(key: String): String {
        val encoded = prefs.getString(key, null).orEmpty()
        if (encoded.isBlank()) {
            return ""
        }
        return try {
            val raw = Base64.getDecoder().decode(encoded)
            String(cipher.decrypt(raw), StandardCharsets.UTF_8)
        } catch (_: Exception) {
            // Keystore invalidated (e.g., reinstall/restore) or corrupted blob: never leak or crash.
            ""
        }
    }

    companion object {
        private const val PREFS_NAME = "zhishu_keystore_secrets"
        private const val KEY_API_TOKEN = "enc_api_token_v1"
        private const val KEY_PAIRING_SECRET = "enc_pairing_secret_v1"
    }
}
