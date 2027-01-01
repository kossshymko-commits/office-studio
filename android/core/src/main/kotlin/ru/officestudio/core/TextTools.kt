package ru.officestudio.core

import java.io.InputStream
import kotlin.math.max
import kotlin.math.min

/** Подсчёты, стиль, транслит, сравнение текстов. */
object TextTools {

    data class Stats(
        val chars: Int, val charsNoSpaces: Int, val words: Int, val sentences: Int, val paragraphs: Int,
        val readMinutes: Double, val speakMinutes: Double, val topWords: List<Pair<String, Int>>, val pagesA4: Double,
    )

    private val STOP = ("и в во на с со к ко по из за для от до у о об а но или же ли бы не ни это как что то так его её ее их " +
        "он она оно они мы вы я ты мне меня нас вам при под над без уже ещё еще было был была были быть есть где когда если " +
        "чтобы также тоже который которая которые которых этот эта эти этого этой все всё весь вся свой своя свои the a an of to in and is are for on with").split(' ').toSet()

    fun stats(text: String): Stats {
        val words = Regex("[\\p{L}\\p{N}]+(?:[-'][\\p{L}\\p{N}]+)*").findAll(text).map { it.value }.toList()
        val sentences = Regex("[^.!?…]+[.!?…]+").findAll(text).count().coerceAtLeast(if (words.isNotEmpty()) 1 else 0)
        val paragraphs = text.split(Regex("\\n\\s*\\n|\\n")).count { it.isNotBlank() }
        val freq = HashMap<String, Int>()
        for (w in words) { val l = w.lowercase(); if (l.length > 3 && l !in STOP) freq[l] = (freq[l] ?: 0) + 1 }
        val top = freq.entries.sortedByDescending { it.value }.take(15).map { it.key to it.value }
        val chars = text.length
        return Stats(chars, text.count { !it.isWhitespace() }, words.size, sentences, paragraphs,
            words.size / 200.0, words.size / 130.0, top, chars / 1800.0)
    }

    // ------------------------------------------------------------------ стиль

    private val STYLE_RULES = listOf(
        "\\bосуществл\\w*" to "канцелярит: «осуществлять» — лучше «делать», «проводить»",
        "\\bявля(ет|ют)ся\\b" to "канцелярит: «является» часто можно убрать или заменить на тире",
        "\\bданн(ый|ая|ое|ые|ого|ой|ом|ых|ым|ую)\\b" to "канцелярит: «данный» — лучше «этот»",
        "\\bв целях\\b" to "канцелярит: «в целях» — лучше «чтобы», «для»",
        "\\bв рамках\\b" to "канцелярит: «в рамках» — часто лишнее",
        "\\bимеет место\\b" to "канцелярит: «имеет место» — лучше «есть», «бывает»",
        "\\bпроизвод(ит|ят|ить|ится)\\b" to "канцелярит: «производить» — лучше конкретный глагол",
        "\\bна сегодняшний день\\b|\\bв настоящее время\\b|\\bна данный момент\\b" to "вода: лучше «сейчас»",
        "\\bв связи с тем,? что\\b|\\bввиду того,? что\\b|\\bвследствие того,? что\\b" to "канцелярит: лучше «потому что», «так как»",
        "\\bпут[её]м\\b" to "канцелярит: «путём» — переформулируйте через глагол",
        "\\bв случае,? если\\b" to "канцелярит: «в случае если» — хватит «если»",
        "\\bс целью\\b" to "канцелярит: «с целью» — лучше «чтобы»",
        "\\bпо причине\\b" to "канцелярит: «по причине» — лучше «из-за»",
        "\\b(необходимо|следует|стоит|хотелось бы) отметить\\b" to "вода: вводные слова обычно можно удалить",
        "\\bочень\\b" to "усилитель: «очень» ослабляет текст",
        "\\bдостаточно\\b" to "вода: «достаточно» часто лишнее",
        "\\bпрактически\\b|\\bфактически\\b|\\bбуквально\\b|\\bсобственно\\b|\\bв принципе\\b|\\bкак бы\\b|\\bпросто\\b" to "вода: слово-паразит",
        "\\bабсолютно\\b|\\bсовершенно\\b|\\bкрайне\\b|\\bчрезвычайно\\b" to "усилитель: лишний",
        "\\bуникальн\\w*|\\bлучш(ий|ая|ее|ие)\\b|\\bвысококачественн\\w*|\\bиндивидуальн\\w* подход" to "штамп: оценка без доказательств",
        "\\b(был|была|было|были) (сделан|проведен|проведён|выполнен|осуществлен|принят)\\w*" to "страдательный залог: лучше «мы сделали»",
        "\\b\\w+ени(е|я|ю|ем) \\w+ени(е|я|ю|ем)\\b" to "цепочка отглагольных существительных — тяжело читать",
    ).map { Regex(fixBounds(it.first), RegexOption.IGNORE_CASE) to it.second }

