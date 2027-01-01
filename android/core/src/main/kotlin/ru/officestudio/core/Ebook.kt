package ru.officestudio.core

import org.jsoup.Jsoup
import org.jsoup.parser.Parser
import java.io.File
import java.util.UUID

/** Электронная книга: главы в виде документа + обложка. */
class Book(
    var title: String = "",
    var author: String = "",
    val chapters: MutableList<Pair<String, Doc>> = mutableListOf(),
    var cover: ByteArray? = null,
    var lang: String = "ru",
) {
    fun toDoc(): Doc {
        val d = Doc(title = title, author = author)
        if (title.isNotBlank()) d.blocks += Para.of(title, PStyle.TITLE, Align.CENTER)
        if (author.isNotBlank()) d.blocks += Para.of(author, align = Align.CENTER)
        cover?.let { c -> val (w, h) = imageSize(c); d.blocks += Image(c, if (c.size > 1 && c[0] == 0xFF.toByte()) "jpeg" else "png", w, h, 10f) }
        chapters.forEachIndexed { i, (t, doc) ->
            if (i > 0 || d.blocks.isNotEmpty()) d.blocks += PageBreak
            if (t.isNotBlank() && (doc.blocks.firstOrNull() as? Para)?.text?.trim() != t.trim()) d.blocks += Para.of(t, PStyle.H1)
            d.blocks.addAll(doc.blocks)
        }
        return d
    }

    companion object {
        fun fromDoc(doc: Doc, title: String, author: String = ""): Book {
            val b = Book(title = title.ifBlank { doc.title }, author = author.ifBlank { doc.author })
            var cur: Doc? = null; var curTitle = ""
            for (bl in doc.blocks) {
                if (bl is Para && (bl.style == PStyle.H1 || bl.style == PStyle.TITLE) && !bl.isEmpty()) {
                    cur?.let { if (it.blocks.isNotEmpty()) b.chapters += curTitle to it }
                    cur = Doc(); curTitle = bl.text.trim()
                    cur.blocks += bl
                    continue
                }
                if (bl == PageBreak) continue
                if (cur == null) { cur = Doc(); curTitle = b.title.ifBlank { "Начало" } }
                cur.blocks += bl
            }
            cur?.let { if (it.blocks.isNotEmpty()) b.chapters += curTitle to it }
            if (b.chapters.isEmpty()) b.chapters += (b.title.ifBlank { "Текст" } to doc)
            return b
        }
    }
}

object Ebook {

    fun read(file: File): Book = when (file.extension.lowercase()) {
        "epub" -> readEpub(file)
        "fb2" -> readFb2(file.readBytes())
        "zip" -> ZipIn(file).use { z -> z.names.firstOrNull { it.endsWith(".fb2", true) }?.let { readFb2(z.bytes(it)!!) } ?: Book() }
        "txt" -> Book.fromDoc(Doc.fromText(Data.readText(file), markdown = false), file.nameWithoutExtension)
        else -> Book.fromDoc(Extract.doc(file), file.nameWithoutExtension)
    }

    // ------------------------------------------------------------------ EPUB

