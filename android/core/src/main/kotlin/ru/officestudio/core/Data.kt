package ru.officestudio.core

import java.io.File
import java.nio.ByteBuffer
import java.nio.charset.CharacterCodingException
import java.nio.charset.Charset
import java.nio.charset.CodingErrorAction

/** Таблицы в текстовых форматах: CSV, JSON, XML; чистка, объединение, разбиение. */
object Data {

    /** Текст файла: UTF-8, иначе Windows-1251 (частый случай для русских файлов). */
    fun readText(file: File): String = decode(file.readBytes())

    fun decode(bytes: ByteArray): String {
        if (bytes.size >= 3 && bytes[0] == 0xEF.toByte() && bytes[1] == 0xBB.toByte() && bytes[2] == 0xBF.toByte())
            return String(bytes, 3, bytes.size - 3, Charsets.UTF_8)
        if (bytes.size >= 2 && bytes[0] == 0xFF.toByte() && bytes[1] == 0xFE.toByte()) return String(bytes, Charsets.UTF_16LE).drop(1)
        if (bytes.size >= 2 && bytes[0] == 0xFE.toByte() && bytes[1] == 0xFF.toByte()) return String(bytes, Charsets.UTF_16BE).drop(1)
        return try {
            Charsets.UTF_8.newDecoder().onMalformedInput(CodingErrorAction.REPORT).onUnmappableCharacter(CodingErrorAction.REPORT)
                .decode(ByteBuffer.wrap(bytes)).toString()
        } catch (e: CharacterCodingException) {
            val cp1251 = String(bytes, Charset.forName("windows-1251"))
            val koi = String(bytes, Charset.forName("KOI8-R"))
            // у KOI8-R в русском тексте много заглавных — выбираем вариант, где больше строчных кириллических
            fun lowerCyr(s: String) = s.count { it in 'а'..'я' }
            if (lowerCyr(koi) > lowerCyr(cp1251) * 1.3) koi else cp1251
        }
    }

    // ------------------------------------------------------------------ CSV

    fun detectDelimiter(text: String): Char {
        val sample = text.lineSequence().take(10).joinToString("\n")
        return listOf(';', ',', '\t', '|').maxByOrNull { d -> sample.count { it == d } } ?: ','
    }

    fun parseCsv(text: String, delim: Char = detectDelimiter(text)): List<List<String>> {
        val rows = mutableListOf<List<String>>()
        var row = mutableListOf<String>()
        val cell = StringBuilder()
        var inQ = false
        var i = 0
        val s = text.removePrefix("\uFEFF")
        while (i < s.length) {
            val ch = s[i]
            if (inQ) {
                if (ch == '"') {
                    if (i + 1 < s.length && s[i + 1] == '"') { cell.append('"'); i++ } else inQ = false
                } else cell.append(ch)
            } else when (ch) {
                '"' -> inQ = true
                delim -> { row += cell.toString(); cell.clear() }
                '\r' -> {}
                '\n' -> { row += cell.toString(); cell.clear(); rows += row; row = mutableListOf() }
                else -> cell.append(ch)
            }
            i++
        }
        if (cell.isNotEmpty() || row.isNotEmpty()) { row += cell.toString(); rows += row }
        return rows.filterNot { it.size == 1 && it[0].isEmpty() }
    }

    fun toCsv(rows: List<List<String>>, delim: Char = ';'): String {
        val sb = StringBuilder("\uFEFF")
        for (r in rows) {
            sb.append(r.joinToString(delim.toString()) { v ->
                if (v.contains(delim) || v.contains('"') || v.contains('\n') || v.contains('\r')) "\"" + v.replace("\"", "\"\"") + "\"" else v
            }).append("\r\n")
        }
        return sb.toString()
    }

    // ------------------------------------------------------------------ JSON (свой небольшой разбор)

    fun parseJson(text: String): Any? = JsonReader(text.trim().removePrefix("\uFEFF")).value()

