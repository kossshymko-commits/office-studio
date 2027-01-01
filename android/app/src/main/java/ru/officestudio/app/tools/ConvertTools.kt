package ru.officestudio.app.tools

import ru.officestudio.app.ToolError
import ru.officestudio.app.engine.Images
import ru.officestudio.app.engine.Ocr
import ru.officestudio.app.engine.PdfTools
import ru.officestudio.app.engine.Render
import ru.officestudio.app.fail
import ru.officestudio.core.Align
import ru.officestudio.core.Catalog
import ru.officestudio.core.Data
import ru.officestudio.core.Doc
import ru.officestudio.core.Docx
import ru.officestudio.core.Extract
import ru.officestudio.core.PStyle
import ru.officestudio.core.Para
import ru.officestudio.core.Sheet
import ru.officestudio.core.Workbook
import ru.officestudio.core.Xlsx

object ConvertTools {
    fun register() {
        Tools.reg("office_to_pdf") {
            each { f, _ ->
                if (Conv.isPdf(f)) fail("Это уже PDF")
                add(Conv.toPdf(f, outFile(f.nameWithoutExtension, "pdf")))
            }
        }

        Tools.reg("pdf_to_word") {
            each { f, _ ->
                val pages = PdfTools.text(f)
                val doc = Doc(title = f.nameWithoutExtension)
                val useOcr = b("ocr")
                var ocrPages = 0
                val empty = pages.map { it.trim().length < 20 }
                if (useOcr && empty.any { it }) {
                    PdfTools.render(f, 220) { i, n, bmp ->
                        progress(i.toFloat() / n, "Страница ${i + 1} из $n")
                        val t = if (empty[i]) { ocrPages++; Ocr.text(app, bmp) } else pages[i]
                        addPage(doc, t, i > 0)
                        bmp.recycle()
                    }
                } else pages.forEachIndexed { i, t -> addPage(doc, t, i > 0) }
                if (ocrPages > 0) note("Распознано страниц-сканов: $ocrPages")
                Docx.write(doc, add(outFile(f.nameWithoutExtension, "docx")))
            }
        }

        Tools.reg("pdf_to_excel") {
            each { f, _ ->
                val pages = PdfTools.text(f)
                if (pages.all { it.isBlank() }) fail("В PDF нет текста — это скан. Сначала «Распознать текст».")
                val wb = Workbook(mutableListOf())
                pages.forEachIndexed { i, t ->
                    val rows = t.lines().filter { it.isNotBlank() }.map { line ->
                        // столбцы — по двум и более пробелам или табуляции
                        line.trim().split(Regex("\\t+|\\s{2,}")).map { it.trim() }
                    }
                    if (rows.isNotEmpty()) wb.sheets += Sheet("Стр. ${i + 1}").apply { setRows(rows) }
                }
                if (wb.sheets.isEmpty()) wb.sheets += Sheet("Лист1")
                Xlsx.write(wb, add(outFile(f.nameWithoutExtension, "xlsx")))
            }
        }

        Tools.reg("images_to_pdf") {
            val fs = need().filter { Conv.isImage(it) }
            if (fs.isEmpty()) fail("Добавьте картинки")
            val page = s("page"); val fit = s("fit")
            val out = outFile(if (fs.size == 1) fs[0].nameWithoutExtension else "Картинки (${fs.size})", "pdf")
            Render.imagesToPdf(fs, out, byImage = page.startsWith("По"), margin = when { fit.startsWith("Без") -> 0; fit.startsWith("Больш") -> 2; else -> 1 },
                letter = page == "Letter") { i -> progress(i.toFloat() / fs.size, fs[i].name) }
            add(out)
        }

        Tools.reg("pdf_to_images") {
            val png = s("format") == "PNG"
            val dpi = s("dpi").filter { it.isDigit() }.toIntOrNull() ?: 150
            each { f, _ ->
                PdfTools.render(f, dpi) { i, n, b ->
                    progress(i.toFloat() / n, "Страница ${i + 1} из $n")
                    Images.save(b, add(outFile("${f.nameWithoutExtension} — стр. ${i + 1}", if (png) "png" else "jpg")), 92)
                    b.recycle()
                }
            }
        }

        Tools.reg("office_any") {
            val to = s("format").lowercase()
            each { f, _ ->
                val from = Conv.ext(f)
                if (from == to) fail("Файл уже в формате .$to")
                val out = outFile(f.nameWithoutExtension, to)
                when {
                    to == "pdf" -> Conv.toPdf(f, out)
                    to in setOf("xlsx", "ods", "csv") -> Conv.writeWorkbook(if (Conv.isSheet(f)) Extract.workbook(f) else tablesOf(Conv.doc(app, f)), out)
                    to == "pptx" -> Conv.writeDeck(if (Conv.isSlides(f)) Extract.deck(f) else ru.officestudio.core.Deck.fromDoc(Conv.doc(app, f)), out)
                    Conv.isSheet(f) -> Conv.writeWorkbook(Extract.workbook(f), out)
                    Conv.isSlides(f) -> Conv.writeDeck(Extract.deck(f), out)
                    else -> Conv.writeDoc(Conv.doc(app, f), out)
                }
                add(out)
            }
        }

        Tools.reg("to_txt") {
            each { f, _ -> add(outFile(f.nameWithoutExtension, "txt").apply { writeText(Conv.text(app, f) { progress(it) }) }) }
        }

        Tools.reg("txt_to_word") {
            each { f, _ ->
                val doc = Doc.fromText(Data.readText(f), markdown = true)
                doc.defaultFont = s("font"); doc.defaultSizePt = s("size").toFloatOrNull() ?: 14f
                doc.paragraphs.filter { it.style == PStyle.NORMAL }.forEach { it.firstIndentCm = 1.25f; it.align = Align.JUSTIFY; it.lineSpacing = 1.15f }
                Docx.write(doc, add(outFile(f.nameWithoutExtension, "docx")))
            }
        }

        Tools.reg("excel_csv") {
            each { f, _ ->
                if (Conv.ext(f) in setOf("csv", "tsv")) {
                    Xlsx.write(Extract.workbook(f), add(outFile(f.nameWithoutExtension, "xlsx")))
                } else {
                    val wb = Extract.workbook(f)
                    for (s in wb.sheets) {
                        val rows = s.rows(); if (rows.isEmpty()) continue
                        add(outFile(if (wb.sheets.size > 1) "${f.nameWithoutExtension} — ${s.name}" else f.nameWithoutExtension, "csv").apply { writeText("\uFEFF" + Data.toCsv(rows)) })
                    }
                }
            }
        }
    }

    fun addPage(doc: Doc, text: String, pageBreak: Boolean) {
        if (pageBreak) doc.blocks += ru.officestudio.core.PageBreak
        val paras = text.replace("\r", "").split(Regex("\\n\\s*\\n"))
        for (p in paras) {
            val t = p.trim().replace(Regex("(\\p{L})-\\n(\\p{Ll})"), "$1$2").replace(Regex("\\n(?=\\p{Ll})"), " ")
            if (t.isEmpty()) continue
            for (line in t.split('\n')) if (line.isNotBlank()) doc.blocks += Para.of(line.trim())
        }
    }

    /** Таблицы документа → книга Excel (или текст по строкам). */
    fun tablesOf(doc: Doc): Workbook {
        val tables = doc.blocks.filterIsInstance<ru.officestudio.core.Table>()
        if (tables.isEmpty()) return Workbook.ofRows(doc.plainText().lines().filter { it.isNotBlank() }.map { listOf(it) }, boldHeader = false)
        val wb = Workbook(mutableListOf())
        tables.forEachIndexed { i, t -> wb.sheets += Sheet("Таблица ${i + 1}").apply { setRows(t.rows, boldHeader = t.header) } }
        return wb
    }

}
