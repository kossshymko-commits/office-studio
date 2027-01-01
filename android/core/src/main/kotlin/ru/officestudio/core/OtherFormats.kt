package ru.officestudio.core

import org.jsoup.Jsoup
import org.jsoup.nodes.Element
import org.jsoup.nodes.Node
import org.jsoup.nodes.TextNode
import org.xmlpull.v1.XmlPullParser
import java.io.File
import java.nio.charset.Charset

/** OpenDocument (LibreOffice): .odt, .ods, .odp — чтение и простая запись. */
object Odf {
    fun readOdt(file: File): Doc = ZipIn(file).use { z ->
        val doc = Doc()
        val xml = z.bytes("content.xml") ?: return doc
        val p = Xml.parser(xml)
        var para: Para? = null
        var inList = 0
        var table: Table? = null; var row: MutableList<String>? = null; var cell: StringBuilder? = null
        var ev = p.eventType
        while (ev != XmlPullParser.END_DOCUMENT) {
            when (ev) {
                XmlPullParser.START_TAG -> when (Xml.local(p.name)) {
                    "h" -> if (cell == null) para = Para(style = when (Xml.a(p, "text:outline-level")) { "1" -> PStyle.H1; "2" -> PStyle.H2; else -> PStyle.H3 })
                    "p" -> if (cell == null) para = Para(style = if (inList > 0) PStyle.BULLET else PStyle.NORMAL)
                    "list" -> inList++
                    "table" -> table = Table()
                    "table-row" -> row = mutableListOf()
                    "table-cell" -> cell = StringBuilder()
                    "tab" -> (para?.runs?.lastOrNull())?.let { it.text += "\t" } ?: para?.runs?.add(Run("\t"))
                    "line-break" -> para?.runs?.add(Run("\n"))
                    "s" -> para?.runs?.add(Run(" ".repeat(Xml.a(p, "text:c")?.toIntOrNull() ?: 1)))
                    "image" -> {
                        val href = Xml.a(p, "xlink:href")
                        if (href != null && table == null) z.bytes(href)?.let { b -> val (w, h) = imageSize(b); doc.blocks += Image(b, href.substringAfterLast('.', "png"), w, h) }
                    }
                }
                XmlPullParser.TEXT -> {
                    if (cell != null) cell!!.append(p.text)
                    else para?.runs?.add(Run(p.text))
                }
                XmlPullParser.END_TAG -> when (Xml.local(p.name)) {
                    "h", "p" -> if (cell != null) cell!!.append('\n') else { para?.let { doc.blocks += it }; para = null }
                    "list" -> inList--
                    "table-cell" -> { row?.add(cell.toString().trim()); cell = null }
                    "table-row" -> { row?.let { table?.rows?.add(it) }; row = null }
                    "table" -> { table?.let { doc.blocks += it }; table = null }
                }
            }
            ev = p.next()
        }
        doc
    }

