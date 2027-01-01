package ru.officestudio.app

import android.content.ContentValues
import android.content.Context
import android.content.Intent
import android.net.Uri
import android.os.Build
import android.os.Environment
import android.provider.MediaStore
import android.provider.OpenableColumns
import android.webkit.MimeTypeMap
import androidx.core.content.FileProvider
import java.io.File
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale
import java.util.UUID

/** Рабочие копии файлов, результаты, сохранение в «Загрузки», открыть и поделиться. */
object Files {
    fun inDir(c: Context) = File(c.filesDir, "in").apply { mkdirs() }
    fun outRoot(c: Context) = File(c.filesDir, "results").apply { mkdirs() }
    fun tmp(c: Context) = File(c.cacheDir, "tmp").apply { mkdirs() }

    fun newOutDir(c: Context, toolId: String): File {
        val stamp = SimpleDateFormat("yyyyMMdd-HHmmss", Locale.US).format(Date())
        return File(outRoot(c), "$stamp-$toolId-${UUID.randomUUID().toString().take(4)}").apply { mkdirs() }
    }

    fun displayName(c: Context, uri: Uri): String {
        if (uri.scheme == "file") return File(uri.path ?: "file").name
        var name: String? = null
        runCatching {
            c.contentResolver.query(uri, arrayOf(OpenableColumns.DISPLAY_NAME), null, null, null)?.use { cur ->
                if (cur.moveToFirst()) name = cur.getString(0)
            }
        }
        var n = name ?: uri.lastPathSegment?.substringAfterLast('/') ?: "файл"
        if (!n.contains('.')) {
            val ext = c.contentResolver.getType(uri)?.let { MimeTypeMap.getSingleton().getExtensionFromMimeType(it) }
            if (ext != null) n = "$n.$ext"
        }
        return safeName(n)
    }

    fun safeName(n: String) = n.replace(Regex("[\\\\/:*?\"<>|\\u0000-\\u001f]"), "_").take(150).ifBlank { "файл" }

    /** Копия файла в рабочую папку (оригинал не меняем). */
    fun import(c: Context, uri: Uri): File {
        val dir = File(inDir(c), UUID.randomUUID().toString().take(8)).apply { mkdirs() }
        val f = File(dir, displayName(c, uri))
        c.contentResolver.openInputStream(uri)!!.use { i -> f.outputStream().use { o -> i.copyTo(o, 1 shl 16) } }
        return f
    }

    fun unique(dir: File, base: String, ext: String): File {
        val b = safeName(base).take(120)
        var f = File(dir, if (ext.isEmpty()) b else "$b.$ext")
        var i = 2
        while (f.exists()) { f = File(dir, if (ext.isEmpty()) "$b ($i)" else "$b ($i).$ext"); i++ }
        return f
    }

    fun mime(f: File): String = mimeOf(f.extension)
    fun mimeOf(ext: String): String = when (ext.lowercase()) {
        "docx" -> "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        "xlsx" -> "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        "pptx" -> "application/vnd.openxmlformats-officedocument.presentationml.presentation"
        "odt" -> "application/vnd.oasis.opendocument.text"
        "ods" -> "application/vnd.oasis.opendocument.spreadsheet"
        "odp" -> "application/vnd.oasis.opendocument.presentation"
        "epub" -> "application/epub+zip"
        "fb2" -> "application/x-fictionbook+xml"
        "md" -> "text/markdown"
        "srt" -> "application/x-subrip"
        "osenc" -> "application/octet-stream"
        "7z" -> "application/x-7z-compressed"
        "csv" -> "text/csv"
        "json" -> "application/json"
        else -> MimeTypeMap.getSingleton().getMimeTypeFromExtension(ext.lowercase()) ?: "application/octet-stream"
    }

    fun uriFor(c: Context, f: File): Uri = FileProvider.getUriForFile(c, c.packageName + ".files", f)

