package ru.officestudio.core

import org.xmlpull.v1.XmlPullParser
import java.io.File
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale
import java.util.TimeZone

/** Чтение и запись документов Word (.docx) без сторонних библиотек. */
object Docx {

    // ------------------------------------------------------------------ чтение

    fun read(file: File): Doc = ZipIn(file).use { z -> read(z) }

    fun read(z: ZipIn): Doc {
        val doc = Doc()
        val styles = readStyles(z)
        val numFmt = readNumbering(z)
        val rels = readRels(z, "word/_rels/document.xml.rels")
        styles.defaultFont?.let { doc.defaultFont = it; doc.facts["defaultFont"] = it }
        styles.defaultSize?.let { doc.defaultSizePt = it; doc.facts["defaultSize"] = it.toString() }
        readCore(z)?.let { (t, a) -> doc.title = t; doc.author = a }

        val xml = z.bytes("word/document.xml") ?: return doc
        val p = Xml.parser(xml)
        val paraStack = ArrayDeque<Para>()
        var run: Run? = null
        var inRPr = false
        var inPPr = false
        var tableDepth = 0
        var table: Table? = null
        var row: MutableList<String>? = null
        var cell: StringBuilder? = null
        var skipDepth = 0
        var inSectPr = false
        var pendingPageBreak = false
        val textBoxParas = mutableListOf<Para>()

        fun currentPara(): Para? = paraStack.lastOrNull()

        var ev = p.eventType
        while (ev != XmlPullParser.END_DOCUMENT) {
            if (ev == XmlPullParser.START_TAG) {
                val name = Xml.local(p.name)
                if (skipDepth > 0) { skipDepth++; ev = p.next(); continue }
                when (name) {
                    "Fallback" -> { skipDepth = 1 }
                    "tbl" -> {
                        tableDepth++
                        if (tableDepth == 1 && paraStack.isEmpty()) { table = Table() }
                    }
                    "tr" -> if (tableDepth == 1 && table != null) row = mutableListOf()
                    "tc" -> if (tableDepth == 1 && table != null) cell = StringBuilder()
                    "p" -> paraStack.addLast(Para())
                    "pPr" -> inPPr = true
                    "rPr" -> if (run != null) inRPr = true
                    "pStyle" -> if (inPPr) currentPara()?.let { para ->
                        val id = Xml.a(p, "w:val") ?: ""
                        para.style = styles.kind(id)
                        if (para.style == PStyle.NUMBERED || para.style == PStyle.BULLET) { /* оставляем */ }
                    }
                    "numId" -> if (inPPr) currentPara()?.let { para ->
                        val id = Xml.a(p, "w:val") ?: ""
                        if (id != "0") para.style = if (numFmt[id] == "bullet") PStyle.BULLET else PStyle.NUMBERED
                    }
                    "jc" -> if (inPPr && !inRPr) currentPara()?.align = when (Xml.a(p, "w:val")) {
                        "center" -> Align.CENTER; "right", "end" -> Align.RIGHT; "both", "distribute" -> Align.JUSTIFY; else -> Align.LEFT
                    }
                    "ind" -> if (inPPr) currentPara()?.let { para ->
                        Xml.a(p, "w:firstLine")?.toFloatOrNull()?.let { para.firstIndentCm = it / 567f }
                        Xml.a(p, "w:hanging")?.toFloatOrNull()?.let { para.firstIndentCm = -it / 567f }
                    }
                    "spacing" -> if (inPPr && !inRPr) currentPara()?.let { para ->
                        val rule = Xml.a(p, "w:lineRule") ?: "auto"
                        Xml.a(p, "w:line")?.toFloatOrNull()?.let { if (rule == "auto") para.lineSpacing = it / 240f }
                    }
                    "r" -> run = Run("")
                    "b" -> if (inRPr) run?.bold = onOff(p)
                    "i" -> if (inRPr) run?.italic = onOff(p)
                    "u" -> if (inRPr) run?.underline = (Xml.a(p, "w:val") ?: "single") != "none"
                    "strike", "dstrike" -> if (inRPr) run?.strike = onOff(p)
                    "sz" -> if (inRPr) Xml.a(p, "w:val")?.toFloatOrNull()?.let { run?.sizePt = it / 2f }
                    "color" -> if (inRPr) Xml.a(p, "w:val")?.let { v -> if (v != "auto") v.toIntOrNull(16)?.let { run?.color = it } }
                    "rFonts" -> if (inRPr) (Xml.a(p, "w:ascii") ?: Xml.a(p, "w:hAnsi") ?: Xml.a(p, "w:cs"))?.let { run?.font = it }
                    "highlight" -> if (inRPr) run?.highlight = highlightColor(Xml.a(p, "w:val"))
                    "t" -> if (run != null) {
                        val t = p.nextText()
                        run?.text = (run?.text ?: "") + t
                        ev = p.eventType
                        continue
                    }
                    "tab" -> if (run != null && !inPPr) run?.text = (run?.text ?: "") + "\t"
                    "br" -> if (run != null) {
                        if (Xml.a(p, "w:type") == "page") pendingPageBreak = true else run?.text = (run?.text ?: "") + "\n"
                    }
                    "cr" -> if (run != null) run?.text = (run?.text ?: "") + "\n"
                    "blip" -> {
                        val id = Xml.a(p, "r:embed")
                        addImage(z, rels, id, doc, tableDepth)
                    }
                    "imagedata" -> {
                        val id = Xml.a(p, "r:id")
                        addImage(z, rels, id, doc, tableDepth)
                    }
                    "sectPr" -> inSectPr = true
                    "pgMar" -> if (inSectPr) {
                        Xml.a(p, "w:left")?.toFloatOrNull()?.let { doc.page.marginLeftMm = it / 56.7f }
                        Xml.a(p, "w:right")?.toFloatOrNull()?.let { doc.page.marginRightMm = it / 56.7f }
                        Xml.a(p, "w:top")?.toFloatOrNull()?.let { doc.page.marginTopMm = it / 56.7f }
                        Xml.a(p, "w:bottom")?.toFloatOrNull()?.let { doc.page.marginBottomMm = it / 56.7f }
                        doc.facts["margins"] = "yes"
                    }
                    "pgSz" -> if (inSectPr) { if (Xml.a(p, "w:orient") == "landscape") doc.page.landscape = true }
                    "footerReference", "headerReference" -> if (inSectPr) {
                        val id = Xml.a(p, "r:id")
                        val target = rels[id]
                        if (target != null) {
                            val fx = z.text("word/" + target.removePrefix("/word/").removePrefix("./")) ?: ""
                            if (fx.contains("PAGE")) doc.pageNumbers = true
                        }
                    }
                }
            } else if (ev == XmlPullParser.END_TAG) {
                val name = Xml.local(p.name)
                if (skipDepth > 0) { skipDepth--; ev = p.next(); continue }
                when (name) {
                    "pPr" -> inPPr = false
                    "rPr" -> inRPr = false
                    "sectPr" -> inSectPr = false
                    "r" -> {
                        val r = run
                        val para = currentPara()
                        if (r != null && para != null && r.text.isNotEmpty()) {
                            val last = para.runs.lastOrNull()
                            if (last != null && sameFormat(last, r)) last.text += r.text else para.runs += r
                        }
                        run = null
                    }
                    "p" -> {
                        val para = paraStack.removeLastOrNull()
                        if (para != null) {
                            if (tableDepth > 0 && cell != null) {
                                if (cell!!.isNotEmpty()) cell!!.append('\n')
                                cell!!.append(para.text)
                            } else if (paraStack.isNotEmpty()) {
                                // абзац внутри надписи (текстового поля)
                                if (!para.isEmpty()) textBoxParas += para
                            } else {
                                if (para.runs.isEmpty()) para.runs += Run("")
                                doc.blocks += para
                                if (textBoxParas.isNotEmpty()) { doc.blocks.addAll(textBoxParas); textBoxParas.clear() }
                                if (pendingPageBreak) { doc.blocks += PageBreak; pendingPageBreak = false }
                            }
                        }
                    }
                    "tc" -> if (tableDepth == 1 && cell != null) { row?.add(cell.toString()); cell = null }
                    "tr" -> if (tableDepth == 1 && row != null) { table?.rows?.add(row!!); row = null }
                    "tbl" -> {
                        if (tableDepth == 1 && table != null) { doc.blocks += table!!; table = null }
                        tableDepth--
                    }
                }
            }
            ev = p.next()
        }
        // пустые хвостовые абзацы не нужны
        while (doc.blocks.size > 1 && (doc.blocks.last() as? Para)?.isEmpty() == true) doc.blocks.removeAt(doc.blocks.lastIndex)
        collectFacts(doc, styles)
        return doc
    }