    /** \b в Java не работает с кириллицей как нужно — заменяем на границы букв. */
    private fun fixBounds(rx: String): String {
        val sb = StringBuilder()
        var i = 0
        while (i < rx.length) {
            if (rx.startsWith("\\b", i)) {
                // граница: если дальше буква/группа — это начало слова, иначе конец
                val next = rx.getOrNull(i + 2)
                val isStart = next != null && next != '|' && next != ')' && (i == 0 || rx[i - 1] == '|' || rx[i - 1] == '(')
                sb.append(if (isStart) "(?<![\\p{L}\\p{N}])" else "(?![\\p{L}\\p{N}])")
                i += 2; continue
            }
            sb.append(rx[i]); i++
        }
        return sb.toString()
    }

    data class Mark(val start: Int, val end: Int, val why: String)

    fun styleCheck(text: String): Pair<List<Mark>, Map<String, Any>> {
        val marks = mutableListOf<Mark>()
        for ((re, why) in STYLE_RULES) for (m in re.findAll(text)) marks += Mark(m.range.first, m.range.last + 1, why)
        val sentences = Regex("[^.!?…\\n]+[.!?…]*").findAll(text).toList()
        var long = 0
        for (s in sentences) {
            val n = Regex("[\\p{L}\\p{N}]+").findAll(s.value).count()
            if (n > 25) { long++; marks += Mark(s.range.first, s.range.last + 1, "длинное предложение ($n слов) — разделите на два") }
        }
        val words = Regex("[А-Яа-яЁёA-Za-z]{5,}").findAll(text).toList()
        for (i in words.indices) {
            val base = words[i].value.lowercase().take(6)
            for (j in i + 1 until min(words.size, i + 9)) {
                if (words[j].value.lowercase().take(6) == base) { marks += Mark(words[j].range.first, words[j].range.last + 1, "повтор: «${words[i].value}» рядом"); break }
            }
        }
        marks.sortBy { it.start }
        val nWords = max(1, Regex("[\\p{L}\\p{N}]+").findAll(text).count())
        val bad = marks.count { !it.why.startsWith("длинное") }
        val score = (10 - 50.0 * bad / nWords - 3.0 * long / max(1, sentences.size)).coerceIn(0.0, 10.0)
        return marks to mapOf("words" to nWords, "sentences" to sentences.size, "marks" to marks.size, "long" to long,
            "score" to Math.round(score * 10) / 10.0)
    }

    // ------------------------------------------------------------------ транслит

    private const val RU = "абвгдеёжзийклмнопрстуфхцчшщъыьэюя"
    private val GOST_779 = RU.toList().zip(listOf("a", "b", "v", "g", "d", "e", "yo", "zh", "z", "i", "j", "k", "l", "m", "n", "o", "p", "r", "s",
        "t", "u", "f", "x", "cz", "ch", "sh", "shh", "``", "y`", "`", "e`", "yu", "ya")).toMap()
    private val ICAO = RU.toList().zip(listOf("a", "b", "v", "g", "d", "e", "e", "zh", "z", "i", "i", "k", "l", "m", "n", "o", "p", "r", "s", "t",
        "u", "f", "kh", "ts", "ch", "sh", "shch", "ie", "y", "", "e", "iu", "ia")).toMap()
    private val SIMPLE = RU.toList().zip(listOf("a", "b", "v", "g", "d", "e", "e", "zh", "z", "i", "y", "k", "l", "m", "n", "o", "p", "r", "s", "t",
        "u", "f", "kh", "ts", "ch", "sh", "sch", "", "y", "", "e", "yu", "ya")).toMap()
    private val BY_EXTRA = mapOf('і' to "i", 'ў' to "u", 'ґ' to "g", 'є' to "ye", 'ї' to "yi")
    val TRANSLIT_SYSTEMS = listOf("Как в загранпаспорте (ICAO)", "Простая (для ссылок и имён файлов)", "ГОСТ 7.79-2000 (Б)")

