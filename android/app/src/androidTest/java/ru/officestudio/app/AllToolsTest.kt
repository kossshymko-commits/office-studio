package ru.officestudio.app

import android.content.Context
import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import android.util.Log
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.runBlocking
import kotlinx.coroutines.withTimeout
import org.junit.Assert.assertTrue
import org.junit.FixMethodOrder
import org.junit.Test
import org.junit.runner.RunWith
import org.junit.runners.MethodSorters
import ru.officestudio.app.ai.Ai
import ru.officestudio.app.ai.LlamaNative
import ru.officestudio.app.ai.LocalAi
import ru.officestudio.app.tools.SlideVideo
import ru.officestudio.app.tools.Tools
import ru.officestudio.core.*
import java.io.File

/**
 * Прогоняет каждую функцию на настоящих файлах и пишет отчёт в files/report/tools.tsv.
 * Запуск: ./gradlew :app:connectedDebugAndroidTest -PwithX86
 */
@RunWith(AndroidJUnit4::class)
@FixMethodOrder(MethodSorters.NAME_ASCENDING)
class AllToolsTest {
    private val c: Context get() = InstrumentationRegistry.getInstrumentation().targetContext
    private val report by lazy { File(c.getExternalFilesDir(null), "report").apply { mkdirs() } }
    private val dir by lazy { File(c.cacheDir, "samples").apply { deleteRecursively(); mkdirs() } }

    private fun log(file: String, line: String) { Log.i("OSTEST", line); File(report, file).appendText(line + "\n") }

    // ───────── образцы
    private fun sampleDoc(): Doc {
        val d = Doc(title = "Проверка")
        d.blocks += Para.of("Отчёт о проверке", PStyle.H1)
        d.blocks += Para.of("Привет! Это тестовый документ Office Studio. Телефон +7 912 345-67-89, почта test@example.com.")
        d.blocks += Para.of("Раздел первый", PStyle.H2)
        repeat(8) { d.blocks += Para.of("Абзац номер ${it + 1}: мы проверяем, как работают все функции программы на телефоне, и этот текст нужен для проверки.") }
        d.blocks += Table(mutableListOf(mutableListOf("Имя", "Сумма"), mutableListOf("Анна", "100"), mutableListOf("Борис", "250")))
        d.blocks += PageBreak
        d.blocks += Para.of("Раздел второй", PStyle.H2)
        d.blocks += Para.of("Вторая страница. Привет ещё раз.")
        return d
    }
    private val rows = listOf(listOf("Имя", "Город", "Сумма"), listOf("Анна", "Минск", "100"), listOf("Борис", "Витебск", "250"),
        listOf("Вера", "Минск", "75"), listOf("Анна", "Минск", "100"), listOf("Глеб", "Гомель", "310"))

    private fun png(name: String, w: Int = 800, h: Int = 600, text: String = "Office Studio"): File {
        val b = Bitmap.createBitmap(w, h, Bitmap.Config.ARGB_8888)
        val cv = Canvas(b); cv.drawColor(Color.WHITE)
        val p = Paint(Paint.ANTI_ALIAS_FLAG).apply { color = Color.rgb(30, 90, 200) }
        cv.drawCircle(w / 2f, h / 2f, h / 3f, p)
        p.color = Color.BLACK; p.textSize = 44f
        cv.drawText(text, 40f, 80f, p)
        cv.drawText("Привет мир 2027", 40f, h - 60f, p)
        val f = File(dir, name)
        f.outputStream().use { b.compress(if (name.endsWith("jpg")) Bitmap.CompressFormat.JPEG else Bitmap.CompressFormat.PNG, 92, it) }
        return f
    }

    private lateinit var S: MutableMap<String, File>