    fun readEpub(file: File): Book = ZipIn(file).use { z ->
        val book = Book()
        val container = z.text("META-INF/container.xml") ?: ""
        val opfPath = Regex("full-path=\"([^\"]+)\"").find(container)?.groupValues?.get(1)
            ?: z.names.firstOrNull { it.endsWith(".opf") } ?: return book
        val base = opfPath.substringBeforeLast('/', "").let { if (it.isEmpty()) "" else "$it/" }
        val opf = Jsoup.parse(z.text(opfPath) ?: "", "", Parser.xmlParser())
        book.title = opf.select("dc|title, title").firstOrNull()?.text() ?: file.nameWithoutExtension
        book.author = opf.select("dc|creator, creator").firstOrNull()?.text() ?: ""
        book.lang = opf.select("dc|language, language").firstOrNull()?.text() ?: "ru"
        val manifest = opf.select("manifest > item").associate { it.attr("id") to (it.attr("href") to it.attr("media-type")) }
        // обложка
        val coverId = opf.select("meta[name=cover]").attr("content").ifEmpty { opf.select("manifest > item[properties~=cover-image]").attr("id") }
        manifest[coverId]?.let { (href, _) -> book.cover = z.bytes(norm(base + href)) }
        // названия глав из оглавления
        val tocTitles = HashMap<String, String>()
        manifest.values.firstOrNull { it.second == "application/x-dtbncx+xml" }?.let { (href, _) ->
            val ncx = Jsoup.parse(z.text(norm(base + href)) ?: "", "", Parser.xmlParser())
            ncx.select("navPoint").forEach { np ->
                val src = np.selectFirst("content")?.attr("src")?.substringBefore('#') ?: return@forEach
                val label = np.selectFirst("navLabel text")?.text() ?: return@forEach
                tocTitles.putIfAbsent(norm(base + src), label)
            }
        }
        for (ref in opf.select("spine > itemref")) {
            val (href, type) = manifest[ref.attr("idref")] ?: continue
            if (!type.contains("html")) continue
            val path = norm(base + href)
            val html = z.text(path) ?: continue
            val doc = HtmlDoc.read(html)
            // картинки глав
            Jsoup.parse(html).select("img, image").forEach { img ->
                val src = img.attr("src").ifEmpty { img.attr("xlink:href").ifEmpty { img.attr("href") } }
                if (src.isNotBlank() && !src.startsWith("data:")) {
                    z.bytes(norm(path.substringBeforeLast('/', "") + "/" + src))?.let { b -> val (w, h) = imageSize(b); doc.blocks += Image(b, src.substringAfterLast('.'), w, h) }
                }
            }
            if (doc.blocks.isEmpty()) continue
            val title = tocTitles[path] ?: doc.paragraphs.firstOrNull { it.style in setOf(PStyle.H1, PStyle.H2, PStyle.TITLE) }?.text ?: "Глава ${book.chapters.size + 1}"
            book.chapters += title to doc
        }
        book
    }

    private fun norm(path: String): String {
        val parts = ArrayDeque<String>()
        for (seg in java.net.URLDecoder.decode(path.replace("+", "%2B"), "UTF-8").split('/')) {
            when (seg) { ".." -> parts.removeLastOrNull(); ".", "" -> {}; else -> parts.addLast(seg) }
        }
        return parts.joinToString("/")
    }

