package cn.zhishu.knowledge.core.crypto

interface TokenCipher {
    fun encrypt(plaintext: ByteArray): ByteArray
    fun decrypt(ciphertext: ByteArray): ByteArray
}

interface TokenStore {
    fun saveToken(token: String)
    fun readToken(): String
    fun clearToken()
    fun hasToken(): Boolean

    fun savePairingSecret(secret: String)
    fun readPairingSecret(): String
    fun clearPairingSecret()
    fun hasPairingSecret(): Boolean
}
