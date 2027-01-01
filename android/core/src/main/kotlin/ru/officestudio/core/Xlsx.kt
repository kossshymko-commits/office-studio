package ru.officestudio.core

import org.xmlpull.v1.XmlPullParser
import java.io.File
import java.util.Calendar
import java.util.GregorianCalendar
import java.util.Locale

/** Ячейка: value — то, что видно (для формул — вычисленное значение). */
class Cell(var value: String = "", var formula: String? = null, var bold: Boolean = false) {
    fun copy() = Cell(value, formula, bold)
}

class Sheet(var name: String) {
    val cells = HashMap<Long, Cell>()
    val colWidths = HashMap<Int, Float>()

    fun key(r: Int, c: Int): Long = (r.toLong() shl 20) or c.toLong()
    fun get(r: Int, c: Int): Cell? = cells[key(r, c)]
    fun text(r: Int, c: Int): String = cells[key(r, c)]?.value ?: ""
    fun set(r: Int, c: Int, value: String, formula: String? = null, bold: Boolean = false) {
        if (value.isEmpty() && formula == null) { cells.remove(key(r, c)); return }
        cells[key(r, c)] = Cell(value, formula, bold)
    }
    val maxRow: Int get() = cells.keys.maxOfOrNull { (it shr 20).toInt() } ?: -1
    val maxCol: Int get() = cells.keys.maxOfOrNull { (it and 0xFFFFF).toInt() } ?: -1

    fun rows(): List<List<String>> {
        val mr = maxRow; val mc = maxCol
        return (0..mr).map { r -> (0..mc).map { c -> text(r, c) } }
    }

    fun setRows(rows: List<List<String>>, boldHeader: Boolean = false) {
        cells.clear()
        rows.forEachIndexed { r, row -> row.forEachIndexed { c, v -> if (v.isNotEmpty()) set(r, c, v, bold = boldHeader && r == 0) } }
    }

    fun insertRow(at: Int) = shift(rowAt = at, delta = 1)
    fun deleteRow(at: Int) { (0..maxCol).forEach { cells.remove(key(at, it)) }; shift(rowAt = at + 1, delta = -1) }
    fun insertCol(at: Int) = shiftCol(at, 1)
    fun deleteCol(at: Int) { (0..maxRow).forEach { cells.remove(key(it, at)) }; shiftCol(at + 1, -1) }

    private fun shift(rowAt: Int, delta: Int) {
        val moved = cells.filterKeys { (it shr 20).toInt() >= rowAt }.toList()
        moved.forEach { cells.remove(it.first) }
        moved.forEach { (k, v) -> cells[key((k shr 20).toInt() + delta, (k and 0xFFFFF).toInt())] = v }
    }

    private fun shiftCol(colAt: Int, delta: Int) {
        val moved = cells.filterKeys { (it and 0xFFFFF).toInt() >= colAt }.toList()
        moved.forEach { cells.remove(it.first) }
        moved.forEach { (k, v) -> cells[key((k shr 20).toInt(), (k and 0xFFFFF).toInt() + delta)] = v }
    }

    fun copy(): Sheet {
        val s = Sheet(name)
        cells.forEach { (k, v) -> s.cells[k] = v.copy() }
        s.colWidths.putAll(colWidths)
        return s
    }
}

class Workbook(val sheets: MutableList<Sheet> = mutableListOf(Sheet("Лист1"))) {
    fun sheet(name: String) = sheets.firstOrNull { it.name.equals(name, true) }

    /** Пересчитать все формулы. */
    fun recalc() = Formula.recalc(this)

    companion object {
        fun ofRows(rows: List<List<String>>, name: String = "Лист1", boldHeader: Boolean = true): Workbook {
            val s = Sheet(name); s.setRows(rows, boldHeader); return Workbook(mutableListOf(s))
        }
    }
}

object Xlsx {

    fun colName(c: Int): String {
        var n = c + 1
        val sb = StringBuilder()
        while (n > 0) { val m = (n - 1) % 26; sb.insert(0, ('A' + m)); n = (n - 1) / 26 }
        return sb.toString()
    }

