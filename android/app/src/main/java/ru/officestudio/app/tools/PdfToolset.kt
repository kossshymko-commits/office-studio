package ru.officestudio.app.tools

import android.graphics.Bitmap
import android.graphics.BitmapFactory
import ru.officestudio.app.Prefs
import ru.officestudio.app.engine.Images
import ru.officestudio.app.engine.Ocr
import ru.officestudio.app.engine.PdfTools
import ru.officestudio.app.engine.Render
import ru.officestudio.app.fail
import ru.officestudio.core.Doc
import ru.officestudio.core.Docx
import ru.officestudio.core.Image
import ru.officestudio.core.Align
import ru.officestudio.core.Para
import java.io.File
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

object PdfToolset {
    fun register() {
        Tools.reg("pdf_merge") {
            val fs = need(2)
            progress(0.1f, "Склеиваю")
            val tmp = ArrayList<File>()
            val srcs = fs.mapIndexed { i, f -> if (Conv.isPdf(f)) f else Conv.toPdf(f, File(out, ".part$i.pdf")).also { tmp += it } }
            val res = outFile("Объединённый (${fs.size})", "pdf")
            PdfTools.merge(srcs, res)
            tmp.forEach { it.delete() }
            add(res)
            note("Склеено файлов: ${fs.size}, страниц: ${PdfTools.pageCount(res)}")
        }

        Tools.reg("pdf_split") {
            val mode = s("mode"); val spec = s("pages")
            each { f, _ ->
                val n = PdfTools.pageCount(f)
                val groups: List<List<Int>> = when {
                    mode.startsWith("По диап") -> {
                        if (spec.isBlank()) fail("Укажите диапазоны, например 1-3,4-10")
                        spec.split(',', ';').map { PdfTools.parsePages(it, n) }.filter { it.isNotEmpty() }
                    }
                    mode.startsWith("По N") -> { val k = spec.filter { it.isDigit() }.toIntOrNull()?.coerceAtLeast(1) ?: fail("Укажите число страниц в части"); (0 until n).chunked(k) }
                    else -> (0 until n).map { listOf(it) }
                }
                if (groups.isEmpty()) fail("Нет страниц для разделения")
                groups.forEachIndexed { gi, g ->
                    progress(gi.toFloat() / groups.size)
                    val name = if (g.size == 1) "${f.nameWithoutExtension} — стр. ${g[0] + 1}" else "${f.nameWithoutExtension} — стр. ${g.first() + 1}-${g.last() + 1}"
                    PdfTools.extractPages(f, g, add(outFile(name, "pdf")))
                }
            }
        }

        Tools.reg("pdf_rotate") {
            val a = s("angle").toIntOrNull() ?: 90
            each { f, _ -> PdfTools.rotate(f, add(outFile(f.nameWithoutExtension, "pdf")), a, s("pages")) }
        }

        Tools.reg("pdf_pages") {
            val f = need()[0]
            val n = PdfTools.pageCount(f)
            var order = if (s("order").isBlank()) (0 until n).toList() else PdfTools.parsePages(s("order"), n)
            val del = PdfTools.parsePages(s("delete"), n).toSet().takeIf { s("delete").isNotBlank() } ?: emptySet()
            order = order.filter { it !in del }
            if (order.isEmpty()) fail("Не осталось ни одной страницы")
            PdfTools.extractPages(f, order, add(outFile(f.nameWithoutExtension, "pdf")))
            note("Страниц было $n, стало ${order.size}")
        }

        Tools.reg("pdf_compress") {
            each { f, _ ->
                val o = outFile(f.nameWithoutExtension + " (сжатый)", "pdf")
                PdfTools.compress(f, o, s("level"))
                add(o)
                val pct = if (f.length() > 0) 100 - o.length() * 100 / f.length() else 0
                note("${f.name}: ${ru.officestudio.app.Files.size(f.length())} → ${ru.officestudio.app.Files.size(o.length())}" + if (pct > 0) " (−$pct%)" else " (сжимать почти нечего)")
            }
        }

        Tools.reg("pdf_protect") {
            val pw = s("password"); if (pw.length < 4) fail("Пароль — не меньше 4 знаков")
            each { f, _ -> PdfTools.protect(f, add(outFile(f.nameWithoutExtension + " (с паролем)", "pdf")), pw, b("noprint"), b("nocopy")) }
            note("Запишите пароль: без него файл не открыть.")
        }

        Tools.reg("pdf_unprotect") {
            each { f, _ -> PdfTools.unprotect(f, add(outFile(f.nameWithoutExtension + " (без пароля)", "pdf")), s("password")) }
        }

        Tools.reg("pdf_watermark") {
            val text = s("text").ifBlank { "КОПИЯ" }
            val op = (s("opacity").filter { it.isDigit() }.toFloatOrNull() ?: 20f) / 100f
            each { f, _ -> PdfTools.watermark(app, f, add(outFile(f.nameWithoutExtension, "pdf")), text, op, s("color")) }
        }

        Tools.reg("pdf_numbers") {
            each { f, _ -> PdfTools.numbers(app, f, add(outFile(f.nameWithoutExtension, "pdf")), s("pos"), s("style"), i("start", 1)) }
        }

        Tools.reg("pdf_extract_images") {
            each { f, _ ->
                val r = PdfTools.extractImages(f, out, f.nameWithoutExtension)
                r.forEach { add(it) }
                note("${f.name}: картинок ${r.size}")
            }
        }

        Tools.reg("pdf_extract_text") {
            each { f, _ ->
                val t = Conv.text(app, f) { progress(it) }
                if (s("format") == "DOCX") { val d = Doc(title = f.nameWithoutExtension); ConvertTools.addPage(d, t, false); Docx.write(d, add(outFile(f.nameWithoutExtension, "docx"))) }
                else add(outFile(f.nameWithoutExtension, "txt").apply { writeText(t) })
            }
        }

        Tools.reg("pdf_info") { each { f, _ -> note("📕 ${f.name}\n" + PdfTools.info(f) + "\n") } }

        Tools.reg("ocr") {
            val lang = Ocr.langCode(s("lang"))
            val fmt = s("format")
            val fs = need()
            // много картинок → один документ
            val imgs = fs.filter { Conv.isImage(it) }
            val pdfs = fs.filter { Conv.isPdf(it) }
            if (imgs.isNotEmpty()) {
                val base = if (imgs.size == 1) imgs[0].nameWithoutExtension else "Распознанный текст (${imgs.size})"
                if (fmt.startsWith("PDF")) {
                    val bmps = imgs.mapNotNull { Images.load(it, 3000) }
                    Ocr.searchablePdf(app, bmps, add(outFile(base, "pdf")), lang) { progress(it) }
                    bmps.forEach { it.recycle() }
                } else {
                    val d = Doc(title = base)
                    imgs.forEachIndexed { i, f ->
                        progress(i.toFloat() / imgs.size, f.name)
                        val b = Images.load(f, 3000) ?: return@forEachIndexed
                        ConvertTools.addPage(d, Ocr.text(app, b, lang), i > 0); b.recycle()
                    }
                    saveText(this, d, base, fmt)
                }
            }
            for (f in pdfs) {
                if (fmt.startsWith("PDF")) {
                    val bmps = ArrayList<Bitmap>()
                    PdfTools.render(f, 200) { _, _, b -> bmps += b }
                    Ocr.searchablePdf(app, bmps, add(outFile(f.nameWithoutExtension + " (с текстом)", "pdf")), lang) { progress(it) }
                    bmps.forEach { it.recycle() }
                } else {
                    val d = Doc(title = f.nameWithoutExtension)
                    PdfTools.render(f, 220) { i, n, b -> progress(i.toFloat() / n, "Страница ${i + 1} из $n"); ConvertTools.addPage(d, Ocr.text(app, b, lang), i > 0); b.recycle() }
                    saveText(this, d, f.nameWithoutExtension, fmt)
                }
            }
            if (results.isEmpty()) fail("Добавьте фото, скан или PDF")
        }

        // ── подпись и печать
        Tools.reg("stamp_pages") {
            val what = s("what")
            val img: Bitmap = when (what) {
                "Подпись" -> signature(Prefs.signaturePath) ?: fail("Сначала нарисуйте подпись: «Моя подпись и печать»")
                "Печать" -> signature(Prefs.stampPath) ?: fail("Сначала добавьте фото печати: «Моя подпись и печать»")
                "Дата" -> PdfTools.textStamp(SimpleDateFormat("dd.MM.yyyy", Locale("ru")).format(Date()))
                "Инициалы" -> PdfTools.textStamp(s("text").ifBlank { initials(Prefs.profile["ФИО"] ?: "") }.ifBlank { fail("Впишите инициалы или заполните ФИО в «Мои данные»") })
                else -> PdfTools.textStamp(s("text").ifBlank { fail("Впишите текст") })
            }
            val w = when (what) { "Печать" -> 120f; "Подпись" -> 130f; else -> 110f }
            each { f, _ ->
                val pdf = if (Conv.isPdf(f)) f else Conv.toPdf(f, File(out, ".src.pdf"))
                PdfTools.stamp(pdf, add(outFile(f.nameWithoutExtension + " (подписан)", "pdf")), img, s("pages"), s("pos"), w)
                if (pdf != f) pdf.delete()
            }
        }

        Tools.reg("sign_word") {
            val path = if (s("what") == "Печать") Prefs.stampPath else Prefs.signaturePath
            val bytes = File(path).takeIf { path.isNotBlank() && it.exists() }?.readBytes() ?: fail("Сначала добавьте подпись или печать: «Моя подпись и печать»")
            val (w, h) = ru.officestudio.core.imageSize(bytes)
            each { f, _ ->
                val d = Docx.read(f)
                val fio = Prefs.profile["ФИО"].orEmpty()
                d.blocks += Para.of("")
                if (fio.isNotBlank()) d.blocks += Para.of(fio, align = Align.RIGHT)
                d.blocks += Image(bytes, "png", w, h, if (s("what") == "Печать") 4f else 4.5f)
                Docx.write(d, add(outFile(f.nameWithoutExtension + " (подписан)", "docx")))
            }
        }

        Tools.reg("pdf_redact") {
            val what = s("what")
            val rx: Regex = when {
                what.startsWith("Телеф") -> Regex("(?:\\+?\\d[\\d\\s()-]{8,}\\d)|[\\w.+-]+@[\\w-]+\\.[\\w.]+")
                what.startsWith("Номер") -> Regex("\\b(?:\\d[ -]?){13,19}\\b|\\b[A-Z]{2}\\d{2}[A-Z0-9]{10,30}\\b|\\b\\d{20}\\b")
                else -> {
                    val words = s("words").split(',').map { it.trim() }.filter { it.isNotEmpty() }
                    if (words.isEmpty()) fail("Впишите слова через запятую")
                    Regex(words.joinToString("|") { Regex.escape(it) }, RegexOption.IGNORE_CASE)
                }
            }
            each { f, _ ->
                val hits = PdfTools.findText(f) { t -> rx.findAll(t).map { it.range }.toList() }
                if (hits.isEmpty()) { note("${f.name}: ничего не найдено"); return@each }
                PdfTools.redact(f, add(outFile(f.nameWithoutExtension + " (скрыто)", "pdf")), hits)
                note("${f.name}: закрашено мест — ${hits.size} на ${hits.map { it.page }.distinct().size} стр.")
            }
        }

        // ── печать
        Tools.reg("print_file") {
            each { f, _ -> add(if (Conv.isPdf(f)) f.copyTo(outFile(f.nameWithoutExtension, "pdf")) else Conv.toPdf(f, outFile(f.nameWithoutExtension, "pdf"))) }
        }
        Tools.reg("print_nup") {
            val n = s("n").toIntOrNull() ?: 2
            each { f, _ ->
                val pdf = Conv.toPdf(f, File(out, ".src.pdf"))
                PdfTools.nUp(pdf, add(outFile("${f.nameWithoutExtension} — $n на листе", "pdf")), n)
                if (pdf != f) pdf.delete()
            }
        }
        Tools.reg("print_booklet") {
            each { f, _ ->
                val pdf = Conv.toPdf(f, File(out, ".src.pdf"))
                PdfTools.booklet(pdf, add(outFile("${f.nameWithoutExtension} — буклет", "pdf")))
                if (pdf != f) pdf.delete()
            }
            note("Печатайте с двух сторон, переворот по короткому краю, потом сложите пачку пополам.")
        }
    }

    private fun saveText(ctx: ru.officestudio.app.RunCtx, d: Doc, base: String, fmt: String) {
        val f = ctx.outFile(base, if (fmt == "TXT") "txt" else "docx")
        if (fmt == "TXT") f.writeText(d.plainText()) else Docx.write(d, f)
        ctx.add(f)
        val words = d.plainText().split(Regex("\\s+")).count { it.isNotBlank() }
        ctx.note("Распознано слов: $words")
    }

    fun signature(path: String): Bitmap? = path.takeIf { it.isNotBlank() }?.let { p -> File(p).takeIf { it.exists() }?.let { BitmapFactory.decodeFile(it.path) } }

    fun initials(fio: String): String {
        val w = fio.trim().split(Regex("\\s+")).filter { it.isNotEmpty() }
        return when (w.size) { 0 -> ""; 1 -> w[0]; 2 -> "${w[1].first()}. ${w[0]}"; else -> "${w[1].first()}. ${w[2].first()}. ${w[0]}" }
    }

}