    private fun samples(): MutableMap<String, File> {
        val m = linkedMapOf<String, File>()
        val d = sampleDoc()
        m["docx"] = File(dir, "Документ.docx").also { Docx.write(d, it) }
        m["docx2"] = File(dir, "Документ 2.docx").also { val d2 = sampleDoc(); d2.blocks += Para.of("Новый абзац во второй версии."); Docx.write(d2, it) }
        m["odt"] = File(dir, "Документ.odt").also { Odf.writeOdt(d, it) }
        m["rtf"] = File(dir, "Документ.rtf").also { Rtf.write(d, it) }
        m["txt"] = File(dir, "Заметка.txt").also { it.writeText("Привет! Это заметка для проверки. Сегодня хороший день.\nВторая строка текста с ашибкой.\n") }
        m["md"] = File(dir, "Readme.md").also { it.writeText("# Заголовок\n\nПривет, **мир**.\n\n- пункт 1\n- пункт 2\n") }
        m["html"] = File(dir, "Страница.html").also { it.writeText(HtmlDoc.write(d)) }
        m["xlsx"] = File(dir, "Таблица.xlsx").also { Xlsx.write(Workbook.ofRows(rows), it) }
        m["xlsx2"] = File(dir, "Таблица 2.xlsx").also { Xlsx.write(Workbook.ofRows(rows.dropLast(1) + listOf(listOf("Дина", "Брест", "90"))), it) }
        m["csv"] = File(dir, "Данные.csv").also { it.writeText(Data.toCsv(rows)) }
        m["csv2"] = File(dir, "Данные 2.csv").also { it.writeText(Data.toCsv(rows.take(3))) }
        m["json"] = File(dir, "Данные.json").also { it.writeText(Data.rowsToJson(rows)) }
        m["ods"] = File(dir, "Таблица.ods").also { Odf.writeOds(Workbook.ofRows(rows), it) }
        val deck = Deck(mutableListOf(Slide("Office Studio", mutableListOf("Документы", "PDF", "Сканер")), Slide("Итоги", mutableListOf("Всё работает", "Быстро"))), 0, "Проверка")
        m["pptx"] = File(dir, "Слайды.pptx").also { Pptx.write(deck, it) }
        m["pdf"] = File(dir, "Файл.pdf").also { ru.officestudio.app.engine.Render.docToPdf(d, it) }
        m["pdf2"] = File(dir, "Файл 2.pdf").also { ru.officestudio.app.engine.Render.docToPdf(sampleDoc().also { x -> x.blocks += Para.of("Ещё страница") }, it) }
        m["png"] = png("Картинка.png")
        m["jpg"] = png("Фото.jpg", 1200, 900, "Фото")
        m["png2"] = png("Картинка 2.png", 600, 800, "Вторая")
        val book = Book.fromDoc(d, "Книга", "Автор")
        m["epub"] = File(dir, "Книга.epub").also { Ebook.writeEpub(book, it) }
        m["fb2"] = File(dir, "Книга.fb2").also { Ebook.writeFb2(book, it) }
        m["tpl"] = File(dir, "Шаблон.docx").also { Docx.write(Doc(mutableListOf(Para.of("Уважаемый {{Имя}}! Ваша сумма: {{Сумма}} руб."))), it) }
        m["dup"] = File(dir, "Копия.txt").also { m["txt"]!!.copyTo(it, true) }
        // подпись и печать
        m["sig"] = png("Подпись.png", 400, 160, "Подпись")
        Prefs.signaturePath = m["sig"]!!.path; Prefs.stampPath = m["sig"]!!.path
        Prefs.profile = mapOf("ФИО" to "Иванов Иван Иванович", "Город" to "Минск")
        return m
    }

    private data class R(val id: String, val status: String, val ms: Long, val info: String)

