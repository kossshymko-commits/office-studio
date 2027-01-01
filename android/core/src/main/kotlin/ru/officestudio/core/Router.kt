package ru.officestudio.core

import kotlin.math.ln
import kotlin.math.max
import kotlin.math.min

enum class PKind { CHOICE, TEXT, MULTILINE, NUMBER, BOOL, PASSWORD, COLOR, FILE }

data class Param(
    val key: String,
    val label: String,
    val kind: PKind = PKind.TEXT,
    val default: String = "",
    val choices: List<String> = emptyList(),
    val hint: String = "",
)

/** Описание функции — без кода запуска (код живёт в приложении). */
data class ToolInfo(
    val id: String,
    val group: String,
    val title: String,
    val desc: String,
    val emoji: String = "",
    val inputs: Set<String> = emptySet(),   // расширения без точки; пусто — любые
    val params: List<Param> = emptyList(),
    val keywords: String = "",
    val needsFiles: Boolean = true,
    val multi: Boolean = true,
    val minFiles: Int = 1,
    val screen: String? = null,            // своё окно (редактор, сканер...)
    val confirm: String = "",              // спросить перед запуском (необратимые действия)
) {
    fun accepts(ext: String) = inputs.isEmpty() || ext.lowercase() in inputs
}

data class GroupInfo(val id: String, val title: String, val emoji: String, val color: Int, val anim: String)

/**
 * Подбор функции по словам просьбы и типам файлов — без ИИ.
 * Нужен, чтобы: 1) маленькая модель выбирала из 8 подходящих, а не из 80;
 * 2) без ИИ программа всё равно открывала нужную функцию; 3) доставать простые параметры из текста.
 */
class Router(private val tools: List<ToolInfo>, private val groups: Map<String, GroupInfo>) {