    private fun onOff(p: XmlPullParser): Boolean {
        val v = Xml.a(p, "w:val") ?: return true
        return v != "0" && v != "false" && v != "off"
    }

    private fun sameFormat(a: Run, b: Run) = a.bold == b.bold && a.italic == b.italic && a.underline == b.underline &&
        a.strike == b.strike && a.sizePt == b.sizePt && a.color == b.color && a.highlight == b.highlight && a.font == b.font

    private fun highlightColor(v: String?): Int? = when (v) {
        "yellow" -> 0xFFFF00; "green" -> 0x00FF00; "cyan" -> 0x00FFFF; "magenta" -> 0xFF00FF
        "red" -> 0xFF0000; "blue" -> 0x0000FF; "lightGray" -> 0xD3D3D3; "darkGray" -> 0xA9A9A9
        null, "none" -> null; else -> 0xFFFF00
    }

    private fun addImage(z: ZipIn, rels: Map<String, String>, id: String?, doc: Doc, tableDepth: Int) {
        if (id == null || tableDepth > 0) return
        val target = rels[id] ?: return
        val path = if (target.startsWith("/")) target.removePrefix("/") else "word/" + target.removePrefix("./")
        val bytes = z.bytes(path) ?: return
        val ext = path.substringAfterLast('.', "png").lowercase()
        if (ext !in setOf("png", "jpg", "jpeg", "gif", "bmp", "webp")) return
        val (w, h) = imageSize(bytes)
        doc.blocks += Image(bytes, ext, w, h)
    }