    fun ref(r: Int, c: Int) = colName(c) + (r + 1)

    /** "B12" → (11, 1) */
    fun parseRef(s: String): Pair<Int, Int>? {
        val m = Regex("^\\$?([A-Za-z]{1,3})\\$?(\\d{1,7})$").find(s.trim()) ?: return null
        var c = 0
        for (ch in m.groupValues[1].uppercase()) c = c * 26 + (ch - 'A' + 1)
        return (m.groupValues[2].toInt() - 1) to (c - 1)
    }

    // ------------------------------------------------------------------ чтение

    fun read(file: File): Workbook = ZipIn(file).use { z -> read(z) }

    fun read(z: ZipIn): Workbook {
        val shared = readShared(z)
        val dateStyles = readDateStyles(z)
        val wbRels = Docx.readRels(z, "xl/_rels/workbook.xml.rels")
        val sheetsInfo = mutableListOf<Pair<String, String>>()   // name -> path
        z.bytes("xl/workbook.xml")?.let { xml ->
            val p = Xml.parser(xml)
            var ev = p.eventType
            while (ev != XmlPullParser.END_DOCUMENT) {
                if (ev == XmlPullParser.START_TAG && Xml.local(p.name) == "sheet") {
                    val name = Xml.a(p, "name") ?: "Лист${sheetsInfo.size + 1}"
                    val rid = Xml.a(p, "r:id")
                    val target = wbRels[rid] ?: "worksheets/sheet${sheetsInfo.size + 1}.xml"
                    val path = if (target.startsWith("/")) target.removePrefix("/") else "xl/" + target.removePrefix("./")
                    sheetsInfo += name to path
                }
                ev = p.next()
            }
        }
        if (sheetsInfo.isEmpty()) {
            z.names.filter { it.startsWith("xl/worksheets/sheet") && it.endsWith(".xml") }.sorted()
                .forEachIndexed { i, path -> sheetsInfo += "Лист${i + 1}" to path }
        }
        val wb = Workbook(mutableListOf())
        for ((name, path) in sheetsInfo) {
            val sheet = Sheet(name)
            z.bytes(path)?.let { readSheet(it, sheet, shared, dateStyles) }
            wb.sheets += sheet
        }
        if (wb.sheets.isEmpty()) wb.sheets += Sheet("Лист1")
        return wb
    }

    private fun readShared(z: ZipIn): List<String> {
        val xml = z.bytes("xl/sharedStrings.xml") ?: return emptyList()
        val out = mutableListOf<String>()
        val p = Xml.parser(xml)
        var cur: StringBuilder? = null
        var inRPh = false
        var ev = p.eventType
        while (ev != XmlPullParser.END_DOCUMENT) {
            if (ev == XmlPullParser.START_TAG) {
                when (Xml.local(p.name)) {
                    "si" -> cur = StringBuilder()
                    "rPh" -> inRPh = true
                    "t" -> if (!inRPh) { cur?.append(p.nextText()); ev = p.eventType; continue }
                }
            } else if (ev == XmlPullParser.END_TAG) {
                when (Xml.local(p.name)) {
                    "si" -> { out += cur?.toString() ?: ""; cur = null }
                    "rPh" -> inRPh = false
                }
            }
            ev = p.next()
        }
        return out
    }