    fun translit(text: String, system: String = TRANSLIT_SYSTEMS[0]): String {
        val table = when (system) { TRANSLIT_SYSTEMS[1] -> SIMPLE; TRANSLIT_SYSTEMS[2] -> GOST_779; else -> ICAO } + BY_EXTRA
        val sb = StringBuilder()
        text.forEachIndexed { i, ch ->
            val low = ch.lowercaseChar()
            var t = table[low]
            if (t == null) { sb.append(ch); return@forEachIndexed }
            if (ch != low && t.isNotEmpty()) {
                val nxt = text.getOrNull(i + 1)
                val prevUpper = i > 0 && text[i - 1].isUpperCase()
                t = if ((nxt != null && nxt.isUpperCase()) || ((nxt == null || !nxt.isLetter()) && prevUpper)) t.uppercase() else t.replaceFirstChar { it.uppercase() }
            }
            sb.append(t)
        }
        return sb.toString()
    }

    private val BACK = linkedMapOf("shch" to "щ", "sch" to "щ", "zh" to "ж", "kh" to "х", "ts" to "ц", "ch" to "ч", "sh" to "ш",
        "yu" to "ю", "ya" to "я", "yo" to "ё", "iu" to "ю", "ia" to "я", "ye" to "е", "a" to "а", "b" to "б", "v" to "в", "g" to "г",
        "d" to "д", "e" to "е", "z" to "з", "i" to "и", "y" to "ы", "k" to "к", "l" to "л", "m" to "м", "n" to "н", "o" to "о",
        "p" to "п", "r" to "р", "s" to "с", "t" to "т", "u" to "у", "f" to "ф", "h" to "х", "c" to "к", "j" to "й", "w" to "в", "x" to "кс", "q" to "к")
    private val BACK_RX = Regex(BACK.keys.sortedByDescending { it.length }.joinToString("|"), RegexOption.IGNORE_CASE)

    fun detranslit(text: String): String = BACK_RX.replace(text) { m ->
        val s = m.value; val r = BACK[s.lowercase()] ?: s
        when { s.length > 1 && s.all { it.isUpperCase() } -> r.uppercase(); s[0].isUpperCase() -> r.replaceFirstChar { it.uppercase() }; else -> r }
    }

    // ------------------------------------------------------------------ сравнение

    enum class DiffOp { SAME, ADD, DEL }
    data class DiffPart(val op: DiffOp, val text: String)

    private fun tokens(s: String): List<String> = Regex("\\s+|[\\p{L}\\p{N}]+|[^\\s\\p{L}\\p{N}]").findAll(s).map { it.value }.toList()

    /** Сравнение по словам (наибольшая общая подпоследовательность, с ограничением размера). */
    fun diff(a: String, b: String): List<DiffPart> {
        val out = mutableListOf<DiffPart>()
        // сначала по строкам, потом внутри изменённых строк — по словам
        val la = a.split('\n'); val lb = b.split('\n')
        val lines = lcsDiff(la, lb)
        var i = 0
        while (i < lines.size) {
            val p = lines[i]
            if (p.op == DiffOp.DEL && i + 1 < lines.size && lines[i + 1].op == DiffOp.ADD) {
                val ta = tokens(p.text); val tb = tokens(lines[i + 1].text)
                if (ta.size * tb.size < 400_000) {
                    for (w in lcsDiff(ta, tb)) add(out, w.op, w.text)
                    add(out, DiffOp.SAME, "\n"); i += 2; continue
                }
            }
            add(out, p.op, p.text + "\n"); i++
        }
        return out
    }

    private fun add(out: MutableList<DiffPart>, op: DiffOp, t: String) {
        val last = out.lastOrNull()
        if (last != null && last.op == op) out[out.lastIndex] = DiffPart(op, last.text + t) else out += DiffPart(op, t)
    }

    private fun lcsDiff(a: List<String>, b: List<String>): List<DiffPart> {
        // общие начало и конец
        var pre = 0
        while (pre < a.size && pre < b.size && a[pre] == b[pre]) pre++
        var suf = 0
        while (suf < a.size - pre && suf < b.size - pre && a[a.size - 1 - suf] == b[b.size - 1 - suf]) suf++
        val A = a.subList(pre, a.size - suf); val B = b.subList(pre, b.size - suf)
        val out = mutableListOf<DiffPart>()
        a.take(pre).forEach { out += DiffPart(DiffOp.SAME, it) }
        if (A.size.toLong() * B.size > 4_000_000L) {
            A.forEach { out += DiffPart(DiffOp.DEL, it) }; B.forEach { out += DiffPart(DiffOp.ADD, it) }
        } else {
            val n = A.size; val m = B.size
            val dp = Array(n + 1) { IntArray(m + 1) }
            for (i in n - 1 downTo 0) for (j in m - 1 downTo 0) dp[i][j] = if (A[i] == B[j]) dp[i + 1][j + 1] + 1 else max(dp[i + 1][j], dp[i][j + 1])
            var i = 0; var j = 0
            while (i < n && j < m) {
                when {
                    A[i] == B[j] -> { out += DiffPart(DiffOp.SAME, A[i]); i++; j++ }
                    dp[i + 1][j] >= dp[i][j + 1] -> { out += DiffPart(DiffOp.DEL, A[i]); i++ }
                    else -> { out += DiffPart(DiffOp.ADD, B[j]); j++ }
                }
            }
            while (i < n) { out += DiffPart(DiffOp.DEL, A[i]); i++ }
            while (j < m) { out += DiffPart(DiffOp.ADD, B[j]); j++ }
        }
        a.takeLast(suf).forEach { out += DiffPart(DiffOp.SAME, it) }
        return out
    }

