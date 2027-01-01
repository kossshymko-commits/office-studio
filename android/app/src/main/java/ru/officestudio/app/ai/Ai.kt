package ru.officestudio.app.ai

import android.content.Context
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import ru.officestudio.app.Prefs
import ru.officestudio.core.Catalog
import ru.officestudio.core.Data
import ru.officestudio.core.ToolInfo
import java.util.concurrent.TimeUnit

/** Облачный ИИ по ключу пользователя (по желанию). */
object CloudAi {
    val PROVIDERS = linkedMapOf(
        "gemini" to "Google Gemini",
        "openai" to "OpenAI или совместимый (DeepSeek, OpenRouter, свой сервер)",
        "claude" to "Anthropic Claude",
    )
    fun defaultModel(p: String) = when (p) { "gemini" -> "gemini-2.5-flash"; "claude" -> "claude-sonnet-5-6"; else -> "gpt-4.1-mini" }

    private val http = OkHttpClient.Builder().connectTimeout(20, TimeUnit.SECONDS).readTimeout(180, TimeUnit.SECONDS).build()
    private val JSON = "application/json; charset=utf-8".toMediaType()

    fun configured() = Prefs.cloudKey.isNotBlank() || (Prefs.cloudProvider == "openai" && Prefs.cloudUrl.isNotBlank())

    suspend fun ask(system: String, turns: List<Pair<String, String>>, maxTokens: Int = 2048): String = withContext(Dispatchers.IO) {
        val p = Prefs.cloudProvider
        val model = Prefs.cloudModel.ifBlank { defaultModel(p) }
        val key = Prefs.cloudKey.trim()
        val req: Request = when (p) {
            "gemini" -> {
                val body = mapOf(
                    "systemInstruction" to mapOf("parts" to listOf(mapOf("text" to system))),
                    "contents" to turns.map { (r, t) -> mapOf("role" to if (r == "assistant") "model" else "user", "parts" to listOf(mapOf("text" to t))) },
                    "generationConfig" to mapOf("maxOutputTokens" to maxTokens),
                )
                Request.Builder().url("https://generativelanguage.googleapis.com/v1beta/models/$model:generateContent")
                    .header("x-goog-api-key", key).post(Data.jsonString(body, pretty = false).toRequestBody(JSON)).build()
            }
            "claude" -> {
                val body = mapOf("model" to model, "max_tokens" to maxTokens, "system" to system,
                    "messages" to turns.map { (r, t) -> mapOf("role" to r, "content" to t) })
                Request.Builder().url("https://api.anthropic.com/v1/messages").header("x-api-key", key)
                    .header("anthropic-version", "2023-06-01").post(Data.jsonString(body, pretty = false).toRequestBody(JSON)).build()
            }
            else -> {
                val base = Prefs.cloudUrl.trim().ifBlank { "https://api.openai.com/v1" }.trimEnd('/')
                val body = mapOf("model" to model, "max_tokens" to maxTokens,
                    "messages" to listOf(mapOf("role" to "system", "content" to system)) + turns.map { (r, t) -> mapOf("role" to r, "content" to t) })
                Request.Builder().url("$base/chat/completions").apply { if (key.isNotBlank()) header("Authorization", "Bearer $key") }
                    .post(Data.jsonString(body, pretty = false).toRequestBody(JSON)).build()
            }
        }
        http.newCall(req).execute().use { r ->
            val text = r.body?.string() ?: ""
            if (!r.isSuccessful) throw IllegalStateException("Облачный ИИ ответил ошибкой ${r.code}: " + text.take(200))
            @Suppress("UNCHECKED_CAST")
            val j = Data.parseJson(text) as? Map<String, Any?> ?: throw IllegalStateException("Непонятный ответ облака")
            val out = when (p) {
                "gemini" -> ((((j["candidates"] as? List<*>)?.firstOrNull() as? Map<*, *>)?.get("content") as? Map<*, *>)?.get("parts") as? List<*>)
                    ?.joinToString("") { (it as? Map<*, *>)?.get("text")?.toString() ?: "" }
                "claude" -> (j["content"] as? List<*>)?.joinToString("") { (it as? Map<*, *>)?.get("text")?.toString() ?: "" }
                else -> (((j["choices"] as? List<*>)?.firstOrNull() as? Map<*, *>)?.get("message") as? Map<*, *>)?.get("content")?.toString()
            }
            LocalAi.clean(out ?: "")
        }
    }
}

