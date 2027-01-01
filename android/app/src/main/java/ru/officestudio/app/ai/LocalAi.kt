package ru.officestudio.app.ai

import android.app.ActivityManager
import android.content.Context
import android.os.Build
import android.util.Log
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext
import ru.officestudio.app.Prefs
import java.io.File
import java.io.RandomAccessFile

/**
 * Модель внутри APK. Файл модели лежит в APK как lib/<abi>/libqwen4b.so или libqwen2b.so —
 * без сжатия и с выравниванием, поэтому читается прямо из APK по смещению, без распаковки (экономит 2,7 ГБ места).
 */
object LocalAi {
    class ModelFile(val id: String, val title: String, val path: String, val offset: Long, val size: Long)

    private const val TAG = "LocalAi"
    private val mutex = Mutex()
    @Volatile private var handle = 0L
    @Volatile var current: ModelFile? = null
        private set
    @Volatile var busy = false
        private set
    var lastError: String? = null
        private set

    fun totalRamGb(c: Context): Double {
        val am = c.getSystemService(Context.ACTIVITY_SERVICE) as ActivityManager
        val mi = ActivityManager.MemoryInfo(); am.getMemoryInfo(mi)
        return mi.totalMem / 1e9
    }

    /** Какие модели есть в этом APK. */
    fun available(c: Context): List<ModelFile> {
        val out = mutableListOf<ModelFile>()
        val ai = c.applicationInfo
        val apks = listOfNotNull(ai.sourceDir) + (ai.splitSourceDirs?.toList() ?: emptyList())
        val abis = Build.SUPPORTED_ABIS.toList()
        for ((id, title) in listOf("4b" to "Qwen 3.5 4B (сильная)", "2b" to "Qwen 3.5 2B (быстрая)")) {
            val name = "libqwen$id.so"
            // если установщик всё же распаковал библиотеки
            val ext = File(ai.nativeLibraryDir, name)
            if (ext.exists() && ext.length() > 100_000_000) { out += ModelFile(id, title, ext.path, 0, ext.length()); continue }
            loop@ for (apk in apks) for (abi in abis) {
                val e = ApkZip.find(File(apk), "lib/$abi/$name") ?: continue
                out += ModelFile(id, title, apk, e.first, e.second); break@loop
            }
        }
        return out
    }

    /** Выбор модели: 4B на телефонах с 8 ГБ памяти и больше, иначе 2B. Настройка может это изменить. */
    fun choose(c: Context): ModelFile? {
        val all = available(c)
        if (all.isEmpty()) return null
        val want = when (Prefs.aiMode) {
            "4b" -> "4b"; "2b" -> "2b"
            else -> if (totalRamGb(c) >= 7.3) "4b" else "2b"
        }
        return all.firstOrNull { it.id == want } ?: all.first()
    }

    fun supported(c: Context) = Build.SUPPORTED_ABIS.any { it == "arm64-v8a" || it == "x86_64" } && LlamaNative.cpuOk && available(c).isNotEmpty()

    private suspend fun ensureLoaded(c: Context): Long {
        val m = choose(c) ?: throw IllegalStateException("Встроенная модель недоступна на этом телефоне")
        if (handle != 0L && current?.id == m.id) return handle
        if (!LlamaNative.ensure()) throw IllegalStateException("Не загрузился движок ИИ: ${LlamaNative.loadError}")
        unload()
        val nctx = if (m.id == "4b") 6144 else 8192
        var h = LlamaNative.load(m.path, m.offset, true, nctx, 0)
        if (h == 0L) h = LlamaNative.load(m.path, m.offset, false, nctx, 0)
        if (h == 0L && m.id == "4b") {
            // не хватило памяти — пробуем лёгкую
            available(c).firstOrNull { it.id == "2b" }?.let { m2 ->
                h = LlamaNative.load(m2.path, m2.offset, true, 8192, 0)
                if (h != 0L) { current = m2; handle = h; return h }
            }
        }
        if (h == 0L) throw IllegalStateException("Модель не загрузилась: не хватает памяти")
        handle = h; current = m
        Log.i(TAG, "loaded ${m.id} from ${m.path}@${m.offset}")
        return h
    }

    fun unload() {
        val h = handle
        if (h != 0L) { handle = 0L; current = null; runCatching { LlamaNative.free(h) } }
    }

