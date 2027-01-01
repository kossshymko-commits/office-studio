package ru.officestudio.app.tools

import android.content.Context
import android.net.Uri
import android.os.Handler
import android.os.Looper
import androidx.media3.common.MediaItem
import androidx.media3.common.MimeTypes
import androidx.media3.transformer.Composition
import androidx.media3.transformer.EditedMediaItem
import androidx.media3.transformer.EditedMediaItemSequence
import androidx.media3.transformer.ExportException
import androidx.media3.transformer.ExportResult
import androidx.media3.transformer.ProgressHolder
import androidx.media3.transformer.Transformer
import com.google.zxing.BarcodeFormat
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.suspendCancellableCoroutine
import kotlinx.coroutines.withContext
import ru.officestudio.app.Prefs
import ru.officestudio.app.ToolError
import ru.officestudio.app.ai.Ai
import ru.officestudio.app.engine.Images
import ru.officestudio.app.engine.Media
import ru.officestudio.app.engine.PdfTools
import ru.officestudio.app.engine.Qr
import ru.officestudio.app.engine.Render
import ru.officestudio.app.engine.Speech
import ru.officestudio.app.fail
import ru.officestudio.core.Deck
import ru.officestudio.core.Doc
import ru.officestudio.core.Docx
import java.io.File
import kotlin.coroutines.resume
import kotlin.coroutines.resumeWithException
import kotlin.math.max