    class Styles(val names: Map<String, String>, val defaultFont: String?, val defaultSize: Float?,
                 val normalSpacing: Float?, val normalIndent: Float?, val normalJc: String?, val normalFont: String?, val normalSize: Float?) {
        fun kind(id: String): PStyle {
            val n = (names[id] ?: id).lowercase()
            return when {
                n == "title" || n == "название" || n == "заголовок" -> PStyle.TITLE
                n.contains("heading 1") || n.contains("заголовок 1") || n == "heading1" -> PStyle.H1
                n.contains("heading 2") || n.contains("заголовок 2") || n == "heading2" -> PStyle.H2
                n.contains("heading") || n.contains("заголовок") -> PStyle.H3
                n.contains("list bullet") -> PStyle.BULLET
                n.contains("list number") -> PStyle.NUMBERED
                n.contains("quote") || n.contains("цитата") -> PStyle.QUOTE
                else -> PStyle.NORMAL
            }
        }
    }

    private fun readStyles(z: ZipIn): Styles {
        val names = mutableMapOf<String, String>()
        var defFont: String? = null; var defSize: Float? = null
        var nSpacing: Float? = null; var nIndent: Float? = null; var nJc: String? = null; var nFont: String? = null; var nSize: Float? = null
        val xml = z.bytes("word/styles.xml") ?: return Styles(names, null, null, null, null, null, null, null)
        val p = Xml.parser(xml)
        var curId: String? = null
        var inDefaults = false
        var isNormal = false
        var ev = p.eventType
        while (ev != XmlPullParser.END_DOCUMENT) {
            if (ev == XmlPullParser.START_TAG) {
                when (Xml.local(p.name)) {
                    "docDefaults" -> inDefaults = true
                    "style" -> {
                        curId = Xml.a(p, "w:styleId")
                        isNormal = Xml.a(p, "w:default") == "1" && Xml.a(p, "w:type") == "paragraph"
                    }
                    "name" -> if (curId != null) names[curId!!] = Xml.a(p, "w:val") ?: ""
                    "rFonts" -> {
                        val f = Xml.a(p, "w:ascii") ?: Xml.a(p, "w:hAnsi")
                        if (inDefaults && f != null) defFont = f
                        if (isNormal && f != null) nFont = f
                    }
                    "sz" -> {
                        val s = Xml.a(p, "w:val")?.toFloatOrNull()?.div(2f)
                        if (inDefaults && s != null) defSize = s
                        if (isNormal && s != null) nSize = s
                    }
                    "spacing" -> if (isNormal || inDefaults) {
                        Xml.a(p, "w:line")?.toFloatOrNull()?.let { if ((Xml.a(p, "w:lineRule") ?: "auto") == "auto") nSpacing = it / 240f }
                    }
                    "ind" -> if (isNormal) Xml.a(p, "w:firstLine")?.toFloatOrNull()?.let { nIndent = it / 567f }
                    "jc" -> if (isNormal) nJc = Xml.a(p, "w:val")
                }
            } else if (ev == XmlPullParser.END_TAG) {
                when (Xml.local(p.name)) {
                    "docDefaults" -> inDefaults = false
                    "style" -> { curId = null; isNormal = false }
                }
            }
            ev = p.next()
        }
        return Styles(names, nFont ?: defFont, nSize ?: defSize, nSpacing, nIndent, nJc, nFont, nSize)
    }

    private fun readNumbering(z: ZipIn): Map<String, String> {
        val xml = z.bytes("word/numbering.xml") ?: return emptyMap()
        val absFmt = mutableMapOf<String, String>()
        val numToAbs = mutableMapOf<String, String>()
        val p = Xml.parser(xml)
        var curAbs: String? = null; var curLvl: String? = null; var curNum: String? = null
        var ev = p.eventType
        while (ev != XmlPullParser.END_DOCUMENT) {
            if (ev == XmlPullParser.START_TAG) {
                when (Xml.local(p.name)) {
                    "abstractNum" -> curAbs = Xml.a(p, "w:abstractNumId")
                    "lvl" -> curLvl = Xml.a(p, "w:ilvl")
                    "numFmt" -> if (curAbs != null && curLvl == "0") absFmt[curAbs!!] = Xml.a(p, "w:val") ?: "decimal"
                    "num" -> curNum = Xml.a(p, "w:numId")
                    "abstractNumId" -> if (curNum != null) numToAbs[curNum!!] = Xml.a(p, "w:val") ?: ""
                }
            } else if (ev == XmlPullParser.END_TAG) {
                when (Xml.local(p.name)) {
                    "abstractNum" -> curAbs = null
                    "lvl" -> curLvl = null
                    "num" -> curNum = null
                }
            }
            ev = p.next()
        }
        return numToAbs.mapValues { (_, abs) -> absFmt[abs] ?: "decimal" }
    }