    private class JsonReader(val s: String) {
        var i = 0
        fun ws() { while (i < s.length && s[i].isWhitespace()) i++ }
        fun value(): Any? {
            ws()
            if (i >= s.length) return null
            return when (s[i]) {
                '{' -> obj(); '[' -> arr(); '"' -> str()
                't' -> { i += 4; true }; 'f' -> { i += 5; false }; 'n' -> { i += 4; null }
                else -> num()
            }
        }
        fun obj(): Map<String, Any?> {
            val m = LinkedHashMap<String, Any?>(); i++
            while (true) {
                ws(); if (i >= s.length) break
                if (s[i] == '}') { i++; break }
                if (s[i] == ',') { i++; continue }
                val k = str(); ws(); if (i < s.length && s[i] == ':') i++
                m[k] = value()
            }
            return m
        }
        fun arr(): List<Any?> {
            val l = mutableListOf<Any?>(); i++
            while (true) {
                ws(); if (i >= s.length) break
                if (s[i] == ']') { i++; break }
                if (s[i] == ',') { i++; continue }
                l += value()
            }
            return l
        }
        fun str(): String {
            val sb = StringBuilder(); i++
            while (i < s.length && s[i] != '"') {
                if (s[i] == '\\' && i + 1 < s.length) {
                    i++
                    when (s[i]) {
                        'n' -> sb.append('\n'); 't' -> sb.append('\t'); 'r' -> sb.append('\r'); 'b' -> sb.append('\b'); 'f' -> sb.append('\u000C')
                        'u' -> { sb.append(s.substring(i + 1, minOf(s.length, i + 5)).toInt(16).toChar()); i += 4 }
                        else -> sb.append(s[i])
                    }
                } else sb.append(s[i])
                i++
            }
            i++
            return sb.toString()
        }
        fun num(): Any {
            val st = i
            while (i < s.length && (s[i].isDigit() || s[i] in "+-.eE")) i++
            val t = s.substring(st, i)
            if (t.isEmpty()) { i++; return "" }
            return t.toLongOrNull() ?: t.toDoubleOrNull() ?: t
        }
    }

    fun jsonString(v: Any?, indent: Int = 0, pretty: Boolean = true): String {
        val pad = if (pretty) "  ".repeat(indent) else ""
        val pad1 = if (pretty) "  ".repeat(indent + 1) else ""
        val nl = if (pretty) "\n" else ""
        return when (v) {
            null -> "null"
            is Boolean, is Int, is Long -> v.toString()
            is Double -> if (v == Math.rint(v) && kotlin.math.abs(v) < 1e15) v.toLong().toString() else v.toString()
            is Number -> v.toString()
            is Map<*, *> -> if (v.isEmpty()) "{}" else v.entries.joinToString(",$nl", "{$nl", "$nl$pad}") { (k, x) -> pad1 + quote(k.toString()) + (if (pretty) ": " else ":") + jsonString(x, indent + 1, pretty) }
            is List<*> -> if (v.isEmpty()) "[]" else v.joinToString(",$nl", "[$nl", "$nl$pad]") { pad1 + jsonString(it, indent + 1, pretty) }
            else -> quote(v.toString())
        }
    }

    fun quote(s: String): String {
        val sb = StringBuilder("\"")
        for (c in s) when (c) {
            '"' -> sb.append("\\\""); '\\' -> sb.append("\\\\"); '\n' -> sb.append("\\n"); '\r' -> sb.append("\\r"); '\t' -> sb.append("\\t")
            else -> if (c.code < 0x20) sb.append("\\u%04x".format(c.code)) else sb.append(c)
        }
        return sb.append('"').toString()
    }

    /** JSON → строки таблицы (массив объектов или объект с массивом внутри). */
    fun jsonToRows(v: Any?): List<List<String>> {
        val list: List<Any?> = when (v) {
            is List<*> -> v
            is Map<*, *> -> (v.values.firstOrNull { it is List<*> } as? List<Any?>) ?: listOf(v)
            else -> listOf(v)
        }
        val keys = LinkedHashSet<String>()
        val flat = list.map { item -> flatten(item).also { keys.addAll(it.keys) } }
        if (keys.isEmpty()) return list.map { listOf(it?.toString() ?: "") }
        val header = keys.toList()
        return listOf(header) + flat.map { m -> header.map { m[it] ?: "" } }
    }

