package ru.officestudio.app.tools

import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import android.graphics.RectF
import android.graphics.pdf.PdfDocument
import android.text.Layout
import android.text.StaticLayout
import android.text.TextPaint
import com.google.zxing.BarcodeFormat
import ru.officestudio.app.Files
import ru.officestudio.app.History
import ru.officestudio.app.engine.Archive
import ru.officestudio.app.engine.Images
import ru.officestudio.app.engine.Net
import ru.officestudio.app.engine.PdfTools
import ru.officestudio.app.engine.Qr
import ru.officestudio.app.fail
import ru.officestudio.core.Crypto
import ru.officestudio.core.Docx
import ru.officestudio.core.Extract
import ru.officestudio.core.Pptx
import ru.officestudio.core.Xlsx
import java.io.File
import java.security.MessageDigest
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

object MoreTools {
    fun register() {
        // ── архивы
        Tools.reg("archive_make") {
            val fs = need()
            val name = s("name").ifBlank { "Архив" }
            val items = fs.map { it.name to it }.let { list ->
                // одинаковые имена — с номером
                val seen = HashMap<String, Int>()
                list.map { (n, f) -> val k = seen.merge(n, 1, Int::plus)!!; (if (k == 1) n else "${File(n).nameWithoutExtension} ($k).${File(n).extension}") to f }
            }
            progress(0.1f, "Упаковываю")
            when (s("format")) {
                "7Z" -> Archive.sevenZ(items, add(outFile(name, "7z")))
                "TAR.GZ" -> Archive.tarGz(items, add(outFile(name, "tar.gz")))
                else -> Archive.zip(items, add(outFile(name, "zip")), s("password"))
            }
            val total = fs.sumOf { it.length() }
            note("Файлов: ${fs.size}, было ${Files.size(total)}, архив ${Files.size(results.first().length())}")
        }

        Tools.reg("archive_extract") {
            each { f, _ ->
                val dir = File(out, f.nameWithoutExtension.removeSuffix(".tar")).apply { mkdirs() }
                val list = Archive.extract(f, dir, s("password")) { progress(it) }
                list.take(500).forEach { add(it) }
                note("${f.name}: файлов ${list.size}" + if (list.size > 500) " (показаны первые 500)" else "")
            }
        }

        Tools.reg("files_rename") {
            val fs = need()
            val pat = s("pattern").ifBlank { "{имя}" }
            val date = SimpleDateFormat("yyyy-MM-dd", Locale.US).format(Date())
            val width = (fs.size + i("start", 1)).toString().length
            fs.forEachIndexed { idx, f ->
                var base = pat.replace("{имя}", f.nameWithoutExtension).replace("{n}", (i("start", 1) + idx).toString().padStart(width, '0'))
                    .replace("{дата}", date).replace("{расш}", f.extension)
                if (s("find").isNotEmpty()) base = base.replace(s("find"), s("replace"))
                base = when (s("case")) { "строчные" -> base.lowercase(); "ПРОПИСНЫЕ" -> base.uppercase(); else -> base }
                add(f.copyTo(outFile(base, f.extension)))
            }
            note("Переименовано копий: ${fs.size}. Сохраните их кнопкой «Сохранить всё».")
        }

        Tools.reg("files_dupes") {
            val fs = need(2)
            val groups = fs.groupBy { f -> MessageDigest.getInstance("SHA-256").let { md -> f.inputStream().use { i -> val b = ByteArray(1 shl 16); while (true) { val n = i.read(b); if (n < 0) break; md.update(b, 0, n) } }; md.digest().joinToString("") { "%02x".format(it) } } }
                .values.filter { it.size > 1 }
            if (groups.isEmpty()) { note("Одинаковых файлов нет (проверено ${fs.size})."); return@reg }
            var extra = 0L
            groups.forEachIndexed { gi, g -> note("Группа ${gi + 1}: " + g.joinToString(" = ") { it.name }); extra += g.drop(1).sumOf { it.length() } }
            note("Лишние копии занимают ${Files.size(extra)}. Удалите их в своей галерее или проводнике — Office Studio работает с копиями и не трогает оригиналы.")
        }

        Tools.reg("files_sort") {
            val fs = need()
            val by = s("by")
            val fmt = SimpleDateFormat("yyyy-MM", Locale.US)
            val items = fs.map { f ->
                val folder = when {
                    by.startsWith("По месяц") -> fmt.format(Date(f.lastModified()))
                    by.startsWith("По расш") -> f.extension.lowercase().ifBlank { "без расширения" }
                    else -> when (f.extension.lowercase()) {
                        in ru.officestudio.core.Catalog.DOCS -> "Документы"; in ru.officestudio.core.Catalog.SHEETS -> "Таблицы"; in ru.officestudio.core.Catalog.SLIDES -> "Презентации"
                        "pdf" -> "PDF"; in ru.officestudio.core.Catalog.IMG -> "Картинки"; in ru.officestudio.core.Catalog.VIDEO -> "Видео"; in ru.officestudio.core.Catalog.AUDIO -> "Звук"
                        in ru.officestudio.core.Catalog.ARCH -> "Архивы"; else -> "Другое"
                    }
                }
                "$folder/${f.name}" to f
            }
            Archive.zip(items, add(outFile("Разложено по папкам", "zip")), "")
            items.groupBy { it.first.substringBefore('/') }.forEach { (k, v) -> note("$k — ${v.size}") }
        }

        // ── безопасность
        Tools.reg("file_encrypt") {
            val pw = s("password"); if (pw.length < 6) fail("Пароль — не меньше 6 знаков")
            if (pw != s("password2")) fail("Пароли не совпадают")
            each { f, _ -> Crypto.encrypt(f, add(outFile(f.name, "osenc")), pw) { progress(it) } }
            note("Файлы зашифрованы (AES-256). Без пароля их не открыть — запишите его.")
        }
        Tools.reg("file_decrypt") {
            each { f, _ ->
                if (!Crypto.isEncrypted(f)) fail("${f.name} — не зашифрован Office Studio")
                try { add(Crypto.decrypt(f, out, s("password")) { progress(it) }) } catch (e: Crypto.WrongPassword) { fail("Неверный пароль") }
            }
        }
        Tools.reg("meta_clean") {
            each { f, _ ->
                val o = outFile(f.nameWithoutExtension, f.extension)
                when {
                    Conv.isImage(f) -> { val b = Images.load(f, 10000) ?: fail("Не открылась картинка"); Images.save(b, o, 95); b.recycle(); note("${f.name}: убраны GPS, камера, дата съёмки") }
                    Conv.isPdf(f) -> { PdfTools.cleanMeta(f, o); note("${f.name}: убраны автор, программа, даты") }
                    Conv.ext(f) == "docx" -> { val d = Docx.read(f); d.author = ""; Docx.write(d, o); note("${f.name}: убраны автор и правки") }
                    Conv.ext(f) == "xlsx" -> { Xlsx.write(Xlsx.read(f), o); note("${f.name}: убраны автор и скрытые данные") }
                    Conv.ext(f) == "pptx" -> { Pptx.write(Pptx.read(f), o); note("${f.name}: убраны автор и заметки") }
                    else -> { Conv.writeDoc(Extract.doc(f), o); note("${f.name}: пересохранён без скрытых данных") }
                }
                add(o)
            }
        }
        Tools.reg("file_shred") {
            var n = 0; var bytes = 0L
            val dirs = listOf(Files.inDir(app), Files.outRoot(app), Files.tmp(app), File(app.cacheDir, "tts"))
            for (d in dirs) d.walkBottomUp().forEach { f ->
                if (f.isFile) {
                    runCatching {
                        val len = f.length(); bytes += len
                        java.io.RandomAccessFile(f, "rw").use { r -> val z = ByteArray(1 shl 16); java.security.SecureRandom().nextBytes(z); var left = len; r.seek(0); while (left > 0) { val k = minOf(left, z.size.toLong()).toInt(); r.write(z, 0, k); left -= k } }
                    }
                    f.delete(); n++
                } else if (f != d) f.delete()
            }
            kotlinx.coroutines.withContext(kotlinx.coroutines.Dispatchers.Main) { History.clearAll(app) }
            note("Стёрто файлов: $n (${Files.size(bytes)}). История очищена. Ваши оригиналы в галерее и «Загрузках» не тронуты.")
        }

        // ── облако и отправка
        Tools.reg("cloud_save") {
            val folder = s("folder").ifBlank { "Office Studio" }
            each { f, _ -> Net.yandexUpload(f, folder) { progress(it, f.name) }; note("☁ ${f.name} → Яндекс Диск/$folder") }
        }
        Tools.reg("share") { need().forEach { add(it) } }

        // ── этикетки
        Tools.reg("labels") {
            val f = need()[0]
            val rows = Extract.workbook(f).sheets.first().rows().filter { r -> r.any { it.isNotBlank() } }
            if (rows.size < 2) fail("В таблице нет строк")
            val head = rows[0]; val body = rows.drop(1)
            val (cols, rowsN) = s("grid").split('×').map { it.trim().toInt() }.let { it[0] to it[1] }
            val codeCol = OfficeTools.col(rows, s("codecol"))
            val code = s("code")
            val pd = PdfDocument()
            val pw = 595; val ph = 842; val m = 20f
            val cw = (pw - 2 * m) / cols; val ch = (ph - 2 * m) / rowsN
            val tp = TextPaint(Paint.ANTI_ALIAS_FLAG).apply { textSize = (ch / 9).coerceIn(6f, 11f); color = Color.BLACK }
            val border = Paint().apply { style = Paint.Style.STROKE; color = 0xFFCBD5E1.toInt(); strokeWidth = 0.5f }
            body.chunked(cols * rowsN).forEachIndexed { pi, chunk ->
                progress(pi.toFloat() * cols * rowsN / body.size)
                val page = pd.startPage(PdfDocument.PageInfo.Builder(pw, ph, pi + 1).create())
                val c: Canvas = page.canvas
                chunk.forEachIndexed { k, r ->
                    val x = m + (k % cols) * cw; val y = m + (k / cols) * ch
                    c.drawRect(RectF(x, y, x + cw, y + ch), border)
                    var textW = cw - 8
                    val value = r.getOrElse(codeCol) { "" }
                    if (code != "Без кода" && value.isNotBlank()) {
                        runCatching {
                            if (code == "QR") {
                                val s = (minOf(ch, cw / 2) - 8).toInt()
                                val q = Qr.encode(value, BarcodeFormat.QR_CODE, s * 3)
                                c.drawBitmap(q, null, RectF(x + cw - s - 4, y + 4, x + cw - 4, y + 4 + s), null); q.recycle(); textW = cw - s - 12
                            } else {
                                val bh = ch * 0.35f
                                val q = Qr.encode(value, BarcodeFormat.CODE_128, ((cw - 8) * 3).toInt(), (bh * 3).toInt())
                                c.drawBitmap(q, null, RectF(x + 4, y + ch - bh - 4, x + cw - 4, y + ch - 4), null); q.recycle()
                            }
                        }
                    }
                    val text = head.indices.filter { r.getOrElse(it) { "" }.isNotBlank() }.joinToString("\n") { i -> if (i == 0) r[i] else r[i] }
                    val l = StaticLayout.Builder.obtain(text, 0, text.length, tp, textW.toInt().coerceAtLeast(20)).setAlignment(Layout.Alignment.ALIGN_NORMAL).build()
                    c.save(); c.translate(x + 4, y + 4); c.clipRect(0f, 0f, textW, if (code.startsWith("Штрих")) ch * 0.6f else ch - 8); l.draw(c); c.restore()
                }
                pd.finishPage(page)
            }
            add(outFile("Этикетки — ${f.nameWithoutExtension}", "pdf")).outputStream().use { pd.writeTo(it) }
            pd.close()
            note("Этикеток: ${body.size}")
        }
    }
}