    fun readOds(file: File): Workbook = ZipIn(file).use { z ->
        val wb = Workbook(mutableListOf())
        val xml = z.bytes("content.xml") ?: return Workbook()
        val p = Xml.parser(xml)
        var sheet: Sheet? = null
        var r = 0; var c = 0
        var cell: StringBuilder? = null; var cellVal: String? = null; var repeat = 1; var formula: String? = null
        var rowRepeat = 1
        var ev = p.eventType
        while (ev != XmlPullParser.END_DOCUMENT) {
            when (ev) {
                XmlPullParser.START_TAG -> when (Xml.local(p.name)) {
                    "table" -> { sheet = Sheet(Xml.a(p, "table:name") ?: "Лист${wb.sheets.size + 1}"); wb.sheets += sheet!!; r = 0 }
                    "table-row" -> { c = 0; rowRepeat = (Xml.a(p, "table:number-rows-repeated")?.toIntOrNull() ?: 1).coerceAtMost(1000) }
                    "table-cell", "covered-table-cell" -> {
                        cell = StringBuilder()
                        val type = Xml.a(p, "office:value-type")
                        cellVal = when (type) { "float", "percentage", "currency" -> Xml.a(p, "office:value"); "date" -> Xml.a(p, "office:date-value"); else -> null }
                        formula = Xml.a(p, "table:formula")?.let { f -> "=" + f.substringAfter(':').removePrefix("=").replace(Regex("\\[\\.?([A-Z]+\\d+)(?::\\.?([A-Z]+\\d+))?]")) { m -> if (m.groupValues[2].isNotEmpty()) "${m.groupValues[1]}:${m.groupValues[2]}" else m.groupValues[1] } }
                        repeat = (Xml.a(p, "table:number-columns-repeated")?.toIntOrNull() ?: 1).coerceAtMost(200)
                    }
                }
                XmlPullParser.TEXT -> cell?.append(p.text)
                XmlPullParser.END_TAG -> when (Xml.local(p.name)) {
                    "p" -> cell?.append('\n')
                    "table-cell", "covered-table-cell" -> {
                        val v = (cellVal?.let { Xlsx.toNumber(it)?.let { n -> Xlsx.fmtNum(n) } ?: it } ?: cell.toString().trimEnd('\n'))
                        if (v.isNotEmpty() || formula != null) for (k in 0 until repeat) sheet?.set(r, c + k, v, formula)
                        c += repeat; cell = null
                    }
                    "table-row" -> {
                        if (rowRepeat > 1 && sheet != null) {
                            val src = (0..c).map { sheet!!.get(r, it) }
                            if (src.any { it != null }) for (k in 1 until rowRepeat) src.forEachIndexed { ci, cl -> cl?.let { sheet!!.set(r + k, ci, it.value, it.formula) } }
                        }
                        r += rowRepeat
                    }
                }
            }
            ev = p.next()
        }
        if (wb.sheets.isEmpty()) wb.sheets += Sheet("Лист1")
        wb
    }

    fun readOdp(file: File): Deck = ZipIn(file).use { z ->
        val deck = Deck()
        val xml = z.bytes("content.xml") ?: return deck
        val p = Xml.parser(xml)
        var slide: Slide? = null; var para: StringBuilder? = null
        var ev = p.eventType
        while (ev != XmlPullParser.END_DOCUMENT) {
            when (ev) {
                XmlPullParser.START_TAG -> when (Xml.local(p.name)) {
                    "page" -> { slide = Slide(); deck.slides += slide!! }
                    "p", "h" -> para = StringBuilder()
                    "image" -> Xml.a(p, "xlink:href")?.let { h -> if (slide?.image == null) z.bytes(h)?.let { slide?.image = it; slide?.imageExt = h.substringAfterLast('.') } }
                }
                XmlPullParser.TEXT -> para?.append(p.text)
                XmlPullParser.END_TAG -> when (Xml.local(p.name)) {
                    "p", "h" -> { val t = para?.toString()?.trim() ?: ""; if (t.isNotEmpty()) slide?.let { if (it.title.isEmpty()) it.title = t else it.bullets += t }; para = null }
                }
            }
            ev = p.next()
        }
        deck
    }

    private const val MANIFEST_HEAD = """<?xml version="1.0" encoding="UTF-8"?>
<manifest:manifest xmlns:manifest="urn:oasis:names:tc:opendocument:xmlns:manifest:1.0" manifest:version="1.2"><manifest:file-entry manifest:full-path="/" manifest:media-type="MIME"/><manifest:file-entry manifest:full-path="content.xml" manifest:media-type="text/xml"/><manifest:file-entry manifest:full-path="styles.xml" manifest:media-type="text/xml"/>"""

