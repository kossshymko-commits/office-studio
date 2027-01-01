package ru.officestudio.core

import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale
import kotlin.math.abs
import kotlin.math.floor
import kotlin.math.pow
import kotlin.math.sqrt

/**
 * Формулы таблиц: =A1+B2*2, =СУММ(A1:A10), =ЕСЛИ(A1>5;"да";"нет") и т. п.
 * Понимает английские и русские имена функций, разделители «,» и «;».
 */
object Formula {

    class FErr(val code: String) : Exception(code)

    private val ruToEn = mapOf(
        "СУММ" to "SUM", "СРЗНАЧ" to "AVERAGE", "МИН" to "MIN", "МАКС" to "MAX", "СЧЁТ" to "COUNT", "СЧЕТ" to "COUNT",
        "СЧЁТЗ" to "COUNTA", "СЧЕТЗ" to "COUNTA", "ЕСЛИ" to "IF", "ОКРУГЛ" to "ROUND", "ОКРУГЛВВЕРХ" to "ROUNDUP", "ОКРУГЛВНИЗ" to "ROUNDDOWN",
        "ABS" to "ABS", "КОРЕНЬ" to "SQRT", "СТЕПЕНЬ" to "POWER", "СЦЕП" to "CONCAT", "СЦЕПИТЬ" to "CONCATENATE",
        "ДЛСТР" to "LEN", "ПРОПИСН" to "UPPER", "СТРОЧН" to "LOWER", "СЕГОДНЯ" to "TODAY", "ТДАТА" to "NOW",
        "И" to "AND", "ИЛИ" to "OR", "НЕ" to "NOT", "СУММЕСЛИ" to "SUMIF", "СЧЁТЕСЛИ" to "COUNTIF", "СЧЕТЕСЛИ" to "COUNTIF",
        "ВПР" to "VLOOKUP", "ЦЕЛОЕ" to "INT", "ОСТАТ" to "MOD", "СЖПРОБЕЛЫ" to "TRIM", "ЛЕВСИМВ" to "LEFT", "ПРАВСИМВ" to "RIGHT",
        "ПСТР" to "MID", "ПРОИЗВЕД" to "PRODUCT", "МЕДИАНА" to "MEDIAN", "ЕСЛИОШИБКА" to "IFERROR", "ТЕКСТ" to "TEXT",
        "ПИ" to "PI", "СРЗНАЧЕСЛИ" to "AVERAGEIF", "ЕПУСТО" to "ISBLANK", "ЧИСЛО" to "ISNUMBER", "ЕЧИСЛО" to "ISNUMBER",
    )

    /** Для записи в .xlsx: русские имена → английские, «;» → «,». */
    fun toExcel(f: String): String {
        val toks = tokenize(f)
        val sb = StringBuilder()
        for (t in toks) {
            when (t.type) {
                T.FUNC -> sb.append(ruToEn[t.text.uppercase()] ?: t.text.uppercase())
                T.SEP -> sb.append(',')
                T.STR -> sb.append('"').append(t.text.replace("\"", "\"\"")).append('"')
                T.NUM -> sb.append(t.text.replace(',', '.'))
                else -> sb.append(t.text)
            }
        }
        return sb.toString()
    }

    private enum class T { NUM, STR, REF, RANGE, FUNC, OP, LP, RP, SEP, BOOL }
    private data class Tok(val type: T, val text: String)