    fun diffSummary(parts: List<DiffPart>): String {
        val added = parts.filter { it.op == DiffOp.ADD }.sumOf { Regex("[\\p{L}\\p{N}]+").findAll(it.text).count() }
        val removed = parts.filter { it.op == DiffOp.DEL }.sumOf { Regex("[\\p{L}\\p{N}]+").findAll(it.text).count() }
        return if (added == 0 && removed == 0) "Тексты совпадают." else "Добавлено слов: $added, удалено слов: $removed."
    }

    /** Одинаковые предложения в разных текстах (или повторы внутри одного). */
    fun similarity(texts: List<Pair<String, String>>): List<Triple<String, String, String>> {
        val seen = HashMap<String, MutableList<String>>()
        val original = HashMap<String, String>()
        for ((name, t) in texts) {
            for (s in Regex("[^.!?…\\n]{25,}[.!?…]?").findAll(t)) {
                val norm = s.value.lowercase().replace(Regex("[^\\p{L}\\p{N} ]"), "").replace(Regex("\\s+"), " ").trim()
                if (norm.length < 25) continue
                seen.getOrPut(norm) { mutableListOf() }.add(name)
                original.putIfAbsent(norm, s.value.trim())
            }
        }
        return seen.filter { it.value.size > 1 }.map { (k, v) -> Triple(original[k] ?: k, v.distinct().joinToString(", "), v.size.toString()) }
    }

    fun percentSame(a: String, b: String): Double {
        fun sh(t: String): Set<String> {
            val w = Regex("[\\p{L}\\p{N}]+").findAll(t.lowercase()).map { it.value }.toList()
            return (0..w.size - 3).map { w.subList(it, it + 3).joinToString(" ") }.toSet()
        }
        val sa = sh(a); val sb = sh(b)
        if (sa.isEmpty() || sb.isEmpty()) return 0.0
        return 100.0 * sa.intersect(sb).size / min(sa.size, sb.size)
    }
}

/**
 * Упрощённая проверка орфографии по словарям Hunspell (ru_RU, en_US):
 * слово ищется в словаре с учётом окончаний (SFX) и приставок (PFX).
 */
class Hunspell(aff: InputStream, dic: InputStream) {
    private class Affix(val flag: Char, val strip: String, val add: String, val cond: Regex?, val cross: Boolean, val contFlags: String)

    private val words = HashMap<String, String>(200_000)
    private val sfx = HashMap<String, MutableList<Affix>>()   // по окончанию "add"
    private val pfx = HashMap<String, MutableList<Affix>>()
    private var maxAdd = 0
    var tryChars = "оеаинтсрвлкмдпуяыьгзбчйхжшюцщэфъё"

    init {
        val crossMap = HashMap<Char, Boolean>()
        aff.bufferedReader(Charsets.UTF_8).useLines { lines ->
            for (line in lines) {
                val p = line.trim().split(Regex("\\s+"))
                if (p.isEmpty()) continue
                when (p[0]) {
                    "TRY" -> if (p.size > 1) tryChars = p[1].lowercase().toSet().joinToString("")
                    "SFX", "PFX" -> {
                        if (p.size == 4 && (p[2] == "Y" || p[2] == "N") && p[3].all { it.isDigit() }) { crossMap[p[1][0]] = p[2] == "Y"; continue }
                        if (p.size < 4) continue
                        val flag = p[1][0]
                        val strip = if (p[2] == "0") "" else p[2]
                        val addFull = p[3]
                        val add = addFull.substringBefore('/').let { if (it == "0") "" else it }
                        val cont = if (addFull.contains('/')) addFull.substringAfter('/') else ""
                        val condStr = p.getOrNull(4) ?: "."
                        val cond = if (condStr == ".") null else runCatching {
                            Regex(if (p[0] == "SFX") "$condStr$" else "^$condStr")
                        }.getOrNull()
                        val a = Affix(flag, strip, add, cond, crossMap[flag] ?: false, cont)
                        if (p[0] == "SFX") sfx.getOrPut(add) { mutableListOf() }.add(a) else pfx.getOrPut(add) { mutableListOf() }.add(a)
                        maxAdd = max(maxAdd, add.length)
                    }
                }
            }
        }
        dic.bufferedReader(Charsets.UTF_8).useLines { lines ->
            var first = true
            for (raw in lines) {
                if (first) { first = false; if (raw.trim().all { it.isDigit() }) continue }
                val line = raw.trim()
                if (line.isEmpty()) continue
                val w = line.substringBefore('/').substringBefore('\t')
                val flags = if (line.contains('/')) line.substringAfter('/').substringBefore('\t').substringBefore(' ') else ""
                val key = w.lowercase()
                words[key] = (words[key] ?: "") + flags
            }
        }
    }