    fun stop() { val h = handle; if (h != 0L) runCatching { LlamaNative.stop(h) } }

    /** Готовый запрос в формате ChatML; «думание» модели выключено. */
    fun chatPrompt(system: String, turns: List<Pair<String, String>>): String {
        val sb = StringBuilder()
        sb.append("<|im_start|>system\n").append(system.trim()).append("<|im_end|>\n")
        for ((role, text) in turns) sb.append("<|im_start|>").append(role).append('\n').append(text.trim()).append("<|im_end|>\n")
        sb.append("<|im_start|>assistant\n<think>\n\n</think>\n\n")
        return sb.toString()
    }

    suspend fun generate(
        c: Context, system: String, turns: List<Pair<String, String>>, maxTokens: Int = 1024, temp: Float = 0.6f,
        grammar: String? = null, onToken: ((String) -> Unit)? = null,
    ): String = withContext(Dispatchers.IO) {
        mutex.withLock {
            busy = true
            try {
                val h = ensureLoaded(c)
                val sink = onToken?.let { cb -> TokenSink { piece -> cb(piece); true } }
                val raw = LlamaNative.generate(h, chatPrompt(system, turns), maxTokens, temp, grammar, sink)
                clean(raw)
            } catch (e: Throwable) { lastError = e.message; throw e } finally { busy = false }
        }
    }

    fun clean(s: String): String = s.replace(Regex("(?s)<think>.*?</think>"), "").replace("<|im_end|>", "").replace("<think>", "").replace("</think>", "").trim()
}

/** Чтение центрального каталога APK (ZIP) — чтобы найти, где в файле лежат данные нужной записи. */
object ApkZip {
    private val cache = HashMap<String, Map<String, Pair<Long, Long>>>()

    /** (смещение данных, размер) записи без сжатия; null — нет такой или сжата. */
    fun find(apk: File, name: String): Pair<Long, Long>? {
        if (!apk.exists()) return null
        val key = apk.path + ":" + apk.lastModified()
        val map = synchronized(cache) { cache.getOrPut(key) { runCatching { scan(apk) }.getOrDefault(emptyMap()) } }
        return map[name]
    }

    private fun u16(b: ByteArray, o: Int) = (b[o].toInt() and 0xFF) or ((b[o + 1].toInt() and 0xFF) shl 8)
    private fun u32(b: ByteArray, o: Int) = (u16(b, o).toLong()) or (u16(b, o + 2).toLong() shl 16)

    private fun scan(apk: File): Map<String, Pair<Long, Long>> = RandomAccessFile(apk, "r").use { f ->
        val len = f.length()
        val tail = minOf(len, 66_000L).toInt()
        val buf = ByteArray(tail)
        f.seek(len - tail); f.readFully(buf)
        var eocd = -1
        for (i in tail - 22 downTo 0) if (buf[i] == 0x50.toByte() && buf[i + 1] == 0x4b.toByte() && buf[i + 2] == 5.toByte() && buf[i + 3] == 6.toByte()) { eocd = i; break }
        if (eocd < 0) return emptyMap()
        val cdSize = u32(buf, eocd + 12); val cdOff = u32(buf, eocd + 16)
        val cd = ByteArray(cdSize.toInt())
        f.seek(cdOff); f.readFully(cd)
        val out = HashMap<String, Pair<Long, Long>>()
        var p = 0
        val lh = ByteArray(30)
        while (p + 46 <= cd.size && u32(cd, p) == 0x02014b50L) {
            val method = u16(cd, p + 10)
            val csize = u32(cd, p + 20)
            val nlen = u16(cd, p + 28); val elen = u16(cd, p + 30); val clen = u16(cd, p + 32)
            val lho = u32(cd, p + 42)
            val name = String(cd, p + 46, nlen, Charsets.UTF_8)
            if (method == 0 && name.endsWith(".so") && name.contains("libqwen")) {
                f.seek(lho); f.readFully(lh)
                if (u32(lh, 0) == 0x04034b50L) {
                    val data = lho + 30 + u16(lh, 26) + u16(lh, 28)
                    out[name] = data to csize
                }
            }
            p += 46 + nlen + elen + clen
        }
        out
    }
}