    companion object {
        val SYN: Map<String, String> = mapOf(
            "пдф" to "pdf", "ворд" to "word docx", "эксель" to "excel xlsx", "ексель" to "excel xlsx", "докс" to "docx",
            "джпг" to "jpg", "жпг" to "jpg", "пнг" to "png", "поверпоинт" to "pptx презентац", "презентац" to "pptx презентац слайд",
            "склей" to "объедин склеи merge", "объедин" to "объедин склеи", "соедин" to "объедин склеи",
            "раздел" to "раздел разбить split", "разбей" to "раздел разбить", "разреж" to "раздел разбить",
            "сожми" to "сжать сжат уменьш", "сжать" to "сжать сжат", "уменьш" to "сжать уменьш размер",
            "пароль" to "пароль защит", "запарол" to "пароль защит", "сними" to "снять убрать",
            "поверн" to "повернуть поворот", "переверн" to "повернуть", "водян" to "водяной знак",
            "нумер" to "номер нумерац", "распозна" to "распознать ocr", "фотограф" to "картинки фото сканер",
            "переведи" to "перевести перевод", "перевед" to "перевести перевод",
            "перескаж" to "пересказ кратко ии", "кратко" to "пересказ кратко ии", "суть" to "пересказ кратко ии", "резюме" to "резюме шаблон",
            "договор" to "договор шаблон", "заявлени" to "заявление шаблон", "счёт" to "счёт шаблон", "счет" to "счёт шаблон", "акт" to "акт шаблон",
            "фон" to "фон удалить", "qr" to "qr код", "кьюар" to "qr код", "штрих" to "штрихкод barcode",
            "подпис" to "подпись", "печат" to "печать штамп", "этикет" to "этикетки", "картин" to "картинки изображ фото",
            "фото" to "картинки фото изображ", "таблиц" to "таблица excel", "письм" to "письмо", "рассылк" to "рассылка",
            "слайд" to "слайд презентац", "видео" to "видео mp4", "отредакт" to "редактор", "редакт" to "редактор",
            "переимен" to "переименование имена", "дубл" to "дубли одинаковые", "копии" to "дубли одинаковые",
            "разлож" to "разложить папкам порядок", "рассорт" to "разложить порядок",
            "архив" to "архив zip упаковать", "заархив" to "архив zip упаковать", "упаку" to "архив упаковать", "зип" to "zip архив",
            "распаку" to "распаковать архив", "разархив" to "распаковать архив", "rar" to "распаковать rar", "рар" to "распаковать rar",
            "зашифр" to "зашифровать шифрование", "шифр" to "зашифровать", "расшифруй файл" to "расшифровать",
            "сотри" to "удалить навсегда стереть", "уничтож" to "удалить навсегда",
            "метадан" to "метаданные скрытые", "exif" to "метаданные exif", "gps" to "метаданные gps",
            "сравн" to "сравнить разница", "разниц" to "сравнить разница", "отлич" to "сравнить разница",
            "посчит" to "подсчёт слов", "символ" to "подсчёт символов знаков", "знаков" to "подсчёт знаков",
            "плагиат" to "одинаковый текст совпадения", "уникальн" to "одинаковый совпадения",
            "почист" to "почистить таблицу", "очист" to "почистить очистить", "json" to "json данные", "xml" to "xml данные",
            "csv" to "csv данные", "сайт" to "сайта страницы", "найди" to "поиск найти", "поиск" to "поиск найти",
            "отмен" to "история", "верни" to "история", "очеред" to "очередь пакетно",
            "обреж" to "обрезать кадрировать", "кадрир" to "обрезать кадрировать", "убер" to "снять убрать удалить",
            "мп4" to "mp4 видео", "mp4" to "mp4 видео", "мп3" to "mp3 звук", "mp3" to "mp3 звук", "музык" to "звук",
            "звук" to "звук аудио", "аудио" to "аудио звук", "голосов" to "аудио расшифровать", "диктофон" to "аудио расшифровать",
            "расшифруй" to "расшифровать аудио", "транскриб" to "расшифровать аудио", "субтитр" to "субтитры", "озвуч" to "озвучить речь",
            "вслух" to "озвучить вслух", "книг" to "книга epub читалка", "epub" to "epub книга", "fb2" to "fb2 книга",
            "читалк" to "читалка книга", "почитать" to "читалка книга", "буклет" to "буклет книжка", "брошюр" to "буклет",
            "на листе" to "на листе страницы", "распечат" to "печать принтер", "принтер" to "печать принтер",
            "скан" to "сканер распознать", "сканир" to "сканер сканировать", "отскан" to "сканер сканировать", "камер" to "сканер камера",
            "облак" to "облако", "яндекс диск" to "облако яндекс",
            "орфограф" to "орфография ошибки", "ошибк" to "орфография ошибки", "опечат" to "орфография опечатки",
            "канцеляр" to "канцелярит стиль", "гост" to "гост оформление", "курсов" to "гост оформление", "диплом" to "гост оформление",
            "английск" to "перевести английский", "транслит" to "транслитерация латиница", "латиниц" to "транслитерация латиница",
            "чат" to "чат ии вопрос", "спроси" to "чат ии вопрос", "вопрос" to "чат ии", "ответь" to "чат ии",
        )
        private val CONVERT_RX = Regex("перев\\w*\\s+(в|во|из)\\s+(pdf|пдф|word|ворд|docx|doc|excel|эксель|xlsx|jpg|jpeg|png|txt|epub|fb2|mp4|mp3|gif|картинк|текст|таблиц|документ|формат)")
        private val GENERIC = listOf("постав", "добав", "удали", "удалит", "убери", "убрат", "сделай", "сделат", "нужн", "хочу")
        private val STOP = ("и в во на с со к ко по из за для от до у о об а но или же ли бы не это мне меня мой моя мои мою " +
            "сделай сделать пожалуйста надо нужно хочу можно файл файлы файла документ документы этот эти этого все всё весь").split(' ').toSet()

        fun norm(w: String): String { val x = w.lowercase().trim('.', ',', '!', '?', ';', ':', '«', '»', '"', '\'', '(', ')'); return if (x.length > 6) x.take(6) else x }
        fun words(text: String): List<String> = Regex("[a-zа-яё0-9]+").findAll(text.lowercase()).map { it.value }.filter { it !in STOP }.toList()
    }

    private fun hay(t: ToolInfo) = "${t.title} ${t.desc} ${t.keywords} ${groups[t.group]?.title ?: ""}".lowercase()
    private val hays by lazy { tools.map { hay(it) } }

    private fun idf(k6: String): Double {
        val df = hays.count { it.contains(k6) }
        return min(2.0, 0.5 + ln(hays.size.toDouble() / max(1, df)) / 2)
    }

