package ru.officestudio.core

import org.xmlpull.v1.XmlPullParser
import java.io.File

class Slide(
    var title: String = "",
    val bullets: MutableList<String> = mutableListOf(),
    var image: ByteArray? = null,
    var imageExt: String = "png",
    var notes: String = "",
)

data class DeckTheme(val name: String, val bg: Int, val title: Int, val text: Int, val accent: Int, val bg2: Int)

class Deck(val slides: MutableList<Slide> = mutableListOf(), var theme: Int = 0, var title: String = "") {
    companion object {
        val THEMES = listOf(
            DeckTheme("Океан", 0x0F2A47, 0xFFFFFF, 0xDCE8F5, 0x3DB5FF, 0x16406B),
            DeckTheme("Светлая", 0xFFFFFF, 0x1B2A41, 0x33415C, 0x3D7BFF, 0xEEF3FB),
            DeckTheme("Закат", 0x2B1537, 0xFFE3C7, 0xF5D9E8, 0xFF7A59, 0x4A1F4F),
            DeckTheme("Лес", 0x0F2E22, 0xE8FFF1, 0xCDE9DA, 0x35D07F, 0x184A35),
            DeckTheme("Графит", 0x1E1F24, 0xFFFFFF, 0xC9CCD6, 0xFFC44D, 0x2C2E36),
            DeckTheme("Бумага", 0xFBF7EE, 0x3A2E1F, 0x4E4435, 0xC26B2B, 0xF1E9D8),
        )

        /** Слайды из документа: заголовки — новые слайды, абзацы — пункты. */
        fun fromDoc(doc: Doc, maxBullets: Int = 6): Deck {
            val deck = Deck()
            var cur: Slide? = null
            val title = doc.paragraphs.firstOrNull { it.style == PStyle.TITLE || it.style == PStyle.H1 }?.text ?: doc.title
            if (title.isNotBlank()) deck.slides += Slide(title = title)
            for (b in doc.blocks) {
                when (b) {
                    is Para -> {
                        if (b.isEmpty()) continue
                        if (b.style == PStyle.TITLE || b.style == PStyle.H1 || b.style == PStyle.H2) {
                            if (b.text == title && deck.slides.size == 1 && cur == null) continue
                            cur = Slide(title = b.text.take(90)); deck.slides += cur
                        } else {
                            if (cur == null || cur.bullets.size >= maxBullets) {
                                cur = Slide(title = cur?.title?.let { if (it.endsWith("(продолжение)")) it else "$it (продолжение)" } ?: "")
                                deck.slides += cur
                            }
                            cur.bullets += shorten(b.text)
                        }
                    }
                    is Image -> {
                        if (cur == null || cur.image != null) { cur = Slide(title = ""); deck.slides += cur }
                        cur.image = b.bytes; cur.imageExt = b.ext
                    }
                    is Table -> {
                        val s = Slide(title = cur?.title ?: "Таблица")
                        b.rows.take(maxBullets).forEach { s.bullets += it.joinToString(" | ") }
                        deck.slides += s; cur = s
                    }
                    else -> {}
                }
            }
            if (deck.slides.isEmpty()) deck.slides += Slide(title = "Презентация")
            return deck
        }

        fun shorten(t: String, max: Int = 160): String {
            val s = t.trim()
            if (s.length <= max) return s
            val cut = s.take(max)
            val dot = cut.lastIndexOfAny(charArrayOf('.', ';', '!', '?'))
            return if (dot > max / 2) cut.take(dot + 1) else cut.substringBeforeLast(' ') + "…"
        }
    }
}

object Pptx {
    const val W = 12192000L
    const val H = 6858000L

    // ------------------------------------------------------------------ чтение

    fun read(file: File): Deck = ZipIn(file).use { z -> read(z) }

    fun read(z: ZipIn): Deck {
        val deck = Deck()
        val presRels = Docx.readRels(z, "ppt/_rels/presentation.xml.rels")
        val order = mutableListOf<String>()
        z.bytes("ppt/presentation.xml")?.let { xml ->
            val p = Xml.parser(xml)
            var ev = p.eventType
            while (ev != XmlPullParser.END_DOCUMENT) {
                if (ev == XmlPullParser.START_TAG && Xml.local(p.name) == "sldId") {
                    presRels[Xml.a(p, "r:id")]?.let { order += "ppt/" + it.removePrefix("/ppt/").removePrefix("./") }
                }
                ev = p.next()
            }
        }
        if (order.isEmpty()) order += z.names.filter { Regex("ppt/slides/slide\\d+\\.xml").matches(it) }
            .sortedBy { it.filter { ch -> ch.isDigit() }.toIntOrNull() ?: 0 }
        for (path in order) {
            val xml = z.bytes(path) ?: continue
            val relsPath = path.substringBeforeLast('/') + "/_rels/" + path.substringAfterLast('/') + ".rels"
            val rels = Docx.readRels(z, relsPath)
            deck.slides += readSlide(xml, rels, z, path)
        }
        return deck
    }

