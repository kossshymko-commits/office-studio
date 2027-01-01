package ru.officestudio.app.engine

import net.lingala.zip4j.ZipFile
import net.lingala.zip4j.model.ZipParameters
import net.lingala.zip4j.model.enums.AesKeyStrength
import net.lingala.zip4j.model.enums.EncryptionMethod
import org.apache.commons.compress.archivers.sevenz.SevenZFile
import org.apache.commons.compress.archivers.sevenz.SevenZOutputFile
import org.apache.commons.compress.archivers.tar.TarArchiveEntry
import org.apache.commons.compress.archivers.tar.TarArchiveInputStream
import org.apache.commons.compress.archivers.tar.TarArchiveOutputStream
import org.apache.commons.compress.compressors.bzip2.BZip2CompressorInputStream
import org.apache.commons.compress.compressors.gzip.GzipCompressorInputStream
import org.apache.commons.compress.compressors.gzip.GzipCompressorOutputStream
import org.apache.commons.compress.compressors.xz.XZCompressorInputStream
import ru.officestudio.app.ToolError
import java.io.File
import java.io.InputStream

object Archive {
    /** files: (путь внутри архива, файл) */
    fun zip(files: List<Pair<String, File>>, out: File, password: String) {
        val z = if (password.isNotEmpty()) ZipFile(out, password.toCharArray()) else ZipFile(out)
        z.charset = Charsets.UTF_8
        for ((path, f) in files) {
            val p = ZipParameters().apply {
                fileNameInZip = path
                if (password.isNotEmpty()) { isEncryptFiles = true; encryptionMethod = EncryptionMethod.AES; aesKeyStrength = AesKeyStrength.KEY_STRENGTH_256 }
            }
            z.addFile(f, p)
        }
        z.close()
    }

    fun sevenZ(files: List<Pair<String, File>>, out: File) {
        SevenZOutputFile(out).use { o ->
            for ((path, f) in files) {
                val e = o.createArchiveEntry(f, path)
                o.putArchiveEntry(e)
                f.inputStream().use { i -> val buf = ByteArray(1 shl 16); while (true) { val n = i.read(buf); if (n < 0) break; o.write(buf, 0, n) } }
                o.closeArchiveEntry()
            }
        }
    }

    fun tarGz(files: List<Pair<String, File>>, out: File) {
        TarArchiveOutputStream(GzipCompressorOutputStream(out.outputStream().buffered())).use { o ->
            o.setLongFileMode(TarArchiveOutputStream.LONGFILE_POSIX)
            for ((path, f) in files) {
                o.putArchiveEntry(TarArchiveEntry(f, path))
                f.inputStream().use { it.copyTo(o) }
                o.closeArchiveEntry()
            }
        }
    }

    private fun safe(dir: File, name: String): File {
        val f = File(dir, name.replace('\\', '/').trimStart('/'))
        if (!f.canonicalPath.startsWith(dir.canonicalPath)) throw ToolError("В архиве опасный путь: $name")
        return f
    }

    /** Распаковать в папку; вернуть список файлов. */
    fun extract(src: File, dir: File, password: String, progress: (Float) -> Unit): List<File> {
        val name = src.name.lowercase()
        val out = mutableListOf<File>()
        when {
            name.endsWith(".zip") -> {
                val z = ZipFile(src)
                if (z.isEncrypted) { if (password.isEmpty()) throw ToolError("Архив защищён паролем — укажите пароль"); z.setPassword(password.toCharArray()) }
                val hs = z.fileHeaders
                // имена в старых архивах Windows — в cp866
                if (hs.any { h -> !h.isFileNameUTF8Encoded && h.fileName.any { it.code in 0x80..0xFF } }) { z.charset = charset("CP866") }
                val heads = z.fileHeaders
                heads.forEachIndexed { i, h ->
                    progress(i.toFloat() / heads.size)
                    safe(dir, h.fileName)
                    try { z.extractFile(h, dir.path) } catch (e: net.lingala.zip4j.exception.ZipException) {
                        if (e.type == net.lingala.zip4j.exception.ZipException.Type.WRONG_PASSWORD) throw ToolError("Неверный пароль архива") else throw e
                    }
                    if (!h.isDirectory) out += File(dir, h.fileName)
                }
            }
            name.endsWith(".7z") -> {
                val sz = if (password.isNotEmpty()) SevenZFile.builder().setFile(src).setPassword(password.toCharArray()).get() else SevenZFile.builder().setFile(src).get()
                sz.use { z ->
                    var e = z.nextEntry
                    while (e != null) {
                        if (!e.isDirectory) {
                            val f = safe(dir, e.name); f.parentFile?.mkdirs()
                            f.outputStream().use { o -> val buf = ByteArray(1 shl 16); while (true) { val n = z.read(buf); if (n < 0) break; o.write(buf, 0, n) } }
                            out += f
                        }
                        e = z.nextEntry
                    }
                }
            }
            name.endsWith(".rar") -> {
                try {
                    val arc = if (password.isNotEmpty()) com.github.junrar.Archive(src, password) else com.github.junrar.Archive(src)
                    arc.use { a ->
                        if (a.isEncrypted && password.isEmpty()) throw ToolError("Архив защищён паролем — укажите пароль")
                        val hs = a.fileHeaders
                        hs.forEachIndexed { i, h ->
                            progress(i.toFloat() / hs.size)
                            if (h.isDirectory) return@forEachIndexed
                            val f = safe(dir, h.fileName); f.parentFile?.mkdirs()
                            f.outputStream().use { a.extractFile(h, it) }
                            out += f
                        }
                    }
                } catch (e: com.github.junrar.exception.UnsupportedRarV5Exception) {
                    throw ToolError("Это архив RAR5 — его формат закрыт. Попросите прислать ZIP или 7z.")
                } catch (e: com.github.junrar.exception.RarException) {
                    throw ToolError("Не удалось распаковать RAR: ${e.message ?: e.javaClass.simpleName}")
                }
            }
            name.endsWith(".tar") || name.endsWith(".tar.gz") || name.endsWith(".tgz") || name.endsWith(".tar.bz2") || name.endsWith(".tar.xz") -> {
                val raw: InputStream = src.inputStream().buffered()
                val ins = when { name.endsWith("gz") -> GzipCompressorInputStream(raw); name.endsWith("bz2") -> BZip2CompressorInputStream(raw); name.endsWith("xz") -> XZCompressorInputStream(raw); else -> raw }
                TarArchiveInputStream(ins).use { t ->
                    var e = t.nextEntry
                    while (e != null) {
                        if (!e.isDirectory) { val f = safe(dir, e.name); f.parentFile?.mkdirs(); f.outputStream().use { t.copyTo(it) }; out += f }
                        e = t.nextEntry
                    }
                }
            }
            name.endsWith(".gz") || name.endsWith(".bz2") || name.endsWith(".xz") -> {
                val raw = src.inputStream().buffered()
                val ins = when { name.endsWith("gz") -> GzipCompressorInputStream(raw); name.endsWith("bz2") -> BZip2CompressorInputStream(raw); else -> XZCompressorInputStream(raw) }
                val f = File(dir, src.name.substringBeforeLast('.'))
                ins.use { i -> f.outputStream().use { i.copyTo(it) } }
                out += f
            }
            else -> throw ToolError("Неизвестный вид архива")
        }
        progress(1f)
        return out
    }
}
