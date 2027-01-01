package ru.officestudio.app.tools

import android.content.Context
import ru.officestudio.app.RunCtx
import ru.officestudio.app.ToolError
import ru.officestudio.app.engine.Images
import ru.officestudio.app.engine.Ocr
import ru.officestudio.app.engine.PdfTools
import ru.officestudio.app.engine.Render
import ru.officestudio.core.Catalog
import ru.officestudio.core.Data
import ru.officestudio.core.Deck
import ru.officestudio.core.Doc
import ru.officestudio.core.Docx
import ru.officestudio.core.Ebook
import ru.officestudio.core.Extract
import ru.officestudio.core.HtmlDoc
import ru.officestudio.core.Odf
import ru.officestudio.core.Pptx
import ru.officestudio.core.Rtf
import ru.officestudio.core.Workbook
import ru.officestudio.core.Xlsx
import java.io.File

typealias Runner = suspend RunCtx.() -> Unit

object Tools {
    private val map = HashMap<String, Runner>()
    fun reg(id: String, r: Runner) { map[id] = r }

    init {
        ConvertTools.register()
        PdfToolset.register()
        OfficeTools.register()
        MediaTools.register()
        MoreTools.register()
    }

    fun runner(id: String): Runner? = map[id]
    fun missing(): List<String> = Catalog.tools.filter { it.screen == null && it.id !in map }.map { it.id }
}

/** Общие преобразования. */
object Conv {
    fun ext(f: File) = f.extension.lowercase()
    fun isPdf(f: File) = ext(f) == "pdf"
    fun isImage(f: File) = ext(f) in Catalog.IMG
    fun isSheet(f: File) = ext(f) in Catalog.SHEETS || ext(f) in setOf("json", "xml")
    fun isSlides(f: File) = ext(f) in Catalog.SLIDES

    /** Любой документ → PDF (PDF отдаётся как есть). */
    fun toPdf(f: File, out: File): File {
        when {
            isPdf(f) -> return f
            isImage(f) -> Render.imagesToPdf(listOf(f), out, byImage = false, margin = 1)
            isSheet(f) -> Render.workbookToPdf(Extract.workbook(f), out)
            isSlides(f) -> Render.deckToPdf(Extract.deck(f), out)
            else -> Render.docToPdf(Extract.doc(f), out)
        }
        return out
    }

    fun writeDoc(doc: Doc, out: File) {
        when (ext(out)) {
            "docx" -> Docx.write(doc, out)
            "pdf" -> Render.docToPdf(doc, out)
            "odt" -> Odf.writeOdt(doc, out)
            "rtf" -> Rtf.write(doc, out)
            "txt" -> out.writeText(doc.plainText())
            "md" -> out.writeText(HtmlDoc.toMarkdown(doc))
            "html", "htm" -> out.writeText(HtmlDoc.write(doc))
            "epub" -> Ebook.writeEpub(ru.officestudio.core.Book.fromDoc(doc, out.nameWithoutExtension), out)
            "fb2" -> Ebook.writeFb2(ru.officestudio.core.Book.fromDoc(doc, out.nameWithoutExtension), out)
            else -> throw ToolError("Не умею сохранять в .${ext(out)}")
        }
    }

    fun writeWorkbook(wb: Workbook, out: File) {
        when (ext(out)) {
            "xlsx" -> Xlsx.write(wb, out)
            "ods" -> Odf.writeOds(wb, out)
            "csv" -> out.writeText("\uFEFF" + Data.toCsv(wb.sheets.first().rows()))
            "tsv" -> out.writeText(wb.sheets.first().rows().joinToString("\n") { it.joinToString("\t") })
            "json" -> out.writeText(Data.rowsToJson(wb.sheets.first().rows()))
            "xml" -> out.writeText(Data.rowsToXml(wb.sheets.first().rows()))
            "pdf" -> Render.workbookToPdf(wb, out)
            "docx", "odt", "html", "txt", "md", "rtf" -> writeDoc(Doc().apply { wb.sheets.forEach { s -> if (wb.sheets.size > 1) blocks += ru.officestudio.core.Para.of(s.name, ru.officestudio.core.PStyle.H2); blocks += ru.officestudio.core.Table(s.rows().map { it.toMutableList() }.toMutableList()) } }, out)
            else -> throw ToolError("Не умею сохранять таблицу в .${ext(out)}")
        }
    }

    fun writeDeck(d: Deck, out: File) {
        when (ext(out)) {
            "pptx" -> Pptx.write(d, out)
            "pdf" -> Render.deckToPdf(d, out)
            else -> writeDoc(Doc().apply { d.slides.forEach { s -> blocks += ru.officestudio.core.Para.of(s.title, ru.officestudio.core.PStyle.H2); s.bullets.forEach { blocks += ru.officestudio.core.Para.of(it, ru.officestudio.core.PStyle.BULLET) } } }, out)
        }
    }

    /** Текст любого файла; для сканов и картинок — распознавание. */
    fun text(c: Context, f: File, ocrIfEmpty: Boolean = true, progress: (Float) -> Unit = {}): String {
        return when {
            isPdf(f) -> {
                val pages = PdfTools.text(f)
                val t = pages.joinToString("\n\n").trim()
                if (t.length >= 20 || !ocrIfEmpty) t else {
                    val sb = StringBuilder()
                    PdfTools.render(f, 200) { i, n, b -> progress(i.toFloat() / n); sb.append(Ocr.text(c, b)).append("\n\n"); b.recycle() }
                    sb.toString().trim()
                }
            }
            isImage(f) -> { val b = Images.load(f, 3000) ?: throw ToolError("Не удалось открыть картинку"); Ocr.text(c, b).also { b.recycle() } }
            else -> Extract.text(f)
        }
    }

    /** Документ из файла; PDF — по тексту страниц. */
    fun doc(c: Context, f: File): Doc = when {
        isPdf(f) || isImage(f) -> Doc.fromText(text(c, f), markdown = false).apply { title = f.nameWithoutExtension }
        else -> Extract.doc(f)
    }
}