object MediaTools {
    fun register() {
        // ── картинки
        Tools.reg("img_convert") {
            val to = s("format").lowercase()
            each { f, _ ->
                val b = Images.load(f, 8000) ?: fail("Не удалось открыть картинку")
                Images.save(b, add(outFile(f.nameWithoutExtension, to)), if (to == "png") 100 else 92); b.recycle()
            }
        }
        Tools.reg("img_compress") {
            val lv = s("level"); val q = when { lv.startsWith("Слаб") -> 88; lv.startsWith("Сил") -> 60; else -> 75 }
            val maxSide = s("maxside").toIntOrNull() ?: 100000
            var before = 0L; var after = 0L
            each { f, _ ->
                var b = Images.load(f, 8000) ?: fail("Не удалось открыть картинку")
                if (max(b.width, b.height) > maxSide) b = Images.scale(b, maxSide.toFloat() / max(b.width, b.height))
                val ext = if (Conv.ext(f) == "png" && b.hasAlpha()) "webp" else "jpg"
                val o = add(outFile(f.nameWithoutExtension, ext)); Images.save(b, o, q); b.recycle()
                before += f.length(); after += o.length()
            }
            note("Было ${ru.officestudio.app.Files.size(before)}, стало ${ru.officestudio.app.Files.size(after)}")
        }
        Tools.reg("img_resize") {
            each { f, _ ->
                val b = Images.load(f, 10000) ?: fail("Не удалось открыть картинку")
                val pct = i("percent", 0); val w = i("width", 0); val h = i("height", 0)
                val k = when { pct > 0 -> pct / 100f; w > 0 -> w.toFloat() / b.width; h > 0 -> h.toFloat() / b.height; else -> 1f }
                val r = if (w > 0 && h > 0 && pct == 0) android.graphics.Bitmap.createScaledBitmap(b, w, h, true) else Images.scale(b, k)
                Images.save(r, add(outFile("${f.nameWithoutExtension} ${r.width}×${r.height}", outExt(f))), 92); r.recycle()
            }
        }
        Tools.reg("img_crop") {
            each { f, _ -> val b = Images.load(f, 8000) ?: fail("Не удалось открыть картинку"); val r = Images.crop(b, s("ratio")); Images.save(r, add(outFile(f.nameWithoutExtension + " (обрезано)", outExt(f))), 92) }
        }
        Tools.reg("img_rotate") {
            val m = when (s("mirror")) { "По горизонтали" -> 1; "По вертикали" -> 2; else -> 0 }
            each { f, _ -> val b = Images.load(f, 8000) ?: fail("Не удалось открыть картинку"); val r = Images.transform(b, s("angle").toIntOrNull() ?: 0, m); Images.save(r, add(outFile(f.nameWithoutExtension, outExt(f))), 95) }
        }
        Tools.reg("img_bg_remove") {
            each { f, _ ->
                progress(0.1f, "Ищу объект")
                val b = Images.load(f, 2400) ?: fail("Не удалось открыть картинку")
                val r = Images.removeBackground(b, s("bg"))
                Images.save(r, add(outFile(f.nameWithoutExtension + " (без фона)", if (s("bg").startsWith("Прозр")) "png" else "jpg")), 95)
            }
        }
        Tools.reg("img_collage") {
            val pages = Images.collage(need(2).filter { Conv.isImage(it) }, s("cols").toIntOrNull() ?: 2)
            if (s("format") == "PDF") {
                val tmp = pages.mapIndexed { i, b -> File(out, ".c$i.jpg").also { Images.save(b, it, 92); b.recycle() } }
                Render.imagesToPdf(tmp, add(outFile("Коллаж", "pdf")), byImage = false, margin = 0)
                tmp.forEach { it.delete() }
            } else pages.forEachIndexed { i, b -> Images.save(b, add(outFile(if (pages.size > 1) "Коллаж ${i + 1}" else "Коллаж", "jpg")), 92); b.recycle() }
        }

        // ── QR
        Tools.reg("qr_make") {
            val kind = s("kind"); val size = i("size", 1024).coerceIn(200, 4000)
            val (text, fmt, name) = when {
                kind.contains("Wi-Fi") -> Triple(Qr.wifi(s("ssid").ifBlank { fail("Впишите имя сети Wi-Fi") }, s("wifipass")), BarcodeFormat.QR_CODE, "QR Wi-Fi ${s("ssid")}")
                kind.contains("контакт") -> Triple(Qr.vcard(Prefs.profile.filterValues { it.isNotBlank() }.ifEmpty { fail("Заполните «Мои данные» — из них сделаю визитку") }), BarcodeFormat.QR_CODE, "QR визитка")
                kind.contains("128") -> Triple(s("text").trim().ifBlank { fail("Впишите текст или цифры") }, BarcodeFormat.CODE_128, "Штрихкод")
                kind.contains("EAN") -> {
                    val d = s("text").filter { it.isDigit() }
                    val code = when (d.length) {
                        12 -> d + Qr.ean13Check(d)
                        13 -> { val ok = d.take(12) + Qr.ean13Check(d.take(12)); if (ok != d) fail("Последняя цифра EAN-13 неверная. Правильный код: $ok (или впишите первые 12 цифр)"); d }
                        else -> fail("Для EAN-13 нужно 12 или 13 цифр")
                    }
                    Triple(code, BarcodeFormat.EAN_13, "EAN-13 $code")
                }
                else -> Triple(s("text").trim().ifBlank { fail("Впишите ссылку или текст") }, BarcodeFormat.QR_CODE, "QR-код")
            }
            val bmp = if (fmt == BarcodeFormat.QR_CODE) Qr.encode(text, fmt, size) else Qr.encode(text, fmt, size, size / 3)
            Images.save(bmp, add(outFile(name.take(60), "png")), 100)
            note("Закодировано: ${text.take(200)}")
        }
        Tools.reg("qr_read") {
            var total = 0
            each { f, _ ->
                val bitmaps = mutableListOf<android.graphics.Bitmap>()
                if (Conv.isPdf(f)) PdfTools.render(f, 200) { _, _, b -> bitmaps += b } else Images.load(f, 3000)?.let { bitmaps += it }
                bitmaps.forEachIndexed { pi, b ->
                    val rs = Qr.decode(b)
                    rs.forEach { r -> total++; note((if (bitmaps.size > 1) "Стр. ${pi + 1}: " else "") + Qr.describe(r)) }
                    b.recycle()
                }
            }
            if (total == 0) note("Кодов не найдено. Снимите ближе и ровнее.")
        }

        // ── видео и звук
        Tools.reg("media_convert") {
            val to = s("format").lowercase()
            each { f, _ ->
                when (to) {
                    "wav" -> Media.toWav(f, add(outFile(f.nameWithoutExtension, "wav"))) { progress(it) }
                    "m4a" -> { if (!Media.hasAudio(f)) fail("В файле нет звука"); Media.transform(app, f, add(outFile(f.nameWithoutExtension, "m4a")), audioOnly = true) { progress(it) } }
                    else -> { if (!Media.hasVideo(f)) fail("В файле нет видео — выберите M4A или WAV"); Media.transform(app, f, add(outFile(f.nameWithoutExtension, "mp4"))) { progress(it) } }
                }
            }
        }
        Tools.reg("media_audio") {
            each { f, _ ->
                if (!Media.hasAudio(f)) fail("В видео нет звука")
                if (s("format") == "WAV") Media.toWav(f, add(outFile(f.nameWithoutExtension, "wav"))) { progress(it) }
                else Media.transform(app, f, add(outFile(f.nameWithoutExtension, "m4a")), audioOnly = true) { progress(it) }
            }
        }
        Tools.reg("media_compress") {
            val h = s("res").filter { it.isDigit() }.toIntOrNull() ?: 720
            val lv = s("level")
            val br = (when (h) { 480 -> 1_200_000; 1080 -> 5_000_000; else -> 2_500_000 } * when { lv.startsWith("Слаб") -> 1.4; lv.startsWith("Сил") -> 0.55; else -> 0.85 }).toInt()
            each { f, _ ->
                val o = add(outFile(f.nameWithoutExtension + " (сжатое)", "mp4"))
                Media.transform(app, f, o, height = h, bitrate = br) { progress(it) }
                note("${f.name}: ${ru.officestudio.app.Files.size(f.length())} → ${ru.officestudio.app.Files.size(o.length())}")
            }
        }
        Tools.reg("media_trim") {
            val a = Media.parseTime(s("from")) ?: fail("Начало — в виде мм:сс")
            val bTo = Media.parseTime(s("to")) ?: fail("Конец — в виде мм:сс")
            if (bTo <= a) fail("Конец должен быть позже начала")
            each { f, _ ->
                val video = Media.hasVideo(f)
                Media.transform(app, f, add(outFile(f.nameWithoutExtension + " (${s("from")}–${s("to")})".replace(':', '.'), if (video) "mp4" else "m4a")), a, bTo, audioOnly = !video) { progress(it) }
            }
        }
        Tools.reg("media_gif") {
            val from = Media.parseTime(s("from")) ?: 0L
            each { f, _ -> Media.gif(f, add(outFile(f.nameWithoutExtension, "gif")), from, i("sec", 5).coerceIn(1, 20), s("width").toIntOrNull() ?: 480) { progress(it) } }
        }
        Tools.reg("media_subtitles") {
            each { f, _ ->
                progress(0.02f, "Распознаю речь")
                val w = Speech.transcribe(app, f) { progress(it) }
                if (w.isEmpty()) fail("Речь не найдена")
                add(outFile(f.nameWithoutExtension, "srt").apply { writeText(Speech.toSrt(w)) })
            }
        }

        // ── ИИ и речь
        Tools.reg("audio_transcribe") {
            each { f, _ ->
                progress(0.02f, "Распознаю речь")
                val w = Speech.transcribe(app, f) { progress(it, "Распознаю речь") }
                if (w.isEmpty()) fail("Речь не найдена — проверьте, есть ли в файле голос")
                val text = Speech.toText(w)
                when (s("format")) {
                    "TXT" -> add(outFile(f.nameWithoutExtension, "txt").apply { writeText(text) })
                    "SRT" -> add(outFile(f.nameWithoutExtension, "srt").apply { writeText(Speech.toSrt(w)) })
                    else -> Docx.write(Doc.fromText("# ${f.nameWithoutExtension}\n\n$text", markdown = true), add(outFile(f.nameWithoutExtension, "docx")))
                }
                note("Слов: ${w.size}. Знаки препинания расставлены по паузам — проверьте текст.")
            }
        }

        Tools.reg("tts") {
            val rate = when (s("rate")) { "Медленная" -> 0.8f; "Быстрая" -> 1.3f; else -> 1f }
            if (files.isEmpty()) fail("Добавьте документ для озвучки")
            each { f, _ ->
                val t = Conv.text(app, f)
                if (t.isBlank()) fail("В файле нет текста")
                Speech.synthesize(app, t, add(outFile(f.nameWithoutExtension, "wav")), s("lang"), rate) { progress(it, "Озвучиваю") }
            }
        }

        Tools.reg("ai_text") {
            val task = s("task")
            val prompt = when (task) {
                "Кратко пересказать" -> "Кратко перескажи текст: 5–10 предложений, главное в начале."
                "Исправить ошибки" -> "Исправь орфографию, пунктуацию и опечатки. Смысл и стиль не меняй. Верни только исправленный текст."
                "Переписать проще" -> "Перепиши текст простым понятным языком, короткими предложениями. Верни только текст."
                "Сделать официальнее" -> "Перепиши текст в официально-деловом стиле. Верни только текст."
                "Ответить на письмо" -> "Составь вежливый ответ на это письмо от первого лица. Только текст ответа."
                "Составить план" -> "Составь структурированный план по этому тексту: пункты и подпункты."
                "Главные мысли списком" -> "Выпиши главные мысли текста списком, каждая с новой строки, начиная с «- »."
                else -> s("prompt").ifBlank { fail("Впишите свою просьбу") }
            }
            val sys = "Ты помощник в офисной программе Office Studio. Отвечай по-русски (если не попросили другой язык), по делу, без вступлений."
            val whole = task in setOf("Исправить ошибки", "Переписать проще", "Сделать официальнее")
            if (files.isEmpty()) {
                val t = s("prompt").ifBlank { fail("Добавьте файл или впишите просьбу") }
                val r = Ai.ask(app, sys, t, maxTokens = 1500)
                note(r); Docx.write(Doc.fromText(r), add(outFile("Ответ ИИ", "docx"))); return@reg
            }
            each { f, _ ->
                progress(0.05f, "Читаю файл")
                val text = Conv.text(app, f)
                if (text.isBlank()) fail("В файле нет текста")
                val result = if (whole) Ai.mapChunks(app, sys + " " + prompt, text, 2500) { progress(it, "ИИ работает") }
                else {
                    val src = if (text.length > 14000) text.take(7000) + "\n…\n" + text.takeLast(7000) else text
                    progress(0.2f, "ИИ думает")
                    Ai.ask(app, sys, "$prompt\n\nТекст (${f.name}):\n$src", maxTokens = 1500, temp = 0.4f)
                }
                if (result.isBlank()) fail("ИИ вернул пустой ответ — попробуйте ещё раз")
                if (!whole) note(result)
                Docx.write(Doc.fromText(result, markdown = true).apply { title = "${task}: ${f.nameWithoutExtension}" },
                    add(outFile("${f.nameWithoutExtension} — ${task.lowercase().take(30)}", "docx")))
            }
        }

        Tools.reg("ai_write") {
            val p = s("prompt").ifBlank { fail("Опишите, что написать") }
            val prof = Prefs.profile.filterValues { it.isNotBlank() }
            val sys = "Ты составляешь документы на русском языке. Пиши готовый текст документа в формате Markdown (# заголовок, абзацы, списки), без пояснений." +
                if (prof.isNotEmpty()) " Данные автора: " + prof.entries.joinToString("; ") { "${it.key}: ${it.value}" } else ""
            progress(0.1f, "ИИ пишет")
            val r = Ai.ask(app, sys, p, maxTokens = 2000, temp = 0.6f) { }
            val d = Doc.fromText(r, markdown = true)
            val title = d.paragraphs.firstOrNull { !it.isEmpty() }?.text?.take(50)?.ifBlank { null } ?: "Документ"
            val fmt = s("format").lowercase()
            val o = outFile(title, fmt)
            Conv.writeDoc(d, o); add(o)
        }
    }

