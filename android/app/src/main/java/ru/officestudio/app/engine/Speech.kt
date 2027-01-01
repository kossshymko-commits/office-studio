package ru.officestudio.app.engine

import android.Manifest
import android.annotation.SuppressLint
import android.content.Context
import android.content.pm.PackageManager
import android.media.AudioFormat
import android.media.AudioRecord
import android.media.MediaRecorder
import android.os.Bundle
import android.speech.tts.TextToSpeech
import android.speech.tts.UtteranceProgressListener
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.isActive
import kotlinx.coroutines.suspendCancellableCoroutine
import kotlinx.coroutines.withContext
import org.vosk.Model
import org.vosk.Recognizer
import ru.officestudio.app.Files
import ru.officestudio.core.Data
import ru.officestudio.core.Srt
import java.io.File
import java.util.Locale
import kotlin.coroutines.resume

/** Речь ↔ текст без интернета: Vosk (распознавание, русский) и голос телефона (озвучка). */
object Speech {
    @Volatile private var model: Model? = null

    fun model(c: Context): Model {
        model?.let { return it }
        synchronized(this) {
            model?.let { return it }
            val dir = Files.copyAssetDir(c, "vosk-ru", File(c.filesDir, "vosk-ru"))
            return Model(dir.path).also { model = it }
        }
    }

    class Word(val text: String, val startMs: Long, val endMs: Long)

    /** Расшифровка файла: слова с временем. */
    suspend fun transcribe(c: Context, f: File, progress: (Float) -> Unit): List<Word> = withContext(Dispatchers.Default) {
        val rec = Recognizer(model(c), 16000f)
        rec.setWords(true)
        val words = mutableListOf<Word>()
        fun take(json: String) {
            @Suppress("UNCHECKED_CAST")
            val m = Data.parseJson(json) as? Map<String, Any?> ?: return
            (m["result"] as? List<*>)?.forEach { w ->
                val x = w as? Map<*, *> ?: return@forEach
                words += Word(x["word"].toString(), ((x["start"] as? Number)?.toDouble() ?: 0.0).times(1000).toLong(), ((x["end"] as? Number)?.toDouble() ?: 0.0).times(1000).toLong())
            }
        }
        val dur = Media.durationMs(f).coerceAtLeast(1)
        try {
            Media.decodePcm(f, 16000, true) { s, n, pos ->
                if (rec.acceptWaveForm(s, n)) take(rec.result)
                progress(pos.toFloat() / dur)
            }
            take(rec.finalResult)
        } finally { rec.close() }
        words
    }

    /** Слова → абзацы с заглавными буквами и точками по паузам. */
    fun toText(words: List<Word>): String {
        val sb = StringBuilder()
        var sentenceStart = true
        var prevEnd = 0L
        for ((i, w) in words.withIndex()) {
            val gap = if (i == 0) 0 else w.startMs - prevEnd
            if (i > 0) {
                when {
                    gap > 1800 -> { sb.append(".\n\n"); sentenceStart = true }
                    gap > 700 -> { sb.append(". "); sentenceStart = true }
                    else -> sb.append(' ')
                }
            }
            sb.append(if (sentenceStart) w.text.replaceFirstChar { it.titlecase() } else w.text)
            sentenceStart = false
            prevEnd = w.endMs
        }
        if (sb.isNotEmpty()) sb.append('.')
        return sb.toString()
    }

    fun toSrt(words: List<Word>): String = Srt.write(Srt.fromWords(words.map { Triple(it.text, it.startMs, it.endMs) }))

