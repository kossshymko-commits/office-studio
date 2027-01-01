package ru.officestudio.core

import org.xmlpull.v1.XmlPullParser
import org.xmlpull.v1.XmlPullParserFactory
import java.io.ByteArrayOutputStream
import java.io.File
import java.io.InputStream
import java.util.zip.ZipEntry
import java.util.zip.ZipFile
import java.util.zip.ZipOutputStream

/** Простая модель текстового документа: абзацы с оформлением, таблицы, картинки. */
enum class PStyle { NORMAL, TITLE, H1, H2, H3, BULLET, NUMBERED, QUOTE, CODE }
enum class Align { LEFT, CENTER, RIGHT, JUSTIFY }

data class Run(
    var text: String,
    var bold: Boolean = false,
    var italic: Boolean = false,
    var underline: Boolean = false,
    var strike: Boolean = false,
    var sizePt: Float? = null,
    var color: Int? = null,          // 0xRRGGBB
    var highlight: Int? = null,      // 0xRRGGBB
    var font: String? = null,
)

sealed class Block

class Para(
    val runs: MutableList<Run> = mutableListOf(),
    var style: PStyle = PStyle.NORMAL,
    var align: Align = Align.LEFT,
    var firstIndentCm: Float? = null,
    var lineSpacing: Float? = null,   // 1.0, 1.5 ...
) : Block() {
    val text: String get() = runs.joinToString("") { it.text }
    fun isEmpty() = runs.all { it.text.isBlank() }

    companion object {
        fun of(text: String, style: PStyle = PStyle.NORMAL, align: Align = Align.LEFT, bold: Boolean = false) =
            Para(mutableListOf(Run(text, bold = bold)), style, align)
    }
}

class Table(val rows: MutableList<MutableList<String>> = mutableListOf(), var header: Boolean = true) : Block()

class Image(val bytes: ByteArray, val ext: String, val widthPx: Int, val heightPx: Int, var widthCm: Float = 12f) : Block()

object PageBreak : Block()

class PageSetup(
    var marginLeftMm: Float = 30f,
    var marginRightMm: Float = 15f,
    var marginTopMm: Float = 20f,
    var marginBottomMm: Float = 20f,
    var landscape: Boolean = false,
)

class Doc(
    val blocks: MutableList<Block> = mutableListOf(),
    var title: String = "",
    var author: String = "",
    val page: PageSetup = PageSetup(),
    var defaultFont: String = "Times New Roman",
    var defaultSizePt: Float = 14f,
    var pageNumbers: Boolean = false,
    /** Найденные в файле стили (для проверки по ГОСТ) */
    val facts: MutableMap<String, String> = mutableMapOf(),
) {
    val paragraphs: List<Para> get() = blocks.filterIsInstance<Para>()

    fun plainText(): String {
        val sb = StringBuilder()
        var num = 0
        for (b in blocks) {
            when (b) {
                is Para -> {
                    if (b.style == PStyle.NUMBERED) { num++; sb.append(num).append(". ") } else num = 0
                    if (b.style == PStyle.BULLET) sb.append("• ")
                    sb.append(b.text).append('\n')
                }
                is Table -> { b.rows.forEach { sb.append(it.joinToString("\t")).append('\n') }; sb.append('\n') }
                is Image -> {}
                PageBreak -> sb.append('\n')
            }
        }
        return sb.toString().trimEnd() + "\n"
    }

    companion object {
        /** Документ из простого текста: пустая строка — новый абзац, строки «# » — заголовки, «- » — списки. */
        fun fromText(text: String, markdown: Boolean = true): Doc {
            val d = Doc()
            val lines = text.replace("\r\n", "\n").replace('\r', '\n').split('\n')
            var tableRows: MutableList<MutableList<String>>? = null
            fun flushTable() { tableRows?.let { if (it.isNotEmpty()) d.blocks += Table(it) }; tableRows = null }
            for (raw in lines) {
                val line = raw.trimEnd()
                if (markdown && line.trimStart().startsWith("|") && line.trimEnd().endsWith("|")) {
                    val cells = line.trim().trim('|').split('|').map { it.trim() }
                    if (cells.all { it.matches(Regex(":?-{2,}:?")) }) continue
                    if (tableRows == null) tableRows = mutableListOf()
                    tableRows!!.add(cells.toMutableList()); continue
                } else flushTable()
                if (line.isBlank()) continue
                if (markdown) {
                    val t = line.trimStart()
                    when {
                        t.startsWith("### ") -> { d.blocks += Para(parseInline(t.drop(4)), PStyle.H3); continue }
                        t.startsWith("## ") -> { d.blocks += Para(parseInline(t.drop(3)), PStyle.H2); continue }
                        t.startsWith("# ") -> { d.blocks += Para(parseInline(t.drop(2)), PStyle.H1); continue }
                        t.startsWith("- ") || t.startsWith("* ") || t.startsWith("• ") -> { d.blocks += Para(parseInline(t.drop(2)), PStyle.BULLET); continue }
                        Regex("^\\d{1,3}[.)] .*").matches(t) -> { d.blocks += Para(parseInline(t.substringAfter(' ')), PStyle.NUMBERED); continue }
                        t.startsWith("> ") -> { d.blocks += Para(parseInline(t.drop(2)), PStyle.QUOTE); continue }
                    }
                    d.blocks += Para(parseInline(line))
                } else d.blocks += Para(mutableListOf(Run(line)))
            }
            flushTable()
            return d
        }

        /** **жирный** и *курсив* внутри строки. */
        fun parseInline(s: String): MutableList<Run> {
            val out = mutableListOf<Run>()
            val re = Regex("\\*\\*(.+?)\\*\\*|\\*(.+?)\\*")
            var pos = 0
            for (m in re.findAll(s)) {
                if (m.range.first > pos) out += Run(s.substring(pos, m.range.first))
                if (m.groupValues[1].isNotEmpty()) out += Run(m.groupValues[1], bold = true)
                else out += Run(m.groupValues[2], italic = true)
                pos = m.range.last + 1
            }
            if (pos < s.length) out += Run(s.substring(pos))
            if (out.isEmpty()) out += Run("")
            return out
        }
    }
}