    fun check(word0: String): Boolean {
        val word = word0.lowercase().replace('ё', 'е').let { if (words.containsKey(word0.lowercase())) word0.lowercase() else it }
        if (word.length <= 1 || word.any { it.isDigit() }) return true
        if (words.containsKey(word) || words.containsKey(word0.lowercase())) return true
        if (checkSuffix(word, null)) return true
        // приставки
        for (len in 1..min(word.length - 1, maxAdd)) {
            val pre = word.substring(0, len)
            val list = pfx[pre] ?: continue
            for (a in list) {
                val base = a.strip + word.substring(len)
                if (a.cond != null && !a.cond.containsMatchIn(base)) continue
                if (words[base]?.contains(a.flag) == true) return true
                if (a.cross && checkSuffix(base, a.flag)) return true
            }
        }
        // через дефис — каждую часть
        if (word.contains('-')) return word.split('-').all { it.isEmpty() || check(it) }
        return false
    }

    private fun checkSuffix(word: String, needPrefixFlag: Char?): Boolean {
        for (len in 0..min(word.length - 1, maxAdd)) {
            val end = word.substring(word.length - len)
            val list = sfx[end] ?: continue
            for (a in list) {
                val base = word.substring(0, word.length - len) + a.strip
                if (a.cond != null && !a.cond.containsMatchIn(base)) continue
                val fl = words[base] ?: continue
                if (fl.contains(a.flag) && (needPrefixFlag == null || (a.cross && fl.contains(needPrefixFlag)))) return true
            }
        }
        return false
    }

    private val soft = listOf("ао", "еиэя", "ыи", "ёе", "сз", "тд", "шщ", "ъь", "бп", "вф", "гк", "жш")

    /** Расстояние между словами: похожие буквы (а/о, е/и) дешевле. */
    private fun cost(a: String, b: String): Double {
        var prev = DoubleArray(b.length + 1) { it.toDouble() }
        for (i in 1..a.length) {
            val cur = DoubleArray(b.length + 1); cur[0] = i.toDouble()
            for (j in 1..b.length) {
                val x = a[i - 1]; val y = b[j - 1]
                val sub = if (x == y) 0.0 else if (soft.any { g -> x in g && y in g }) 0.4 else 1.0
                cur[j] = minOf(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + sub)
            }
            prev = cur
        }
        return prev[b.length] + if (b.contains(' ')) 0.5 else 0.0
    }

    fun suggest(word0: String, limit: Int = 4): List<String> {
        val w = word0.lowercase()
        val out = LinkedHashSet<String>()
        val alphabet = if (w.any { it in 'a'..'z' }) "etaoinshrdlcumwfgypbvkjxqz" else tryChars
        // замены, вставки, удаления, перестановки
        for (i in w.indices) {
            val del = w.removeRange(i, i + 1); if (check(del)) out += del
            if (i + 1 < w.length) { val sw = w.substring(0, i) + w[i + 1] + w[i] + w.substring(i + 2); if (check(sw)) out += sw }
            for (c in alphabet) {
                if (c != w[i]) { val rep = w.substring(0, i) + c + w.substring(i + 1); if (check(rep)) out += rep }
            }
            if (out.size >= limit * 3) break
        }
        for (i in 0..w.length) for (c in alphabet) {
            val ins = w.substring(0, i) + c + w.substring(i); if (check(ins)) out += ins
            if (out.size >= limit * 3) break
        }
        // раздельное написание
        for (i in 2 until w.length - 1) if (check(w.substring(0, i)) && check(w.substring(i))) { out += w.substring(0, i) + " " + w.substring(i); break }
        val cap = word0.firstOrNull()?.isUpperCase() == true
        return out.sortedBy { cost(w, it) }.take(limit).map { if (cap) it.replaceFirstChar { c -> c.uppercase() } else it }
    }
}