/** Единая точка: встроенная модель, при неудаче — облако (если включено). */
object Ai {
    fun status(c: Context): String = when {
        Prefs.aiMode == "off" -> "ИИ выключен в настройках"
        Prefs.aiMode == "cloud" -> if (CloudAi.configured()) "Облачный ИИ: " + (CloudAi.PROVIDERS[Prefs.cloudProvider] ?: "") else "Облачный ИИ не настроен"
        LocalAi.supported(c) -> (LocalAi.choose(c)?.title ?: "") + " · на телефоне, без интернета"
        CloudAi.configured() -> "Облачный ИИ (встроенная модель не поддерживается этим телефоном)"
        else -> "ИИ на этом телефоне недоступен — можно подключить облачный в настройках"
    }

    fun usable(c: Context) = Prefs.aiMode != "off" && (LocalAi.supported(c) && Prefs.aiMode != "cloud" || CloudAi.configured())

    suspend fun ask(
        c: Context, system: String, user: String, maxTokens: Int = 1024, temp: Float = 0.6f,
        history: List<Pair<String, String>> = emptyList(), grammar: String? = null, onToken: ((String) -> Unit)? = null,
    ): String {
        val turns = history + ("user" to user)
        if (Prefs.aiMode == "off") throw IllegalStateException("ИИ выключен в настройках")
        val useCloud = Prefs.aiMode == "cloud" || !LocalAi.supported(c)
        if (useCloud) {
            if (!CloudAi.configured()) throw IllegalStateException("Встроенный ИИ недоступен на этом телефоне. Подключите облачный ИИ в настройках.")
            return CloudAi.ask(system, turns, maxTokens).also { onToken?.invoke(it) }
        }
        return try {
            LocalAi.generate(c, system, turns, maxTokens, temp, grammar, onToken)
        } catch (e: Throwable) {
            if (Prefs.cloudFallback && CloudAi.configured()) CloudAi.ask(system, turns, maxTokens).also { onToken?.invoke(it) } else throw e
        }
    }

    /** Длинный текст по частям (перевод, исправление): каждая часть отдельно. */
    suspend fun mapChunks(c: Context, system: String, text: String, chunk: Int = 2500, progress: (Float) -> Unit = {}): String {
        val parts = chunks(text, chunk)
        val out = StringBuilder()
        parts.forEachIndexed { i, p ->
            progress(i.toFloat() / parts.size)
            out.append(ask(c, system, p, maxTokens = (p.length * 1.2).toInt().coerceIn(256, 3000), temp = 0.3f)).append("\n\n")
        }
        progress(1f)
        return out.toString().trim()
    }

    fun chunks(text: String, size: Int): List<String> {
        val paras = text.split(Regex("\\n\\s*\\n|\\n"))
        val out = mutableListOf<String>(); val cur = StringBuilder()
        for (p in paras) {
            if (cur.length + p.length > size && cur.isNotEmpty()) { out += cur.toString(); cur.clear() }
            if (p.length > size) { p.chunked(size).forEach { out += it }; continue }
            cur.append(p).append('\n')
        }
        if (cur.isNotBlank()) out += cur.toString()
        return out.ifEmpty { listOf(text) }
    }

    class Pick(val tool: ToolInfo, val params: Map<String, String>, val byAi: Boolean, val alternatives: List<ToolInfo>)

    /** По просьбе и файлам выбрать функцию. Сначала быстрый подбор по словам, если неясно — спросить модель. */
    suspend fun route(c: Context, request: String, exts: List<String>): Pick? {
        val router = Catalog.router
        val ranked = router.rank(request, exts, 8)
        val sure = router.best(request, exts)
        val cands = ranked.map { it.second }.ifEmpty { Catalog.tools.filter { t -> exts.isEmpty() || exts.any { t.accepts(it) } }.take(8) }
        if (sure != null || !usable(c) || cands.size <= 1) {
            val t = sure ?: cands.firstOrNull() ?: return null
            return Pick(t, router.guessParams(t, request), false, cands.filter { it != t }.take(4))
        }
        val list = cands.joinToString("\n") { "${it.id}: ${it.title} — ${it.desc}" }
        val grammar = "root ::= \"{\\\"tool\\\": \\\"\" id \"\\\"}\"\nid ::= " + cands.joinToString(" | ") { "\"${it.id}\"" }
        val ans = runCatching {
            ask(c, "Ты выбираешь одну функцию программы Office Studio по просьбе пользователя. Ответь только JSON вида {\"tool\": \"id\"}.",
                "Файлы: ${exts.joinToString().ifBlank { "нет" }}\nПросьба: $request\n\nФункции:\n$list", maxTokens = 40, temp = 0.1f, grammar = grammar)
        }.getOrNull() ?: ""
        val id = Regex("\"tool\"\\s*:\\s*\"([a-z_0-9]+)\"").find(ans)?.groupValues?.get(1)
        val t = cands.firstOrNull { it.id == id } ?: cands.first()
        return Pick(t, router.guessParams(t, request), id != null, cands.filter { it != t }.take(4))
    }
}