    private fun readSlide(xml: ByteArray, rels: Map<String, String>, z: ZipIn, slidePath: String): Slide {
        val slide = Slide()
        val p = Xml.parser(xml)
        var inSp = false; var isTitle = false
        val paras = mutableListOf<String>()
        var curPara: StringBuilder? = null
        var ev = p.eventType
        while (ev != XmlPullParser.END_DOCUMENT) {
            if (ev == XmlPullParser.START_TAG) {
                when (Xml.local(p.name)) {
                    "sp" -> { inSp = true; isTitle = false; paras.clear() }
                    "ph" -> if (inSp) { val t = Xml.a(p, "type"); if (t == "title" || t == "ctrTitle") isTitle = true }
                    "p" -> if (inSp) curPara = StringBuilder()
                    "t" -> if (curPara != null) { curPara!!.append(p.nextText()); ev = p.eventType; continue }
                    "br" -> curPara?.append(' ')
                    "blip" -> if (slide.image == null) {
                        val target = rels[Xml.a(p, "r:embed")]
                        if (target != null) {
                            val path = normalize(slidePath.substringBeforeLast('/') + "/" + target)
                            z.bytes(path)?.let { slide.image = it; slide.imageExt = path.substringAfterLast('.', "png") }
                        }
                    }
                }
            } else if (ev == XmlPullParser.END_TAG) {
                when (Xml.local(p.name)) {
                    "p" -> if (curPara != null) { val t = curPara.toString().trim(); if (t.isNotEmpty()) paras += t; curPara = null }
                    "sp" -> {
                        if (isTitle && slide.title.isEmpty()) slide.title = paras.joinToString(" ")
                        else if (!isTitle && slide.title.isEmpty() && slide.bullets.isEmpty() && paras.size == 1 && paras[0].length < 90) slide.title = paras[0]
                        else slide.bullets += paras
                        inSp = false
                    }
                }
            }
            ev = p.next()
        }
        return slide
    }

    private fun normalize(path: String): String {
        val parts = ArrayDeque<String>()
        for (seg in path.split('/')) {
            when (seg) { ".." -> parts.removeLastOrNull(); ".", "" -> {}; else -> parts.addLast(seg) }
        }
        return parts.joinToString("/")
    }

    // ------------------------------------------------------------------ запись