    private fun tokenize(src: String): List<Tok> {
        val s = src.trim().removePrefix("=")
        val out = mutableListOf<Tok>()
        var i = 0
        while (i < s.length) {
            val ch = s[i]
            when {
                ch.isWhitespace() -> i++
                ch == '"' -> {
                    val sb = StringBuilder(); i++
                    while (i < s.length) {
                        if (s[i] == '"') { if (i + 1 < s.length && s[i + 1] == '"') { sb.append('"'); i += 2; continue } else { i++; break } }
                        sb.append(s[i]); i++
                    }
                    out += Tok(T.STR, sb.toString())
                }
                ch.isDigit() || (ch == '.' && i + 1 < s.length && s[i + 1].isDigit()) -> {
                    val st = i
                    while (i < s.length && (s[i].isDigit() || s[i] == '.')) i++
                    // дробная часть через запятую: 3,5 — только если после запятой цифры и это не разделитель аргументов
                    if (i < s.length && s[i] == ',' && i + 1 < s.length && s[i + 1].isDigit() && !s.contains(';').not()) {
                        i++; while (i < s.length && s[i].isDigit()) i++
                    }
                    if (i < s.length && (s[i] == 'e' || s[i] == 'E') && i + 1 < s.length && (s[i + 1].isDigit() || s[i + 1] == '-' || s[i + 1] == '+')) {
                        i += 2; while (i < s.length && s[i].isDigit()) i++
                    }
                    out += Tok(T.NUM, s.substring(st, i))
                }
                ch.isLetter() || ch == '$' || ch == '_' -> {
                    val st = i
                    while (i < s.length && (s[i].isLetterOrDigit() || s[i] == '$' || s[i] == '_' || s[i] == '.')) i++
                    var word = s.substring(st, i)
                    // диапазон A1:B5
                    if (i < s.length && s[i] == ':' && Xlsx.parseRef(word) != null) {
                        val st2 = i + 1; var j = st2
                        while (j < s.length && (s[j].isLetterOrDigit() || s[j] == '$')) j++
                        val second = s.substring(st2, j)
                        if (Xlsx.parseRef(second) != null) { out += Tok(T.RANGE, "$word:$second"); i = j; continue }
                    }
                    var k = i; while (k < s.length && s[k] == ' ') k++
                    if (k < s.length && s[k] == '(') { out += Tok(T.FUNC, word); i = k; continue }
                    val up = word.uppercase()
                    when {
                        up == "TRUE" || up == "ИСТИНА" -> out += Tok(T.BOOL, "TRUE")
                        up == "FALSE" || up == "ЛОЖЬ" -> out += Tok(T.BOOL, "FALSE")
                        Xlsx.parseRef(word) != null -> out += Tok(T.REF, word)
                        else -> { word = up; out += Tok(T.REF, word) } // неизвестное имя → #ИМЯ?
                    }
                }
                ch == '(' -> { out += Tok(T.LP, "("); i++ }
                ch == ')' -> { out += Tok(T.RP, ")"); i++ }
                ch == ',' || ch == ';' -> { out += Tok(T.SEP, ch.toString()); i++ }
                ch == '<' || ch == '>' -> {
                    if (i + 1 < s.length && (s[i + 1] == '=' || (ch == '<' && s[i + 1] == '>'))) { out += Tok(T.OP, s.substring(i, i + 2)); i += 2 }
                    else { out += Tok(T.OP, ch.toString()); i++ }
                }
                ch in "+-*/^&=%" -> { out += Tok(T.OP, ch.toString()); i++ }
                else -> i++
            }
        }
        return out
    }

    // ------------------------------------------------------------------ вычисление

    private class Ctx(val wb: Workbook, val sheet: Sheet, val visiting: MutableSet<String>, val cache: MutableMap<String, Any>)

    private class Parser(val toks: List<Tok>, val ctx: Ctx) {
        var pos = 0
        fun peek() = toks.getOrNull(pos)
        fun next() = toks[pos++]

        fun parseExpr(): Any = parseCompare()

        fun parseCompare(): Any {
            var left = parseConcat()
            while (peek()?.type == T.OP && peek()!!.text in setOf("=", "<>", "<", ">", "<=", ">=")) {
                val op = next().text
                val right = parseConcat()
                left = compare(left, right, op)
            }
            return left
        }