    private const val NS = """xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0" xmlns:style="urn:oasis:names:tc:opendocument:xmlns:style:1.0" xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0" xmlns:table="urn:oasis:names:tc:opendocument:xmlns:table:1.0" xmlns:fo="urn:oasis:names:tc:opendocument:xmlns:xsl-fo-compatible:1.0" office:version="1.2""""

    fun writeOdt(doc: Doc, file: File) {
        val body = StringBuilder()
        for (b in doc.blocks) when (b) {
            is Para -> {
                val inner = b.runs.joinToString("") { r ->
                    val t = Xml.esc(r.text).replace("\t", "<text:tab/>").replace("\n", "<text:line-break/>")
                    when { r.bold && r.italic -> "<text:span text:style-name=\"BI\">$t</text:span>"; r.bold -> "<text:span text:style-name=\"B\">$t</text:span>"; r.italic -> "<text:span text:style-name=\"I\">$t</text:span>"; else -> t }
                }
                when (b.style) {
                    PStyle.TITLE, PStyle.H1 -> body.append("<text:h text:style-name=\"Heading_20_1\" text:outline-level=\"1\">$inner</text:h>")
                    PStyle.H2 -> body.append("<text:h text:style-name=\"Heading_20_2\" text:outline-level=\"2\">$inner</text:h>")
                    PStyle.H3 -> body.append("<text:h text:style-name=\"Heading_20_3\" text:outline-level=\"3\">$inner</text:h>")
                    PStyle.BULLET, PStyle.NUMBERED -> body.append("<text:list><text:list-item><text:p>$inner</text:p></text:list-item></text:list>")
                    else -> body.append("<text:p text:style-name=\"${if (b.align == Align.CENTER) "C" else if (b.align == Align.JUSTIFY) "J" else "Standard"}\">$inner</text:p>")
                }
            }
            is Table -> {
                val cols = b.rows.maxOfOrNull { it.size } ?: 1
                body.append("<table:table table:name=\"Таблица\"><table:table-column table:number-columns-repeated=\"$cols\"/>")
                for (r in b.rows) { body.append("<table:table-row>"); for (c in 0 until cols) body.append("<table:table-cell office:value-type=\"string\"><text:p>${Xml.esc(r.getOrElse(c) { "" })}</text:p></table:table-cell>"); body.append("</table:table-row>") }
                body.append("</table:table>")
            }
            PageBreak -> body.append("<text:p text:style-name=\"PB\"/>")
            is Image -> {}
        }
        val content = """<?xml version="1.0" encoding="UTF-8"?>
<office:document-content $NS><office:automatic-styles><style:style style:name="B" style:family="text"><style:text-properties fo:font-weight="bold"/></style:style><style:style style:name="I" style:family="text"><style:text-properties fo:font-style="italic"/></style:style><style:style style:name="BI" style:family="text"><style:text-properties fo:font-weight="bold" fo:font-style="italic"/></style:style><style:style style:name="C" style:family="paragraph"><style:paragraph-properties fo:text-align="center"/></style:style><style:style style:name="J" style:family="paragraph"><style:paragraph-properties fo:text-align="justify"/></style:style><style:style style:name="PB" style:family="paragraph"><style:paragraph-properties fo:break-before="page"/></style:style></office:automatic-styles><office:body><office:text>$body</office:text></office:body></office:document-content>"""
        val styles = """<?xml version="1.0" encoding="UTF-8"?>
<office:document-styles $NS><office:styles><style:default-style style:family="paragraph"><style:text-properties style:font-name="${Xml.esc(doc.defaultFont)}" fo:font-family="${Xml.esc(doc.defaultFont)}" fo:font-size="${doc.defaultSizePt}pt"/></style:default-style><style:style style:name="Standard" style:family="paragraph"/><style:style style:name="Heading_20_1" style:display-name="Heading 1" style:family="paragraph"><style:text-properties fo:font-size="150%" fo:font-weight="bold"/></style:style><style:style style:name="Heading_20_2" style:display-name="Heading 2" style:family="paragraph"><style:text-properties fo:font-size="130%" fo:font-weight="bold"/></style:style><style:style style:name="Heading_20_3" style:display-name="Heading 3" style:family="paragraph"><style:text-properties fo:font-size="115%" fo:font-weight="bold"/></style:style></office:styles></office:document-styles>"""
        writePackage(file, "application/vnd.oasis.opendocument.text", content, styles)
    }

