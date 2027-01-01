package ru.officestudio.app.tools

import ru.officestudio.app.RunCtx
import ru.officestudio.app.ai.Ai
import ru.officestudio.app.engine.Charts
import ru.officestudio.app.engine.Images
import ru.officestudio.app.engine.Net
import ru.officestudio.app.engine.Render
import ru.officestudio.app.fail
import ru.officestudio.core.Align
import ru.officestudio.core.Book
import ru.officestudio.core.Data
import ru.officestudio.core.Deck
import ru.officestudio.core.Doc
import ru.officestudio.core.Docx
import ru.officestudio.core.Ebook
import ru.officestudio.core.Extract
import ru.officestudio.core.Gost
import ru.officestudio.core.Odf
import ru.officestudio.core.PStyle
import ru.officestudio.core.Para
import ru.officestudio.core.Pptx
import ru.officestudio.core.Rtf
import ru.officestudio.core.Run
import ru.officestudio.core.Sheet
import ru.officestudio.core.Slide
import ru.officestudio.core.Table
import ru.officestudio.core.Templates
import ru.officestudio.core.TextTools
import ru.officestudio.core.Workbook
import ru.officestudio.core.Xlsx
import java.io.File

object OfficeTools {
    /** Номер столбца по букве («B») или заголовку («Сумма»). */
    fun col(rows: List<List<String>>, spec: String): Int {
        val s = spec.trim()
        if (s.isEmpty()) return 0
        val head = rows.firstOrNull() ?: emptyList()
        head.indexOfFirst { it.trim().equals(s, true) }.takeIf { it >= 0 }?.let { return it }
        if (s.matches(Regex("[A-Za-z]{1,3}"))) return Xlsx.parseRef(s.uppercase() + "1")?.second ?: 0
        s.toIntOrNull()?.let { return (it - 1).coerceAtLeast(0) }
        head.indexOfFirst { it.trim().lowercase().startsWith(s.lowercase()) }.takeIf { it >= 0 }?.let { return it }
        fail("Нет столбца «$s». Есть: ${head.take(10).joinToString()}")
    }

    /** Сохранить документ в тот же формат, что и был. */
    fun saveSame(ctx: RunCtx, doc: Doc, src: File, suffix: String = ""): File {
        val ext = when (Conv.ext(src)) { "docx", "odt", "rtf", "txt", "md", "html", "htm" -> Conv.ext(src); else -> "docx" }
        val f = ctx.outFile(src.nameWithoutExtension + suffix, ext)
        Conv.writeDoc(doc, f)
        return ctx.add(f)
    }

    private fun replaceInDoc(doc: Doc, find: String, rep: String, case: Boolean): Int {
        val opt = if (case) setOf() else setOf(RegexOption.IGNORE_CASE)
        val rx = Regex(Regex.escape(find), opt)
        var n = 0
        for (b in doc.blocks) when (b) {
            is Para -> {
                val inRuns = b.runs.sumOf { r -> rx.findAll(r.text).count() }
                val whole = rx.findAll(b.text).count()
                if (whole == 0) continue
                if (inRuns == whole) b.runs.forEach { r -> r.text = rx.replace(r.text, Regex.escapeReplacement(rep)) }
                else { val first = b.runs.first().copy(text = rx.replace(b.text, Regex.escapeReplacement(rep))); b.runs.clear(); b.runs += first }
                n += whole
            }
            is Table -> for (r in b.rows) for (i in r.indices) { val k = rx.findAll(r[i]).count(); if (k > 0) { r[i] = rx.replace(r[i], Regex.escapeReplacement(rep)); n += k } }
            else -> {}
        }
        return n
    }