    fun writeEpub(book: Book, file: File) {
        val id = "urn:uuid:" + UUID.randomUUID()
        file.parentFile?.mkdirs()
        ZipOut(file).use { z ->
            z.put("mimetype", "application/epub+zip".toByteArray(), store = true)
            z.put("META-INF/container.xml", """<?xml version="1.0" encoding="UTF-8"?>
<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container"><rootfiles><rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/></rootfiles></container>""")
            val manifest = StringBuilder(); val spine = StringBuilder(); val nav = StringBuilder(); val ncx = StringBuilder()
            var imgN = 0
            if (book.cover != null) {
                val ext = if (book.cover!![0] == 0xFF.toByte()) "jpg" else "png"
                z.put("OEBPS/cover.$ext", book.cover!!)
                manifest.append("<item id=\"cover-img\" href=\"cover.$ext\" media-type=\"image/${if (ext == "jpg") "jpeg" else "png"}\" properties=\"cover-image\"/>")
                z.put("OEBPS/cover.xhtml", xhtml(book.title, "<div style=\"text-align:center\"><img src=\"cover.$ext\" alt=\"\" style=\"max-width:100%;max-height:100%\"/></div>", book.lang))
                manifest.append("<item id=\"cover\" href=\"cover.xhtml\" media-type=\"application/xhtml+xml\"/>")
                spine.append("<itemref idref=\"cover\"/>")
            }
            book.chapters.forEachIndexed { i, (title, doc) ->
                val body = StringBuilder()
                for (b in doc.blocks) {
                    if (b is Image) {
                        imgN++
                        val ext = if (b.ext.startsWith("jp")) "jpg" else if (b.ext == "gif") "gif" else "png"
                        z.put("OEBPS/img$imgN.$ext", b.bytes)
                        manifest.append("<item id=\"img$imgN\" href=\"img$imgN.$ext\" media-type=\"image/${if (ext == "jpg") "jpeg" else ext}\"/>")
                        body.append("<p style=\"text-align:center\"><img src=\"img$imgN.$ext\" alt=\"\"/></p>\n")
                    } else {
                        val one = Doc(mutableListOf(b))
                        val html = HtmlDoc.write(one, embedImages = false)
                        body.append(Jsoup.parse(html).body().html().let { xmlFix(it) }).append('\n')
                    }
                }
                z.put("OEBPS/ch${i + 1}.xhtml", xhtml(title, body.toString(), book.lang))
                manifest.append("<item id=\"ch${i + 1}\" href=\"ch${i + 1}.xhtml\" media-type=\"application/xhtml+xml\"/>")
                spine.append("<itemref idref=\"ch${i + 1}\"/>")
                nav.append("<li><a href=\"ch${i + 1}.xhtml\">${Xml.esc(title)}</a></li>")
                ncx.append("<navPoint id=\"np${i + 1}\" playOrder=\"${i + 1}\"><navLabel><text>${Xml.esc(title)}</text></navLabel><content src=\"ch${i + 1}.xhtml\"/></navPoint>")
            }
            z.put("OEBPS/nav.xhtml", """<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE html><html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops" lang="${book.lang}"><head><title>Оглавление</title></head><body><nav epub:type="toc"><h1>Оглавление</h1><ol>$nav</ol></nav></body></html>""")
            z.put("OEBPS/toc.ncx", """<?xml version="1.0" encoding="UTF-8"?>
<ncx xmlns="http://www.daisy.org/z3986/2005/ncx/" version="2005-1"><head><meta name="dtb:uid" content="$id"/></head><docTitle><text>${Xml.esc(book.title)}</text></docTitle><navMap>$ncx</navMap></ncx>""")
            val now = java.text.SimpleDateFormat("yyyy-MM-dd'T'HH:mm:ss'Z'", java.util.Locale.US).apply { timeZone = java.util.TimeZone.getTimeZone("UTC") }.format(java.util.Date())
            z.put("OEBPS/content.opf", """<?xml version="1.0" encoding="UTF-8"?>
<package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="bookid"><metadata xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:identifier id="bookid">$id</dc:identifier><dc:title>${Xml.esc(book.title.ifBlank { "Книга" })}</dc:title><dc:creator>${Xml.esc(book.author)}</dc:creator><dc:language>${book.lang}</dc:language><meta property="dcterms:modified">$now</meta>${if (book.cover != null) "<meta name=\"cover\" content=\"cover-img\"/>" else ""}</metadata><manifest><item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/><item id="ncx" href="toc.ncx" media-type="application/x-dtbncx+xml"/>$manifest</manifest><spine toc="ncx">$spine</spine></package>""")
        }
    }

    private fun xmlFix(html: String): String =
        html.replace("<br>", "<br/>").replace(Regex("<img([^>]*?)(?<!/)>"), "<img$1/>").replace(Regex("<hr([^>]*?)(?<!/)>"), "<hr$1/>").replace("&nbsp;", "&#160;")

    private fun xhtml(title: String, body: String, lang: String) = """<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE html><html xmlns="http://www.w3.org/1999/xhtml" lang="$lang" xml:lang="$lang"><head><meta charset="UTF-8"/><title>${Xml.esc(title)}</title></head><body>
$body
</body></html>"""