    /** Голосовой ввод: слушает микрофон и отдаёт распознанный текст по кусочкам, пока scope активен. */
    @SuppressLint("MissingPermission")
    suspend fun listen(c: Context, onPartial: (String) -> Unit, onFinal: (String) -> Unit) = withContext(Dispatchers.Default) {
        if (c.checkSelfPermission(Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) return@withContext
        val rate = 16000
        val min = AudioRecord.getMinBufferSize(rate, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT)
        val ar = AudioRecord(MediaRecorder.AudioSource.VOICE_RECOGNITION, rate, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT, maxOf(min, 8192))
        val rec = Recognizer(model(c), rate.toFloat())
        val buf = ShortArray(4096)
        val done = StringBuilder()
        var silent = 0
        try {
            ar.startRecording()
            while (isActive) {
                val n = ar.read(buf, 0, buf.size)
                if (n <= 0) continue
                val loud = buf.take(n).maxOf { kotlin.math.abs(it.toInt()) } > 900
                silent = if (loud) 0 else silent + n
                if (rec.acceptWaveForm(buf, n)) {
                    val t = (Data.parseJson(rec.result) as? Map<*, *>)?.get("text")?.toString().orEmpty()
                    if (t.isNotBlank()) { if (done.isNotEmpty()) done.append(' '); done.append(t) }
                    onPartial(done.toString())
                } else {
                    val p = (Data.parseJson(rec.partialResult) as? Map<*, *>)?.get("partial")?.toString().orEmpty()
                    onPartial((done.toString() + " " + p).trim())
                }
                if (silent > rate * 3 && done.isNotEmpty()) break   // 3 секунды тишины — конец
                if (silent > rate * 8) break
            }
            val t = (Data.parseJson(rec.finalResult) as? Map<*, *>)?.get("text")?.toString().orEmpty()
            if (t.isNotBlank()) { if (done.isNotEmpty()) done.append(' '); done.append(t) }
        } finally {
            runCatching { ar.stop() }; ar.release(); rec.close()
        }
        val text = done.toString().trim().replaceFirstChar { it.titlecase() }
        withContext(Dispatchers.Main) { onFinal(text) }
    }

    // ───────── озвучка

    private suspend fun tts(c: Context): TextToSpeech = suspendCancellableCoroutine { cont ->
        var t: TextToSpeech? = null
        t = TextToSpeech(c.applicationContext) { st ->
            if (st == TextToSpeech.SUCCESS) cont.resume(t!!) else { t?.shutdown(); cont.resume(TextToSpeech(c.applicationContext) {}) }
        }
    }

    suspend fun synthesize(c: Context, text: String, out: File, lang: String, rate: Float, progress: (Float) -> Unit) {
        val t = tts(c)
        try {
            val loc = if (lang.startsWith("Англ")) Locale.US else Locale("ru", "RU")
            val r = t.setLanguage(loc)
            if (r == TextToSpeech.LANG_MISSING_DATA || r == TextToSpeech.LANG_NOT_SUPPORTED)
                throw ru.officestudio.app.ToolError("В телефоне нет голоса для этого языка. Установите его в настройках: Язык и ввод → Синтез речи.")
            t.setSpeechRate(rate)
            val max = (TextToSpeech.getMaxSpeechInputLength() - 100).coerceAtLeast(500)
            val parts = ru.officestudio.app.ai.Ai.chunks(text, minOf(max, 3000)).filter { it.isNotBlank() }
            val files = mutableListOf<File>()
            val tmp = File(c.cacheDir, "tts").apply { mkdirs() }
            parts.forEachIndexed { i, p ->
                progress(i.toFloat() / parts.size)
                val f = File(tmp, "part$i.wav"); f.delete()
                val ok = suspendCancellableCoroutine<Boolean> { cont ->
                    t.setOnUtteranceProgressListener(object : UtteranceProgressListener() {
                        override fun onStart(utteranceId: String?) {}
                        override fun onDone(utteranceId: String?) { if (cont.isActive) cont.resume(true) }
                        @Deprecated("old") override fun onError(utteranceId: String?) { if (cont.isActive) cont.resume(false) }
                        override fun onError(utteranceId: String?, errorCode: Int) { if (cont.isActive) cont.resume(false) }
                    })
                    if (t.synthesizeToFile(p, Bundle(), f, "u$i") != TextToSpeech.SUCCESS) cont.resume(false)
                }
                if (ok && f.length() > 44) files += f
            }
            if (files.isEmpty()) throw ru.officestudio.app.ToolError("Голос телефона не смог озвучить текст")
            Media.concatWav(files, out)
            files.forEach { it.delete() }
            progress(1f)
        } finally { t.shutdown() }
    }

    /** Прочитать вслух (читалка): возвращает TextToSpeech, чтобы остановить. */
    fun speaker(c: Context, onReady: (TextToSpeech) -> Unit): TextToSpeech {
        var t: TextToSpeech? = null
        t = TextToSpeech(c.applicationContext) { st -> if (st == TextToSpeech.SUCCESS) { t!!.language = Locale("ru", "RU"); onReady(t!!) } }
        return t
    }

}