    fun readRels(z: ZipIn, path: String): Map<String, String> {
        val xml = z.bytes(path) ?: return emptyMap()
        val out = mutableMapOf<String, String>()
        val p = Xml.parser(xml)
        var ev = p.eventType
        while (ev != XmlPullParser.END_DOCUMENT) {
            if (ev == XmlPullParser.START_TAG && Xml.local(p.name) == "Relationship") {
                val id = Xml.a(p, "Id"); val t = Xml.a(p, "Target")
                if (id != null && t != null) out[id] = t
            }
            ev = p.next()
        }
        return out
    }

    private fun readCore(z: ZipIn): Pair<String, String>? {
        val xml = z.bytes("docProps/core.xml") ?: return null
        var title = ""; var author = ""
        val p = Xml.parser(xml)
        var ev = p.eventType
        while (ev != XmlPullParser.END_DOCUMENT) {
            if (ev == XmlPullParser.START_TAG) {
                when (Xml.local(p.name)) {
                    "title" -> { title = p.nextText(); ev = p.eventType; continue }
                    "creator" -> { author = p.nextText(); ev = p.eventType; continue }
                }
            }
            ev = p.next()
        }
        return title to author
    }

    private fun collectFacts(doc: Doc, st: Styles) {
        st.normalSpacing?.let { doc.facts["normalSpacing"] = it.toString() }
        st.normalIndent?.let { doc.facts["normalIndent"] = it.toString() }
        st.normalJc?.let { doc.facts["normalJc"] = it }
        // самый частый шрифт и кегль в обычных абзацах
        val fonts = mutableMapOf<String, Int>(); val sizes = mutableMapOf<Float, Int>()
        val spacings = mutableMapOf<Float, Int>(); val indents = mutableMapOf<Float, Int>(); val aligns = mutableMapOf<Align, Int>()
        for (para in doc.paragraphs) {
            if (para.style != PStyle.NORMAL || para.isEmpty()) continue
            val len = para.text.length
            for (r in para.runs) {
                val f = r.font ?: doc.defaultFont
                fonts[f] = (fonts[f] ?: 0) + r.text.length
                val s = r.sizePt ?: doc.defaultSizePt
                sizes[s] = (sizes[s] ?: 0) + r.text.length
            }
            val sp = para.lineSpacing ?: st.normalSpacing ?: 1f
            spacings[sp] = (spacings[sp] ?: 0) + len
            val ind = para.firstIndentCm ?: st.normalIndent ?: 0f
            indents[ind] = (indents[ind] ?: 0) + len
            aligns[para.align] = (aligns[para.align] ?: 0) + len
        }
        fonts.maxByOrNull { it.value }?.let { doc.facts["mainFont"] = it.key }
        sizes.maxByOrNull { it.value }?.let { doc.facts["mainSize"] = it.key.toString() }
        spacings.maxByOrNull { it.value }?.let { doc.facts["mainSpacing"] = it.key.toString() }
        indents.maxByOrNull { it.value }?.let { doc.facts["mainIndent"] = it.key.toString() }
        aligns.maxByOrNull { it.value }?.let { doc.facts["mainAlign"] = it.key.name }
    }

    // ------------------------------------------------------------------ запись

