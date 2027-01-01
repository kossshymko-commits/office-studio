package ru.officestudio.core

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

class MoreTest {
    private val out = File("build/samples").apply { mkdirs() }
    private val doc get() = Doc.fromText("# Глава первая\n\nЖили-были **дед** и баба.\n\n- раз\n- два\n\n| A | B |\n|---|---|\n| 1 | 2 |\n\n# Глава вторая\n\nКонец сказки.")

    @Test fun odf() {
        val f = File(out, "t.odt"); Odf.writeOdt(doc, f)
        val r = Odf.readOdt(f)
        assertTrue(r.plainText(), r.plainText().contains("Жили-были дед и баба."))
        assertEquals(PStyle.H1, r.paragraphs.first().style)
        val wb = Workbook.ofRows(listOf(listOf("a", "b"), listOf("1", "2"))); wb.sheets[0].set(2, 1, "", "=SUM(B2:B2)"); wb.recalc()
        val fs = File(out, "t.ods"); Odf.writeOds(wb, fs)
        val rs = Odf.readOds(fs)
        assertEquals("2", rs.sheets[0].text(1, 1)); assertEquals("2", rs.sheets[0].text(2, 1))
    }

    @Test fun rtf() {
        val f = File(out, "t.rtf"); Rtf.write(doc, f)
        val t = Rtf.readText(f)
        assertTrue(t, t.contains("Жили-были дед и баба."))
        assertTrue(Rtf.toText("{\\rtf1\\ansi\\ansicpg1251 {\\fonttbl{\\f0 Arial;}}\\'cf\\'f0\\'e8\\'e2\\'e5\\'f2\\par}").contains("Привет"))
    }

    @Test fun books() {
        val b = Book.fromDoc(doc, "Сказка", "Народ")
        assertEquals(2, b.chapters.size)
        val e = File(out, "t.epub"); Ebook.writeEpub(b, e)
        val re = Ebook.readEpub(e)
        assertEquals("Сказка", re.title); assertEquals(2, re.chapters.size); assertEquals("Глава первая", re.chapters[0].first)
        val f2 = File(out, "t.fb2"); Ebook.writeFb2(b, f2)
        val r2 = Ebook.readFb2(f2.readBytes())
        assertEquals("Сказка", r2.title); assertEquals(2, r2.chapters.size)
        assertTrue(r2.toDoc().plainText().contains("Конец сказки."))
    }

    @Test fun crypto() {
        val src = File(out, "secret.bin"); src.writeBytes(ByteArray(2_500_000) { (it % 251).toByte() })
        val enc = File(out, "secret.bin.osenc"); Crypto.encrypt(src, enc, "пароль1")
        assertTrue(Crypto.isEncrypted(enc))
        val dec = Crypto.decrypt(enc, File(out, "dec"), "пароль1")
        assertTrue(dec.readBytes().contentEquals(src.readBytes()))
        try { Crypto.decrypt(enc, File(out, "dec2"), "wrong"); throw AssertionError("no") } catch (e: Crypto.WrongPassword) {}
        val empty = File(out, "empty.txt"); empty.writeText("")
        Crypto.encrypt(empty, File(out, "empty.osenc"), "x"); assertEquals(0L, Crypto.decrypt(File(out, "empty.osenc"), File(out, "dec3"), "x").length())
    }

    @Test fun data() {
        val rows = Data.parseCsv("Имя;Город\nИван;Минск\n\"Пётр; мл.\";Витебск\n")
        assertEquals(listOf("Пётр; мл.", "Витебск"), rows[2])
        val json = Data.rowsToJson(rows)
        assertEquals(rows, Data.jsonToRows(Data.parseJson(json)))
        assertEquals(rows, Data.xmlToRows(Data.rowsToXml(rows)))
        val c = Data.clean(listOf(listOf("a", "b"), listOf(" x ", "1"), listOf("x", "1"), listOf("", "")))
        assertEquals(1, c.removedDupes); assertEquals(1, c.removedEmpty)
        assertEquals("Привет", Data.decode("Привет".toByteArray(charset("windows-1251"))))
    }