    /** Номера стилей ячеек, у которых формат — дата. */
    private fun readDateStyles(z: ZipIn): Set<Int> {
        val xml = z.bytes("xl/styles.xml") ?: return emptySet()
        val custom = mutableMapOf<Int, String>()
        val xfs = mutableListOf<Int>()
        val p = Xml.parser(xml)
        var inCellXfs = false
        var ev = p.eventType
        while (ev != XmlPullParser.END_DOCUMENT) {
            if (ev == XmlPullParser.START_TAG) {
                when (Xml.local(p.name)) {
                    "numFmt" -> {
                        val id = Xml.a(p, "numFmtId")?.toIntOrNull(); val code = Xml.a(p, "formatCode")
                        if (id != null && code != null) custom[id] = code
                    }
                    "cellXfs" -> inCellXfs = true
                    "xf" -> if (inCellXfs) xfs += Xml.a(p, "numFmtId")?.toIntOrNull() ?: 0
                }
            } else if (ev == XmlPullParser.END_TAG && Xml.local(p.name) == "cellXfs") inCellXfs = false
            ev = p.next()
        }
        val out = mutableSetOf<Int>()
        xfs.forEachIndexed { i, fid ->
            val isDate = fid in 14..22 || fid in 45..47 || custom[fid]?.let { code ->
                val c = code.replace(Regex("\"[^\"]*\""), "").replace(Regex("\\[[^]]*]"), "").lowercase()
                (c.contains('d') || c.contains('y') || c.contains("mm")) && !c.contains("0")
            } == true
            if (isDate) out += i
        }
        return out
    }

    private fun readSheet(xml: ByteArray, sheet: Sheet, shared: List<String>, dateStyles: Set<Int>) {
        val p = Xml.parser(xml)
        var r = 0; var c = 0; var t = ""; var s = 0
        var v: String? = null; var f: String? = null
        var inlineText: StringBuilder? = null
        var nextRow = 0; var nextCol = 0
        var ev = p.eventType
        while (ev != XmlPullParser.END_DOCUMENT) {
            if (ev == XmlPullParser.START_TAG) {
                when (Xml.local(p.name)) {
                    "row" -> { nextRow = (Xml.a(p, "r")?.toIntOrNull() ?: (nextRow + 1)) - 1; nextCol = 0 }
                    "c" -> {
                        val rr = Xml.a(p, "r")?.let { parseRef(it) }
                        if (rr != null) { r = rr.first; c = rr.second } else { r = nextRow; c = nextCol }
                        nextCol = c + 1
                        t = Xml.a(p, "t") ?: "n"
                        s = Xml.a(p, "s")?.toIntOrNull() ?: 0
                        v = null; f = null; inlineText = null
                    }
                    "v" -> { v = p.nextText(); ev = p.eventType; continue }
                    "f" -> { val ft = p.nextText(); if (ft.isNotEmpty()) f = ft; ev = p.eventType; continue }
                    "is" -> inlineText = StringBuilder()
                    "t" -> if (inlineText != null) { inlineText!!.append(p.nextText()); ev = p.eventType; continue }
                    "col" -> {
                        val min = Xml.a(p, "min")?.toIntOrNull(); val max = Xml.a(p, "max")?.toIntOrNull()
                        val w = Xml.a(p, "width")?.toFloatOrNull()
                        if (min != null && max != null && w != null && max - min < 100) for (i in min..max) sheet.colWidths[i - 1] = w
                    }
                }
            } else if (ev == XmlPullParser.END_TAG) {
                when (Xml.local(p.name)) {
                    "c" -> {
                        val raw = v
                        val value = when (t) {
                            "s" -> raw?.toIntOrNull()?.let { shared.getOrNull(it) } ?: ""
                            "inlineStr" -> inlineText?.toString() ?: ""
                            "b" -> if (raw == "1") "ИСТИНА" else "ЛОЖЬ"
                            "str", "e" -> raw ?: ""
                            else -> if (raw != null && s in dateStyles) serialToDate(raw) else numText(raw ?: "")
                        }
                        if (value.isNotEmpty() || f != null) sheet.set(r, c, value, f?.let { "=$it" })
                    }
                    "row" -> nextRow++
                }
            }
            ev = p.next()
        }
    }

    private fun numText(raw: String): String {
        val d = raw.toDoubleOrNull() ?: return raw
        return fmtNum(d)
    }

    fun fmtNum(d: Double): String {
        if (d.isNaN() || d.isInfinite()) return d.toString()
        if (d == Math.rint(d) && kotlin.math.abs(d) < 1e15) return d.toLong().toString()
        val s = "%.10f".format(Locale.US, d).trimEnd('0').trimEnd('.')
        return s
    }