    fun openIntent(c: Context, f: File): Intent = Intent(Intent.ACTION_VIEW).apply {
        setDataAndType(uriFor(c, f), mime(f)); addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION or Intent.FLAG_ACTIVITY_NEW_TASK)
    }

    fun shareIntent(c: Context, files: List<File>, target: String? = null): Intent {
        val uris = ArrayList(files.map { uriFor(c, it) })
        val i = if (uris.size == 1) Intent(Intent.ACTION_SEND).apply { putExtra(Intent.EXTRA_STREAM, uris[0]); type = mime(files[0]) }
        else Intent(Intent.ACTION_SEND_MULTIPLE).apply { putParcelableArrayListExtra(Intent.EXTRA_STREAM, uris); type = "*/*" }
        i.putExtra(Intent.EXTRA_SUBJECT, files.joinToString { it.name })
        i.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
        if (target != null) i.setPackage(target)
        return if (target != null) i else Intent.createChooser(i, "Отправить").addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
    }


    /** Отправить: почта, Telegram, WhatsApp, ВКонтакте, Одноклассники, Viber — или общий выбор. */
    val TARGETS = listOf("mail" to "✉ Почта", "org.telegram.messenger" to "✈ Telegram", "com.whatsapp" to "🟢 WhatsApp",
        "com.vkontakte.android" to "🔵 ВКонтакте", "ru.ok.android" to "🟠 Одноклассники", "com.viber.voip" to "🟣 Viber", "ru.oneme.app" to "💬 MAX")

    fun sendTo(c: Context, files: List<File>, target: String) {
        val base = shareIntent(c, files, if (target == "mail" || target == "any") null else target)
        try {
            if (target == "mail") {
                val uris = ArrayList(files.map { uriFor(c, it) })
                val i = (if (uris.size == 1) Intent(Intent.ACTION_SEND).putExtra(Intent.EXTRA_STREAM, uris[0]) else Intent(Intent.ACTION_SEND_MULTIPLE).putParcelableArrayListExtra(Intent.EXTRA_STREAM, uris))
                    .setType(if (files.size == 1) mime(files[0]) else "*/*")
                    .putExtra(Intent.EXTRA_SUBJECT, files.joinToString { it.name })
                    .putExtra(Intent.EXTRA_TEXT, "Файл подготовлен в Office Studio.")
                    .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
                i.selector = Intent(Intent.ACTION_SENDTO, Uri.parse("mailto:"))
                c.startActivity(Intent.createChooser(i, "Отправить по почте").addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
            } else c.startActivity(base.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
        } catch (e: android.content.ActivityNotFoundException) {
            val name = TARGETS.firstOrNull { it.first == target }?.second?.drop(2) ?: "это приложение"
            android.widget.Toast.makeText(c, "$name не установлено — выберите, куда отправить", android.widget.Toast.LENGTH_SHORT).show()
            c.startActivity(shareIntent(c, files))
        }
    }

    /** Сохранить в «Загрузки/Office Studio». Возвращает понятный путь. */
    fun saveToDownloads(c: Context, f: File): String {
        if (Build.VERSION.SDK_INT >= 29) {
            val v = ContentValues().apply {
                put(MediaStore.Downloads.DISPLAY_NAME, f.name)
                put(MediaStore.Downloads.MIME_TYPE, mime(f))
                put(MediaStore.Downloads.RELATIVE_PATH, Environment.DIRECTORY_DOWNLOADS + "/Office Studio")
                put(MediaStore.Downloads.IS_PENDING, 1)
            }
            val r = c.contentResolver
            val uri = r.insert(MediaStore.Downloads.EXTERNAL_CONTENT_URI, v) ?: error("Не удалось создать файл в «Загрузках»")
            r.openOutputStream(uri)!!.use { o -> f.inputStream().use { it.copyTo(o, 1 shl 16) } }
            v.clear(); v.put(MediaStore.Downloads.IS_PENDING, 0); r.update(uri, v, null, null)
        } else {
            @Suppress("DEPRECATION")
            val dir = File(Environment.getExternalStoragePublicDirectory(Environment.DIRECTORY_DOWNLOADS), "Office Studio").apply { mkdirs() }
            f.copyTo(unique(dir, f.nameWithoutExtension, f.extension))
        }
        return "Загрузки/Office Studio/${f.name}"
    }

    /** Сохранить в выбранное место (через системный выбор файла). */
    fun writeTo(c: Context, f: File, uri: Uri) {
        c.contentResolver.openOutputStream(uri, "w")!!.use { o -> f.inputStream().use { it.copyTo(o, 1 shl 16) } }
    }

    fun size(bytes: Long): String = when {
        bytes >= 1L shl 30 -> "%.1f ГБ".format(bytes / 1073741824.0)
        bytes >= 1L shl 20 -> "%.1f МБ".format(bytes / 1048576.0)
        bytes >= 1024 -> "%.0f КБ".format(bytes / 1024.0)
        else -> "$bytes Б"
    }

    fun icon(ext: String): String = when (ext.lowercase()) {
        "pdf" -> "📕"; "docx", "odt", "rtf", "doc" -> "📝"; "xlsx", "ods", "csv", "tsv" -> "📊"; "pptx", "odp" -> "📽"
        "jpg", "jpeg", "png", "webp", "heic", "bmp", "gif" -> "🖼"; "mp4", "mkv", "webm", "mov", "3gp" -> "🎬"
        "mp3", "wav", "m4a", "ogg", "aac", "flac", "opus", "amr" -> "🎵"; "zip", "rar", "7z", "gz", "tar" -> "📦"
        "epub", "fb2" -> "📚"; "txt", "md" -> "📃"; "osenc" -> "🔐"; "srt" -> "💬"; "json", "xml" -> "🧮"
        else -> "📄"
    }

    fun copyAsset(c: Context, asset: String, dst: File): File {
        if (dst.exists() && dst.length() > 0) return dst
        dst.parentFile?.mkdirs()
        val tmp = File(dst.path + ".part")
        c.assets.open(asset).use { i -> tmp.outputStream().use { i.copyTo(it, 1 shl 16) } }
        tmp.renameTo(dst)
        return dst
    }

    fun copyAssetDir(c: Context, asset: String, dst: File): File {
        val mark = File(dst, ".ok")
        if (mark.exists()) return dst
        fun rec(a: String, d: File) {
            val list = c.assets.list(a) ?: emptyArray()
            if (list.isEmpty()) { copyAsset(c, a, d); return }
            d.mkdirs()
            for (n in list) rec("$a/$n", File(d, n))
        }
        rec(asset, dst)
        mark.writeText("1")
        return dst
    }
}