    private suspend fun run(id: String, files: List<File>, params: Map<String, String> = emptyMap(), timeoutMs: Long = 180_000): R {
        val tool = Catalog.toolMap[id] ?: return R(id, "NO_TOOL", 0, "")
        val runner = Tools.runner(id) ?: return R(id, "NO_RUNNER", 0, "")
        val out = Files.newOutDir(c, id)
        val ctx = RunCtx(c, tool, files, params, out) { _, _ -> }
        val t0 = System.currentTimeMillis()
        return try {
            withTimeout(timeoutMs) { runner(ctx) }
            val res = ctx.results.filter { it.exists() }
            val empty = res.filter { it.isFile && it.length() == 0L }
            val info = res.joinToString(" ") { "${it.name}(${it.length()})" } + (if (ctx.notes.isNotEmpty()) " | " + ctx.notes.toString().trim().replace('\n', ' ').take(300) else "")
            when {
                res.isEmpty() && ctx.notes.isEmpty() -> R(id, "EMPTY", System.currentTimeMillis() - t0, info)
                empty.isNotEmpty() -> R(id, "ZERO_FILE", System.currentTimeMillis() - t0, info)
                else -> R(id, "OK", System.currentTimeMillis() - t0, info).also { last[id] = res }
            }
        } catch (e: ToolError) { R(id, "TOOL_ERROR", System.currentTimeMillis() - t0, e.message ?: "")
        } catch (e: CancellationException) { R(id, "TIMEOUT", System.currentTimeMillis() - t0, "")
        } catch (e: Throwable) { R(id, "CRASH", System.currentTimeMillis() - t0, e.javaClass.simpleName + ": " + e.message + " @ " + e.stackTrace.take(4).joinToString(" < ")) }
    }
    private val last = HashMap<String, List<File>>()
    private fun out(id: String, ext: String): File = last[id]?.firstOrNull { it.extension.equals(ext, true) } ?: error("нет результата $id .$ext")

    // Эти ошибки ожидаемы без сети/аккаунтов
    private val soft = setOf("cloud_save", "web_tables")