    fun writeOds(wb: Workbook, file: File) {
        val body = StringBuilder()
        for (s in wb.sheets) {
            body.append("<table:table table:name=\"${Xml.esc(s.name)}\">")
            val mc = s.maxCol.coerceAtLeast(0)
            body.append("<table:table-column table:number-columns-repeated=\"${mc + 1}\"/>")
            for (r in 0..s.maxRow) {
                body.append("<table:table-row>")
                for (c in 0..mc) {
                    val cell = s.get(r, c)
                    val v = cell?.value ?: ""
                    val n = Xlsx.toNumber(v)
                    val f = cell?.formula?.let { " table:formula=\"of:=${Xml.esc(Formula.toExcel(it).replace(Regex("([A-Z]+\\d+):([A-Z]+\\d+)"), "[.$1:.$2]").replace(Regex("(?<![.:A-Z])([A-Z]{1,3}\\d+)(?![\\d:])"), "[.$1]"))}\"" } ?: ""
                    if (n != null) body.append("<table:table-cell$f office:value-type=\"float\" office:value=\"${Xlsx.fmtNum(n)}\"><text:p>${Xml.esc(v)}</text:p></table:table-cell>")
                    else body.append("<table:table-cell$f office:value-type=\"string\"><text:p>${Xml.esc(v)}</text:p></table:table-cell>")
                }
                body.append("</table:table-row>")
            }
            body.append("</table:table>")
        }
        val content = """<?xml version="1.0" encoding="UTF-8"?>
<office:document-content $NS><office:body><office:spreadsheet>$body</office:spreadsheet></office:body></office:document-content>"""
        val styles = """<?xml version="1.0" encoding="UTF-8"?>
<office:document-styles $NS><office:styles/></office:document-styles>"""
        writePackage(file, "application/vnd.oasis.opendocument.spreadsheet", content, styles)
    }

    private fun writePackage(file: File, mime: String, content: String, styles: String) {
        file.parentFile?.mkdirs()
        ZipOut(file).use { z ->
            z.put("mimetype", mime.toByteArray(), store = true)
            z.put("META-INF/manifest.xml", MANIFEST_HEAD.replace("MIME", mime) + "</manifest:manifest>")
            z.put("content.xml", content)
            z.put("styles.xml", styles)
        }
    }
}

/** RTF: извлечение текста и простая запись. */
object Rtf {
    fun readText(file: File): String = toText(String(file.readBytes(), Charsets.ISO_8859_1))