    // ------------------------------------------------------------------ FB2

    fun readFb2(bytes: ByteArray): Book {
        val text = run {
            val head = String(bytes, 0, minOf(bytes.size, 200), Charsets.ISO_8859_1)
            val enc = Regex("encoding=\"([^\"]+)\"").find(head)?.groupValues?.get(1)
            if (enc != null && !enc.equals("utf-8", true)) runCatching { String(bytes, charset(enc)) }.getOrElse { Data.decode(bytes) } else Data.decode(bytes)
        }
        val x = Jsoup.parse(text, "", Parser.xmlParser())
        val book = Book()
        val ti = x.selectFirst("description title-info")
        book.title = ti?.selectFirst("book-title")?.text() ?: ""
        book.author = ti?.select("author")?.joinToString(", ") { a -> listOf("first-name", "middle-name", "last-name").mapNotNull { a.selectFirst(it)?.text() }.joinToString(" ") } ?: ""
        val binaries = x.select("binary").associate { it.attr("id") to runCatching { java.util.Base64.getMimeDecoder().decode(it.text()) }.getOrNull() }
        ti?.selectFirst("coverpage image")?.let { img -> val href = img.attributes().firstOrNull { it.key.endsWith("href") }?.value?.removePrefix("#"); book.cover = binaries[href] }
        val bodies = x.select("FictionBook > body, body").filter { it.attr("name") != "notes" }
        for (body in bodies.take(1)) {
            val sections = body.children().filter { it.tagName() == "section" }
            if (sections.isEmpty()) { val d = Doc(); fb2Blocks(body, d, binaries, 1); book.chapters += (book.title to d) }
            for (s in sections) {
                val d = Doc()
                val t = s.selectFirst("> title")?.text() ?: "Глава ${book.chapters.size + 1}"
                fb2Blocks(s, d, binaries, 1)
                book.chapters += (t to d)
            }
        }
        if (book.title.isBlank()) book.title = book.chapters.firstOrNull()?.first ?: "Книга"
        return book
    }

    private fun fb2Blocks(e: org.jsoup.nodes.Element, d: Doc, bin: Map<String, ByteArray?>, level: Int) {
        for (c in e.children()) {
            when (c.tagName()) {
                "title" -> d.blocks += Para.of(c.text(), if (level <= 1) PStyle.H1 else if (level == 2) PStyle.H2 else PStyle.H3)
                "subtitle" -> d.blocks += Para.of(c.text(), PStyle.H3)
                "p" -> {
                    val runs = mutableListOf<Run>()
                    for (n in c.childNodes()) when (n) {
                        is org.jsoup.nodes.TextNode -> runs += Run(n.text())
                        is org.jsoup.nodes.Element -> runs += Run(n.text(), bold = n.tagName() == "strong", italic = n.tagName() == "emphasis")
                    }
                    if (runs.isNotEmpty()) d.blocks += Para(runs, firstIndentCm = 1f)
                }
                "empty-line" -> {}
                "epigraph", "cite", "poem", "stanza" -> { val before = d.blocks.size; fb2Blocks(c, d, bin, level); for (i in before until d.blocks.size) (d.blocks[i] as? Para)?.let { if (it.style == PStyle.NORMAL) it.style = PStyle.QUOTE } }
                "v", "text-author" -> d.blocks += Para.of(c.text(), PStyle.QUOTE)
                "image" -> { val href = c.attributes().firstOrNull { it.key.endsWith("href") }?.value?.removePrefix("#"); bin[href]?.let { b -> val (w, h) = imageSize(b); d.blocks += Image(b, "png", w, h) } }
                "section" -> fb2Blocks(c, d, bin, level + 1)
                "table" -> { val t = Table(); c.select("tr").forEach { tr -> t.rows += tr.children().map { it.text() }.toMutableList() }; d.blocks += t }
            }
        }
    }