    @Test fun router() {
        val g = mapOf("pdf" to GroupInfo("pdf", "PDF", "", 0, ""), "convert" to GroupInfo("convert", "Конвертер", "", 0, ""), "lang" to GroupInfo("lang", "Языки", "", 0, ""))
        val tools = listOf(
            ToolInfo("pdf_merge", "pdf", "Объединить PDF", "Склеить несколько PDF в один", inputs = setOf("pdf")),
            ToolInfo("pdf_compress", "pdf", "Сжать PDF", "Уменьшить размер PDF", inputs = setOf("pdf"), params = listOf(Param("level", "Сила", PKind.CHOICE, "Среднее", listOf("Слабое", "Среднее", "Сильное")))),
            ToolInfo("office_to_pdf", "convert", "Word, Excel, PowerPoint → PDF", "Перевести документ в PDF", inputs = setOf("docx", "xlsx", "pptx")),
            ToolInfo("doc_translate", "lang", "Перевести документ", "Перевод на другой язык", inputs = setOf("docx", "pdf", "txt")),
        )
        val r = Router(tools, g)
        assertEquals("pdf_merge", r.best("склей эти пдф", listOf("pdf"))?.id)
        assertEquals("office_to_pdf", r.best("переведи в пдф", listOf("docx"))?.id)
        assertEquals("doc_translate", r.best("переведи на английский", listOf("docx"))?.id)
        assertEquals("Сильное", r.guessParams(tools[1], "сожми посильнее")["level"])
    }

    @Test fun gostAndTemplates() {
        val d = Doc.fromText("# Введение.\n\nОбычный текст.")
        assertTrue(Gost.check(d).isNotEmpty())
        val f = Gost.fix(d)
        val ff = File(out, "gost.docx"); Docx.write(f, ff)
        val back = Docx.read(ff)
        println(Gost.check(back))
        assertTrue(Gost.check(back).toString(), Gost.check(back).isEmpty())
        val t = Templates.fill(Templates.ALL["Заявление на отпуск"]!!, mapOf("ФИО" to "Иванов И.И."))
        assertTrue(t.contains("Иванов И.И."))
    }
}

class CatalogTest {
    @org.junit.Test fun routing() {
        val r = Catalog.router
        fun best(q: String, vararg ext: String) = r.best(q, ext.toList())?.id
        val cases = listOf(
            Triple("склей эти пдф", arrayOf("pdf", "pdf"), "pdf_merge"),
            Triple("сделай из ворда пдф", arrayOf("docx"), "office_to_pdf"),
            Triple("сожми посильнее", arrayOf("pdf"), "pdf_compress"),
            Triple("поставь пароль 1234", arrayOf("pdf"), "pdf_protect"),
            Triple("распознай текст с фото", arrayOf("jpg"), "ocr"),
            Triple("переведи на английский", arrayOf("docx"), "doc_translate"),
            Triple("удали фон", arrayOf("png"), "img_bg_remove"),
            Triple("вытащи звук из видео", arrayOf("mp4"), "media_audio"),
            Triple("распакуй", arrayOf("rar"), "archive_extract"),
            Triple("перескажи кратко", arrayOf("pdf"), "ai_text"),
            Triple("сделай qr код на сайт", arrayOf(), "qr_make"),
            Triple("расшифруй диктофон", arrayOf("m4a"), "audio_transcribe"),
            Triple("проверь орфографию", arrayOf("docx"), "spell_check"),
            Triple("пронумеруй страницы", arrayOf("pdf"), "pdf_numbers"),
        )
        val bad = cases.filter { (q, e, want) -> best(q, *e) != want }.map { (q, e, want) -> "$q → ${best(q, *e)} (нужно $want)" }
        println("catalog tools=${Catalog.tools.size}, miss=${bad.size}\n" + bad.joinToString("\n"))
        org.junit.Assert.assertTrue(bad.joinToString("\n"), bad.size <= 1)
        org.junit.Assert.assertEquals(Catalog.tools.size, Catalog.toolMap.size)
        for (t in Catalog.tools) org.junit.Assert.assertNotNull(t.id, Catalog.groupMap[t.group])
    }
}

class RouterParamsTest {
    @Test fun password() {
        val t = Catalog.toolMap["pdf_protect"]!!
        assertEquals(null, Catalog.router.guessParams(t, "поставь пароль на файл")["password"])
        assertEquals("qwe123", Catalog.router.guessParams(t, "поставь пароль qwe123")["password"])
        assertTrue(Templates.fields("Уважаемый {{Имя}}! {{Сумма}}") == listOf("Имя", "Сумма"))
    }
}