    private fun outExt(f: File) = when (Conv.ext(f)) { "png" -> "png"; "webp" -> "webp"; else -> "jpg" }
}

/** Слайды → видео MP4 (каждый слайд N секунд). */
object SlideVideo {
    suspend fun make(c: Context, deck: Deck, out: File, sec: Int, progress: (Float) -> Unit) {
        val dir = File(out.parentFile, ".slides_${System.nanoTime()}").apply { mkdirs() }
        val pngs = deck.slides.mapIndexed { i, s -> File(dir, "s$i.png").also { f -> val b = Render.slideBitmap(s, deck, i, 1280); Images.save(b, f, 100); b.recycle() } }
        try {
            withContext(Dispatchers.Main) {
                val items = pngs.map { f ->
                    EditedMediaItem.Builder(MediaItem.Builder().setUri(Uri.fromFile(f)).setImageDurationMs(sec.coerceIn(1, 60) * 1000L).build()).setFrameRate(30).build()
                }
                val comp = Composition.Builder(EditedMediaItemSequence.Builder(items).build()).build()
                suspendCancellableCoroutine<Unit> { cont ->
                    val h = Handler(Looper.getMainLooper())
                    val t = Transformer.Builder(c).setVideoMimeType(MimeTypes.VIDEO_H264).addListener(object : Transformer.Listener {
                        override fun onCompleted(composition: Composition, exportResult: ExportResult) { if (cont.isActive) cont.resume(Unit) }
                        override fun onError(composition: Composition, exportResult: ExportResult, exportException: ExportException) { if (cont.isActive) cont.resumeWithException(ToolError("Видео не собралось: ${exportException.errorCodeName}")) }
                    }).build()
                    t.start(comp, out.path)
                    val ph = ProgressHolder()
                    val poll = object : Runnable { override fun run() { if (!cont.isActive) return; if (t.getProgress(ph) == Transformer.PROGRESS_STATE_AVAILABLE) progress(ph.progress / 100f); h.postDelayed(this, 400) } }
                    h.post(poll)
                    cont.invokeOnCancellation { h.post { t.cancel() } }
                }
            }
        } finally { dir.deleteRecursively() }
    }
}