    fun writeFb2(book: Book, file: File) {
        val sb = StringBuilder("<?xml version=\"1.0\" encoding=\"UTF-8\"?>\n<FictionBook xmlns=\"http://www.gribuser.ru/xml/fictionbook/2.0\" xmlns:l=\"http://www.w3.org/1999/xlink\">\n<description><title-info><genre>prose</genre>")
        val parts = book.author.trim().split(Regex("\\s+")).filter { it.isNotEmpty() }
        sb.append("<author>")
        if (parts.isNotEmpty()) { sb.append("<first-name>${Xml.esc(parts.first())}</first-name>"); if (parts.size > 1) sb.append("<last-name>${Xml.esc(parts.drop(1).joinToString(" "))}</last-name>") } else sb.append("<nickname>Office Studio</nickname>")
        sb.append("</author><book-title>${Xml.esc(book.title.ifBlank { "Книга" })}</book-title>")
        if (book.cover != null) sb.append("<coverpage><image l:href=\"#cover\"/></coverpage>")
        sb.append("<lang>${book.lang}</lang></title-info><document-info><author><nickname>Office Studio</nickname></author><program-used>Office Studio</program-used><id>${UUID.randomUUID()}</id><version>1.0</version></document-info></description>\n<body>\n")
        val binaries = mutableListOf<Pair<String, ByteArray>>()
        book.chapters.forEach { (title, doc) ->
            sb.append("<section><title><p>${Xml.esc(title)}</p></title>\n")
            var first = true
            for (b in doc.blocks) {
                when (b) {
                    is Para -> {
                        if (first && b.text.trim() == title.trim()) { first = false; continue }
                        first = false
                        if (b.isEmpty()) { sb.append("<empty-line/>\n"); continue }
                        val inner = b.runs.joinToString("") { r -> val t = Xml.esc(r.text); when { r.bold -> "<strong>$t</strong>"; r.italic -> "<emphasis>$t</emphasis>"; else -> t } }
                        if (b.style in setOf(PStyle.H1, PStyle.H2, PStyle.H3, PStyle.TITLE)) sb.append("<subtitle>$inner</subtitle>\n") else sb.append("<p>$inner</p>\n")
                    }
                    is Table -> b.rows.forEach { sb.append("<p>${Xml.esc(it.joinToString(" | "))}</p>\n") }
                    is Image -> { val id = "img${binaries.size + 1}"; binaries += id to b.bytes; sb.append("<image l:href=\"#$id\"/>\n") }
                    else -> {}
                }
            }
            sb.append("</section>\n")
        }
        sb.append("</body>\n")
        book.cover?.let { sb.append("<binary id=\"cover\" content-type=\"image/${if (it[0] == 0xFF.toByte()) "jpeg" else "png"}\">${java.util.Base64.getEncoder().encodeToString(it)}</binary>\n") }
        binaries.forEach { (id, b) -> sb.append("<binary id=\"$id\" content-type=\"image/${if (b[0] == 0xFF.toByte()) "jpeg" else "png"}\">${java.util.Base64.getEncoder().encodeToString(b)}</binary>\n") }
        sb.append("</FictionBook>\n")
        file.writeText(sb.toString())
    }

    fun writeTxt(book: Book, file: File) {
        val sb = StringBuilder()
        if (book.title.isNotBlank()) sb.append(book.title).append("\n")
        if (book.author.isNotBlank()) sb.append(book.author).append("\n")
        for ((t, d) in book.chapters) sb.append("\n\n").append(t).append("\n\n").append(d.plainText())
        file.writeText(sb.toString())
    }

    /** Книга по главам в HTML для читалки. */
    fun chapterHtml(doc: Doc, dark: Boolean, fontPx: Int, serif: Boolean = true): String {
        val html = HtmlDoc.write(doc, dark = dark)
        return html.replace("font-size:17px", "font-size:${fontPx}px").let { if (!serif) it.replace("font-family:'Times New Roman',serif", "font-family:sans-serif") else it }
    }
}