    @Test fun a_tools() = runBlocking {
        File(report, "tools.tsv").delete()
        S = samples()
        val missing = Tools.missing()
        log("tools.tsv", "missing\t${missing.joinToString(",")}")
        val plan: List<Triple<String, List<String>, Map<String, String>>> = listOf(
            Triple("office_to_pdf", listOf("docx", "xlsx", "pptx", "odt", "rtf", "md", "html", "epub", "fb2", "csv", "ods", "txt"), mapOf()),
            Triple("pdf_to_word", listOf("pdf"), mapOf("ocr" to "false")),
            Triple("pdf_to_excel", listOf("pdf"), mapOf()),
            Triple("images_to_pdf", listOf("png", "jpg"), mapOf()),
            Triple("pdf_to_images", listOf("pdf"), mapOf()),
            Triple("office_any", listOf("docx"), mapOf("format" to "ODT")),
            Triple("office_any", listOf("odt"), mapOf("format" to "RTF")),
            Triple("office_any", listOf("xlsx"), mapOf("format" to "ODS")),
            Triple("office_any", listOf("pptx"), mapOf("format" to "PDF")),
            Triple("office_any", listOf("pdf"), mapOf("format" to "DOCX")),
            Triple("office_any", listOf("docx"), mapOf("format" to "EPUB")),
            Triple("office_any", listOf("csv"), mapOf("format" to "XLSX")),
            Triple("to_txt", listOf("docx", "pdf", "pptx", "xlsx", "epub"), mapOf()),
            Triple("txt_to_word", listOf("txt", "md"), mapOf()),
            Triple("excel_csv", listOf("xlsx", "csv"), mapOf()),
            Triple("pdf_merge", listOf("pdf", "pdf2", "png"), mapOf()),
            Triple("pdf_split", listOf("pdf"), mapOf()),
            Triple("pdf_rotate", listOf("pdf"), mapOf("angle" to "90")),
            Triple("pdf_pages", listOf("pdf"), mapOf("order" to "2,1")),
            Triple("pdf_compress", listOf("pdf"), mapOf()),
            Triple("pdf_protect", listOf("pdf"), mapOf("password" to "1234")),
            Triple("pdf_watermark", listOf("pdf"), mapOf()),
            Triple("pdf_numbers", listOf("pdf"), mapOf("style" to "Стр. 1 из 10")),
            Triple("pdf_extract_images", listOf("pdf"), mapOf()),
            Triple("pdf_extract_text", listOf("pdf"), mapOf("format" to "DOCX")),
            Triple("pdf_info", listOf("pdf"), mapOf()),
            Triple("ocr", listOf("png"), mapOf("format" to "TXT")),
            Triple("ocr", listOf("jpg"), mapOf()),
            Triple("find_replace", listOf("docx", "txt", "xlsx"), mapOf("find" to "Привет", "replace" to "Здравствуйте")),
            Triple("doc_toc", listOf("docx"), mapOf()),
            Triple("doc_format", listOf("docx"), mapOf()),
            Triple("sheet_sort", listOf("xlsx"), mapOf("column" to "C", "desc" to "true")),
            Triple("sheet_chart", listOf("xlsx"), mapOf()),
            Triple("sheet_pivot", listOf("xlsx"), mapOf("by" to "B", "value" to "C")),
            Triple("slides_from_doc", listOf("docx"), mapOf("ai" to "false")),
            Triple("slides_from_table", listOf("xlsx"), mapOf()),
            Triple("slides_export", listOf("pptx"), mapOf("format" to "PNG")),
            Triple("slides_export", listOf("pptx"), mapOf("format" to "PDF")),
            Triple("slides_export", listOf("pptx"), mapOf("format" to "MP4", "sec" to "2")),
            Triple("tts", listOf("txt"), mapOf()),
            Triple("mail_merge", listOf("tpl", "csv"), mapOf()),
            Triple("img_convert", listOf("png"), mapOf("format" to "WEBP")),
            Triple("img_compress", listOf("jpg"), mapOf()),
            Triple("img_resize", listOf("jpg"), mapOf("width" to "400")),
            Triple("img_crop", listOf("jpg"), mapOf("ratio" to "1:1")),
            Triple("img_rotate", listOf("png"), mapOf()),
            Triple("img_bg_remove", listOf("png"), mapOf()),
            Triple("img_collage", listOf("png", "jpg", "png2"), mapOf()),
            Triple("qr_make", listOf(), mapOf("text" to "https://example.com")),
            Triple("qr_make", listOf(), mapOf("kind" to "Штрихкод EAN-13", "text" to "460000000000")),
            Triple("labels", listOf("csv"), mapOf()),
            Triple("stamp_pages", listOf("pdf"), mapOf()),
            Triple("stamp_pages", listOf("pdf"), mapOf("what" to "Дата", "pages" to "Все")),
            Triple("sign_word", listOf("docx"), mapOf()),
            Triple("pdf_redact", listOf("pdf"), mapOf()),
            Triple("pdf_redact", listOf("pdf"), mapOf("what" to "Свои слова", "words" to "Привет")),
            Triple("archive_make", listOf("docx", "png", "txt"), mapOf()),
            Triple("archive_make", listOf("docx", "png"), mapOf("format" to "7Z")),
            Triple("archive_make", listOf("docx", "png"), mapOf("format" to "TAR.GZ")),
            Triple("files_rename", listOf("png", "jpg"), mapOf("pattern" to "Фото {n}")),
            Triple("files_dupes", listOf("txt", "dup", "md"), mapOf()),
            Triple("files_sort", listOf("png", "jpg", "docx", "txt"), mapOf()),
            Triple("compare_docs", listOf("docx", "docx2"), mapOf()),
            Triple("compare_sheets", listOf("xlsx", "xlsx2"), mapOf()),
            Triple("text_stats", listOf("docx"), mapOf()),
            Triple("text_similarity", listOf("docx", "docx2"), mapOf()),
            Triple("data_clean", listOf("csv"), mapOf()),
            Triple("data_merge", listOf("csv", "csv2"), mapOf()),
            Triple("data_split", listOf("xlsx"), mapOf("value" to "B")),
            Triple("data_convert", listOf("xlsx"), mapOf("format" to "JSON")),
            Triple("data_convert", listOf("json"), mapOf("format" to "XLSX")),
            Triple("data_convert", listOf("csv"), mapOf("format" to "XML")),
            Triple("ebook_convert", listOf("docx"), mapOf("format" to "FB2")),
            Triple("ebook_convert", listOf("epub"), mapOf("format" to "PDF")),
            Triple("ebook_convert", listOf("fb2"), mapOf("format" to "EPUB")),
            Triple("print_nup", listOf("pdf"), mapOf("n" to "4")),
            Triple("print_booklet", listOf("docx"), mapOf()),
            Triple("file_encrypt", listOf("docx"), mapOf("password" to "секрет1", "password2" to "секрет1")),
            Triple("meta_clean", listOf("jpg", "docx", "pdf"), mapOf()),
            Triple("file_search", listOf("docx", "txt", "pdf", "xlsx"), mapOf("query" to "привет")),
            Triple("spell_check", listOf("txt"), mapOf("online" to "false")),
            Triple("spell_check", listOf("docx"), mapOf("online" to "false", "fix" to "true")),
            Triple("style_check", listOf("docx"), mapOf()),
            Triple("gost_check", listOf("docx"), mapOf()),
            Triple("translit", listOf("txt"), mapOf()),
            Triple("cloud_save", listOf("txt"), mapOf()),
            Triple("web_tables", listOf(), mapOf("url" to "https://ru.wikipedia.org/wiki/Минск")),
        )
        val results = mutableListOf<R>()
        suspend fun go(id: String, files: List<File>, p: Map<String, String> = emptyMap()) {
            val r = run(id, files, p)
            results += r
            log("tools.tsv", "${r.id}\t${r.status}\t${r.ms}ms\t${files.joinToString(",") { it.name }}\t$p\t${r.info}")
        }
        for ((id, keys, p) in plan) go(id, keys.map { S[it]!! }, p)
        // цепочки: результат одной функции — вход другой
        runCatching { go("pdf_unprotect", listOf(out("pdf_protect", "pdf")), mapOf("password" to "1234")) }
        runCatching { go("qr_read", listOf(last["qr_make"]!!.first())) }
        runCatching { go("archive_extract", listOf(out("archive_make", "gz"))) }
        runCatching { go("file_decrypt", listOf(last["file_encrypt"]!!.first()), mapOf("password" to "секрет1")) }
        runCatching { go("ocr", listOf(S["pdf"]!!), mapOf("format" to "PDF с поиском")) }
        // видео и звук
        val mp4 = File(dir, "Ролик.mp4")
        runCatching { SlideVideo.make(c, Pptx.read(S["pptx"]!!), mp4, 3) { } }.onFailure { log("tools.tsv", "slidevideo\tCRASH\t\t\t\t$it") }
        if (mp4.exists()) {
            go("media_convert", listOf(mp4), mapOf("format" to "MP4"))
            val noAudio = run("media_audio", listOf(mp4))
            log("tools.tsv", "media_audio_no_sound\t${noAudio.status}\t${noAudio.info}")
            go("media_compress", listOf(mp4), mapOf("res" to "480p"))
            go("media_trim", listOf(mp4), mapOf("from" to "00:01", "to" to "00:04"))
            go("media_gif", listOf(mp4), mapOf("sec" to "3", "width" to "320"))
        }
        val wav = last["tts"]?.firstOrNull { it.extension in setOf("wav", "m4a", "mp3") }
        if (wav != null) {
            go("audio_transcribe", listOf(wav), mapOf("format" to "TXT"))
            go("media_subtitles", listOf(wav))
            go("media_convert", listOf(wav), mapOf("format" to "M4A"))
            go("media_trim", listOf(wav), mapOf("from" to "00:00", "to" to "00:02"))
        }
        // уничтожение — на копии
        val victim = File(dir, "Удалить.txt").also { it.writeText("секрет") }
        go("file_shred", listOf(victim))

        val bad = results.filter { it.status != "OK" && it.id !in soft }
        log("summary.txt", "всего ${results.size}, ок ${results.count { it.status == "OK" }}, ошибок ${bad.size}: ${bad.joinToString { it.id + "=" + it.status }}")
        assertTrue("Не прошли: " + bad.joinToString { "${it.id}=${it.status} ${it.info}" }, bad.isEmpty() && missing.isEmpty())
    }