    fun toText(rtf: String): String {
        val out = StringBuilder()
        var i = 0
        var charset: Charset = Charset.forName("windows-1251")
        val stack = ArrayDeque<Boolean>()   // пропускать ли группу
        var skip = false
        var uc = 1
        var pendingSkip = 0
        val bytes = java.io.ByteArrayOutputStream()
        fun flushBytes() { if (bytes.size() > 0) { if (!skip) out.append(String(bytes.toByteArray(), charset)); bytes.reset() } }
        while (i < rtf.length) {
            val ch = rtf[i]
            when (ch) {
                '{' -> { flushBytes(); stack.addLast(skip); i++ }
                '}' -> { flushBytes(); skip = stack.removeLastOrNull() ?: false; i++ }
                '\\' -> {
                    if (i + 1 >= rtf.length) { i++; continue }
                    val n = rtf[i + 1]
                    if (n == '\'') {
                        val hex = rtf.substring(i + 2, minOf(rtf.length, i + 4))
                        if (pendingSkip > 0) pendingSkip-- else hex.toIntOrNull(16)?.let { bytes.write(it) }
                        i += 4; continue
                    }
                    if (!n.isLetter()) {
                        flushBytes()
                        if (n == '*') skip = true
                        else if (!skip && (n == '\\' || n == '{' || n == '}')) out.append(n)
                        else if (!skip && n == '~') out.append('\u00A0')
                        i += 2; continue
                    }
                    var j = i + 1
                    while (j < rtf.length && rtf[j].isLetter()) j++
                    val word = rtf.substring(i + 1, j)
                    var k = j
                    if (k < rtf.length && (rtf[k] == '-' || rtf[k].isDigit())) { k++; while (k < rtf.length && rtf[k].isDigit()) k++ }
                    val param = rtf.substring(j, k).toIntOrNull()
                    if (k < rtf.length && rtf[k] == ' ') k++
                    flushBytes()
                    when (word) {
                        "par", "line", "sect", "row" -> if (!skip) out.append('\n')
                        "tab", "cell" -> if (!skip) out.append('\t')
                        "u" -> if (!skip && param != null) { out.append((if (param < 0) param + 65536 else param).toChar()); pendingSkip = uc }
                        "uc" -> uc = param ?: 1
                        "ansicpg" -> param?.let { runCatching { charset = Charset.forName("windows-$it") } }
                        "fonttbl", "colortbl", "stylesheet", "info", "pict", "header", "footer", "object", "themedata", "datastore", "latentstyles", "xmlnstbl", "listtable", "listoverridetable", "rsidtbl", "generator" -> skip = true
                    }
                    i = k
                }
                '\r', '\n' -> i++
                else -> {
                    if (pendingSkip > 0) { pendingSkip--; i++; continue }
                    flushBytes(); if (!skip) out.append(ch); i++
                }
            }
        }
        flushBytes()
        return out.toString().replace(Regex("\n{3,}"), "\n\n").trim() + "\n"
    }

    fun write(doc: Doc, file: File) {
        val sb = StringBuilder("{\\rtf1\\ansi\\ansicpg1251\\deff0{\\fonttbl{\\f0 Times New Roman;}}\\fs${(doc.defaultSizePt * 2).toInt()}\n")
        fun esc(s: String) = buildString {
            for (c in s) when {
                c == '\\' || c == '{' || c == '}' -> append('\\').append(c)
                c == '\n' -> append("\\line ")
                c == '\t' -> append("\\tab ")
                c.code > 127 -> append("\\u").append(if (c.code > 32767) c.code - 65536 else c.code).append('?')
                else -> append(c)
            }
        }
        for (b in doc.blocks) when (b) {
            is Para -> {
                sb.append("\\pard")
                when (b.align) { Align.CENTER -> sb.append("\\qc"); Align.RIGHT -> sb.append("\\qr"); Align.JUSTIFY -> sb.append("\\qj"); else -> {} }
                sb.append(' ')
                if (b.style in listOf(PStyle.H1, PStyle.H2, PStyle.H3, PStyle.TITLE)) sb.append("{\\b\\fs${if (b.style == PStyle.H3) 30 else 36} ")
                if (b.style == PStyle.BULLET) sb.append("\\u8226? ")
                for (r in b.runs) {
                    val ctl = (if (r.bold) "\\b" else "") + (if (r.italic) "\\i" else "") + (if (r.underline) "\\ul" else "")
                    sb.append('{').append(ctl); if (ctl.isNotEmpty()) sb.append(' ')
                    sb.append(esc(r.text)).append('}')
                }
                if (b.style in listOf(PStyle.H1, PStyle.H2, PStyle.H3, PStyle.TITLE)) sb.append('}')
                sb.append("\\par\n")
            }
            is Table -> for (r in b.rows) sb.append("\\pard ").append(esc(r.joinToString("\t"))).append("\\par\n")
            PageBreak -> sb.append("\\page\n")
            is Image -> {}
        }
        sb.append('}')
        file.writeText(sb.toString(), Charsets.US_ASCII)
    }
}

