package ru.officestudio.app.engine

import android.content.Context
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import okhttp3.Credentials
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody
import okhttp3.RequestBody.Companion.toRequestBody
import okio.BufferedSink
import okio.source
import ru.officestudio.app.Prefs
import ru.officestudio.app.ToolError
import ru.officestudio.core.Data
import ru.officestudio.core.Hunspell
import java.io.File
import java.net.URLEncoder
import java.util.concurrent.TimeUnit

/** Облако, проверка орфографии, словари. */
object Net {
    val http: OkHttpClient = OkHttpClient.Builder().connectTimeout(20, TimeUnit.SECONDS).readTimeout(120, TimeUnit.SECONDS).writeTimeout(300, TimeUnit.SECONDS).build()

    // ───── Яндекс Диск по WebDAV (логин + пароль приложения)

    private fun davPath(folder: String, name: String = ""): String {
        val parts = (folder.split('/') + listOf(name)).filter { it.isNotBlank() }
        return "https://webdav.yandex.ru/" + parts.joinToString("/") { URLEncoder.encode(it, "UTF-8").replace("+", "%20") }
    }

    suspend fun yandexUpload(f: File, folder: String, progress: (Float) -> Unit) = withContext(Dispatchers.IO) {
        if (Prefs.yaLogin.isBlank() || Prefs.yaPass.isBlank()) throw ToolError("Укажите логин и пароль приложения Яндекс Диска в настройках")
        val auth = Credentials.basic(Prefs.yaLogin.trim(), Prefs.yaPass.trim())
        // папки по очереди
        var acc = ""
        for (p in folder.split('/').filter { it.isNotBlank() }) {
            acc += "/$p"
            http.newCall(Request.Builder().url(davPath(acc)).header("Authorization", auth).method("MKCOL", null).build()).execute().close()
        }
        val body = object : RequestBody() {
            override fun contentType() = "application/octet-stream".toMediaType()
            override fun contentLength() = f.length()
            override fun writeTo(sink: BufferedSink) {
                f.source().use { src -> var done = 0L
                    while (true) { val n = src.read(sink.buffer, 65536L); if (n < 0) break; done += n; sink.flush(); progress(done.toFloat() / f.length()) } }
            }
        }
        http.newCall(Request.Builder().url(davPath(folder, f.name)).header("Authorization", auth).put(body).build()).execute().use { r ->
            when (r.code) {
                in 200..299 -> {}
                401 -> throw ToolError("Яндекс Диск не принял логин и пароль. Нужен пароль приложения (id.yandex.ru → Безопасность → Пароли приложений)")
                507 -> throw ToolError("На Яндекс Диске не хватает места")
                else -> throw ToolError("Яндекс Диск ответил ошибкой ${r.code}")
            }
        }
    }

    // ───── проверка орфографии

    @Volatile private var ru: Hunspell? = null
    @Volatile private var en: Hunspell? = null

    fun hunspell(c: Context, lang: String = "ru"): Hunspell {
        if (lang == "en") { en?.let { return it }; return c.assets.open("dict/en_US.aff").use { a -> c.assets.open("dict/en_US.dic").use { d -> Hunspell(a, d) } }.also { en = it } }
        ru?.let { return it }
        return c.assets.open("dict/ru_RU.aff").use { a -> c.assets.open("dict/ru_RU.dic").use { d -> Hunspell(a, d) } }.also { ru = it }
    }

    class Miss(val word: String, val start: Int, val suggestions: List<String>)

    fun spellOffline(c: Context, text: String): List<Miss> {
        val out = mutableListOf<Miss>()
        val rx = Regex("[\\p{L}][\\p{L}'’-]*[\\p{L}]|[\\p{L}]")
        val h = hunspell(c)
        val hEn by lazy { hunspell(c, "en") }
        val cache = HashMap<String, Boolean>()
        for (m in rx.findAll(text)) {
            val w = m.value
            if (w.length < 2 || w.any { it.isDigit() } || w.all { it.isUpperCase() }) continue
            val latin = w.all { it in 'a'..'z' || it in 'A'..'Z' || it == '\'' || it == '-' }
            val ok = cache.getOrPut(w) { if (latin) hEn.check(w) else h.check(w) }
            if (!ok) out += Miss(w, m.range.first, if (latin) hEn.suggest(w) else h.suggest(w))
        }
        return out
    }

    /** Яндекс Спеллер (точнее, нужен интернет). Возвращает null, если недоступен. */
    suspend fun spellOnline(text: String): List<Miss>? = withContext(Dispatchers.IO) {
        runCatching {
            val out = mutableListOf<Miss>()
            var base = 0
            for (chunk in text.chunked(9000)) {
                val body = "text=" + URLEncoder.encode(chunk, "UTF-8") + "&lang=ru,en&options=518"
                val req = Request.Builder().url("https://speller.yandex.net/services/spellservice.json/checkText")
                    .post(body.toRequestBody("application/x-www-form-urlencoded".toMediaType())).build()
                http.newCall(req).execute().use { r ->
                    if (!r.isSuccessful) return@runCatching null
                    (Data.parseJson(r.body?.string() ?: "[]") as? List<*>)?.forEach { e ->
                        val m = e as? Map<*, *> ?: return@forEach
                        out += Miss(m["word"].toString(), base + ((m["pos"] as? Number)?.toInt() ?: 0), (m["s"] as? List<*>)?.map { it.toString() } ?: emptyList())
                    }
                }
                base += chunk.length
            }
            out
        }.getOrNull()
    }

    suspend fun fetch(url: String): String = withContext(Dispatchers.IO) {
        val u = if (url.startsWith("http")) url else "https://$url"
        http.newCall(Request.Builder().url(u).header("User-Agent", "Mozilla/5.0 (Android) OfficeStudio").build()).execute().use { r ->
            if (!r.isSuccessful) throw ToolError("Страница не открылась: ошибка ${r.code}")
            r.body?.string() ?: ""
        }
    }
}
