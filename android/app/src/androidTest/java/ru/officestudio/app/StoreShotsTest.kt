package ru.officestudio.app

import android.graphics.Bitmap
import android.graphics.Canvas
import androidx.test.core.app.ActivityScenario
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import kotlinx.coroutines.runBlocking
import org.junit.Test
import org.junit.runner.RunWith
import ru.officestudio.app.ai.Ai
import ru.officestudio.app.ui.Nav
import ru.officestudio.app.ui.Screen
import ru.officestudio.app.ui.ThemeState
import ru.officestudio.app.ui.showChatExample
import ru.officestudio.core.*
import java.io.File

/** 10 снимков экрана и иконка 512×512 для страницы в RuStore (files/report/store). */
@RunWith(AndroidJUnit4::class)
class StoreShotsTest {
    @Test fun store() {
        val ins = InstrumentationRegistry.getInstrumentation()
        val c = ins.targetContext
        val out = File(c.getExternalFilesDir(null), "report/store").apply { deleteRecursively(); mkdirs() }
        Prefs.noAds = true
        Ads.hidden = true

        // иконка 512×512
        val icon = c.packageManager.getApplicationIcon(c.packageName)
        val ib = Bitmap.createBitmap(512, 512, Bitmap.Config.ARGB_8888)
        val cv = Canvas(ib)
        if (icon is android.graphics.drawable.AdaptiveIconDrawable) {
            // квадрат без маски: магазин сам скругляет углы; слои 108dp, видимая часть — центральные 72dp
            val pad = (512 * 18f / 72f).toInt()
            for (d in listOfNotNull(icon.background, icon.foreground)) { d.setBounds(-pad, -pad, 512 + pad, 512 + pad); d.draw(cv) }
        } else { icon.setBounds(0, 0, 512, 512); icon.draw(cv) }
        File(out, "icon_512.png").outputStream().use { ib.compress(Bitmap.CompressFormat.PNG, 100, it) }

        val dir = File(c.cacheDir, "store_samples").apply { deleteRecursively(); mkdirs() }
        val contract = Doc(mutableListOf(
            Para.of("Договор оказания услуг № 12", PStyle.H1, Align.CENTER),
            Para.of("г. Минск                                                            1 января 2027 г.", align = Align.LEFT),
            Para.of("ООО «Вектор», именуемое в дальнейшем «Заказчик», и ИП Иванов И. И., именуемый в дальнейшем «Исполнитель», заключили настоящий договор о нижеследующем.", align = Align.JUSTIFY),
            Para.of("1. Предмет договора", PStyle.H2),
            Para.of("Исполнитель обязуется оказать услуги по подготовке отчётной документации, а Заказчик — принять и оплатить их.", align = Align.JUSTIFY),
            Para.of("2. Стоимость и порядок оплаты", PStyle.H2),
            Para.of("Стоимость услуг составляет 1 200 рублей. Оплата производится в течение 5 банковских дней после подписания акта.", align = Align.JUSTIFY),
            Table(mutableListOf(mutableListOf("Услуга", "Сумма"), mutableListOf("Подготовка отчёта", "800"), mutableListOf("Проверка документов", "400"))),
        ), title = "Договор")
        val docx = File(dir, "Договор оказания услуг.docx").also { Docx.write(contract, it) }
        val pdf = File(dir, "Договор оказания услуг.pdf").also { ru.officestudio.app.engine.Render.docToPdf(contract, it) }
        val sheet = Sheet("Бюджет").apply {
            setRows(listOf(listOf("Статья", "Январь", "Февраль", "Март"), listOf("Аренда", "1200", "1200", "1200"), listOf("Связь", "80", "85", "80"),
                listOf("Реклама", "450", "520", "610"), listOf("Канцелярия", "60", "40", "75"), listOf("Такси", "110", "95", "130")), true)
            set(6, 0, "Итого", bold = true)
            for (col in 1..3) { val l = Xlsx.colName(col); set(6, col, "", formula = "=СУММ(${l}2:${l}6)", bold = true) }
        }
        val xlsx = File(dir, "Бюджет на квартал.xlsx").also { Xlsx.write(Workbook(mutableListOf(sheet)).also { it.recalc() }, it) }
        val deck = Deck(mutableListOf(
            Slide("Итоги квартала", mutableListOf("Выручка выросла на 18%", "Новых клиентов — 240", "Расходы в плане")),
            Slide("Что сделано", mutableListOf("Запустили мобильное приложение", "Открыли 2 филиала", "Обучили команду")),
            Slide("Планы", mutableListOf("Выход в 3 новых города", "Автоматизация отчётов", "Рост на 25%")),
        ), 0, "Итоги квартала")
        val pptx = File(dir, "Итоги квартала.pptx").also { Pptx.write(deck, it) }
        val epub = File(dir, "Книга.epub").also { Ebook.writeEpub(Book.fromDoc(contract, "Договор", "Office Studio"), it) }

        // несколько готовых работ для «Недавних результатов»
        val jobs = listOf(
            Jobs.start(c, Catalog.toolMap["office_to_pdf"]!!, listOf(docx), emptyMap()),
            Jobs.start(c, Catalog.toolMap["pdf_compress"]!!, listOf(pdf), emptyMap()),
            Jobs.start(c, Catalog.toolMap["slides_export"]!!, listOf(pptx), mapOf("format" to "PDF")),
        )
        Thread.sleep(6000)

        // настоящий ответ встроенного ИИ для снимка чата
        val q = "Напиши короткое письмо клиентке Анне Сергеевне: договор готов, ждём подпись до пятницы. Подпись: Иван, ООО «Вектор»."
        val answer = runCatching { runBlocking { Ai.ask(c, "Ты деловой помощник. Пиши по-русски, коротко и вежливо.", q, maxTokens = 220, temp = 0.3f) } }
            .getOrElse { "Здравствуйте! Договор оказания услуг готов и приложен к письму. Просим подписать его до пятницы. Если появятся вопросы, мы на связи." }

        val shots: List<Triple<String, String, () -> Unit>> = listOf(
            Triple("01_home", "light") { Nav.home() },
            Triple("02_tools_pdf", "light") { Nav.go(Screen.Group("pdf")) },
            Triple("03_tool", "light") { Nav.go(Screen.Tool("office_to_pdf", listOf(docx, xlsx, pptx))) },
            Triple("04_result", "light") { val j = jobs[0]; Nav.go(Screen.Result(j, "Готово: PDF", j.results.ifEmpty { listOf(pdf) }, "", "office_to_pdf")) },
            Triple("05_word", "light") { Nav.go(Screen.Doc(docx)) },
            Triple("06_excel", "light") { Nav.go(Screen.Sheet(xlsx)) },
            Triple("07_slides", "light") { Nav.go(Screen.Deck(pptx)) },
            Triple("08_ai_chat", "light") { showChatExample(listOf("user" to q, "assistant" to answer), listOf(docx)); Nav.go(Screen.Chat(listOf(docx))) },
            Triple("09_templates", "light") { Nav.go(Screen.Templates) },
            Triple("10_home_dark", "dark") { Nav.home() },
        )
        val sc = ActivityScenario.launch(MainActivity::class.java)
        Thread.sleep(4000)
        for ((name, theme, open) in shots) {
            ins.runOnMainSync { ThemeState.mode.value = theme; Nav.home(); open() }
            Thread.sleep(3500)
            ins.waitForIdleSync()
            ins.uiAutomation.takeScreenshot()?.let { b -> File(out, "$name.png").outputStream().use { b.compress(Bitmap.CompressFormat.PNG, 100, it) } }
        }
        File(out, "chat_answer.txt").writeText(answer)
        ins.runOnMainSync { Nav.home() }
        sc.close()
        Prefs.noAds = false
    }
}
