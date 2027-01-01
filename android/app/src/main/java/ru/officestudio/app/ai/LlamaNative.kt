package ru.officestudio.app.ai

/** Поток токенов из модели; вернуть false — остановить. */
fun interface TokenSink { fun onToken(piece: String): Boolean }

/** Тонкая обёртка над llama.cpp (libosllm.so). */
object LlamaNative {
    @Volatile var loaded = false
        private set
    @Volatile var loadError: String? = null
        private set

    /** Движок собран для ARMv8.2 (dotprod, fp16): на старых процессорах его нельзя запускать. */
    val cpuOk: Boolean by lazy {
        val abis = android.os.Build.SUPPORTED_ABIS.toList()
        when {
            "x86_64" in abis && "arm64-v8a" !in abis -> true
            "arm64-v8a" in abis -> try {
                val feats = java.io.File("/proc/cpuinfo").readLines().filter { it.startsWith("Features") }
                    .flatMap { it.substringAfter(':').trim().split(Regex("\\s+")) }.toSet()
                feats.isEmpty() || ("asimddp" in feats && "fphp" in feats)
            } catch (_: Throwable) { true }
            else -> false
        }
    }

    fun ensure(): Boolean {
        if (loaded) return true
        if (!cpuOk) { loadError = "процессор телефона слишком старый для встроенного ИИ"; return false }
        return try {
            System.loadLibrary("osllm"); init(); loaded = true; true
        } catch (t: Throwable) { loadError = t.message; false }
    }

    external fun init()
    external fun systemInfo(): String
    external fun load(path: String, offset: Long, mmap: Boolean, nctx: Int, nthreads: Int): Long
    external fun stop(h: Long)
    external fun generate(h: Long, prompt: String, maxTokens: Int, temp: Float, grammar: String?, sink: TokenSink?): String
    external fun free(h: Long)
}