/** Общие помощники для XML и ZIP. */
object Xml {
    private val factory: XmlPullParserFactory by lazy {
        XmlPullParserFactory.newInstance().apply { isNamespaceAware = false }
    }

    fun parser(input: InputStream): XmlPullParser {
        val p = factory.newPullParser()
        p.setInput(input, "UTF-8")
        return p
    }

    fun parser(bytes: ByteArray): XmlPullParser = parser(bytes.inputStream())

    fun esc(s: String): String {
        val sb = StringBuilder(s.length + 16)
        for (ch in s) {
            when (ch) {
                '&' -> sb.append("&amp;")
                '<' -> sb.append("&lt;")
                '>' -> sb.append("&gt;")
                '"' -> sb.append("&quot;")
                '\'' -> sb.append("&apos;")
                else -> if (ch.code < 0x20 && ch != '\t' && ch != '\n' && ch != '\r') { /* недопустимый символ */ } else sb.append(ch)
            }
        }
        return sb.toString()
    }

    /** Атрибут по точному имени с префиксом (w:val) или без префикса. */
    fun a(p: XmlPullParser, qname: String): String? {
        val local = qname.substringAfter(':')
        var fallback: String? = null
        for (i in 0 until p.attributeCount) {
            val n = p.getAttributeName(i)
            if (n == qname) return p.getAttributeValue(i)
            if (n.substringAfter(':') == local && fallback == null) fallback = p.getAttributeValue(i)
        }
        return fallback
    }

    fun local(name: String?): String = name?.substringAfter(':') ?: ""
}

class ZipIn(file: File) : AutoCloseable {
    private val zip = ZipFile(file)
    val names: List<String> = zip.entries().toList().map { it.name }
    fun has(name: String) = zip.getEntry(name) != null
    fun bytes(name: String): ByteArray? = zip.getEntry(name)?.let { e -> zip.getInputStream(e).use { it.readBytes() } }
    fun text(name: String): String? = bytes(name)?.toString(Charsets.UTF_8)
    override fun close() = zip.close()
}

class ZipOut(file: File) : AutoCloseable {
    private val zos = ZipOutputStream(file.outputStream().buffered())
    fun put(name: String, data: ByteArray, store: Boolean = false) {
        val e = ZipEntry(name)
        if (store) {
            e.method = ZipEntry.STORED
            e.size = data.size.toLong(); e.compressedSize = data.size.toLong()
            val crc = java.util.zip.CRC32(); crc.update(data); e.crc = crc.value
        }
        zos.putNextEntry(e); zos.write(data); zos.closeEntry()
    }
    fun put(name: String, text: String) = put(name, text.toByteArray(Charsets.UTF_8))
    override fun close() = zos.close()
}

fun InputStream.readAllBytesCompat(): ByteArray {
    val bos = ByteArrayOutputStream()
    copyTo(bos)
    return bos.toByteArray()
}

fun imageSize(bytes: ByteArray): Pair<Int, Int> {
    // PNG
    if (bytes.size > 24 && bytes[0] == 0x89.toByte() && bytes[1] == 'P'.code.toByte()) {
        val w = ((bytes[16].toInt() and 0xff) shl 24) or ((bytes[17].toInt() and 0xff) shl 16) or ((bytes[18].toInt() and 0xff) shl 8) or (bytes[19].toInt() and 0xff)
        val h = ((bytes[20].toInt() and 0xff) shl 24) or ((bytes[21].toInt() and 0xff) shl 16) or ((bytes[22].toInt() and 0xff) shl 8) or (bytes[23].toInt() and 0xff)
        return w to h
    }
    // JPEG
    if (bytes.size > 4 && bytes[0] == 0xFF.toByte() && bytes[1] == 0xD8.toByte()) {
        var i = 2
        while (i + 9 < bytes.size) {
            if (bytes[i] != 0xFF.toByte()) { i++; continue }
            val marker = bytes[i + 1].toInt() and 0xff
            val len = ((bytes[i + 2].toInt() and 0xff) shl 8) or (bytes[i + 3].toInt() and 0xff)
            if (marker in 0xC0..0xCF && marker != 0xC4 && marker != 0xC8 && marker != 0xCC) {
                val h = ((bytes[i + 5].toInt() and 0xff) shl 8) or (bytes[i + 6].toInt() and 0xff)
                val w = ((bytes[i + 7].toInt() and 0xff) shl 8) or (bytes[i + 8].toInt() and 0xff)
                return w to h
            }
            i += 2 + len
        }
    }
    return 800 to 600
}