    fun write(deck: Deck, file: File) {
        val th = Deck.THEMES[deck.theme.coerceIn(0, Deck.THEMES.lastIndex)]
        file.parentFile?.mkdirs()
        val n = deck.slides.size.coerceAtLeast(1)
        val slides = if (deck.slides.isEmpty()) listOf(Slide(title = deck.title.ifBlank { "Презентация" })) else deck.slides

        val ct = StringBuilder("""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Default Extension="png" ContentType="image/png"/><Default Extension="jpeg" ContentType="image/jpeg"/><Default Extension="gif" ContentType="image/gif"/>
<Override PartName="/ppt/presentation.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.presentation.main+xml"/>
<Override PartName="/ppt/slideMasters/slideMaster1.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slideMaster+xml"/>
<Override PartName="/ppt/slideLayouts/slideLayout1.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slideLayout+xml"/>
<Override PartName="/ppt/theme/theme1.xml" ContentType="application/vnd.openxmlformats-officedocument.theme+xml"/>
<Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/>
<Override PartName="/docProps/app.xml" ContentType="application/vnd.openxmlformats-officedocument.extended-properties+xml"/>""")
        for (i in 1..n) ct.append("\n<Override PartName=\"/ppt/slides/slide$i.xml\" ContentType=\"application/vnd.openxmlformats-officedocument.presentationml.slide+xml\"/>")
        ct.append("\n</Types>")

        val pres = StringBuilder("""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<p:presentation xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" saveSubsetFonts="1"><p:sldMasterIdLst><p:sldMasterId id="2147483648" r:id="rId1"/></p:sldMasterIdLst><p:sldIdLst>""")
        for (i in 1..n) pres.append("<p:sldId id=\"${255 + i}\" r:id=\"rId${i + 1}\"/>")
        pres.append("</p:sldIdLst><p:sldSz cx=\"$W\" cy=\"$H\"/><p:notesSz cx=\"6858000\" cy=\"9144000\"/><p:defaultTextStyle><a:defPPr><a:defRPr lang=\"ru-RU\"/></a:defPPr></p:defaultTextStyle></p:presentation>")

        val presRels = StringBuilder("""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideMaster" Target="slideMasters/slideMaster1.xml"/>""")
        for (i in 1..n) presRels.append("<Relationship Id=\"rId${i + 1}\" Type=\"http://schemas.openxmlformats.org/officeDocument/2006/relationships/slide\" Target=\"slides/slide$i.xml\"/>")
        presRels.append("<Relationship Id=\"rId${n + 2}\" Type=\"http://schemas.openxmlformats.org/officeDocument/2006/relationships/theme\" Target=\"theme/theme1.xml\"/></Relationships>")

        ZipOut(file).use { z ->
            z.put("[Content_Types].xml", ct.toString())
            z.put("_rels/.rels", Docx.ROOT_RELS.replace("word/document.xml", "ppt/presentation.xml"))
            z.put("docProps/core.xml", Docx.coreXml(deck.title, ""))
            z.put("docProps/app.xml", Docx.APP_XML)
            z.put("ppt/presentation.xml", pres.toString())
            z.put("ppt/_rels/presentation.xml.rels", presRels.toString())
            z.put("ppt/slideMasters/slideMaster1.xml", MASTER)
            z.put("ppt/slideMasters/_rels/slideMaster1.xml.rels", """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideLayout" Target="../slideLayouts/slideLayout1.xml"/><Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/theme" Target="../theme/theme1.xml"/></Relationships>""")
            z.put("ppt/slideLayouts/slideLayout1.xml", LAYOUT)
            z.put("ppt/slideLayouts/_rels/slideLayout1.xml.rels", """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideMaster" Target="../slideMasters/slideMaster1.xml"/></Relationships>""")
            z.put("ppt/theme/theme1.xml", theme(th))
            slides.forEachIndexed { i, s ->
                val hasImg = s.image != null
                val ext = if (s.imageExt.lowercase().startsWith("jp")) "jpeg" else if (s.imageExt.lowercase() == "gif") "gif" else "png"
                z.put("ppt/slides/slide${i + 1}.xml", slideXml(s, i, th))
                val rels = StringBuilder("""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideLayout" Target="../slideLayouts/slideLayout1.xml"/>""")
                if (hasImg) rels.append("<Relationship Id=\"rId2\" Type=\"http://schemas.openxmlformats.org/officeDocument/2006/relationships/image\" Target=\"../media/image${i + 1}.$ext\"/>")
                rels.append("</Relationships>")
                z.put("ppt/slides/_rels/slide${i + 1}.xml.rels", rels.toString())
                if (hasImg) z.put("ppt/media/image${i + 1}.$ext", s.image!!)
            }
        }
    }

    private fun hex(c: Int) = "%06X".format(c and 0xFFFFFF)

    private fun slideXml(s: Slide, index: Int, th: DeckTheme): String {
        val cover = index == 0 && s.bullets.isEmpty() && s.image == null
        val sb = StringBuilder("""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<p:sld xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"><p:cSld><p:bg><p:bgPr><a:solidFill><a:srgbClr val="${hex(th.bg)}"/></a:solidFill><a:effectLst/></p:bgPr></p:bg><p:spTree><p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr><p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/><a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr>""")
        // полоса-акцент
        sb.append(rect(10, 0, if (cover) H / 2 - 60000 else 1150000, W, 60000, th.accent))
        if (cover) {
            sb.append(textBox(2, "Заголовок", 700000, H / 2 - 1600000, W - 1400000, 1400000, s.title, 48, true, th.title, "ctr", "b", true))
            if (s.notes.isNotBlank()) sb.append(textBox(3, "Подзаголовок", 700000, H / 2 + 200000, W - 1400000, 900000, s.notes, 24, false, th.text, "ctr", "t", false))
        } else {
            sb.append(textBox(2, "Заголовок", 600000, 250000, W - 1200000, 850000, s.title, 34, true, th.title, "l", "b", true))
            val hasImg = s.image != null
            val textW = if (hasImg) W / 2 - 700000 else W - 1200000
            if (s.bullets.isNotEmpty()) sb.append(bullets(3, 600000, 1450000, textW, H - 1900000, s.bullets, th))
            if (hasImg) {
                val (iw, ih) = imageSize(s.image!!)
                val boxW = W / 2 - 500000; val boxH = H - 1900000
                val scale = minOf(boxW.toDouble() / iw.coerceAtLeast(1), boxH.toDouble() / ih.coerceAtLeast(1))
                val cw = (iw * scale).toLong(); val chh = (ih * scale).toLong()
                val x = if (s.bullets.isEmpty()) (W - cw) / 2 else W / 2 + 100000 + (boxW - cw) / 2
                val y = 1450000 + (boxH - chh) / 2
                sb.append("<p:pic><p:nvPicPr><p:cNvPr id=\"4\" name=\"Рисунок\"/><p:cNvPicPr><a:picLocks noChangeAspect=\"1\"/></p:cNvPicPr><p:nvPr/></p:nvPicPr><p:blipFill><a:blip r:embed=\"rId2\"/><a:stretch><a:fillRect/></a:stretch></p:blipFill><p:spPr><a:xfrm><a:off x=\"$x\" y=\"$y\"/><a:ext cx=\"$cw\" cy=\"$chh\"/></a:xfrm><a:prstGeom prst=\"rect\"><a:avLst/></a:prstGeom></p:spPr></p:pic>")
            }
        }
        sb.append("</p:spTree></p:cSld><p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sld>")
        return sb.toString()
    }