        fun parseConcat(): Any {
            var left = parseAdd()
            while (peek()?.type == T.OP && peek()!!.text == "&") { next(); left = str(left) + str(parseAdd()) }
            return left
        }

        fun parseAdd(): Any {
            var left = parseMul()
            while (peek()?.type == T.OP && (peek()!!.text == "+" || peek()!!.text == "-")) {
                val op = next().text; val r = num(parseMul())
                left = if (op == "+") num(left) + r else num(left) - r
            }
            return left
        }

        fun parseMul(): Any {
            var left = parsePow()
            while (peek()?.type == T.OP && (peek()!!.text == "*" || peek()!!.text == "/")) {
                val op = next().text; val r = num(parsePow())
                left = if (op == "*") num(left) * r else { if (r == 0.0) throw FErr("#DIV/0!"); num(left) / r }
            }
            return left
        }

        fun parsePow(): Any {
            var left = parseUnary()
            while (peek()?.type == T.OP && peek()!!.text == "^") { next(); left = num(left).pow(num(parseUnary())) }
            return left
        }

        fun parseUnary(): Any {
            if (peek()?.type == T.OP && peek()!!.text == "-") { next(); return -num(parseUnary()) }
            if (peek()?.type == T.OP && peek()!!.text == "+") { next(); return num(parseUnary()) }
            var v = parsePrimary()
            while (peek()?.type == T.OP && peek()!!.text == "%") { next(); v = num(v) / 100.0 }
            return v
        }

        fun parsePrimary(): Any {
            val t = peek() ?: throw FErr("#VALUE!")
            return when (t.type) {
                T.NUM -> { next(); t.text.replace(',', '.').toDoubleOrNull() ?: throw FErr("#VALUE!") }
                T.STR -> { next(); t.text }
                T.BOOL -> { next(); t.text == "TRUE" }
                T.REF -> { next(); cellValue(t.text) }
                T.RANGE -> { next(); rangeValues(t.text) }
                T.LP -> { next(); val v = parseExpr(); if (peek()?.type == T.RP) next(); v }
                T.FUNC -> parseFunc()
                else -> throw FErr("#VALUE!")
            }
        }

        fun parseFunc(): Any {
            val name0 = next().text.uppercase()
            val name = ruToEn[name0] ?: name0
            if (peek()?.type == T.LP) next()
            // IF и IFERROR вычисляем лениво
            val argToks = mutableListOf<List<Tok>>()
            val args = mutableListOf<() -> Any>()
            if (peek()?.type == T.RP) { next() } else {
                while (true) {
                    val start = pos
                    skipArg()
                    val end = pos
                    val sub = toks.subList(start, end)
                    argToks += sub
                    args += { val p = Parser(sub, ctx); if (sub.isEmpty()) "" else p.parseExpr() }
                    val t = peek()
                    if (t == null) break
                    if (t.type == T.SEP) { next(); continue }
                    if (t.type == T.RP) { next(); break }
                    break
                }
            }
            lastArgToks = argToks
            return call(name, args)
        }

        var lastArgToks: List<List<Tok>> = emptyList()

        private fun skipArg() {
            var depth = 0
            while (pos < toks.size) {
                val t = toks[pos]
                if (t.type == T.LP) depth++
                if (t.type == T.RP) { if (depth == 0) return; depth-- }
                if (t.type == T.SEP && depth == 0) return
                if (t.type == T.FUNC) { /* скобка идёт отдельным токеном */ }
                pos++
            }
        }

        fun cellValue(ref: String): Any {
            val rc = Xlsx.parseRef(ref) ?: throw FErr("#NAME?")
            return evalCell(ctx, ctx.sheet, rc.first, rc.second)
        }