/** HTML ↔ документ. */
object HtmlDoc {
    fun read(html: String, baseDir: File? = null): Doc {
        val d = Doc()
        val soup = Jsoup.parse(html)
        d.title = soup.title()
        val body = soup.body() ?: return d
        walk(body, d, baseDir)
        return d
    }

    private fun runsOf(e: Element): MutableList<Run> {
        val out = mutableListOf<Run>()
        fun rec(n: Node, b: Boolean, i: Boolean, u: Boolean) {
            when (n) {
                is TextNode -> { val t = n.text(); if (t.isNotEmpty()) out += Run(t, bold = b, italic = i, underline = u) }
                is Element -> {
                    if (n.tagName() == "br") { out += Run("\n"); return }
                    val nb = b || n.tagName() in setOf("b", "strong") || n.attr("style").contains("bold")
                    val ni = i || n.tagName() in setOf("i", "em")
                    val nu = u || n.tagName() == "u"
                    n.childNodes().forEach { rec(it, nb, ni, nu) }
                }
            }
        }
        e.childNodes().forEach { rec(it, false, false, false) }
        // склеить пробелы
        return out.ifEmpty { mutableListOf(Run(e.text())) }
    }

    private fun walk(e: Element, d: Doc, baseDir: File?) {
        for (c in e.children()) {
            when (c.tagName()) {
                "h1" -> d.blocks += Para(runsOf(c), PStyle.H1)
                "h2" -> d.blocks += Para(runsOf(c), PStyle.H2)
                "h3", "h4", "h5", "h6" -> d.blocks += Para(runsOf(c), PStyle.H3)
                "p" -> {
                    if (c.text().isNotBlank()) d.blocks += Para(runsOf(c), align = when (c.attr("align").ifEmpty { Regex("text-align:\\s*(\\w+)").find(c.attr("style"))?.groupValues?.get(1) ?: "" }) { "center" -> Align.CENTER; "right" -> Align.RIGHT; "justify" -> Align.JUSTIFY; else -> Align.LEFT })
                    c.select("img").forEach { img(it, d, baseDir) }
                }
                "ul" -> c.children().filter { it.tagName() == "li" }.forEach { d.blocks += Para(runsOf(it), PStyle.BULLET) }
                "ol" -> c.children().filter { it.tagName() == "li" }.forEach { d.blocks += Para(runsOf(it), PStyle.NUMBERED) }
                "blockquote" -> d.blocks += Para(runsOf(c), PStyle.QUOTE)
                "pre" -> c.wholeText().split('\n').forEach { d.blocks += Para(mutableListOf(Run(it)), PStyle.CODE) }
                "table" -> {
                    val t = Table()
                    c.select("tr").forEach { tr -> t.rows += tr.select("th,td").map { it.text() }.toMutableList() }
                    if (t.rows.isNotEmpty()) d.blocks += t
                }
                "img" -> img(c, d, baseDir)
                "hr" -> {}
                "script", "style", "nav", "noscript" -> {}
                else -> {
                    if (c.children().any { it.isBlock }) walk(c, d, baseDir)
                    else if (c.text().isNotBlank()) d.blocks += Para(runsOf(c))
                }
            }
        }
        // текст прямо в body без тегов
        if (e.tagName() == "body" && d.blocks.isEmpty() && e.text().isNotBlank()) d.blocks += Para(mutableListOf(Run(e.text())))
    }