    fun write(doc: Doc, file: File) {
        val images = mutableListOf<Pair<String, Image>>()   // rId -> картинка
        val body = StringBuilder()
        var numGroups = 0
        var prevNumbered = false
        val numIds = mutableListOf<Int>()
        var imgCounter = 0

        for (b in doc.blocks) {
            when (b) {
                is Para -> {
                    if (b.style == PStyle.NUMBERED && !prevNumbered) { numGroups++; numIds += numGroups + 1 }
                    prevNumbered = b.style == PStyle.NUMBERED
                    body.append(paraXml(b, if (b.style == PStyle.NUMBERED) numGroups + 1 else 1))
                }
                is Table -> { prevNumbered = false; body.append(tableXml(b, doc)); body.append("<w:p/>") }
                is Image -> {
                    prevNumbered = false
                    imgCounter++
                    val rid = "rIdImg$imgCounter"
                    images += rid to b
                    body.append(imageXml(b, rid, imgCounter, doc))
                }
                PageBreak -> { prevNumbered = false; body.append("<w:p><w:r><w:br w:type=\"page\"/></w:r></w:p>") }
            }
        }
        if (doc.blocks.isEmpty()) body.append("<w:p/>")

        val pg = doc.page
        val (pw, ph) = if (pg.landscape) 16838 to 11906 else 11906 to 16838
        val sect = StringBuilder("<w:sectPr>")
        if (doc.pageNumbers) sect.append("<w:footerReference w:type=\"default\" r:id=\"rIdFooter1\"/>")
        sect.append("<w:pgSz w:w=\"$pw\" w:h=\"$ph\"${if (pg.landscape) " w:orient=\"landscape\"" else ""}/>")
        sect.append("<w:pgMar w:top=\"${tw(pg.marginTopMm)}\" w:right=\"${tw(pg.marginRightMm)}\" w:bottom=\"${tw(pg.marginBottomMm)}\" w:left=\"${tw(pg.marginLeftMm)}\" w:header=\"708\" w:footer=\"708\" w:gutter=\"0\"/>")
        sect.append("</w:sectPr>")

        val documentXml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing" xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" xmlns:pic="http://schemas.openxmlformats.org/drawingml/2006/picture"><w:body>$body$sect</w:body></w:document>"""

        val rels = StringBuilder("""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
<Relationship Id="rIdStyles" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>
<Relationship Id="rIdNumbering" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/numbering" Target="numbering.xml"/>
<Relationship Id="rIdSettings" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/settings" Target="settings.xml"/>""")
        if (doc.pageNumbers) rels.append("\n<Relationship Id=\"rIdFooter1\" Type=\"http://schemas.openxmlformats.org/officeDocument/2006/relationships/footer\" Target=\"footer1.xml\"/>")
        images.forEachIndexed { i, (rid, img) ->
            rels.append("\n<Relationship Id=\"$rid\" Type=\"http://schemas.openxmlformats.org/officeDocument/2006/relationships/image\" Target=\"media/image${i + 1}.${normExt(img.ext)}\"/>")
        }
        rels.append("\n</Relationships>")

        val ct = StringBuilder("""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
<Default Extension="xml" ContentType="application/xml"/>
<Default Extension="png" ContentType="image/png"/>
<Default Extension="jpeg" ContentType="image/jpeg"/>
<Default Extension="gif" ContentType="image/gif"/>
<Default Extension="bmp" ContentType="image/bmp"/>
<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>
<Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/>
<Override PartName="/word/numbering.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.numbering+xml"/>
<Override PartName="/word/settings.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.settings+xml"/>
<Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/>
<Override PartName="/docProps/app.xml" ContentType="application/vnd.openxmlformats-officedocument.extended-properties+xml"/>""")
        if (doc.pageNumbers) ct.append("\n<Override PartName=\"/word/footer1.xml\" ContentType=\"application/vnd.openxmlformats-officedocument.wordprocessingml.footer+xml\"/>")
        ct.append("\n</Types>")

