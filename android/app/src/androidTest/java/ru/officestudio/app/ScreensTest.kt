package ru.officestudio.app

import android.graphics.Bitmap
import androidx.test.core.app.ActivityScenario
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import org.junit.Test
import org.junit.runner.RunWith
import ru.officestudio.app.ui.Nav
import ru.officestudio.app.ui.Screen
import ru.officestudio.app.ui.ThemeState
import java.io.File

/** Открывает каждый экран в светлой и тёмной теме и сохраняет снимки в files/report/screens. */
@RunWith(AndroidJUnit4::class)
class ScreensTest {
    @Test fun screens() {
        val ins = InstrumentationRegistry.getInstrumentation()
        val c = ins.targetContext
        val out = File(c.getExternalFilesDir(null), "report/screens").apply { deleteRecursively(); mkdirs() }
        val dir = File(c.cacheDir, "screens_samples").apply { mkdirs() }
        val docx = File(dir, "Договор.docx").also { ru.officestudio.core.Docx.write(ru.officestudio.core.Doc(mutableListOf(
            ru.officestudio.core.Para.of("Договор оказания услуг", ru.officestudio.core.PStyle.H1),
            ru.officestudio.core.Para.of("г. Минск, 1 января 2027 г. Исполнитель обязуется оказать услуги, а Заказчик — оплатить их."))), it) }
        val xlsx = File(dir, "Бюджет.xlsx").also { ru.officestudio.core.Xlsx.write(ru.officestudio.core.Workbook.ofRows(listOf(listOf("Статья", "Сумма"), listOf("Аренда", "1200"), listOf("Связь", "80"), listOf("Итого", "=SUM(B2:B3)"))), it) }
        val pptx = File(dir, "Презентация.pptx").also { ru.officestudio.core.Pptx.write(ru.officestudio.core.Deck(mutableListOf(ru.officestudio.core.Slide("Office Studio", mutableListOf("Документы", "PDF", "ИИ"))), 0, "Демо"), it) }
        val pdf = File(dir, "Счёт.pdf").also { ru.officestudio.app.engine.Render.docToPdf(ru.officestudio.core.Docx.read(docx), it) }
        val epub = File(dir, "Книга.epub").also { ru.officestudio.core.Ebook.writeEpub(ru.officestudio.core.Book.fromDoc(ru.officestudio.core.Docx.read(docx), "Книга", "Автор"), it) }
        val job = Jobs.start(c, ru.officestudio.core.Catalog.toolMap["office_to_pdf"]!!, listOf(docx), emptyMap())
        Thread.sleep(4000)

        val screens: List<Pair<String, Screen>> = listOf(
            "01_home" to Screen.Home,
            "02_group_convert" to Screen.Group("convert"),
            "03_group_pdf" to Screen.Group("pdf"),
            "04_all_tools" to Screen.AllTools,
            "05_tool_pdf_compress" to Screen.Tool("pdf_compress", listOf(pdf)),
            "06_tool_office_any" to Screen.Tool("office_any", listOf(docx)),
            "07_result" to Screen.Result(job, "Готово: PDF", job.results.ifEmpty { listOf(pdf) }, "", "office_to_pdf"),
            "08_doc_editor" to Screen.Doc(docx),
            "09_sheet_editor" to Screen.Sheet(xlsx),
            "10_deck_editor" to Screen.Deck(pptx),
            "11_chat" to Screen.Chat(listOf(docx)),
            "12_templates" to Screen.Templates,
            "13_profile" to Screen.Profile,
            "14_signpad" to Screen.SignPad,
            "15_pdf_edit" to Screen.PdfEdit(pdf),
            "16_pdf_form" to Screen.PdfForm(pdf),
            "17_reader_epub" to Screen.Reader(epub),
            "18_reader_pdf" to Screen.Reader(pdf),
            "19_history" to Screen.History,
            "20_queue" to Screen.Queue,
            "21_settings" to Screen.Settings,
            "22_group_images" to Screen.Group("images"),
            "23_tool_ai_write" to Screen.Tool("ai_write"),
        )
        val sc = ActivityScenario.launch(MainActivity::class.java)
        Thread.sleep(3000)
        for (theme in listOf("light", "dark")) {
            ins.runOnMainSync { ThemeState.mode.value = theme }
            for ((name, s) in screens) {
                ins.runOnMainSync { Nav.home(); if (s !== Screen.Home) Nav.go(s) }
                Thread.sleep(2200)
                ins.waitForIdleSync()
                val bmp: Bitmap? = ins.uiAutomation.takeScreenshot()
                bmp?.let { b -> File(out, "${name}_$theme.png").outputStream().use { b.compress(Bitmap.CompressFormat.PNG, 90, it) } }
            }
        }
        ins.runOnMainSync { Nav.home() }
        sc.close()
    }
}