    fun register() {
        Tools.reg("find_replace") {
            val find = s("find"); if (find.isEmpty()) fail("Впишите, что найти")
            val rep = s("replace"); val case = b("case")
            val rx = Regex(Regex.escape(find), if (case) setOf() else setOf(RegexOption.IGNORE_CASE))
            var total = 0
            each { f, _ ->
                var n = 0
                when {
                    Conv.isSheet(f) -> {
                        val wb = Extract.workbook(f)
                        for (s in wb.sheets) for ((k, c) in s.cells) { val m = rx.findAll(c.value).count(); if (m > 0 && c.formula == null) { c.value = rx.replace(c.value, Regex.escapeReplacement(rep)); n += m } }
                        Conv.writeWorkbook(wb, add(outFile(f.nameWithoutExtension, if (Conv.ext(f) in setOf("xlsx", "ods", "csv")) Conv.ext(f) else "xlsx")))
                    }
                    Conv.isSlides(f) -> {
                        val d = Extract.deck(f)
                        for (sl in d.slides) { n += rx.findAll(sl.title).count(); sl.title = rx.replace(sl.title, Regex.escapeReplacement(rep))
                            for (i in sl.bullets.indices) { n += rx.findAll(sl.bullets[i]).count(); sl.bullets[i] = rx.replace(sl.bullets[i], Regex.escapeReplacement(rep)) } }
                        Pptx.write(d, add(outFile(f.nameWithoutExtension, "pptx")))
                    }
                    else -> { val d = Extract.doc(f); n = replaceInDoc(d, find, rep, case); saveSame(this, d, f) }
                }
                note("${f.name}: замен — $n"); total += n
            }
            if (total == 0) note("Ничего не найдено по «$find».")
        }

        Tools.reg("doc_toc") {
            each { f, _ ->
                val d = Extract.doc(f)
                val heads = d.paragraphs.filter { it.style in setOf(PStyle.H1, PStyle.H2, PStyle.H3) && !it.isEmpty() }
                if (heads.isEmpty()) fail("В документе нет заголовков. Отметьте их стилями «Заголовок 1–3» в редакторе.")
                val at = d.blocks.indexOfFirst { it is Para && it.style == PStyle.TITLE }.let { if (it >= 0) it + 1 else 0 }
                val toc = mutableListOf<ru.officestudio.core.Block>(Para.of("Содержание", PStyle.H1))
                for (h in heads) {
                    val pad = when (h.style) { PStyle.H2 -> "    "; PStyle.H3 -> "        "; else -> "" }
                    toc += Para(mutableListOf(Run(pad + h.text)))
                }
                toc += ru.officestudio.core.PageBreak
                d.blocks.addAll(at, toc)
                if (b("numbers")) d.pageNumbers = true
                saveSame(this, d, f)
                note("${f.name}: в содержании ${heads.size} заголовков")
            }
        }

        Tools.reg("doc_format") {
            val font = s("font"); val size = s("size").replace(',', '.').toFloatOrNull() ?: 14f
            val spacing = s("spacing").replace(',', '.').toFloatOrNull() ?: 1.5f
            val indent = s("indent").replace(',', '.').toFloatOrNull() ?: 1.25f
            val just = s("align").startsWith("По ширине")
            each { f, _ ->
                val d = Extract.doc(f)
                d.defaultFont = font; d.defaultSizePt = size
                for (p in d.paragraphs) {
                    p.runs.forEach { it.font = null; if (p.style == PStyle.NORMAL) it.sizePt = null }
                    if (p.style == PStyle.NORMAL) { p.lineSpacing = spacing; p.firstIndentCm = indent; if (p.align == Align.LEFT || p.align == Align.JUSTIFY) p.align = if (just) Align.JUSTIFY else Align.LEFT }
                }
                saveSame(this, d, f)
            }
        }

        // ── таблицы
        Tools.reg("sheet_sort") {
            each { f, _ ->
                val wb = Extract.workbook(f)
                val sh = wb.sheets.first()
                val rows = sh.rows()
                if (rows.size < 2) fail("В таблице нет строк для сортировки")
                val c = col(rows, s("column"))
                val head = rows[0]
                var body = rows.drop(1)
                val flt = s("filter").trim()
                if (flt.isNotEmpty()) body = body.filter { r -> r.any { it.contains(flt, true) } }
                val cmp = Comparator<List<String>> { a, b ->
                    val x = a.getOrElse(c) { "" }; val y = b.getOrElse(c) { "" }
                    val nx = Xlsx.toNumber(x); val ny = Xlsx.toNumber(y)
                    if (nx != null && ny != null) nx.compareTo(ny) else x.lowercase().compareTo(y.lowercase())
                }
                body = body.sortedWith(if (b("desc")) cmp.reversed() else cmp)
                val ns = Sheet(sh.name).apply { setRows(listOf(head) + body, boldHeader = true) }
                wb.sheets[0] = ns
                Conv.writeWorkbook(wb, add(outFile(f.nameWithoutExtension + " (сортировка)", if (Conv.ext(f) == "csv") "csv" else "xlsx")))
                note("Строк: ${body.size}" + if (flt.isNotEmpty()) " (оставлены строки с «$flt»)" else "")
            }
        }

        Tools.reg("sheet_chart") {
            each { f, _ ->
                val rows = Extract.workbook(f).sheets.first().rows().filter { r -> r.any { it.isNotBlank() } }
                if (rows.size < 2) fail("Нужна таблица: первая строка — заголовки, первый столбец — подписи, дальше числа")
                val head = rows[0]
                val numCols = (1 until head.size).filter { c -> rows.drop(1).count { Xlsx.toNumber(it.getOrElse(c) { "" }) != null } >= (rows.size - 1) / 2 }
                if (numCols.isEmpty()) fail("В таблице нет столбцов с числами")
                val data = rows.drop(1).take(60)
                val labels = data.map { it.getOrElse(0) { "" } }
                val series = numCols.take(6).map { c -> head[c] to data.map { Xlsx.toNumber(it.getOrElse(c) { "" }) ?: 0.0 } }
                val bmp = Charts.draw(s("kind"), f.nameWithoutExtension, labels, series)
                Images.save(bmp, add(outFile(f.nameWithoutExtension + " — график", "png")), 100); bmp.recycle()
            }
        }

        Tools.reg("sheet_pivot") {
            each { f, _ ->
                val rows = Extract.workbook(f).sheets.first().rows()
                if (rows.size < 2) fail("В таблице нет данных")
                val g = col(rows, s("by")); val v = col(rows, s("value")); val fn = s("fn")
                val groups = rows.drop(1).groupBy { it.getOrElse(g) { "" }.ifBlank { "(пусто)" } }
                val res = groups.map { (k, rs) ->
                    val nums = rs.mapNotNull { Xlsx.toNumber(it.getOrElse(v) { "" }) }
                    val x = when (fn) { "Количество" -> rs.size.toDouble(); "Среднее" -> if (nums.isEmpty()) 0.0 else nums.average(); "Максимум" -> nums.maxOrNull() ?: 0.0; "Минимум" -> nums.minOrNull() ?: 0.0; else -> nums.sum() }
                    listOf(k, Xlsx.fmtNum(Math.round(x * 100) / 100.0))
                }.sortedByDescending { Xlsx.toNumber(it[1]) ?: 0.0 }
                val out = listOf(listOf(rows[0].getOrElse(g) { "Группа" }, "$fn: ${rows[0].getOrElse(v) { "" }}")) + res
                val wb = Workbook(mutableListOf(Sheet("Сводная").apply { setRows(out, boldHeader = true) }))
                val sh = wb.sheets[0]; val last = out.size
                if (fn == "Сумма" || fn == "Количество") { sh.set(last, 0, "Итого", bold = true); sh.set(last, 1, "", formula = "=СУММ(B2:B$last)", bold = true); wb.recalc() }
                Xlsx.write(wb, add(outFile(f.nameWithoutExtension + " — сводная", "xlsx")))
                note("Групп: ${res.size}")
            }
        }

        // ── презентации
        Tools.reg("slides_from_doc") {
            val theme = Deck.THEMES.indexOfFirst { it.name == s("theme") }.coerceAtLeast(0)
            each { f, _ ->
                val doc = Conv.doc(app, f)
                val deck = Deck.fromDoc(doc); deck.theme = theme; deck.title = f.nameWithoutExtension
                if (b("ai") && Ai.usable(app)) {
                    deck.slides.forEachIndexed { i, sl ->
                        progress(i.toFloat() / deck.slides.size, "ИИ сокращает слайд ${i + 1}")
                        if (sl.bullets.sumOf { it.length } > 260) runCatching {
                            val r = Ai.ask(app, "Сократи пункты слайда до 3–5 коротких тезисов по 4–10 слов. Каждый тезис с новой строки, без нумерации и маркеров. Только тезисы.",
                                "Заголовок: ${sl.title}\n" + sl.bullets.joinToString("\n"), maxTokens = 300, temp = 0.3f)
                            val lines = r.lines().map { it.trim().trimStart('-', '•', '*', ' ').trim() }.filter { it.length > 2 }.take(6)
                            if (lines.isNotEmpty()) { sl.bullets.clear(); sl.bullets += lines }
                        }
                    }
                }
                Pptx.write(deck, add(outFile(f.nameWithoutExtension, "pptx")))
                note("${f.name}: слайдов ${deck.slides.size}")
            }
        }

        Tools.reg("slides_from_table") {
            val theme = Deck.THEMES.indexOfFirst { it.name == s("theme") }.coerceAtLeast(0)
            each { f, _ ->
                val rows = Extract.workbook(f).sheets.first().rows().filter { r -> r.any { it.isNotBlank() } }
                if (rows.size < 2) fail("В таблице нет строк")
                val head = rows[0]
                val deck = Deck(theme = theme, title = f.nameWithoutExtension)
                deck.slides += Slide(title = f.nameWithoutExtension)
                for (r in rows.drop(1).take(200)) deck.slides += Slide(title = r.getOrElse(0) { "" }, bullets = head.indices.drop(1).filter { r.getOrElse(it) { "" }.isNotBlank() }.map { "${head[it]}: ${r[it]}" }.toMutableList())
                Pptx.write(deck, add(outFile(f.nameWithoutExtension, "pptx")))
            }
        }

        Tools.reg("slides_export") {
            val fmt = s("format")
            each { f, _ ->
                val deck = Extract.deck(f)
                when (fmt) {
                    "PDF" -> Render.deckToPdf(deck, add(outFile(f.nameWithoutExtension, "pdf")))
                    "MP4" -> SlideVideo.make(app, deck, add(outFile(f.nameWithoutExtension, "mp4")), i("sec", 4)) { progress(it) }
                    else -> deck.slides.forEachIndexed { i, sl ->
                        val b = Render.slideBitmap(sl, deck, i)
                        Images.save(b, add(outFile("${f.nameWithoutExtension} — слайд ${i + 1}", "png")), 100); b.recycle()
                    }
                }
            }
        }

        // ── рассылка
        Tools.reg("mail_merge") {
            val fs = need(2)
            val tableF = fs.firstOrNull { Conv.isSheet(it) } ?: fail("Добавьте таблицу с данными (Excel или CSV)")
            val tplF = fs.firstOrNull { it != tableF && !Conv.isSheet(it) } ?: fail("Добавьте документ-шаблон с полями {{Имя}}")
            val rows = Extract.workbook(tableF).sheets.first().rows().filter { r -> r.any { it.isNotBlank() } }
            if (rows.size < 2) fail("В таблице нет строк")
            val head = rows[0].map { it.trim() }
            val fields = Templates.fields(Extract.text(tplF))
            if (fields.isEmpty()) fail("В шаблоне нет полей. Впишите их так: {{ФИО}}, {{Сумма}} — как заголовки столбцов таблицы.")
            val missing = fields.filter { it !in head && it !in Templates.PROFILE_FIELDS }
            if (missing.isNotEmpty()) note("Нет столбцов для полей: ${missing.joinToString()}")
            val nameCol = s("name").takeIf { it.isNotBlank() }?.let { col(rows, it) } ?: head.indexOfFirst { it.contains("ФИО", true) || it.contains("Имя", true) }.takeIf { it >= 0 }
            val pdf = s("format") == "PDF"
            val body = rows.drop(1)
            body.forEachIndexed { i, r ->
                check(); progress(i.toFloat() / body.size, "Документ ${i + 1} из ${body.size}")
                val vals = ru.officestudio.app.Prefs.profile + head.mapIndexed { k, h -> h to r.getOrElse(k) { "" } }.toMap()
                val doc = Templates.fillDoc(Extract.doc(tplF), vals)
                val name = nameCol?.let { r.getOrElse(it) { "" } }?.takeIf { it.isNotBlank() } ?: "${tplF.nameWithoutExtension} ${i + 1}"
                val o = outFile(name, if (pdf) "pdf" else "docx")
                Conv.writeDoc(doc, o); add(o)
            }
            note("Готово документов: ${body.size}")
        }

        // ── проверка текста
        Tools.reg("spell_check") {
            each { f, _ ->
                val text = Extract.text(f)
                progress(0.2f, "Проверяю")
                val online = if (b("online")) Net.spellOnline(text) else null
                val miss = online ?: Net.spellOffline(app, text)
                val uniq = miss.groupBy { it.word.lowercase() }
                note("📝 ${f.name}: ${if (uniq.isEmpty()) "ошибок не найдено" else "возможных ошибок — ${uniq.size}"}" + if (online == null && b("online")) " (без интернета — по словарю)" else "")
                uniq.values.take(60).forEach { g -> note("• ${g[0].word}" + (g[0].suggestions.take(3).takeIf { it.isNotEmpty() }?.let { " → ${it.joinToString(", ")}" } ?: "") + if (g.size > 1) " (×${g.size})" else "") }
                if (b("fix") && uniq.isNotEmpty() && !Conv.isSlides(f)) {
                    val d = Extract.doc(f)
                    var fixed = 0
                    for (g in uniq.values) { val sug = g[0].suggestions.firstOrNull() ?: continue
                        for (p in d.paragraphs) for (r in p.runs) { val nt = r.text.replace(Regex("(?<![\\p{L}])" + Regex.escape(g[0].word) + "(?![\\p{L}])"), sug); if (nt != r.text) { r.text = nt; fixed++ } } }
                    saveSame(this, d, f, " (исправлено)")
                    note("Исправлено автоматически: $fixed. Проверьте результат.")
                }
            }
        }

        Tools.reg("style_check") {
            each { f, _ ->
                val text = Extract.text(f)
                val (marks, st) = TextTools.styleCheck(text)
                note("📝 ${f.name}: оценка ${st["score"]} из 10, слов ${st["words"]}, замечаний ${marks.size}")
                marks.take(50).forEach { m -> note("• «${text.substring(m.start, m.end).take(60)}» — ${m.why}") }
                // отчёт с пометками
                val d = Doc(title = "Проверка стиля — ${f.nameWithoutExtension}")
                d.blocks += Para.of("Проверка стиля: ${f.name}", PStyle.H1)
                d.blocks += Para.of("Оценка: ${st["score"]} из 10. Замечаний: ${marks.size}.")
                var pos = 0
                for (para in text.split("\n")) {
                    val start = pos; val end = pos + para.length; pos = end + 1
                    if (para.isBlank()) continue
                    val runs = mutableListOf<Run>(); var i = start
                    for (m in marks.filter { it.start >= start && it.end <= end }) {
                        if (m.start < i) continue
                        runs += Run(text.substring(i, m.start)); runs += Run(text.substring(m.start, m.end), highlight = 0xFFF59D); i = m.end
                    }
                    runs += Run(text.substring(i, end)); d.blocks += Para(runs)
                }
                Docx.write(d, add(outFile(f.nameWithoutExtension + " — стиль", "docx")))
            }
        }

        Tools.reg("gost_check") {
            each { f, _ ->
                val d = Extract.doc(f)
                val probs = Gost.check(d)
                note("📏 ${f.name}: " + if (probs.isEmpty()) "оформление соответствует ГОСТ" else "замечаний ${probs.size}")
                probs.forEach { note("• $it") }
                if (b("fix") && probs.isNotEmpty()) { saveSame(this, Gost.fix(d), f, " (ГОСТ)"); note("Исправленная копия сохранена.") }
            }
        }

        // ── языки
        Tools.reg("doc_translate") {
            val lang = s("lang")
            val sys = "Переведи текст на $lang язык. Сохрани смысл, числа, имена и разметку строк. Ответь только переводом, без пояснений."
            if (files.isEmpty()) {
                val t = s("text").ifBlank { fail("Добавьте документ") }
                note(Ai.mapChunks(app, sys, t) { progress(it) }); return@reg
            }
            each { f, _ ->
                when {
                    Conv.isSheet(f) -> {
                        val wb = Extract.workbook(f)
                        val cells = wb.sheets.flatMap { s -> s.cells.values.filter { it.formula == null && it.value.any { ch -> ch.isLetter() } } }
                        cells.chunked(40).forEachIndexed { i, part ->
                            progress(i * 40f / cells.size.coerceAtLeast(1))
                            val r = Ai.ask(app, sys + " Каждая строка — отдельная ячейка, верни столько же строк.", part.joinToString("\n") { it.value.replace('\n', ' ') }, maxTokens = 2000, temp = 0.2f).lines()
                            if (r.size >= part.size) part.forEachIndexed { k, c -> c.value = r[k].trim() }
                        }
                        Xlsx.write(wb, add(outFile("${f.nameWithoutExtension} ($lang)", "xlsx")))
                    }
                    Conv.isSlides(f) -> {
                        val d = Extract.deck(f)
                        d.slides.forEachIndexed { i, sl ->
                            progress(i.toFloat() / d.slides.size, "Слайд ${i + 1}")
                            val src = listOf(sl.title) + sl.bullets
                            val r = Ai.ask(app, sys + " Каждая строка — отдельный пункт, верни столько же строк.", src.joinToString("\n"), maxTokens = 1200, temp = 0.2f).lines().filter { it.isNotBlank() }
                            if (r.size >= src.size) { sl.title = r[0].trim(); for (k in sl.bullets.indices) sl.bullets[k] = r[k + 1].trim() }
                        }
                        Pptx.write(d, add(outFile("${f.nameWithoutExtension} ($lang)", "pptx")))
                    }
                    else -> {
                        val d = Conv.doc(app, f)
                        val paras = d.blocks.filterIsInstance<Para>().filter { !it.isEmpty() }
                        // абзацы пачками, чтобы сохранить заголовки и списки
                        val batches = mutableListOf<MutableList<Para>>(); var cur = mutableListOf<Para>(); var len = 0
                        for (p in paras) { if (len + p.text.length > 1800 && cur.isNotEmpty()) { batches += cur; cur = mutableListOf(); len = 0 }; cur += p; len += p.text.length }
                        if (cur.isNotEmpty()) batches += cur
                        batches.forEachIndexed { i, bt ->
                            progress(i.toFloat() / batches.size, "Часть ${i + 1} из ${batches.size}")
                            val r = Ai.ask(app, sys + " Каждая строка — отдельный абзац, верни ровно столько же строк.", bt.joinToString("\n") { it.text.replace('\n', ' ') },
                                maxTokens = 3000, temp = 0.2f).lines().filter { it.isNotBlank() }
                            if (r.size == bt.size) bt.forEachIndexed { k, p -> val st = p.runs.first().copy(text = r[k].trim()); p.runs.clear(); p.runs += st }
                            else { val joined = r.joinToString(" "); val st = bt[0].runs.first().copy(text = joined); bt[0].runs.clear(); bt[0].runs += st; bt.drop(1).forEach { it.runs.clear() } }
                        }
                        for (t in d.blocks.filterIsInstance<Table>()) for (row in t.rows) {
                            val src = row.map { it.replace('\n', ' ') }
                            if (src.all { it.isBlank() || it.none { ch -> ch.isLetter() } }) continue
                            val r = Ai.ask(app, sys + " Строки — ячейки таблицы, верни столько же строк.", src.joinToString("\n"), maxTokens = 800, temp = 0.2f).lines()
                            if (r.size >= src.size) for (k in row.indices) row[k] = r[k].trim()
                        }
                        val ext = if (Conv.ext(f) in setOf("docx", "odt", "txt", "md", "rtf")) Conv.ext(f) else "docx"
                        Conv.writeDoc(d, add(outFile("${f.nameWithoutExtension} ($lang)", ext)))
                    }
                }
            }
        }

        Tools.reg("translit") {
            val sys = s("system"); val back = b("back")
            fun conv(t: String) = if (back) TextTools.detranslit(t) else TextTools.translit(t, sys)
            if (files.isEmpty()) { val t = s("text").ifBlank { fail("Впишите текст или добавьте файл") }; note(conv(t)); return@reg }
            each { f, _ ->
                val d = Extract.doc(f)
                for (p in d.paragraphs) p.runs.forEach { it.text = conv(it.text) }
                for (t in d.blocks.filterIsInstance<Table>()) for (r in t.rows) for (k in r.indices) r[k] = conv(r[k])
                saveSame(this, d, f, if (back) " (кириллица)" else " (латиница)")
            }
        }

        // ── книги
        Tools.reg("ebook_convert") {
            val to = s("format").lowercase()
            each { f, _ ->
                if (Conv.ext(f) == to) fail("Книга уже в формате $to")
                val book: Book = if (Conv.ext(f) in setOf("epub", "fb2")) Ebook.read(f) else Book.fromDoc(Conv.doc(app, f), f.nameWithoutExtension, ru.officestudio.app.Prefs.profile["ФИО"] ?: "")
                val o = outFile(book.title.ifBlank { f.nameWithoutExtension }, to)
                when (to) {
                    "epub" -> Ebook.writeEpub(book, o); "fb2" -> Ebook.writeFb2(book, o); "txt" -> Ebook.writeTxt(book, o)
                    "docx" -> Docx.write(book.toDoc(), o); "pdf" -> Render.docToPdf(book.toDoc().apply { pageNumbers = true }, o)
                }
                add(o)
            }
        }

        // ── сравнение
        Tools.reg("compare_docs") {
            val fs = need(2)
            val a = fs[0]; val b2 = fs[1]
            progress(0.2f, "Читаю")
            val ta = Conv.text(app, a); val tb = Conv.text(app, b2)
            progress(0.5f, "Сравниваю")
            val parts = TextTools.diff(ta, tb)
            note(TextTools.diffSummary(parts) + " Совпадение: ${"%.0f".format(TextTools.percentSame(ta, tb))}%.")
            val d = Doc(title = "Сравнение")
            d.blocks += Para.of("Сравнение документов", PStyle.H1)
            d.blocks += Para(mutableListOf(Run("Было: ", bold = true), Run(a.name), Run("    Стало: ", bold = true), Run(b2.name)))
            d.blocks += Para(mutableListOf(Run("Зелёным", highlight = 0xC8F7C5), Run(" — добавлено, "), Run("красным зачёркнуто", highlight = 0xFFCDD2, strike = true), Run(" — удалено.")))
            var runs = mutableListOf<Run>()
            for (p in parts) {
                val chunks = p.text.split('\n')
                chunks.forEachIndexed { i, ch ->
                    if (i > 0) { d.blocks += Para(runs); runs = mutableListOf() }
                    if (ch.isNotEmpty()) runs += when (p.op) {
                        TextTools.DiffOp.ADD -> Run(ch, highlight = 0xC8F7C5, bold = true)
                        TextTools.DiffOp.DEL -> Run(ch, highlight = 0xFFCDD2, strike = true)
                        else -> Run(ch)
                    }
                }
            }
            if (runs.isNotEmpty()) d.blocks += Para(runs)
            Docx.write(d, add(outFile("Сравнение — ${a.nameWithoutExtension} и ${b2.nameWithoutExtension}", "docx")))
            Render.docToPdf(d, add(outFile("Сравнение — ${a.nameWithoutExtension} и ${b2.nameWithoutExtension}", "pdf")))
        }

        Tools.reg("compare_sheets") {
            val fs = need(2)
            val wa = Extract.workbook(fs[0]); val wb = Extract.workbook(fs[1])
            val out = Workbook(mutableListOf())
            var changed = 0; var addedRows = 0; var removedRows = 0
            val names = (wa.sheets.map { it.name } + wb.sheets.map { it.name }).distinct()
            for (n in names) {
                val sa = wa.sheet(n) ?: wa.sheets.getOrNull(wb.sheets.indexOfFirst { it.name == n }) ?: continue
                val sb = wb.sheet(n) ?: continue
                val ra = sa.rows(); val rb = sb.rows()
                val res = Sheet(n.take(31))
                val rowsN = maxOf(ra.size, rb.size)
                for (r in 0 until rowsN) {
                    val x = ra.getOrNull(r); val y = rb.getOrNull(r)
                    val cols = maxOf(x?.size ?: 0, y?.size ?: 0)
                    if (x == null) addedRows++ else if (y == null) removedRows++
                    for (c in 0 until cols) {
                        val vx = x?.getOrNull(c) ?: ""; val vy = y?.getOrNull(c) ?: ""
                        if (vx == vy) res.set(r, c, vy) else { changed++; res.set(r, c, if (vx.isEmpty()) "+ $vy" else if (vy.isEmpty()) "− $vx" else "$vx → $vy", bold = true) }
                    }
                }
                out.sheets += res
            }
            if (out.sheets.isEmpty()) fail("Не удалось сопоставить листы")
            Xlsx.write(out, add(outFile("Сравнение — ${fs[0].nameWithoutExtension} и ${fs[1].nameWithoutExtension}", "xlsx")))
            note("Изменённых ячеек: $changed, новых строк: $addedRows, удалённых строк: $removedRows. Изменения выделены жирным.")
        }

        Tools.reg("text_stats") {
            each { f, _ ->
                val st = TextTools.stats(Conv.text(app, f))
                note("📊 ${f.name}\nСлов: ${st.words}\nЗнаков с пробелами: ${st.chars}\nЗнаков без пробелов: ${st.charsNoSpaces}\nПредложений: ${st.sentences}\nАбзацев: ${st.paragraphs}\n" +
                    "Страниц A4 (1800 знаков): ${"%.1f".format(st.pagesA4)}\nЧтение: ~${"%.0f".format(Math.ceil(st.readMinutes))} мин, вслух: ~${"%.0f".format(Math.ceil(st.speakMinutes))} мин\n" +
                    "Частые слова: ${st.topWords.take(8).joinToString { "${it.first} (${it.second})" }}\n")
            }
        }

        Tools.reg("text_similarity") {
            val fs = need(2)
            val texts = fs.map { it.name to Conv.text(app, it) }
            for (i in texts.indices) for (j in i + 1 until texts.size) note("${texts[i].first} ↔ ${texts[j].first}: совпадение ${"%.0f".format(TextTools.percentSame(texts[i].second, texts[j].second))}%")
            val same = TextTools.similarity(texts)
            note(if (same.isEmpty()) "Одинаковых предложений нет." else "Одинаковых предложений: ${same.size}")
            if (same.isNotEmpty()) {
                val rows = listOf(listOf("Предложение", "Где встречается", "Раз")) + same.map { listOf(it.first, it.second, it.third) }
                Xlsx.write(Workbook.ofRows(rows, "Совпадения"), add(outFile("Одинаковый текст", "xlsx")))
            }
        }

        // ── данные
        Tools.reg("data_clean") {
            each { f, _ ->
                val rows = Extract.workbook(f).sheets.first().rows()
                val rep = Data.clean(rows, trim = b("trim"), dropEmpty = b("empty"), dropDupes = b("dupes"))
                var fixedNums = 0
                val res = if (b("numbers")) rep.rows.mapIndexed { ri, r -> if (ri == 0) r else r.map { v ->
                    val t = v.trim(); val n = Xlsx.toNumber(t)
                    if (n != null && t != Xlsx.fmtNum(n) && !t.startsWith("0") && t.length < 18) { fixedNums++; Xlsx.fmtNum(n) } else v } } else rep.rows
                val o = outFile(f.nameWithoutExtension + " (чистая)", if (Conv.ext(f) == "csv") "csv" else "xlsx")
                Conv.writeWorkbook(Workbook.ofRows(res), o); add(o)
                note("${f.name}: убрано пустых строк ${rep.removedEmpty}, дублей ${rep.removedDupes}, поправлено пробелов ${rep.trimmed}, чисел ${fixedNums}")
            }
        }

        Tools.reg("data_merge") {
            val fs = need(2)
            val tables = fs.flatMap { f -> Extract.workbook(f).sheets.map { s -> (if (Extract.workbook(f).sheets.size > 1) "${f.nameWithoutExtension}/${s.name}" else f.nameWithoutExtension) to s.rows() } }
            val rows = Data.merge(tables, b("source"))
            Xlsx.write(Workbook.ofRows(rows, "Вместе"), add(outFile("Объединённая таблица", "xlsx")))
            note("Строк: ${rows.size - 1}, столбцов: ${rows.firstOrNull()?.size ?: 0}")
        }

        Tools.reg("data_split") {
            each { f, _ ->
                val rows = Extract.workbook(f).sheets.first().rows()
                val byCol = s("mode").startsWith("По столб")
                val parts = if (byCol) Data.split(rows, col(rows, s("value")), 0) else Data.split(rows, null, s("value").filter { it.isDigit() }.toIntOrNull() ?: fail("Укажите число строк"))
                if (parts.size > 300) fail("Получится ${parts.size} файлов — слишком много. Выберите другой столбец.")
                parts.forEach { (name, r) -> Xlsx.write(Workbook.ofRows(r, name.take(31)), add(outFile("${f.nameWithoutExtension} — $name", "xlsx"))) }
                note("Частей: ${parts.size}")
            }
        }

        Tools.reg("data_convert") {
            val to = s("format").lowercase()
            each { f, _ ->
                if (Conv.ext(f) == to) fail("Файл уже в формате $to")
                Conv.writeWorkbook(Extract.workbook(f), add(outFile(f.nameWithoutExtension, to)))
            }
        }

        Tools.reg("web_tables") {
            val url = s("url").trim().ifBlank { fail("Вставьте адрес страницы") }
            progress(0.2f, "Загружаю страницу")
            val html = Net.fetch(url)
            val jd = org.jsoup.Jsoup.parse(html)
            val tables = jd.select("table")
            if (tables.isEmpty()) fail("На странице нет таблиц")
            val wb = Workbook(mutableListOf())
            tables.take(30).forEachIndexed { i, t ->
                val rows = t.select("tr").map { tr -> tr.select("th,td").map { it.text().trim() } }.filter { it.isNotEmpty() }
                if (rows.size >= 2) wb.sheets += Sheet("Таблица ${i + 1}").apply { setRows(rows, boldHeader = true) }
            }
            if (wb.sheets.isEmpty()) fail("Таблицы на странице пустые")
            val title = jd.title().ifBlank { "Таблицы с сайта" }.take(60)
            Xlsx.write(wb, add(outFile(title, "xlsx")))
            note("Таблиц: ${wb.sheets.size}")
        }

        // ── поиск в файлах
        Tools.reg("file_search") {
            val q = s("query").trim().ifBlank { fail("Впишите, что искать") }
            val pool = files.ifEmpty {
                ru.officestudio.app.History.items.flatMap { it.files } + (Files_inDir(app))
            }.filter { Conv.ext(it) in ru.officestudio.core.Catalog.TEXTY }.distinctBy { it.absolutePath }
            if (pool.isEmpty()) fail("Добавьте файлы, в которых искать")
            var found = 0
            pool.forEachIndexed { i, f ->
                progress(i.toFloat() / pool.size, f.name)
                val t = runCatching { Conv.text(app, f, ocrIfEmpty = false) }.getOrNull() ?: return@forEachIndexed
                val hits = Regex(Regex.escape(q), RegexOption.IGNORE_CASE).findAll(t).toList()
                if (hits.isEmpty()) return@forEachIndexed
                found++
                note("📄 ${f.name} — совпадений ${hits.size}")
                hits.take(3).forEach { m -> val a = (m.range.first - 50).coerceAtLeast(0); val e = (m.range.last + 50).coerceAtMost(t.length - 1)
                    note("   …" + t.substring(a, e + 1).replace('\n', ' ') + "…") }
                add(f)
            }
            if (found == 0) note("«$q» не найдено в ${pool.size} файлах")
        }

    }

    private fun Files_inDir(c: android.content.Context): List<File> = ru.officestudio.app.Files.inDir(c).walkTopDown().filter { it.isFile }.toList()
}