        fun rangeValues(ref: String): List<Any> {
            val (a, b) = ref.split(':')
            val p1 = Xlsx.parseRef(a) ?: throw FErr("#REF!"); val p2 = Xlsx.parseRef(b) ?: throw FErr("#REF!")
            val r1 = minOf(p1.first, p2.first); val r2 = maxOf(p1.first, p2.first)
            val c1 = minOf(p1.second, p2.second); val c2 = maxOf(p1.second, p2.second)
            val out = mutableListOf<Any>()
            val maxR = minOf(r2, ctx.sheet.maxRow); val maxC = minOf(c2, ctx.sheet.maxCol)
            for (r in r1..maxR) for (c in c1..maxC) out += evalCell(ctx, ctx.sheet, r, c)
            return out
        }

        private fun flat(vals: List<Any>): List<Any> = vals.flatMap { if (it is List<*>) it.filterNotNull() else listOf(it) }

        private fun nums(args: List<() -> Any>): List<Double> = flat(args.map { it() }).mapNotNull { v ->
            when (v) { is Double -> v; is Boolean -> if (v) 1.0 else 0.0; is String -> Xlsx.toNumber(v); else -> null }
        }

        private fun matches(v: Any, crit: Any): Boolean {
            val c = str(crit).trim()
            val m = Regex("^(<=|>=|<>|<|>|=)?(.*)$").find(c)!!
            val op = m.groupValues[1].ifEmpty { "=" }
            val rhs = m.groupValues[2]
            val rn = Xlsx.toNumber(rhs)
            val vn = when (v) { is Double -> v; is String -> Xlsx.toNumber(v); else -> null }
            if (rn != null && vn != null) return compare(vn, rn, op) as Boolean
            if (rhs.contains('*') || rhs.contains('?')) {
                val re = Regex("^" + Regex.escape(rhs).replace("\\*", ".*").replace("\\?", ".").replace("\\Q", "").replace("\\E", "") + "$", RegexOption.IGNORE_CASE)
                val ok = re.matches(str(v)); return if (op == "<>") !ok else ok
            }
            return compare(str(v).lowercase(), rhs.lowercase(), op) as Boolean
        }