    private fun rect(id: Int, x: Long, y: Long, w: Long, h: Long, color: Int) =
        "<p:sp><p:nvSpPr><p:cNvPr id=\"$id\" name=\"Полоса\"/><p:cNvSpPr/><p:nvPr/></p:nvSpPr><p:spPr><a:xfrm><a:off x=\"$x\" y=\"$y\"/><a:ext cx=\"$w\" cy=\"$h\"/></a:xfrm><a:prstGeom prst=\"rect\"><a:avLst/></a:prstGeom><a:solidFill><a:srgbClr val=\"${hex(color)}\"/></a:solidFill><a:ln><a:noFill/></a:ln></p:spPr><p:txBody><a:bodyPr/><a:lstStyle/><a:p><a:endParaRPr lang=\"ru-RU\"/></a:p></p:txBody></p:sp>"

    private fun textBox(id: Int, name: String, x: Long, y: Long, w: Long, h: Long, text: String, size: Int, bold: Boolean, color: Int, algn: String, anchor: String, title: Boolean): String {
        val ph = if (title) "<p:nvPr><p:ph type=\"title\"/></p:nvPr>" else "<p:nvPr/>"
        return "<p:sp><p:nvSpPr><p:cNvPr id=\"$id\" name=\"$name\"/><p:cNvSpPr txBox=\"1\"/>$ph</p:nvSpPr><p:spPr><a:xfrm><a:off x=\"$x\" y=\"$y\"/><a:ext cx=\"$w\" cy=\"$h\"/></a:xfrm><a:prstGeom prst=\"rect\"><a:avLst/></a:prstGeom><a:noFill/></p:spPr>" +
            "<p:txBody><a:bodyPr wrap=\"square\" anchor=\"$anchor\"><a:normAutofit/></a:bodyPr><a:lstStyle/><a:p><a:pPr algn=\"$algn\"/><a:r><a:rPr lang=\"ru-RU\" sz=\"${size * 100}\" b=\"${if (bold) 1 else 0}\" dirty=\"0\"><a:solidFill><a:srgbClr val=\"${hex(color)}\"/></a:solidFill><a:latin typeface=\"Segoe UI\"/><a:cs typeface=\"Segoe UI\"/></a:rPr><a:t>${Xml.esc(text)}</a:t></a:r></a:p></p:txBody></p:sp>"
    }

    private fun bullets(id: Int, x: Long, y: Long, w: Long, h: Long, items: List<String>, th: DeckTheme): String {
        val size = when { items.size <= 3 -> 26; items.size <= 5 -> 22; else -> 18 }
        val sb = StringBuilder("<p:sp><p:nvSpPr><p:cNvPr id=\"$id\" name=\"Текст\"/><p:cNvSpPr txBox=\"1\"/><p:nvPr/></p:nvSpPr><p:spPr><a:xfrm><a:off x=\"$x\" y=\"$y\"/><a:ext cx=\"$w\" cy=\"$h\"/></a:xfrm><a:prstGeom prst=\"rect\"><a:avLst/></a:prstGeom><a:noFill/></p:spPr><p:txBody><a:bodyPr wrap=\"square\" anchor=\"t\"><a:normAutofit/></a:bodyPr><a:lstStyle/>")
        for (it in items) {
            sb.append("<a:p><a:pPr marL=\"342900\" indent=\"-342900\"><a:spcBef><a:spcPts val=\"900\"/></a:spcBef><a:buClr><a:srgbClr val=\"${hex(th.accent)}\"/></a:buClr><a:buFont typeface=\"Arial\"/><a:buChar char=\"•\"/></a:pPr>")
            sb.append("<a:r><a:rPr lang=\"ru-RU\" sz=\"${size * 100}\" dirty=\"0\"><a:solidFill><a:srgbClr val=\"${hex(th.text)}\"/></a:solidFill><a:latin typeface=\"Segoe UI\"/><a:cs typeface=\"Segoe UI\"/></a:rPr><a:t>${Xml.esc(it)}</a:t></a:r></a:p>")
        }
        sb.append("</p:txBody></p:sp>")
        return sb.toString()
    }