        file.parentFile?.mkdirs()
        ZipOut(file).use { z ->
            z.put("[Content_Types].xml", ct.toString())
            z.put("_rels/.rels", ROOT_RELS)
            z.put("docProps/core.xml", coreXml(doc.title, doc.author))
            z.put("docProps/app.xml", APP_XML)
            z.put("word/document.xml", documentXml)
            z.put("word/_rels/document.xml.rels", rels.toString())
            z.put("word/styles.xml", stylesXml(doc.defaultFont, doc.defaultSizePt))
            z.put("word/numbering.xml", numberingXml(numIds))
            z.put("word/settings.xml", SETTINGS_XML)
            if (doc.pageNumbers) z.put("word/footer1.xml", FOOTER_XML)
            images.forEachIndexed { i, (_, img) -> z.put("word/media/image${i + 1}.${normExt(img.ext)}", img.bytes) }
        }
    }

    private fun normExt(e: String) = when (e.lowercase()) { "jpg", "jpeg" -> "jpeg"; "gif" -> "gif"; "bmp" -> "bmp"; else -> "png" }

    private fun tw(mm: Float) = (mm * 56.7f).toInt()

    private fun paraXml(p: Para, numId: Int): String {
        val sb = StringBuilder("<w:p><w:pPr>")
        val styleId = when (p.style) {
            PStyle.TITLE -> "Title"; PStyle.H1 -> "Heading1"; PStyle.H2 -> "Heading2"; PStyle.H3 -> "Heading3"
            PStyle.BULLET, PStyle.NUMBERED -> "ListParagraph"; PStyle.QUOTE -> "Quote"; PStyle.CODE -> "Code"; PStyle.NORMAL -> null
        }
        if (styleId != null) sb.append("<w:pStyle w:val=\"$styleId\"/>")
        if (p.style == PStyle.BULLET) sb.append("<w:numPr><w:ilvl w:val=\"0\"/><w:numId w:val=\"1\"/></w:numPr>")
        if (p.style == PStyle.NUMBERED) sb.append("<w:numPr><w:ilvl w:val=\"0\"/><w:numId w:val=\"$numId\"/></w:numPr>")
        p.lineSpacing?.let { sb.append("<w:spacing w:line=\"${(it * 240).toInt()}\" w:lineRule=\"auto\"/>") }
        p.firstIndentCm?.let { if (it >= 0) sb.append("<w:ind w:firstLine=\"${(it * 567).toInt()}\"/>") else sb.append("<w:ind w:hanging=\"${(-it * 567).toInt()}\"/>") }
        when (p.align) {
            Align.CENTER -> sb.append("<w:jc w:val=\"center\"/>")
            Align.RIGHT -> sb.append("<w:jc w:val=\"right\"/>")
            Align.JUSTIFY -> sb.append("<w:jc w:val=\"both\"/>")
            Align.LEFT -> {}
        }
        sb.append("</w:pPr>")
        for (r in p.runs) sb.append(runXml(r))
        sb.append("</w:p>")
        return sb.toString()
    }

    private fun runXml(r: Run): String {
        if (r.text.isEmpty()) return ""
        val pr = StringBuilder()
        r.font?.let { val f = Xml.esc(it); pr.append("<w:rFonts w:ascii=\"$f\" w:hAnsi=\"$f\" w:cs=\"$f\"/>") }
        if (r.bold) pr.append("<w:b/>")
        if (r.italic) pr.append("<w:i/>")
        if (r.strike) pr.append("<w:strike/>")
        r.color?.let { pr.append("<w:color w:val=\"${"%06X".format(it and 0xFFFFFF)}\"/>") }
        r.sizePt?.let { pr.append("<w:sz w:val=\"${(it * 2).toInt()}\"/><w:szCs w:val=\"${(it * 2).toInt()}\"/>") }
        r.highlight?.let { pr.append("<w:shd w:val=\"clear\" w:color=\"auto\" w:fill=\"${"%06X".format(it and 0xFFFFFF)}\"/>") }
        if (r.underline) pr.append("<w:u w:val=\"single\"/>")
        val sb = StringBuilder()
        // переносы строк и табуляции внутри одного фрагмента
        val parts = r.text.split('\n')
        parts.forEachIndexed { i, part ->
            sb.append("<w:r>")
            if (pr.isNotEmpty()) sb.append("<w:rPr>").append(pr).append("</w:rPr>")
            if (i > 0) sb.append("<w:br/>")
            val tabs = part.split('\t')
            tabs.forEachIndexed { j, t ->
                if (j > 0) sb.append("<w:tab/>")
                if (t.isNotEmpty()) sb.append("<w:t xml:space=\"preserve\">").append(Xml.esc(t)).append("</w:t>")
            }
            sb.append("</w:r>")
        }
        return sb.toString()
    }

    private fun tableXml(t: Table, doc: Doc): String {
        val cols = t.rows.maxOfOrNull { it.size } ?: 1
        val widthTw = ((if (doc.page.landscape) 297f else 210f) - doc.page.marginLeftMm - doc.page.marginRightMm) * 56.7f
        val colW = (widthTw / cols.coerceAtLeast(1)).toInt()
        val sb = StringBuilder("<w:tbl><w:tblPr><w:tblStyle w:val=\"TableGrid\"/><w:tblW w:w=\"${colW * cols}\" w:type=\"dxa\"/>")
        sb.append("<w:tblBorders>")
        for (side in listOf("top", "left", "bottom", "right", "insideH", "insideV")) sb.append("<w:$side w:val=\"single\" w:sz=\"4\" w:space=\"0\" w:color=\"808080\"/>")
        sb.append("</w:tblBorders><w:tblLook w:val=\"04A0\"/></w:tblPr><w:tblGrid>")
        repeat(cols) { sb.append("<w:gridCol w:w=\"$colW\"/>") }
        sb.append("</w:tblGrid>")
        t.rows.forEachIndexed { ri, row ->
            sb.append("<w:tr>")
            for (c in 0 until cols) {
                val text = row.getOrNull(c) ?: ""
                sb.append("<w:tc><w:tcPr><w:tcW w:w=\"$colW\" w:type=\"dxa\"/>")
                if (ri == 0 && t.header) sb.append("<w:shd w:val=\"clear\" w:color=\"auto\" w:fill=\"E8EEF7\"/>")
                sb.append("</w:tcPr>")
                val lines = text.split('\n')
                for (line in lines) {
                    sb.append("<w:p><w:pPr><w:spacing w:before=\"0\" w:after=\"0\" w:line=\"240\" w:lineRule=\"auto\"/></w:pPr>")
                    if (line.isNotEmpty()) {
                        sb.append("<w:r>")
                        if (ri == 0 && t.header) sb.append("<w:rPr><w:b/></w:rPr>")
                        sb.append("<w:t xml:space=\"preserve\">").append(Xml.esc(line)).append("</w:t></w:r>")
                    }
                    sb.append("</w:p>")
                }
                sb.append("</w:tc>")
            }
            sb.append("</w:tr>")
        }
        sb.append("</w:tbl>")
        return sb.toString()
    }

    private fun imageXml(img: Image, rid: String, n: Int, doc: Doc): String {
        val maxCm = (if (doc.page.landscape) 297f else 210f) / 10f - (doc.page.marginLeftMm + doc.page.marginRightMm) / 10f
        val wCm = img.widthCm.coerceAtMost(maxCm).coerceAtLeast(1f)
        val ratio = if (img.widthPx > 0) img.heightPx.toFloat() / img.widthPx else 0.75f
        val cx = (wCm * 360000).toLong()
        val cy = (wCm * ratio * 360000).toLong()
        return "<w:p><w:pPr><w:jc w:val=\"center\"/></w:pPr><w:r><w:drawing><wp:inline distT=\"0\" distB=\"0\" distL=\"0\" distR=\"0\">" +
            "<wp:extent cx=\"$cx\" cy=\"$cy\"/><wp:docPr id=\"$n\" name=\"Picture $n\"/>" +
            "<wp:cNvGraphicFramePr><a:graphicFrameLocks noChangeAspect=\"1\"/></wp:cNvGraphicFramePr>" +
            "<a:graphic><a:graphicData uri=\"http://schemas.openxmlformats.org/drawingml/2006/picture\"><pic:pic>" +
            "<pic:nvPicPr><pic:cNvPr id=\"$n\" name=\"image$n.${normExt(img.ext)}\"/><pic:cNvPicPr/></pic:nvPicPr>" +
            "<pic:blipFill><a:blip r:embed=\"$rid\"/><a:stretch><a:fillRect/></a:stretch></pic:blipFill>" +
            "<pic:spPr><a:xfrm><a:off x=\"0\" y=\"0\"/><a:ext cx=\"$cx\" cy=\"$cy\"/></a:xfrm><a:prstGeom prst=\"rect\"><a:avLst/></a:prstGeom></pic:spPr>" +
            "</pic:pic></a:graphicData></a:graphic></wp:inline></w:drawing></w:r></w:p>"
    }

    fun coreXml(title: String, author: String): String {
        val now = SimpleDateFormat("yyyy-MM-dd'T'HH:mm:ss'Z'", Locale.US).apply { timeZone = TimeZone.getTimeZone("UTC") }.format(Date())
        return """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:dcterms="http://purl.org/dc/terms/" xmlns:dcmitype="http://purl.org/dc/dcmitype/" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"><dc:title>${Xml.esc(title)}</dc:title><dc:creator>${Xml.esc(author)}</dc:creator><dcterms:created xsi:type="dcterms:W3CDTF">$now</dcterms:created><dcterms:modified xsi:type="dcterms:W3CDTF">$now</dcterms:modified></cp:coreProperties>"""
    }

    const val ROOT_RELS = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>