    fun serialToDate(raw: String): String {
        val d = raw.toDoubleOrNull() ?: return raw
        val days = d.toLong()
        val cal = GregorianCalendar(1899, Calendar.DECEMBER, 30)
        cal.add(Calendar.DAY_OF_MONTH, days.toInt())
        val frac = d - days
        val base = "%02d.%02d.%04d".format(cal.get(Calendar.DAY_OF_MONTH), cal.get(Calendar.MONTH) + 1, cal.get(Calendar.YEAR))
        if (frac > 0.0001) {
            val secs = (frac * 86400).toLong()
            return base + " %02d:%02d".format(secs / 3600, (secs / 60) % 60)
        }
        return base
    }

    // ------------------------------------------------------------------ запись

    fun write(wb: Workbook, file: File) {
        val strings = LinkedHashMap<String, Int>()
        fun si(s: String): Int = strings.getOrPut(s) { strings.size }

        val sheetXmls = wb.sheets.map { sheet ->
            val sb = StringBuilder()
            sb.append("""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">""")
            val mr = sheet.maxRow; val mc = sheet.maxCol
            if (mr >= 0) sb.append("<dimension ref=\"A1:${ref(mr, mc.coerceAtLeast(0))}\"/>")
            // ширина столбцов: по длине текста
            sb.append("<cols>")
            for (c in 0..mc.coerceAtLeast(0)) {
                val w = sheet.colWidths[c] ?: ((0..mr).maxOfOrNull { r -> sheet.text(r, c).length } ?: 8).coerceIn(8, 60).toFloat() + 2f
                sb.append("<col min=\"${c + 1}\" max=\"${c + 1}\" width=\"$w\" customWidth=\"1\"/>")
            }
            sb.append("</cols><sheetData>")
            val byRow = sheet.cells.entries.groupBy { (it.key shr 20).toInt() }.toSortedMap()
            for ((r, entries) in byRow) {
                sb.append("<row r=\"${r + 1}\">")
                for ((k, cell) in entries.sortedBy { it.key and 0xFFFFF }) {
                    val c = (k and 0xFFFFF).toInt()
                    val st = if (cell.bold) " s=\"1\"" else ""
                    val refS = ref(r, c)
                    val formula = cell.formula?.removePrefix("=")
                    val num = toNumber(cell.value)
                    if (formula != null) {
                        val f = Xml.esc(Formula.toExcel(formula))
                        if (num != null) sb.append("<c r=\"$refS\"$st><f>$f</f><v>${fmtNum(num)}</v></c>")
                        else sb.append("<c r=\"$refS\"$st t=\"str\"><f>$f</f><v>${Xml.esc(cell.value)}</v></c>")
                    } else if (num != null && isPlainNumber(cell.value)) {
                        sb.append("<c r=\"$refS\"$st><v>${fmtNum(num)}</v></c>")
                    } else {
                        sb.append("<c r=\"$refS\"$st t=\"s\"><v>${si(cell.value)}</v></c>")
                    }
                }
                sb.append("</row>")
            }
            sb.append("</sheetData><pageMargins left=\"0.7\" right=\"0.7\" top=\"0.75\" bottom=\"0.75\" header=\"0.3\" footer=\"0.3\"/></worksheet>")
            sb.toString()
        }

        val sst = StringBuilder("""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" count="${strings.size}" uniqueCount="${strings.size}">""")
        for (s in strings.keys) sst.append("<si><t xml:space=\"preserve\">").append(Xml.esc(s)).append("</t></si>")
        sst.append("</sst>")

        val wbXml = StringBuilder("""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><bookViews><workbookView/></bookViews><sheets>""")
        val usedNames = mutableSetOf<String>()
        wb.sheets.forEachIndexed { i, s ->
            var n = s.name.replace(Regex("[\\\\/?*\\[\\]:]"), " ").take(31).ifBlank { "Лист${i + 1}" }
            while (!usedNames.add(n.lowercase())) n = (n.take(28) + " " + (i + 1))
            wbXml.append("<sheet name=\"${Xml.esc(n)}\" sheetId=\"${i + 1}\" r:id=\"rId${i + 1}\"/>")
        }
        wbXml.append("</sheets><calcPr calcId=\"191029\" fullCalcOnLoad=\"1\"/></workbook>")

        val wbRels = StringBuilder("""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">""")
        wb.sheets.indices.forEach { i -> wbRels.append("<Relationship Id=\"rId${i + 1}\" Type=\"http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet\" Target=\"worksheets/sheet${i + 1}.xml\"/>") }
        val n = wb.sheets.size
        wbRels.append("<Relationship Id=\"rId${n + 1}\" Type=\"http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles\" Target=\"styles.xml\"/>")
        wbRels.append("<Relationship Id=\"rId${n + 2}\" Type=\"http://schemas.openxmlformats.org/officeDocument/2006/relationships/sharedStrings\" Target=\"sharedStrings.xml\"/>")
        wbRels.append("</Relationships>")

        val ct = StringBuilder("""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>""")
        wb.sheets.indices.forEach { i -> ct.append("<Override PartName=\"/xl/worksheets/sheet${i + 1}.xml\" ContentType=\"application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml\"/>") }
        ct.append("<Override PartName=\"/xl/styles.xml\" ContentType=\"application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml\"/><Override PartName=\"/xl/sharedStrings.xml\" ContentType=\"application/vnd.openxmlformats-officedocument.spreadsheetml.sharedStrings+xml\"/><Override PartName=\"/docProps/core.xml\" ContentType=\"application/vnd.openxmlformats-package.core-properties+xml\"/><Override PartName=\"/docProps/app.xml\" ContentType=\"application/vnd.openxmlformats-officedocument.extended-properties+xml\"/></Types>")

        file.parentFile?.mkdirs()
        ZipOut(file).use { z ->
            z.put("[Content_Types].xml", ct.toString())
            z.put("_rels/.rels", Docx.ROOT_RELS.replace("word/document.xml", "xl/workbook.xml"))
            z.put("docProps/core.xml", Docx.coreXml("", ""))
            z.put("docProps/app.xml", Docx.APP_XML)
            z.put("xl/workbook.xml", wbXml.toString())
            z.put("xl/_rels/workbook.xml.rels", wbRels.toString())
            z.put("xl/styles.xml", STYLES)
            z.put("xl/sharedStrings.xml", sst.toString())
            sheetXmls.forEachIndexed { i, x -> z.put("xl/worksheets/sheet${i + 1}.xml", x) }
        }
    }