    private fun img(e: Element, d: Doc, baseDir: File?) {
        val src = e.attr("src")
        val bytes = when {
            src.startsWith("data:image") -> runCatching { java.util.Base64.getDecoder().decode(src.substringAfter("base64,")) }.getOrNull()
            baseDir != null && src.isNotBlank() -> File(baseDir, java.net.URLDecoder.decode(src, "UTF-8")).takeIf { it.exists() }?.readBytes()
            else -> null
        } ?: return
        val (w, h) = imageSize(bytes)
        d.blocks += Image(bytes, if (bytes.size > 1 && bytes[0] == 0xFF.toByte()) "jpeg" else "png", w, h)
    }

    fun write(doc: Doc, dark: Boolean = false, embedImages: Boolean = true): String {
        val sb = StringBuilder("<!DOCTYPE html><html lang=\"ru\"><head><meta charset=\"utf-8\"><meta name=\"viewport\" content=\"width=device-width,initial-scale=1\"><title>${Xml.esc(doc.title)}</title><style>")
        sb.append("body{font-family:'Times New Roman',serif;font-size:17px;line-height:1.55;max-width:820px;margin:24px auto;padding:0 16px;")
        sb.append(if (dark) "background:#15171c;color:#e6e6e6}" else "background:#fff;color:#1b1b1b}")
        sb.append("table{border-collapse:collapse;margin:12px 0}td,th{border:1px solid #999;padding:4px 8px}img{max-width:100%}.c{text-align:center}.r{text-align:right}.j{text-align:justify}blockquote{color:#777;border-left:3px solid #aaa;margin:8px 0;padding-left:12px}</style></head><body>\n")
        var listOpen: String? = null
        fun closeList() { listOpen?.let { sb.append("</$it>\n") }; listOpen = null }
        for (b in doc.blocks) {
            when (b) {
                is Para -> {
                    val inner = b.runs.joinToString("") { r ->
                        var t = Xml.esc(r.text).replace("\n", "<br>")
                        if (r.bold) t = "<b>$t</b>"; if (r.italic) t = "<i>$t</i>"; if (r.underline) t = "<u>$t</u>"; if (r.strike) t = "<s>$t</s>"
                        r.color?.let { c -> t = "<span style=\"color:#${"%06X".format(c)}\">$t</span>" }
                        t
                    }
                    val cls = when (b.align) { Align.CENTER -> " class=\"c\""; Align.RIGHT -> " class=\"r\""; Align.JUSTIFY -> " class=\"j\""; else -> "" }
                    when (b.style) {
                        PStyle.BULLET, PStyle.NUMBERED -> {
                            val tag = if (b.style == PStyle.BULLET) "ul" else "ol"
                            if (listOpen != tag) { closeList(); sb.append("<$tag>"); listOpen = tag }
                            sb.append("<li>$inner</li>\n"); continue
                        }
                        else -> closeList()
                    }
                    when (b.style) {
                        PStyle.TITLE, PStyle.H1 -> sb.append("<h1$cls>$inner</h1>\n")
                        PStyle.H2 -> sb.append("<h2$cls>$inner</h2>\n")
                        PStyle.H3 -> sb.append("<h3$cls>$inner</h3>\n")
                        PStyle.QUOTE -> sb.append("<blockquote>$inner</blockquote>\n")
                        PStyle.CODE -> sb.append("<pre>$inner</pre>\n")
                        else -> sb.append("<p$cls>$inner</p>\n")
                    }
                }
                is Table -> {
                    closeList()
                    sb.append("<table>")
                    b.rows.forEachIndexed { i, r -> sb.append("<tr>"); r.forEach { c -> val tg = if (i == 0 && b.header) "th" else "td"; sb.append("<$tg>${Xml.esc(c).replace("\n", "<br>")}</$tg>") }; sb.append("</tr>") }
                    sb.append("</table>\n")
                }
                is Image -> { closeList(); if (embedImages) sb.append("<p class=\"c\"><img src=\"data:image/${if (b.ext.startsWith("jp")) "jpeg" else b.ext};base64,${java.util.Base64.getEncoder().encodeToString(b.bytes)}\"></p>\n") }
                PageBreak -> { closeList(); sb.append("<hr>\n") }
            }
        }
        closeList()
        sb.append("</body></html>")
        return sb.toString()
    }