    private fun flatten(v: Any?, prefix: String = ""): Map<String, String> {
        val out = LinkedHashMap<String, String>()
        when (v) {
            is Map<*, *> -> for ((k, x) in v) {
                val key = if (prefix.isEmpty()) k.toString() else "$prefix.$k"
                if (x is Map<*, *>) out.putAll(flatten(x, key))
                else if (x is List<*>) out[key] = x.joinToString(", ") { (it as? Map<*, *>)?.let { m -> jsonString(m, pretty = false) } ?: it.toString() }
                else out[key] = when (x) { null -> ""; is Double -> Xlsx.fmtNum(x); else -> x.toString() }
            }
            else -> out[prefix.ifEmpty { "значение" }] = v?.toString() ?: ""
        }
        return out
    }

    fun rowsToJson(rows: List<List<String>>): String {
        if (rows.isEmpty()) return "[]"
        val header = rows[0].mapIndexed { i, h -> h.ifBlank { "col${i + 1}" } }
        val list = rows.drop(1).map { r -> LinkedHashMap<String, Any?>().apply { header.forEachIndexed { i, h -> val v = r.getOrElse(i) { "" }; put(h, Xlsx.toNumber(v)?.takeIf { !v.startsWith("0") || v == "0" || v.startsWith("0.") || v.startsWith("0,") } ?: v) } } }
        return jsonString(list)
    }

    fun rowsToXml(rows: List<List<String>>): String {
        val sb = StringBuilder("<?xml version=\"1.0\" encoding=\"UTF-8\"?>\n<rows>\n")
        if (rows.isNotEmpty()) {
            val header = rows[0].mapIndexed { i, h -> xmlName(h.ifBlank { "col${i + 1}" }) }
            for (r in rows.drop(1)) {
                sb.append("  <row>\n")
                header.forEachIndexed { i, h -> sb.append("    <$h>").append(Xml.esc(r.getOrElse(i) { "" })).append("</$h>\n") }
                sb.append("  </row>\n")
            }
        }
        return sb.append("</rows>\n").toString()
    }

    private fun xmlName(s: String): String {
        var n = s.trim().replace(Regex("[^\\p{L}\\p{N}_.-]"), "_")
        if (n.isEmpty() || !(n[0].isLetter() || n[0] == '_')) n = "_$n"
        return n
    }

    /** XML → таблица: повторяющиеся элементы — строки, их дочерние элементы/атрибуты — столбцы. */
    fun xmlToRows(text: String): List<List<String>> {
        val p = Xml.parser(text.toByteArray(Charsets.UTF_8))
        data class Node(val name: String, val attrs: Map<String, String>, val children: MutableList<Node> = mutableListOf(), var text: String = "")
        val root = Node("#root", emptyMap())
        val stack = ArrayDeque<Node>().apply { add(root) }
        var ev = p.eventType
        while (ev != org.xmlpull.v1.XmlPullParser.END_DOCUMENT) {
            when (ev) {
                org.xmlpull.v1.XmlPullParser.START_TAG -> {
                    val attrs = (0 until p.attributeCount).associate { p.getAttributeName(it) to p.getAttributeValue(it) }
                    val n = Node(Xml.local(p.name), attrs); stack.last().children += n; stack.addLast(n)
                }
                org.xmlpull.v1.XmlPullParser.TEXT -> stack.last().text += p.text
                org.xmlpull.v1.XmlPullParser.END_TAG -> stack.removeLast()
            }
            ev = p.next()
        }
        // ищем узел, у которого больше всего одинаковых детей
        var best: List<Node> = emptyList()
        fun walk(n: Node) {
            val groups = n.children.groupBy { it.name }.values.maxByOrNull { it.size } ?: emptyList()
            if (groups.size > best.size) best = groups
            n.children.forEach { walk(it) }
        }
        walk(root)
        if (best.isEmpty()) return emptyList()
        val keys = LinkedHashSet<String>()
        val maps = best.map { n ->
            val m = LinkedHashMap<String, String>()
            n.attrs.forEach { (k, v) -> m["@$k"] = v }
            n.children.forEach { c -> m[c.name] = if (c.children.isEmpty()) c.text.trim() else c.children.joinToString(" ") { it.text.trim() } }
            if (n.children.isEmpty() && n.text.isNotBlank()) m[n.name] = n.text.trim()
            keys.addAll(m.keys); m
        }
        val header = keys.toList()
        return listOf(header) + maps.map { m -> header.map { m[it] ?: "" } }
    }