    /** Номера с ведущим нулём (телефоны, коды) оставляем текстом. */
    private fun isPlainNumber(v: String): Boolean {
        val t = v.trim().removePrefix("-").removePrefix("+")
        if (t.length >= 16) return false
        if (t.length > 1 && t.startsWith("0") && !t.startsWith("0.") && !t.startsWith("0,")) return false
        return true
    }

    /** Число из текста ячейки ("12", "3,5", "-1 200,50"), иначе null. */
    fun toNumber(s: String): Double? {
        val t = s.trim()
        if (t.isEmpty() || t.length > 24) return null
        if (!Regex("^[-+]?[\\d\\u00A0 ]*[.,]?\\d+([eE][-+]?\\d+)?$").matches(t)) return null
        if (t.contains(' ') || t.contains('\u00A0')) {
            // пробел как разделитель тысяч допустим только по три цифры
            if (!Regex("^[-+]?\\d{1,3}([ \\u00A0]\\d{3})+([.,]\\d+)?$").matches(t)) return null
        }
        return t.replace(" ", "").replace("\u00A0", "").replace(',', '.').toDoubleOrNull()
    }

    private const val STYLES = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><fonts count="2"><font><sz val="11"/><name val="Calibri"/><family val="2"/></font><font><b/><sz val="11"/><name val="Calibri"/><family val="2"/></font></fonts><fills count="2"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill></fills><borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders><cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs><cellXfs count="2"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/><xf numFmtId="0" fontId="1" fillId="0" borderId="0" xfId="0" applyFont="1"/></cellXfs><cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles></styleSheet>"""
}
