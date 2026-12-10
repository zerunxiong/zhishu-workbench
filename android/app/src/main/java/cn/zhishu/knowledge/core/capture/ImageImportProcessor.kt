package cn.zhishu.knowledge.core.capture

import android.content.Context
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.net.Uri
import cn.zhishu.knowledge.core.network.CloudflareRelayTransport
import java.io.File
import java.io.FileOutputStream
import java.io.IOException
import java.io.InputStream
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext

class ImageImportException(message: String, cause: Throwable? = null) : IOException(message, cause)

data class ImportedImage(
    val localPath: String,
    val mimeType: String,
    val originalBytes: Long,
    val storedBytes: Long,
    val compressionApplied: Boolean,
)

object ImageImportProcessor {
    const val PENDING_UPLOADS_DIR = "pending_uploads"
    const val MAX_IMAGE_BYTES: Long = CloudflareRelayTransport.MAX_IMAGE_BYTES
    private const val MAX_RAW_IMPORT_BYTES: Long = 48L * 1024L * 1024L
    private const val MAX_DECODE_PIXELS: Long = 64_000_000L

    private val DIRECT_ALLOWED_MIMES = mapOf(
        "image/png" to "png",
        "image/jpeg" to "jpg",
        "image/jpg" to "jpg",
        "image/webp" to "webp",
        "image/gif" to "gif",
    )

    private val MAX_DIMENSIONS = intArrayOf(2560, 1920, 1440, 1080)
    private val JPEG_QUALITIES = intArrayOf(82, 72, 62, 52)

    suspend fun importFromUri(
        context: Context,
        imageUri: Uri,
        captureId: String,
    ): ImportedImage = withContext(Dispatchers.IO) {
        val uploadDir = ensureUploadDir(context)
        val rawPartFile = File(uploadDir, "$captureId.raw.part")
        try {
            val resolver = context.contentResolver
            val resolvedMime = normalizeMime(resolver.getType(imageUri))
            val copiedBytes = resolver.openInputStream(imageUri)?.use { input ->
                streamCopyWithLimit(input, rawPartFile, MAX_RAW_IMPORT_BYTES)
            } ?: throw ImageImportException("无法读取分享图片，来源应用可能已收回授权")

            if (copiedBytes <= 0L) {
                throw ImageImportException("分享的图片文件为空")
            }

            val detectedMime = sniffMimeFromHeader(rawPartFile) ?: resolvedMime ?: "image/jpeg"
            val directExt = DIRECT_ALLOWED_MIMES[detectedMime]

            // Fast path: supported format already within the 8 MiB ceiling.
            if (directExt != null && copiedBytes <= MAX_IMAGE_BYTES) {
                val canonicalMime = if (detectedMime == "image/jpg") "image/jpeg" else detectedMime
                val finalFile = File(uploadDir, "$captureId.$directExt")
                atomicMoveOrCopy(rawPartFile, finalFile)
                return@withContext ImportedImage(
                    localPath = finalFile.absolutePath,
                    mimeType = canonicalMime,
                    originalBytes = copiedBytes,
                    storedBytes = finalFile.length(),
                    compressionApplied = false,
                )
            }

            // Never silently flatten animated GIFs that exceed 8 MiB.
            if (detectedMime == "image/gif" && copiedBytes > MAX_IMAGE_BYTES) {
                throw ImageImportException("GIF 动图超过 8 MiB 上限，已保留记录但拒绝静默转静态图")
            }

            // Oversized JPEG/PNG/WebP or unsupported formats (e.g., HEIC/HEIF/BMP): downsample + re-encode to JPEG <= 8 MiB.
            val compressedFile = compressToJpegWithinLimit(
                sourceFile = rawPartFile,
                uploadDir = uploadDir,
                captureId = captureId,
            )
            ImportedImage(
                localPath = compressedFile.absolutePath,
                mimeType = "image/jpeg",
                originalBytes = copiedBytes,
                storedBytes = compressedFile.length(),
                compressionApplied = true,
            )
        } finally {
            if (rawPartFile.exists()) {
                rawPartFile.delete()
            }
        }
    }

    fun cleanupOrphanPartFiles(context: Context) {
        val uploadDir = File(context.applicationContext.filesDir, PENDING_UPLOADS_DIR)
        if (!uploadDir.isDirectory) return
        uploadDir.listFiles()?.forEach { file ->
            if (file.isFile && file.name.endsWith(".part")) {
                file.delete()
            }
        }
    }

    fun deleteFileQuietly(path: String?) {
        val trimmed = path?.trim().orEmpty()
        if (trimmed.isEmpty()) return
        runCatching {
            val file = File(trimmed)
            if (file.isFile) {
                file.delete()
            }
        }
    }

    private fun ensureUploadDir(context: Context): File {
        val dir = File(context.applicationContext.filesDir, PENDING_UPLOADS_DIR)
        if (!dir.exists() && !dir.mkdirs()) {
            throw ImageImportException("无法创建私有缓存目录 pending_uploads")
        }
        return dir
    }

    private fun streamCopyWithLimit(
        input: InputStream,
        destFile: File,
        hardLimitBytes: Long,
    ): Long {
        var total = 0L
        val buffer = ByteArray(16 * 1024)
        FileOutputStream(destFile).use { output ->
            while (true) {
                val read = input.read(buffer)
                if (read == -1) break
                total += read
                if (total > hardLimitBytes) {
                    throw ImageImportException("源图片体积过大（超过 ${hardLimitBytes / (1024 * 1024)} MiB 保护阈值）")
                }
                output.write(buffer, 0, read)
            }
            output.flush()
        }
        return total
    }