    // ------------------------------------------------------------------ обработка таблиц

    data class CleanReport(val rows: List<List<String>>, val removedEmpty: Int, val removedDupes: Int, val trimmed: Int)

    fun clean(rows: List<List<String>>, trim: Boolean = true, dropEmpty: Boolean = true, dropDupes: Boolean = true, fixCase: Boolean = false): CleanReport {
        var trimmed = 0
        var out = rows.map { r -> r.map { v ->
            var x = v
            if (trim) { val t = v.trim().replace(Regex("[ \\u00A0]{2,}"), " "); if (t != v) trimmed++; x = t }
            if (fixCase && x.length > 1 && x.all { !it.isLetter() || it.isUpperCase() } && x.any { it.isLetter() }) x = x.lowercase().replaceFirstChar { it.uppercase() }
            x
        } }
        val width = out.maxOfOrNull { it.size } ?: 0
        out = out.map { it + List(width - it.size) { "" } }
        var empty = 0
        if (dropEmpty) { val before = out.size; out = out.filter { r -> r.any { it.isNotBlank() } }; empty = before - out.size }
        var dupes = 0
        if (dropDupes && out.isNotEmpty()) {
            val seen = HashSet<String>(); val head = out.first()
            val body = out.drop(1).filter { seen.add(it.joinToString("\u0001") { v -> v.lowercase() }) }
            dupes = out.size - 1 - body.size; out = listOf(head) + body
        }
        // пустые столбцы
        if (dropEmpty && out.isNotEmpty()) {
            val keep = (0 until width).filter { c -> out.any { it.getOrElse(c) { "" }.isNotBlank() } }
            out = out.map { r -> keep.map { r.getOrElse(it) { "" } } }
        }
        return CleanReport(out, empty, dupes, trimmed)
    }

    /** Объединение таблиц: столбцы сопоставляются по заголовкам. */
    fun merge(tables: List<Pair<String, List<List<String>>>>, addSource: Boolean = true): List<List<String>> {
        val header = LinkedHashSet<String>()
        tables.forEach { (_, rows) -> rows.firstOrNull()?.forEach { header += it.trim() } }
        val h = header.toList()
        val out = mutableListOf<List<String>>()
        out += if (addSource) h + "Источник" else h
        for ((name, rows) in tables) {
            if (rows.isEmpty()) continue
            val idx = rows[0].map { it.trim() }
            for (r in rows.drop(1)) {
                val line = h.map { col -> val i = idx.indexOf(col); if (i >= 0) r.getOrElse(i) { "" } else "" }
                out += if (addSource) line + name else line
            }
        }
        return out
    }

    /** Разбить по значению столбца или по N строк. */
    fun split(rows: List<List<String>>, byColumn: Int?, chunk: Int): List<Pair<String, List<List<String>>>> {
        if (rows.isEmpty()) return emptyList()
        val head = rows[0]; val body = rows.drop(1)
        if (byColumn != null) {
            return body.groupBy { it.getOrElse(byColumn) { "" }.ifBlank { "пусто" } }.map { (k, v) -> k to (listOf(head) + v) }
        }
        val n = chunk.coerceAtLeast(1)
        return body.chunked(n).mapIndexed { i, part -> "часть ${i + 1}" to (listOf(head) + part) }
    }
}