        fun call(name: String, a: List<() -> Any>): Any = when (name) {
            "SUM" -> nums(a).sum()
            "PRODUCT" -> nums(a).fold(1.0) { x, y -> x * y }
            "AVERAGE" -> nums(a).let { if (it.isEmpty()) throw FErr("#DIV/0!") else it.average() }
            "MEDIAN" -> nums(a).sorted().let { if (it.isEmpty()) throw FErr("#NUM!") else if (it.size % 2 == 1) it[it.size / 2] else (it[it.size / 2 - 1] + it[it.size / 2]) / 2 }
            "MIN" -> nums(a).minOrNull() ?: 0.0
            "MAX" -> nums(a).maxOrNull() ?: 0.0
            "COUNT" -> flat(a.map { it() }).count { it is Double || (it is String && Xlsx.toNumber(it) != null) }.toDouble()
            "COUNTA" -> flat(a.map { it() }).count { !(it is String && it.isEmpty()) }.toDouble()
            "IF" -> if (bool(a.getOrNull(0)?.invoke() ?: false)) (a.getOrNull(1)?.invoke() ?: true) else (a.getOrNull(2)?.invoke() ?: false)
            "IFERROR" -> try { a[0]() } catch (e: FErr) { a.getOrNull(1)?.invoke() ?: "" }
            "ROUND" -> { val d = (a.getOrNull(1)?.let { num(it()) } ?: 0.0).toInt(); java.math.BigDecimal(num(a[0]()).toString()).setScale(d, java.math.RoundingMode.HALF_UP).toDouble() }
            "ROUNDUP" -> { val d = (a.getOrNull(1)?.let { num(it()) } ?: 0.0).toInt(); val m = 10.0.pow(d); val x = num(a[0]()); kotlin.math.sign(x) * kotlin.math.ceil(abs(x) * m) / m }
            "ROUNDDOWN" -> { val d = (a.getOrNull(1)?.let { num(it()) } ?: 0.0).toInt(); val m = 10.0.pow(d); val x = num(a[0]()); kotlin.math.sign(x) * floor(abs(x) * m) / m }
            "INT" -> floor(num(a[0]()))
            "MOD" -> { val d = num(a[1]()); if (d == 0.0) throw FErr("#DIV/0!"); val x = num(a[0]()); x - d * floor(x / d) }
            "ABS" -> abs(num(a[0]()))
            "SQRT" -> { val x = num(a[0]()); if (x < 0) throw FErr("#NUM!"); sqrt(x) }
            "POWER" -> num(a[0]()).pow(num(a[1]()))
            "PI" -> Math.PI
            "CONCAT", "CONCATENATE" -> flat(a.map { it() }).joinToString("") { str(it) }
            "LEN" -> str(a[0]()).length.toDouble()
            "UPPER" -> str(a[0]()).uppercase()
            "LOWER" -> str(a[0]()).lowercase()
            "TRIM" -> str(a[0]()).trim().replace(Regex("\\s+"), " ")
            "LEFT" -> str(a[0]()).take((a.getOrNull(1)?.let { num(it()) } ?: 1.0).toInt())
            "RIGHT" -> str(a[0]()).takeLast((a.getOrNull(1)?.let { num(it()) } ?: 1.0).toInt())
            "MID" -> { val s = str(a[0]()); val st = num(a[1]()).toInt() - 1; val n = num(a[2]()).toInt(); if (st >= s.length || st < 0) "" else s.substring(st, minOf(s.length, st + n)) }
            "TODAY" -> SimpleDateFormat("dd.MM.yyyy", Locale.US).format(Date())
            "NOW" -> SimpleDateFormat("dd.MM.yyyy HH:mm", Locale.US).format(Date())
            "AND" -> flat(a.map { it() }).all { bool(it) }
            "OR" -> flat(a.map { it() }).any { bool(it) }
            "NOT" -> !bool(a[0]())
            "ISBLANK" -> a[0]().let { it is String && it.isEmpty() }
            "ISNUMBER" -> a[0]().let { it is Double || (it is String && Xlsx.toNumber(it) != null) }
            "TEXT" -> str(a[0]())
            "SUMIF", "AVERAGEIF" -> {
                val range = a[0]().let { if (it is List<*>) it.filterNotNull() else listOf(it) }
                val crit = a[1]()
                val sumR = if (a.size > 2) a[2]().let { if (it is List<*>) it.filterNotNull() else listOf(it) } else range
                val picked = range.indices.filter { matches(range[it], crit) }.mapNotNull { i -> sumR.getOrNull(i)?.let { v -> if (v is Double) v else Xlsx.toNumber(str(v)) } }
                if (name == "SUMIF") picked.sum() else if (picked.isEmpty()) throw FErr("#DIV/0!") else picked.average()
            }
            "COUNTIF" -> {
                val range = a[0]().let { if (it is List<*>) it.filterNotNull() else listOf(it) }
                val crit = a[1](); range.count { matches(it, crit) }.toDouble()
            }
            "VLOOKUP" -> {
                val rangeTok = lastArgToks.getOrNull(1)?.singleOrNull()?.takeIf { it.type == T.RANGE } ?: throw FErr("#REF!")
                val key = a[0]()
                val col = num(a[2]()).toInt()
                val exact = a.getOrNull(3)?.let { !bool(it()) } ?: false
                val (ra, rb) = rangeTok.text.split(':')
                val p1 = Xlsx.parseRef(ra)!!; val p2 = Xlsx.parseRef(rb)!!
                val r1 = minOf(p1.first, p2.first); val r2 = minOf(maxOf(p1.first, p2.first), ctx.sheet.maxRow)
                val c1 = minOf(p1.second, p2.second)
                var found: Any? = null
                for (r in r1..r2) {
                    val v = evalCell(ctx, ctx.sheet, r, c1)
                    if (compare(v, key, "=")) { found = evalCell(ctx, ctx.sheet, r, c1 + col - 1); break }
                }
                if (found == null && !exact) {
                    var best: Int? = null
                    for (r in r1..r2) { if (compare(evalCell(ctx, ctx.sheet, r, c1), key, "<=")) best = r }
                    best?.let { found = evalCell(ctx, ctx.sheet, it, c1 + col - 1) }
                }
                found ?: throw FErr("#N/A")
            }
            else -> throw FErr("#NAME?")
        }
    }

