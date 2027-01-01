package ru.officestudio.core

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

class FormatsTest {
    private val out = File("build/samples").apply { mkdirs() }

    private fun png(): ByteArray {
        // 2x2 PNG
        val b64 = "iVBORw0KGgoAAAANSUhEUgAAAAIAAAACCAIAAAD91JpzAAAAFklEQVR4nGP8z8DAwMDAxMDAwMDAAAANHQEDasKb6QAAAABJRU5ErkJggg=="
        return java.util.Base64.getDecoder().decode(b64)
    }

    @Test fun docxRoundTrip() {
        val d = Doc.fromText("# Заголовок\n\nПервый **жирный** абзац и *курсив*.\n\n- пункт один\n- пункт два\n\n1. раз\n2. два\n\n| Имя | Сумма |\n|---|---|\n| Иван | 10 |\n| Пётр | 20 |\n\nКонец & <скобки>.")
        d.blocks += Image(png(), "png", 2, 2, 5f)
        d.pageNumbers = true
        d.title = "Проверка"
        val f = File(out, "test.docx")
        Docx.write(d, f)
        val r = Docx.read(f)
        val text = r.plainText()
        assertTrue(text, text.contains("Заголовок"))
        assertTrue(text.contains("жирный"))
        assertTrue(text.contains("Иван\t10"))
        assertTrue(text.contains("Конец & <скобки>."))
        assertEquals(PStyle.H1, r.paragraphs.first().style)
        assertTrue(r.paragraphs.any { it.style == PStyle.BULLET })
        assertTrue(r.paragraphs.any { it.style == PStyle.NUMBERED })
        assertTrue(r.blocks.any { it is Image })
        assertTrue(r.pageNumbers)
        assertEquals("Проверка", r.title)
        assertTrue(r.paragraphs.flatMap { it.runs }.any { it.bold && it.text == "жирный" })
    }

    @Test fun xlsxRoundTripAndFormulas() {
        val wb = Workbook.ofRows(listOf(listOf("Товар", "Цена", "Кол-во"), listOf("Чай", "120", "2"), listOf("Кофе", "350,5", "1"), listOf("Код", "007", "")))
        val s = wb.sheets[0]
        s.set(4, 1, "", "=СУММ(B2:B3)")
        s.set(4, 2, "", "=ЕСЛИ(C2>1;\"много\";\"мало\")")
        s.set(5, 1, "", "=B2*C2+B3*C3")
        s.set(6, 1, "", "=ОКРУГЛ(СРЗНАЧ(B2:B3);1)")
        s.set(7, 1, "", "=ВПР(\"Кофе\";A2:C3;2;0)")
        s.set(8, 1, "", "=СЧЁТЕСЛИ(B2:B3;\">200\")")
        s.set(9, 1, "", "=B2/0")
        wb.recalc()
        assertEquals("470.5", s.text(4, 1))
        assertEquals("много", s.text(4, 2))
        assertEquals("590.5", s.text(5, 1))
        assertEquals("235.3", s.text(6, 1))
        assertEquals("350.5", s.text(7, 1))
        assertEquals("1", s.text(8, 1))
        assertEquals("#DIV/0!", s.text(9, 1))
        val f = File(out, "test.xlsx")
        Xlsx.write(wb, f)
        val r = Xlsx.read(f)
        assertEquals("Чай", r.sheets[0].text(1, 0))
        assertEquals("007", r.sheets[0].text(3, 1))
        assertEquals("=SUM(B2:B3)", r.sheets[0].get(4, 1)?.formula)
        assertEquals("470.5", r.sheets[0].text(4, 1))
    }

    @Test fun pptxRoundTrip() {
        val deck = Deck.fromDoc(Doc.fromText("# Отчёт\n\n## Итоги года\n\nВыручка выросла.\n\nКлиентов стало больше.\n\n## Планы\n\nОткрыть филиал."))
        deck.slides.last().image = png()
        val f = File(out, "test.pptx")
        Pptx.write(deck, f)
        val r = Pptx.read(f)
        assertEquals(deck.slides.size, r.slides.size)
        assertEquals("Итоги года", r.slides[1].title)
        assertTrue(r.slides[1].bullets.contains("Выручка выросла."))
        assertTrue(r.slides.last().image != null)
    }
}
