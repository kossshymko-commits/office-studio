package ru.officestudio.app.engine

import android.content.Context
import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.ColorMatrix
import android.graphics.ColorMatrixColorFilter
import android.graphics.Paint
import com.googlecode.leptonica.android.ReadFile
import com.googlecode.tesseract.android.TessBaseAPI
import com.googlecode.tesseract.android.TessPdfRenderer
import ru.officestudio.app.Files
import java.io.File
import kotlin.math.max

/** Распознавание текста без интернета (Tesseract, русский и английский). */
object Ocr {
    private fun dataDir(c: Context): File {
        val base = File(c.filesDir, "tess")
        for (l in listOf("rus", "eng")) Files.copyAsset(c, "tessdata/$l.traineddata", File(base, "tessdata/$l.traineddata"))
        return base
    }

    fun langCode(s: String) = when { s.startsWith("Русский +") -> "rus+eng"; s.startsWith("Русск") -> "rus"; s.startsWith("Англ") -> "eng"; else -> "rus+eng" }

    fun prepare(src: Bitmap): Bitmap {
        val w = src.width
        val k = when { w < 1200 -> 2f; w > 3600 -> 3000f / w; else -> 1f }
        val scaled = if (k != 1f) Bitmap.createScaledBitmap(src, (src.width * k).toInt(), (src.height * k).toInt(), true) else src
        val out = Bitmap.createBitmap(scaled.width, scaled.height, Bitmap.Config.ARGB_8888)
        val cm = ColorMatrix().apply { setSaturation(0f) }
        // немного контраста
        val contrast = 1.25f; val t = (-0.5f * contrast + 0.5f) * 255f
        cm.postConcat(ColorMatrix(floatArrayOf(contrast, 0f, 0f, 0f, t, 0f, contrast, 0f, 0f, t, 0f, 0f, contrast, 0f, t, 0f, 0f, 0f, 1f, 0f)))
        Canvas(out).drawBitmap(scaled, 0f, 0f, Paint().apply { colorFilter = ColorMatrixColorFilter(cm) })
        if (scaled !== src) scaled.recycle()
        return out
    }

    private fun api(c: Context, lang: String): TessBaseAPI {
        val t = TessBaseAPI()
        if (!t.init(dataDir(c).path, lang, TessBaseAPI.OEM_LSTM_ONLY)) { t.recycle(); throw ru.officestudio.app.ToolError("Не удалось запустить распознавание") }
        t.setPageSegMode(TessBaseAPI.PageSegMode.PSM_AUTO)
        return t
    }

    /** Текст с картинки. */
    fun text(c: Context, bmp: Bitmap, lang: String = "rus+eng"): String {
        val t = api(c, lang)
        try {
            val p = prepare(bmp)
            t.setImage(p)
            val s = t.getUTF8Text() ?: ""
            p.recycle()
            return tidy(s)
        } finally { t.recycle() }
    }

    /** Склеить строки внутри абзацев, убрать переносы слов. */
    fun tidy(s: String): String {
        val paras = s.replace("\r", "").split(Regex("\\n\\s*\\n"))
        return paras.joinToString("\n\n") { p ->
            p.trim().replace(Regex("(\\p{L})-\\n(\\p{Ll})"), "$1$2").replace(Regex("\\n(?=\\p{Ll})"), " ").replace(Regex("[ \\t]+"), " ")
        }.trim()
    }

    /** PDF с поиском: картинка страницы + невидимый слой текста. */
    fun searchablePdf(c: Context, pages: List<Bitmap>, out: File, lang: String, progress: (Float) -> Unit) {
        val t = api(c, lang)
        val base = File(out.parentFile, out.nameWithoutExtension)
        val r = TessPdfRenderer(t, base.path)
        try {
            t.beginDocument(r, out.nameWithoutExtension)
            pages.forEachIndexed { i, b ->
                progress(i.toFloat() / pages.size)
                val img = File(c.cacheDir, "ocr_page_$i.jpg")
                val small = if (max(b.width, b.height) > 2600) Images.scale(b.copy(Bitmap.Config.ARGB_8888, false), 2600f / max(b.width, b.height)) else b
                Images.save(small, img, 85)
                val pix = ReadFile.readBitmap(prepare(small))
                t.addPageToDocument(pix, img.path, r)
                pix.recycle(); img.delete()
                if (small !== b) small.recycle()
            }
            t.endDocument(r)
        } finally { r.recycle(); t.recycle() }
        val made = File(base.path + ".pdf")
        if (made.exists() && made != out) made.renameTo(out)
    }
}