/** Текст и документ из любого поддерживаемого файла (кроме PDF и картинок — их читает приложение). */
object Extract {
    val TEXT_EXT = setOf("txt", "md", "csv", "tsv", "json", "xml", "log", "ini", "srt", "vtt", "yaml", "yml", "kt", "java", "py", "js", "html", "htm")
    val DOC_EXT = setOf("docx", "docm", "dotx", "odt", "rtf", "html", "htm", "md", "txt", "fb2", "epub")
    val SHEET_EXT = setOf("xlsx", "xlsm", "ods", "csv", "tsv")
    val SLIDE_EXT = setOf("pptx", "ppsx", "odp")

    fun doc(file: File): Doc = when (file.extension.lowercase()) {
        "docx", "docm", "dotx" -> Docx.read(file)
        "odt" -> Odf.readOdt(file)
        "rtf" -> Doc.fromText(Rtf.readText(file), markdown = false)
        "html", "htm", "xhtml" -> HtmlDoc.read(Data.readText(file), file.parentFile)
        "md", "markdown" -> Doc.fromText(Data.readText(file), markdown = true)
        "fb2", "epub" -> Ebook.read(file).toDoc()
        "xlsx", "xlsm", "ods", "csv", "tsv" -> workbook(file).let { wb -> Doc().apply { wb.sheets.forEach { s -> if (wb.sheets.size > 1) blocks += Para.of(s.name, PStyle.H2); blocks += Table(s.rows().map { it.toMutableList() }.toMutableList()) } } }
        "pptx", "ppsx", "odp" -> deck(file).let { d -> Doc().apply { d.slides.forEachIndexed { i, s -> blocks += Para.of(s.title.ifBlank { "Слайд ${i + 1}" }, PStyle.H2); s.bullets.forEach { b -> blocks += Para.of(b, PStyle.BULLET) }; s.image?.let { im -> val (w, h) = imageSize(im); blocks += Image(im, s.imageExt, w, h) } } } }
        "json" -> Data.jsonToRows(Data.parseJson(Data.readText(file))).let { Doc(mutableListOf(Table(it.map { r -> r.toMutableList() }.toMutableList()))) }
        "srt", "vtt" -> Doc.fromText(Srt.read(Data.readText(file)).joinToString("\n\n") { it.text }, markdown = false)
        else -> Doc.fromText(Data.readText(file), markdown = false)
    }

    fun workbook(file: File): Workbook = when (file.extension.lowercase()) {
        "xlsx", "xlsm" -> Xlsx.read(file)
        "ods" -> Odf.readOds(file)
        "csv", "tsv", "txt" -> Workbook.ofRows(Data.parseCsv(Data.readText(file)), file.nameWithoutExtension.take(31), boldHeader = false)
        "json" -> Workbook.ofRows(Data.jsonToRows(Data.parseJson(Data.readText(file))))
        "xml" -> Workbook.ofRows(Data.xmlToRows(Data.readText(file)))
        else -> throw IllegalArgumentException("Это не таблица: ${file.name}")
    }

    fun deck(file: File): Deck = when (file.extension.lowercase()) {
        "pptx", "ppsx" -> Pptx.read(file)
        "odp" -> Odf.readOdp(file)
        else -> Deck.fromDoc(doc(file))
    }

    fun text(file: File): String = when (file.extension.lowercase()) {
        "xlsx", "xlsm", "ods", "csv", "tsv" -> workbook(file).sheets.joinToString("\n\n") { s -> s.rows().joinToString("\n") { it.joinToString("\t") } }
        "pptx", "ppsx", "odp" -> deck(file).slides.joinToString("\n\n") { (listOf(it.title) + it.bullets).joinToString("\n") }
        in TEXT_EXT - setOf("html", "htm", "json", "srt", "vtt", "md") -> Data.readText(file)
        else -> doc(file).plainText()
    }
}