    fun rank(text: String, exts: List<String> = emptyList(), limit: Int = 10): List<Pair<Double, ToolInfo>> {
        val ws = words(text)
        val low = text.lowercase()
        val joined = ws.joinToString(" ")
        val out = tools.map { t ->
            val h = hay(t); val title = t.title.lowercase()
            var score = 0.0
            for (w in ws) {
                val keys = listOf(w) + SYN.filterKeys { w.startsWith(it) || (it.contains(' ') && low.contains(it)) }.values.flatMap { it.split(' ') }
                var hit = 0.0
                keys.forEachIndexed { ki, k ->
                    val k6 = norm(k)
                    if (k6.length < 2) return@forEachIndexed
                    val near = (if (ki <= 1) 1.0 else 0.8) * idf(k6)
                    if (title.contains(k6)) hit = max(hit, 3.0 * near) else if (h.contains(k6)) hit = max(hit, 1.5 * near)
                }
                if (GENERIC.any { w.startsWith(it) }) hit *= 0.35
                score += hit
            }
            if (exts.isNotEmpty()) {
                val ok = exts.any { t.accepts(it) }
                score += if (ok) 2.0 + (if (t.inputs.isNotEmpty()) 1.0 else 0.0) else -4.0
            } else if (t.needsFiles && t.screen == null) score -= 0.5
            if (t.group == "lang" && CONVERT_RX.containsMatchIn(low)) score -= 8
            if (joined.contains("pdf") && title.contains("pdf")) score += 0.5
            score to t
        }
        return out.sortedByDescending { it.first }.take(limit)
    }

    fun best(text: String, exts: List<String> = emptyList()): ToolInfo? {
        val r = rank(text, exts, 2)
        val top = r.firstOrNull() ?: return null
        return if (top.first > 3.0) top.second else null
    }

    /** Достаёт из текста то, что понятно без ИИ: пароль, страницы, угол, выбор из списка. */
    fun guessParams(t: ToolInfo, text: String): Map<String, String> {
        val low = text.lowercase()
        val keys = t.params.associateBy { it.key }
        val out = LinkedHashMap<String, String>()
        Regex("парол[ьемя]*\\s*[:\\-—]?\\s*[«\"']?([^\\s«»\"',;]+)", RegexOption.IGNORE_CASE).find(text)?.let { m ->
            val pw = m.groupValues[1]
            // «пароль на файл», «паролем для…» — это не пароль, а часть фразы
            if (pw.lowercase() in setOf("на", "для", "к", "в", "от", "файл", "документ", "пдф", "pdf", "архив", "и", "чтобы", "поставь", "поставить")) return@let
            when {
                "new_password" in keys -> out["new_password"] = pw
                "password2" in keys -> { out["password"] = pw; out["password2"] = pw }
                "password" in keys -> out["password"] = pw
            }
        }
        Regex("(?:страниц[аыу]?|стр\\.?)\\s*([\\d][\\d\\s,\\-–]*)").find(low)?.let { m -> if ("pages" in keys) out["pages"] = m.groupValues[1].replace("–", "-").replace(" ", "").trim(',') }
        Regex("(90|180|270)\\s*(?:°|град)").find(low)?.let { if ("angle" in keys) out["angle"] = it.groupValues[1] }
        for (p in t.params) if (p.kind == PKind.CHOICE) {
            for (c in p.choices) {
                val cl = c.lowercase()
                if (cl.length >= 3 && Regex("(?<![a-zа-яё])" + Regex.escape(cl) + "(?![a-zа-яё])").containsMatchIn(low)) { out.putIfAbsent(p.key, c); break }
            }
            // язык: «на английский», «на немецкий»
            if (p.key == "lang") for (c in p.choices) if (low.contains(c.lowercase().take(5))) { out[p.key] = c; break }
        }
        strength(t, low).forEach { (k, v) -> out.putIfAbsent(k, v) }
        if ("text" in keys && (t.group == "pdf" || t.group == "sign")) Regex("[«\"]([^»\"]{1,60})[»\"]").find(text)?.let { out["text"] = it.groupValues[1] }
        return out
    }

    private fun strength(t: ToolInfo, low: String): Map<String, String> {
        val strong = Regex("посильн|сильн|максимал|по максимуму|макс\\b|как можно меньше|очень сильно").containsMatchIn(low)
        val soft = Regex("слегка|чуть|немного|немножко|без потери|не сильно").containsMatchIn(low)
        if (!strong && !soft) return emptyMap()
        val out = HashMap<String, String>()
        for (p in t.params) {
            if (p.kind != PKind.CHOICE) continue
            val hi = p.choices.firstOrNull { Regex("сильн|максим|макс").containsMatchIn(it.lowercase()) }
            val lo = p.choices.firstOrNull { Regex("слаб|лёгк|легк|минимал|мягк").containsMatchIn(it.lowercase()) }
            if (strong && hi != null) out[p.key] = hi else if (soft && lo != null) out[p.key] = lo
        }
        return out
    }
}