    fun toMarkdown(doc: Doc): String {
        val sb = StringBuilder()
        var n = 0
        for (b in doc.blocks) {
            when (b) {
                is Para -> {
                    val t = b.runs.joinToString("") { r -> when { r.bold && r.text.isNotBlank() -> "**${r.text.trim()}** "; r.italic && r.text.isNotBlank() -> "*${r.text.trim()}* "; else -> r.text } }.trim()
                    if (b.style == PStyle.NUMBERED) n++ else n = 0
                    sb.append(when (b.style) {
                        PStyle.TITLE, PStyle.H1 -> "# $t\n\n"; PStyle.H2 -> "## $t\n\n"; PStyle.H3 -> "### $t\n\n"
                        PStyle.BULLET -> "- $t\n"; PStyle.NUMBERED -> "$n. $t\n"; PStyle.QUOTE -> "> $t\n\n"; PStyle.CODE -> "    $t\n"
                        else -> "$t\n\n"
                    })
                }
                is Table -> {
                    if (b.rows.isEmpty()) continue
                    val cols = b.rows.maxOf { it.size }
                    b.rows.forEachIndexed { i, r ->
                        sb.append("| ").append((0 until cols).joinToString(" | ") { r.getOrElse(it) { "" }.replace("|", "\\|").replace("\n", " ") }).append(" |\n")
                        if (i == 0) sb.append("|").append("---|".repeat(cols)).append("\n")
                    }
                    sb.append('\n')
                }
                else -> {}
            }
        }
        return sb.toString()
    }
}

/** Субтитры SRT. */
object Srt {
    data class Cue(val startMs: Long, val endMs: Long, val text: String)

    fun time(ms: Long): String = "%02d:%02d:%02d,%03d".format(ms / 3600000, (ms / 60000) % 60, (ms / 1000) % 60, ms % 1000)

    fun write(cues: List<Cue>): String = cues.mapIndexed { i, c -> "${i + 1}\n${time(c.startMs)} --> ${time(c.endMs)}\n${c.text}\n" }.joinToString("\n")

    fun read(text: String): List<Cue> {
        val out = mutableListOf<Cue>()
        val rx = Regex("(\\d+):(\\d+):(\\d+)[,.](\\d+)\\s*-->\\s*(\\d+):(\\d+):(\\d+)[,.](\\d+)")
        for (block in text.replace("\r", "").split(Regex("\n\\s*\n"))) {
            val lines = block.trim().lines()
            val idx = lines.indexOfFirst { rx.containsMatchIn(it) }
            if (idx < 0) continue
            val m = rx.find(lines[idx])!!.groupValues.drop(1).map { it.toLong() }
            out += Cue(m[0] * 3600000 + m[1] * 60000 + m[2] * 1000 + m[3], m[4] * 3600000 + m[5] * 60000 + m[6] * 1000 + m[7], lines.drop(idx + 1).joinToString("\n"))
        }
        return out
    }

    /** Разбить слова с отметками времени на строки субтитров. */
    fun fromWords(words: List<Triple<String, Long, Long>>, maxChars: Int = 42, maxMs: Long = 4000): List<Cue> {
        val out = mutableListOf<Cue>()
        var cur = StringBuilder(); var st = -1L; var en = 0L
        for ((w, s, e) in words) {
            if (st < 0) st = s
            if (cur.isNotEmpty() && (cur.length + w.length + 1 > maxChars || e - st > maxMs)) {
                out += Cue(st, en, cur.toString()); cur = StringBuilder(); st = s
            }
            if (cur.isNotEmpty()) cur.append(' ')
            cur.append(w); en = e
        }
        if (cur.isNotEmpty()) out += Cue(st, en, cur.toString())
        return out
    }
}