    @Test fun b_ai() = runBlocking {
        File(report, "ai.tsv").delete()
        val models = LocalAi.available(c)
        log("ai.tsv", "cpu_ok\t${LlamaNative.cpuOk}\tmodels\t${models.joinToString { it.id + "@" + it.offset + "/" + it.size }}\tram\t${"%.1f".format(LocalAi.totalRamGb(c))}")
        assertTrue("в APK нет моделей", models.isNotEmpty())
        Prefs.aiMode = "2b"
        val t0 = System.currentTimeMillis()
        val hello = Ai.ask(c, "Ты помощник.", "Скажи одним словом: какой цвет у неба днём?", maxTokens = 24, temp = 0f)
        log("ai.tsv", "ask\t${System.currentTimeMillis() - t0}ms\t${LocalAi.current?.id}\t${hello.replace('\n', ' ')}\t${LlamaNative.systemInfo().take(200)}")
        assertTrue("пустой ответ модели", hello.isNotBlank())
        val routes = listOf(
            "сделай из этого pdf" to listOf("docx"), "сожми пдф" to listOf("pdf"), "вытащи текст с фотографии" to listOf("jpg"),
            "переведи документ на английский" to listOf("docx"), "сделай презентацию по этому тексту" to listOf("docx"),
            "убери фон" to listOf("png"), "поставь пароль на файл" to listOf("pdf"), "сделай qr код на сайт" to listOf(),
            "распиши звонок в текст" to listOf("m4a"), "отсортируй по сумме" to listOf("xlsx"), "перекинь в эксель" to listOf("pdf"),
            "объедини эти файлы" to listOf("pdf", "pdf"),
        )
        var ok = 0
        for ((q, ex) in routes) {
            val t = System.currentTimeMillis()
            val p = runCatching { Ai.route(c, q, ex) }.getOrNull()
            log("ai.tsv", "route\t$q\t$ex\t${p?.tool?.id}\tai=${p?.byAi}\t${p?.params}\t${System.currentTimeMillis() - t}ms")
            if (p != null) ok++
        }
        // функции с ИИ
        val s = if (::S.isInitialized) S else samples().also { S = it }
        for ((id, files, prm) in listOf(
            Triple("ai_text", listOf(s["txt"]!!), mapOf<String, String>()),
            Triple("ai_write", listOf(), mapOf("prompt" to "Напиши короткое поздравление коллегам с Новым годом, три предложения.", "format" to "TXT")),
            Triple("slides_from_doc", listOf(s["docx"]!!), mapOf("ai" to "true")),
            Triple("doc_translate", listOf(s["txt"]!!), mapOf()),
        )) {
            val r = run(id, files, prm, 600_000)
            log("ai.tsv", "${r.id}\t${r.status}\t${r.ms}ms\t${r.info}")
            val text = last[id]?.firstOrNull { it.extension == "txt" }?.readText()?.take(400)?.replace('\n', ' ')
            if (text != null) log("ai.tsv", "text\t$id\t$text")
        }
        LocalAi.unload()
        assertTrue(ok == routes.size)
    }
}