    private fun compressToJpegWithinLimit(
        sourceFile: File,
        uploadDir: File,
        captureId: String,
    ): File {
        val bounds = BitmapFactory.Options().apply { inJustDecodeBounds = true }
        BitmapFactory.decodeFile(sourceFile.absolutePath, bounds)
        val srcWidth = bounds.outWidth
        val srcHeight = bounds.outHeight
        if (srcWidth <= 0 || srcHeight <= 0) {
            throw ImageImportException("无法解码该图片格式，建议另存为 JPG/PNG 后重试")
        }
        val totalPixels = srcWidth.toLong() * srcHeight.toLong()
        if (totalPixels > MAX_DECODE_PIXELS) {
            throw ImageImportException("图片像素分辨率过高（${srcWidth}x${srcHeight}），为防止内存溢出已拒绝解码")
        }

        val outPart = File(uploadDir, "$captureId.compressed.part")
        try {
            for (maxEdge in MAX_DIMENSIONS) {
                val sampleSize = calculateInSampleSize(srcWidth, srcHeight, maxEdge)
                val decodeOpts = BitmapFactory.Options().apply {
                    inSampleSize = sampleSize
                    inPreferredConfig = Bitmap.Config.ARGB_8888
                }
                val decoded = BitmapFactory.decodeFile(sourceFile.absolutePath, decodeOpts)
                    ?: throw ImageImportException("图片压缩解码失败")
                val scaled = scaleDownIfNeeded(decoded, maxEdge)
                try {
                    for (quality in JPEG_QUALITIES) {
                        FileOutputStream(outPart).use { fos ->
                            val encoded = scaled.compress(Bitmap.CompressFormat.JPEG, quality, fos)
                            if (!encoded) {
                                throw ImageImportException("图片重编码为 JPEG 失败")
                            }
                            fos.flush()
                        }
                        if (outPart.length() in 1L..MAX_IMAGE_BYTES) {
                            val finalFile = File(uploadDir, "$captureId.jpg")
                            atomicMoveOrCopy(outPart, finalFile)
                            return finalFile
                        }
                    }
                } finally {
                    if (scaled !== decoded) {
                        scaled.recycle()
                    }
                    decoded.recycle()
                }
            }
            throw ImageImportException("图片经多轮压缩后仍超过 8 MiB 上限")
        } finally {
            if (outPart.exists()) {
                outPart.delete()
            }
        }
    }

    private fun calculateInSampleSize(width: Int, height: Int, maxEdge: Int): Int {
        var sample = 1
        var longest = maxOf(width, height)
        while (longest / 2 >= maxEdge) {
            sample *= 2
            longest /= 2
        }
        return sample
    }

    private fun scaleDownIfNeeded(source: Bitmap, maxEdge: Int): Bitmap {
        val longest = maxOf(source.width, source.height)
        if (longest <= maxEdge) return source
        val ratio = maxEdge.toFloat() / longest.toFloat()
        val targetW = (source.width * ratio).toInt().coerceAtLeast(1)
        val targetH = (source.height * ratio).toInt().coerceAtLeast(1)
        return Bitmap.createScaledBitmap(source, targetW, targetH, true)
    }

    private fun atomicMoveOrCopy(source: File, target: File) {
        if (target.exists()) {
            target.delete()
        }
        if (source.renameTo(target)) {
            return
        }
        source.copyTo(target, overwrite = true)
        source.delete()
    }

    private fun normalizeMime(raw: String?): String? {
        val lower = raw?.trim()?.lowercase()?.substringBefore(';')?.trim().orEmpty()
        return lower.takeIf { it.isNotEmpty() }
    }

    private fun sniffMimeFromHeader(file: File): String? {
        val header = ByteArray(12)
        val read = file.inputStream().use { it.read(header) }
        if (read < 4) return null

        // PNG: 89 50 4E 47
        if (header[0] == 0x89.toByte() && header[1] == 0x50.toByte() &&
            header[2] == 0x4E.toByte() && header[3] == 0x47.toByte()
        ) {
            return "image/png"
        }
        // JPEG: FF D8 FF
        if (header[0] == 0xFF.toByte() && header[1] == 0xD8.toByte() && header[2] == 0xFF.toByte()) {
            return "image/jpeg"
        }
        // GIF87a / GIF89a
        if (header[0] == 'G'.code.toByte() && header[1] == 'I'.code.toByte() && header[2] == 'F'.code.toByte()) {
            return "image/gif"
        }
        // RIFF....WEBP
        if (read >= 12 &&
            header[0] == 'R'.code.toByte() && header[1] == 'I'.code.toByte() &&
            header[2] == 'F'.code.toByte() && header[3] == 'F'.code.toByte() &&
            header[8] == 'W'.code.toByte() && header[9] == 'E'.code.toByte() &&
            header[10] == 'B'.code.toByte() && header[11] == 'P'.code.toByte()
        ) {
            return "image/webp"
        }
        // ISO BMFF (HEIC/HEIF/AVIF): ....ftyp
        if (read >= 12 &&
            header[4] == 'f'.code.toByte() && header[5] == 't'.code.toByte() &&
            header[6] == 'y'.code.toByte() && header[7] == 'p'.code.toByte()
        ) {
            return "image/heic"
        }
        return null
    }
}