<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties" Target="docProps/core.xml"/>
<Relationship Id="rId3" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/extended-properties" Target="docProps/app.xml"/>
</Relationships>"""

    const val APP_XML = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties" xmlns:vt="http://schemas.openxmlformats.org/officeDocument/2006/docPropsVTypes"><Application>Office Studio</Application></Properties>"""

    private const val SETTINGS_XML = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:settings xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:defaultTabStop w:val="708"/><w:characterSpacingControl w:val="doNotCompress"/><w:compat><w:compatSetting w:name="compatibilityMode" w:uri="http://schemas.microsoft.com/office/word" w:val="15"/></w:compat></w:settings>"""

    private const val FOOTER_XML = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:ftr xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><w:p><w:pPr><w:jc w:val="center"/></w:pPr><w:r><w:fldChar w:fldCharType="begin"/></w:r><w:r><w:instrText xml:space="preserve"> PAGE </w:instrText></w:r><w:r><w:fldChar w:fldCharType="separate"/></w:r><w:r><w:t>1</w:t></w:r><w:r><w:fldChar w:fldCharType="end"/></w:r></w:p></w:ftr>"""

    private fun stylesXml(font: String, sizePt: Float): String {
        val f = Xml.esc(font)
        val sz = (sizePt * 2).toInt()
        fun heading(id: String, name: String, size: Int, level: Int) =
            "<w:style w:type=\"paragraph\" w:styleId=\"$id\"><w:name w:val=\"$name\"/><w:basedOn w:val=\"Normal\"/><w:next w:val=\"Normal\"/><w:qFormat/>" +
                "<w:pPr><w:keepNext/><w:spacing w:before=\"240\" w:after=\"120\"/><w:ind w:firstLine=\"0\"/><w:outlineLvl w:val=\"$level\"/></w:pPr><w:rPr><w:b/><w:sz w:val=\"$size\"/><w:szCs w:val=\"$size\"/></w:rPr></w:style>"
        return """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:styles xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:docDefaults><w:rPrDefault><w:rPr><w:rFonts w:ascii="$f" w:hAnsi="$f" w:cs="$f" w:eastAsia="$f"/><w:sz w:val="$sz"/><w:szCs w:val="$sz"/><w:lang w:val="ru-RU"/></w:rPr></w:rPrDefault><w:pPrDefault><w:pPr><w:spacing w:after="120" w:line="276" w:lineRule="auto"/></w:pPr></w:pPrDefault></w:docDefaults>""" +
            "<w:style w:type=\"paragraph\" w:default=\"1\" w:styleId=\"Normal\"><w:name w:val=\"Normal\"/><w:qFormat/></w:style>" +
            "<w:style w:type=\"paragraph\" w:styleId=\"Title\"><w:name w:val=\"Title\"/><w:basedOn w:val=\"Normal\"/><w:next w:val=\"Normal\"/><w:qFormat/><w:pPr><w:jc w:val=\"center\"/><w:spacing w:after=\"240\"/></w:pPr><w:rPr><w:b/><w:sz w:val=\"${sz + 16}\"/><w:szCs w:val=\"${sz + 16}\"/></w:rPr></w:style>" +
            heading("Heading1", "heading 1", sz + 8, 0) + heading("Heading2", "heading 2", sz + 4, 1) + heading("Heading3", "heading 3", sz + 2, 2) +
            "<w:style w:type=\"paragraph\" w:styleId=\"ListParagraph\"><w:name w:val=\"List Paragraph\"/><w:basedOn w:val=\"Normal\"/><w:qFormat/><w:pPr><w:ind w:left=\"720\"/><w:contextualSpacing/></w:pPr></w:style>" +
            "<w:style w:type=\"paragraph\" w:styleId=\"Quote\"><w:name w:val=\"Quote\"/><w:basedOn w:val=\"Normal\"/><w:qFormat/><w:pPr><w:ind w:left=\"720\" w:right=\"720\"/></w:pPr><w:rPr><w:i/><w:color w:val=\"555555\"/></w:rPr></w:style>" +
            "<w:style w:type=\"paragraph\" w:styleId=\"Code\"><w:name w:val=\"Code\"/><w:basedOn w:val=\"Normal\"/><w:rPr><w:rFonts w:ascii=\"Courier New\" w:hAnsi=\"Courier New\" w:cs=\"Courier New\"/><w:sz w:val=\"20\"/></w:rPr></w:style>" +
            "<w:style w:type=\"table\" w:styleId=\"TableGrid\"><w:name w:val=\"Table Grid\"/><w:tblPr><w:tblBorders><w:top w:val=\"single\" w:sz=\"4\" w:space=\"0\" w:color=\"auto\"/><w:left w:val=\"single\" w:sz=\"4\" w:space=\"0\" w:color=\"auto\"/><w:bottom w:val=\"single\" w:sz=\"4\" w:space=\"0\" w:color=\"auto\"/><w:right w:val=\"single\" w:sz=\"4\" w:space=\"0\" w:color=\"auto\"/><w:insideH w:val=\"single\" w:sz=\"4\" w:space=\"0\" w:color=\"auto\"/><w:insideV w:val=\"single\" w:sz=\"4\" w:space=\"0\" w:color=\"auto\"/></w:tblBorders></w:tblPr></w:style>" +
            "</w:styles>"
    }

    private fun numberingXml(numbered: List<Int>): String {
        val sb = StringBuilder("""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:numbering xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">""")
        sb.append("<w:abstractNum w:abstractNumId=\"0\"><w:multiLevelType w:val=\"singleLevel\"/><w:lvl w:ilvl=\"0\"><w:start w:val=\"1\"/><w:numFmt w:val=\"bullet\"/><w:lvlText w:val=\"•\"/><w:lvlJc w:val=\"left\"/><w:pPr><w:ind w:left=\"720\" w:hanging=\"360\"/></w:pPr></w:lvl></w:abstractNum>")
        sb.append("<w:abstractNum w:abstractNumId=\"1\"><w:multiLevelType w:val=\"singleLevel\"/><w:lvl w:ilvl=\"0\"><w:start w:val=\"1\"/><w:numFmt w:val=\"decimal\"/><w:lvlText w:val=\"%1.\"/><w:lvlJc w:val=\"left\"/><w:pPr><w:ind w:left=\"720\" w:hanging=\"360\"/></w:pPr></w:lvl></w:abstractNum>")
        sb.append("<w:num w:numId=\"1\"><w:abstractNumId w:val=\"0\"/></w:num>")
        for (id in numbered) sb.append("<w:num w:numId=\"$id\"><w:abstractNumId w:val=\"1\"/><w:lvlOverride w:ilvl=\"0\"><w:startOverride w:val=\"1\"/></w:lvlOverride></w:num>")
        sb.append("</w:numbering>")
        return sb.toString()
    }
}