    private const val TREE = "<p:spTree><p:nvGrpSpPr><p:cNvPr id=\"1\" name=\"\"/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr><p:grpSpPr><a:xfrm><a:off x=\"0\" y=\"0\"/><a:ext cx=\"0\" cy=\"0\"/><a:chOff x=\"0\" y=\"0\"/><a:chExt cx=\"0\" cy=\"0\"/></a:xfrm></p:grpSpPr></p:spTree>"

    private const val MASTER = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<p:sldMaster xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"><p:cSld><p:bg><p:bgRef idx="1001"><a:schemeClr val="bg1"/></p:bgRef></p:bg>$TREE</p:cSld><p:clrMap bg1="lt1" tx1="dk1" bg2="lt2" tx2="dk2" accent1="accent1" accent2="accent2" accent3="accent3" accent4="accent4" accent5="accent5" accent6="accent6" hlink="hlink" folHlink="folHlink"/><p:sldLayoutIdLst><p:sldLayoutId id="2147483649" r:id="rId1"/></p:sldLayoutIdLst><p:txStyles><p:titleStyle><a:lvl1pPr><a:defRPr sz="4400"/></a:lvl1pPr></p:titleStyle><p:bodyStyle><a:lvl1pPr><a:defRPr sz="2800"/></a:lvl1pPr></p:bodyStyle><p:otherStyle><a:lvl1pPr><a:defRPr sz="1800"/></a:lvl1pPr></p:otherStyle></p:txStyles></p:sldMaster>"""

    private const val LAYOUT = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<p:sldLayout xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" type="blank" preserve="1"><p:cSld name="Пустой">$TREE</p:cSld><p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sldLayout>"""

    private fun theme(th: DeckTheme): String {
        fun clr(tag: String, c: Int) = "<a:$tag><a:srgbClr val=\"${hex(c)}\"/></a:$tag>"
        val fill = "<a:solidFill><a:schemeClr val=\"phClr\"/></a:solidFill>"
        val ln = "<a:ln w=\"9525\"><a:solidFill><a:schemeClr val=\"phClr\"/></a:solidFill></a:ln>"
        val eff = "<a:effectStyle><a:effectLst/></a:effectStyle>"
        return """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<a:theme xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" name="Office Studio"><a:themeElements><a:clrScheme name="Office Studio">""" +
            "<a:dk1><a:srgbClr val=\"000000\"/></a:dk1><a:lt1><a:srgbClr val=\"FFFFFF\"/></a:lt1>" +
            clr("dk2", 0x1B2A41) + clr("lt2", 0xEEF3FB) + clr("accent1", th.accent) + clr("accent2", 0xFF7A59) + clr("accent3", 0x35D07F) +
            clr("accent4", 0xFFC44D) + clr("accent5", 0x9B6BFF) + clr("accent6", 0x3DB5FF) + clr("hlink", 0x0563C1) + clr("folHlink", 0x954F72) +
            "</a:clrScheme><a:fontScheme name=\"Office Studio\"><a:majorFont><a:latin typeface=\"Segoe UI\"/><a:ea typeface=\"\"/><a:cs typeface=\"\"/></a:majorFont><a:minorFont><a:latin typeface=\"Segoe UI\"/><a:ea typeface=\"\"/><a:cs typeface=\"\"/></a:minorFont></a:fontScheme>" +
            "<a:fmtScheme name=\"Office Studio\"><a:fillStyleLst>$fill$fill$fill</a:fillStyleLst><a:lnStyleLst>$ln$ln$ln</a:lnStyleLst><a:effectStyleLst>$eff$eff$eff</a:effectStyleLst><a:bgFillStyleLst>$fill$fill$fill</a:bgFillStyleLst></a:fmtScheme>" +
            "</a:themeElements><a:objectDefaults/><a:extraClrSchemeLst/></a:theme>"
    }
}