    private fun num(v: Any): Double = when (v) {
        is Double -> v
        is Boolean -> if (v) 1.0 else 0.0
        is String -> if (v.isEmpty()) 0.0 else Xlsx.toNumber(v) ?: throw FErr("#VALUE!")
        is List<*> -> (v.firstOrNull() ?: 0.0).let { num(it) }
        else -> throw FErr("#VALUE!")
    }

    private fun str(v: Any): String = when (v) {
        is Double -> Xlsx.fmtNum(v)
        is Boolean -> if (v) "ИСТИНА" else "ЛОЖЬ"
        is List<*> -> v.firstOrNull()?.let { str(it) } ?: ""
        else -> v.toString()
    }

    private fun bool(v: Any): Boolean = when (v) {
        is Boolean -> v
        is Double -> v != 0.0
        is String -> v.equals("TRUE", true) || v.equals("ИСТИНА", true) || (Xlsx.toNumber(v)?.let { it != 0.0 } ?: false)
        else -> false
    }

    private fun compare(a: Any, b: Any, op: String): Boolean {
        val an = (a as? Double) ?: (a as? String)?.let { Xlsx.toNumber(it) }
        val bn = (b as? Double) ?: (b as? String)?.let { Xlsx.toNumber(it) }
        val c = if (an != null && bn != null) an.compareTo(bn) else str(a).lowercase().compareTo(str(b).lowercase())
        return when (op) {
            "=" -> c == 0; "<>" -> c != 0; "<" -> c < 0; ">" -> c > 0; "<=" -> c <= 0; ">=" -> c >= 0; else -> false
        }
    }

    private fun evalCell(ctx: Ctx, sheet: Sheet, r: Int, c: Int): Any {
        val cell = sheet.get(r, c) ?: return ""
        val f = cell.formula ?: return Xlsx.toNumber(cell.value) ?: cell.value
        val key = sheet.name + "!" + r + ":" + c
        ctx.cache[key]?.let { return it }
        if (!ctx.visiting.add(key)) throw FErr("#CYCLE!")
        try {
            val v = Parser(tokenize(f), Ctx(ctx.wb, sheet, ctx.visiting, ctx.cache)).parseExpr()
            ctx.cache[key] = v
            return v
        } finally { ctx.visiting.remove(key) }
    }

    /** Вычислить одну формулу на листе. */
    fun eval(wb: Workbook, sheet: Sheet, formula: String): String = try {
        val v = Parser(tokenize(formula), Ctx(wb, sheet, mutableSetOf(), mutableMapOf())).parseExpr()
        str(if (v is List<*>) (v.firstOrNull() ?: "") else v)
    } catch (e: FErr) { e.code } catch (e: Exception) { "#ERROR!" }

    fun recalc(wb: Workbook) {
        for (sheet in wb.sheets) {
            val ctx = Ctx(wb, sheet, mutableSetOf(), mutableMapOf())
            for ((k, cell) in sheet.cells) {
                if (cell.formula == null) continue
                val r = (k shr 20).toInt(); val c = (k and 0xFFFFF).toInt()
                cell.value = try {
                    val v = evalCell(ctx, sheet, r, c)
                    str(if (v is List<*>) (v.firstOrNull() ?: "") else v)
                } catch (e: FErr) { e.code } catch (e: Exception) { "#ERROR!" }
            }
        }
    }
}
