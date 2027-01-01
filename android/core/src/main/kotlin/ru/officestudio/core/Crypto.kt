package ru.officestudio.core

import java.io.DataInputStream
import java.io.DataOutputStream
import java.io.File
import java.io.InputStream
import java.security.SecureRandom
import javax.crypto.AEADBadTagException
import javax.crypto.Cipher
import javax.crypto.SecretKeyFactory
import javax.crypto.spec.GCMParameterSpec
import javax.crypto.spec.PBEKeySpec
import javax.crypto.spec.SecretKeySpec

/**
 * Шифрование файлов паролем: AES-256-GCM, ключ из пароля через PBKDF2 (200 000 повторов).
 * Файл шифруется кусками по 1 МБ, поэтому большие видео не забивают память.
 */
object Crypto {
    private val MAGIC = "OSENC2".toByteArray()
    private const val CHUNK = 1 shl 20
    private const val ITER = 200_000

    class WrongPassword : Exception("Неверный пароль или файл повреждён")

    private fun key(password: String, salt: ByteArray): SecretKeySpec {
        val f = SecretKeyFactory.getInstance("PBKDF2WithHmacSHA256")
        val k = f.generateSecret(PBEKeySpec(password.toCharArray(), salt, ITER, 256)).encoded
        return SecretKeySpec(k, "AES")
    }

    private fun nonce(prefix: ByteArray, i: Int) = prefix + byteArrayOf((i ushr 24).toByte(), (i ushr 16).toByte(), (i ushr 8).toByte(), i.toByte())

    private fun seal(k: SecretKeySpec, prefix: ByteArray, i: Int, data: ByteArray, len: Int, last: Boolean): ByteArray {
        val c = Cipher.getInstance("AES/GCM/NoPadding")
        c.init(Cipher.ENCRYPT_MODE, k, GCMParameterSpec(128, nonce(prefix, i)))
        c.updateAAD(byteArrayOf(if (last) 1 else 0))
        return c.doFinal(data, 0, len)
    }

    private fun open(k: SecretKeySpec, prefix: ByteArray, i: Int, data: ByteArray, last: Boolean): ByteArray {
        val c = Cipher.getInstance("AES/GCM/NoPadding")
        c.init(Cipher.DECRYPT_MODE, k, GCMParameterSpec(128, nonce(prefix, i)))
        c.updateAAD(byteArrayOf(if (last) 1 else 0))
        return try { c.doFinal(data) } catch (e: AEADBadTagException) { throw WrongPassword() }
    }

    fun isEncrypted(file: File): Boolean = runCatching {
        file.inputStream().use { val b = ByteArray(MAGIC.size); it.read(b) == MAGIC.size && b.contentEquals(MAGIC) }
    }.getOrDefault(false)

    fun encrypt(src: File, dst: File, password: String, progress: (Float) -> Unit = {}) {
        val rnd = SecureRandom()
        val salt = ByteArray(16).also { rnd.nextBytes(it) }
        val prefix = ByteArray(8).also { rnd.nextBytes(it) }
        val k = key(password, salt)
        val total = src.length().coerceAtLeast(1)
        DataOutputStream(dst.outputStream().buffered()).use { out ->
            out.write(MAGIC); out.write(salt); out.write(prefix)
            val name = src.name.toByteArray(Charsets.UTF_8)
            val encName = seal(k, prefix, 0, name, name.size, false)
            out.writeInt(encName.size); out.write(encName)
            src.inputStream().buffered().use { inp ->
                val buf = ByteArray(CHUNK)
                var idx = 1
                var done = 0L
                var n = readFully(inp, buf)
                while (true) {
                    // смотрим вперёд, чтобы пометить последний кусок
                    val next = ByteArray(CHUNK)
                    val m = if (n == CHUNK) readFully(inp, next) else 0
                    val last = m <= 0
                    val enc = seal(k, prefix, idx, buf, maxOf(n, 0), last)
                    out.writeInt(enc.size); out.write(enc)
                    done += maxOf(n, 0); progress(done.toFloat() / total)
                    if (last) break
                    System.arraycopy(next, 0, buf, 0, m); n = m; idx++
                }
            }
        }
    }

    private fun readFully(inp: InputStream, buf: ByteArray): Int {
        var off = 0
        while (off < buf.size) {
            val r = inp.read(buf, off, buf.size - off)
            if (r < 0) break
            off += r
        }
        return off
    }

    /** Расшифровать в папку; возвращает файл с исходным именем. */
    fun decrypt(src: File, outDir: File, password: String, progress: (Float) -> Unit = {}): File {
        val total = src.length().coerceAtLeast(1)
        DataInputStream(src.inputStream().buffered()).use { inp ->
            val magic = ByteArray(MAGIC.size); inp.readFully(magic)
            if (!magic.contentEquals(MAGIC)) throw IllegalArgumentException("Это не файл, зашифрованный Office Studio")
            val salt = ByteArray(16); inp.readFully(salt)
            val prefix = ByteArray(8); inp.readFully(prefix)
            val k = key(password, salt)
            val nameLen = inp.readInt()
            val encName = ByteArray(nameLen); inp.readFully(encName)
            val name = String(open(k, prefix, 0, encName, false), Charsets.UTF_8).replace('/', '_').replace('\\', '_')
            outDir.mkdirs()
            val dst = File(outDir, name.ifBlank { "расшифровано" })
            var idx = 1
            var readBytes = 0L
            dst.outputStream().buffered().use { out ->
                var pending: ByteArray? = null
                while (true) {
                    val len = try { inp.readInt() } catch (e: java.io.EOFException) { -1 }
                    if (len < 0) break
                    val enc = ByteArray(len); inp.readFully(enc); readBytes += len + 4
                    // предыдущий кусок точно не последний
                    pending?.let { out.write(open(k, prefix, idx - 1, it, false)) }
                    pending = enc; idx++
                    progress(readBytes.toFloat() / total)
                }
                val lastEnc = pending ?: throw WrongPassword()
                out.write(open(k, prefix, idx - 1, lastEnc, true))
            }
            return dst
        }
    }
}
