package ru.officestudio.app.ai

/** Поток токенов из модели; вернуть false — остановить. */
fun interface TokenSink { fun onToken(piece: String): Boolean }

/** Тонкая обёртка над llama.cpp (libosllm.so). */
object LlamaNative {
    @Volatile var loaded = false
        private set
    @Volatile var loadError: String? = null
        private set

    fun ensure(): Boolean {
        if (loaded) return true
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
