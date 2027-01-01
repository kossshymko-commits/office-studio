package ru.officestudio.app.engine

import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.ImageDecoder
import android.graphics.Matrix
import android.graphics.Paint
import android.os.Build
import androidx.exifinterface.media.ExifInterface
import kotlinx.coroutines.suspendCancellableCoroutine
import java.io.File
import kotlin.coroutines.resume
import kotlin.coroutines.resumeWithException
import kotlin.math.max
import kotlin.math.min
import kotlin.math.roundToInt

object Images {
    /** Загрузить картинку (JPG, PNG, WEBP, HEIC…) с учётом поворота из EXIF и ограничением размера. */
    fun load(f: File, maxSide: Int = 4096): Bitmap? {
        val ext = f.extension.lowercase()
        if (Build.VERSION.SDK_INT >= 28 && ext in setOf("heic", "heif", "avif", "webp", "gif")) {
            return runCatching {
                ImageDecoder.decodeBitmap(ImageDecoder.createSource(f)) { d, info, _ ->
                    d.allocator = ImageDecoder.ALLOCATOR_SOFTWARE
                    val s = max(info.size.width, info.size.height)
                    if (s > maxSide) { val k = maxSide.toFloat() / s; d.setTargetSize((info.size.width * k).toInt().coerceAtLeast(1), (info.size.height * k).toInt().coerceAtLeast(1)) }
                }
            }.getOrNull()
        }
        val o = BitmapFactory.Options().apply { inJustDecodeBounds = true }
        BitmapFactory.decodeFile(f.path, o)
        if (o.outWidth <= 0) return null
        var s = 1
        while (max(o.outWidth, o.outHeight) / (s * 2) >= maxSide) s *= 2
        var b = BitmapFactory.decodeFile(f.path, BitmapFactory.Options().apply { inSampleSize = s; inPreferredConfig = Bitmap.Config.ARGB_8888 }) ?: return null
        if (max(b.width, b.height) > maxSide) { val k = maxSide.toFloat() / max(b.width, b.height); b = scale(b, k) }
        val rot = runCatching { ExifInterface(f.path).rotationDegrees }.getOrDefault(0)
        val flip = runCatching { ExifInterface(f.path).isFlipped }.getOrDefault(false)
        if (rot != 0 || flip) b = transform(b, rot, if (flip) 1 else 0)
        return b
    }

    fun size(f: File): Pair<Int, Int> {
        val o = BitmapFactory.Options().apply { inJustDecodeBounds = true }
        BitmapFactory.decodeFile(f.path, o)
        return o.outWidth to o.outHeight
    }

    fun scale(b: Bitmap, k: Float): Bitmap {
        if (k == 1f) return b
        val r = Bitmap.createScaledBitmap(b, (b.width * k).roundToInt().coerceAtLeast(1), (b.height * k).roundToInt().coerceAtLeast(1), true)
        if (r !== b) b.recycle()
        return r
    }

    /** mirror: 0 нет, 1 по горизонтали, 2 по вертикали */
    fun transform(b: Bitmap, angle: Int, mirror: Int): Bitmap {
        val m = Matrix()
        if (mirror == 1) m.postScale(-1f, 1f) else if (mirror == 2) m.postScale(1f, -1f)
        if (angle % 360 != 0) m.postRotate(angle.toFloat())
        if (m.isIdentity) return b
        val r = Bitmap.createBitmap(b, 0, 0, b.width, b.height, m, true)
        if (r !== b) b.recycle()
        return r
    }

    fun save(b: Bitmap, f: File, quality: Int = 90) {
        val fmt = when (f.extension.lowercase()) {
            "png" -> Bitmap.CompressFormat.PNG
            "webp" -> if (Build.VERSION.SDK_INT >= 30) (if (quality >= 100) Bitmap.CompressFormat.WEBP_LOSSLESS else Bitmap.CompressFormat.WEBP_LOSSY) else @Suppress("DEPRECATION") Bitmap.CompressFormat.WEBP
            else -> Bitmap.CompressFormat.JPEG
        }
        val src = if (fmt == Bitmap.CompressFormat.JPEG && b.hasAlpha()) flatten(b, Color.WHITE) else b
        f.outputStream().buffered().use { src.compress(fmt, quality, it) }
        if (src !== b) src.recycle()
    }

    fun flatten(b: Bitmap, bg: Int): Bitmap {
        val r = Bitmap.createBitmap(b.width, b.height, Bitmap.Config.ARGB_8888)
        Canvas(r).apply { drawColor(bg); drawBitmap(b, 0f, 0f, null) }
        return r
    }

    fun crop(b: Bitmap, ratio: String): Bitmap {
        if (ratio.startsWith("Убрать")) return trimBorders(b)
        val (a, c) = ratio.split(":").map { it.toFloat() }
        val want = a / c
        val cur = b.width.toFloat() / b.height
        val (w, h) = if (cur > want) (b.height * want).toInt() to b.height else b.width to (b.width / want).toInt()
        val r = Bitmap.createBitmap(b, (b.width - w) / 2, (b.height - h) / 2, w.coerceAtLeast(1), h.coerceAtLeast(1))
        return r
    }

    /** Убрать однотонные поля по краям. */
    fun trimBorders(b: Bitmap, tol: Int = 24): Bitmap {
        val w = b.width; val h = b.height
        val ref = b.getPixel(0, 0)
        fun same(p: Int) = kotlin.math.abs(Color.red(p) - Color.red(ref)) < tol && kotlin.math.abs(Color.green(p) - Color.green(ref)) < tol && kotlin.math.abs(Color.blue(p) - Color.blue(ref)) < tol
        val row = IntArray(w); val col = IntArray(h)
        fun rowSame(y: Int): Boolean { b.getPixels(row, 0, w, 0, y, w, 1); return row.all { same(it) } }
        fun colSame(x: Int): Boolean { b.getPixels(col, 0, 1, x, 0, 1, h); return col.all { same(it) } }
        var top = 0; while (top < h - 1 && rowSame(top)) top++
        var bot = h - 1; while (bot > top && rowSame(bot)) bot--
        var l = 0; while (l < w - 1 && colSame(l)) l++
        var r = w - 1; while (r > l && colSame(r)) r--
        if (r - l < 4 || bot - top < 4) return b
        return Bitmap.createBitmap(b, l, top, r - l + 1, bot - top + 1)
    }

    /** Удаление фона: нейросеть ML Kit (люди), для предметов на однотонном фоне — по цвету фона. */
    suspend fun removeBackground(src: Bitmap, bg: String): Bitmap {
        val mask = personMask(src)
        val w = src.width; val h = src.height
        val px = IntArray(w * h); src.getPixels(px, 0, w, 0, 0, w, h)
        val alpha = mask ?: colorMask(src)
        for (i in px.indices) {
            val a = (alpha[i] * 255).toInt().coerceIn(0, 255)
            px[i] = (px[i] and 0x00FFFFFF) or (a shl 24)
        }
        val cut = Bitmap.createBitmap(px, w, h, Bitmap.Config.ARGB_8888)
        if (bg.startsWith("Прозр")) return cut
        val out = Bitmap.createBitmap(w, h, Bitmap.Config.ARGB_8888)
        val c = Canvas(out)
        when {
            bg.startsWith("Бел") -> c.drawColor(Color.WHITE)
            bg.startsWith("Чёр") -> c.drawColor(Color.BLACK)
            else -> { val small = Bitmap.createScaledBitmap(src, max(1, w / 24), max(1, h / 24), true); c.drawBitmap(small, null, android.graphics.Rect(0, 0, w, h), Paint(Paint.FILTER_BITMAP_FLAG)) }
        }
        c.drawBitmap(cut, 0f, 0f, null)
        return out
    }

    private suspend fun personMask(b: Bitmap): FloatArray? = runCatching {
        val opts = com.google.mlkit.vision.segmentation.selfie.SelfieSegmenterOptions.Builder()
            .setDetectorMode(com.google.mlkit.vision.segmentation.selfie.SelfieSegmenterOptions.SINGLE_IMAGE_MODE)
            .enableRawSizeMask().build()
        val seg = com.google.mlkit.vision.segmentation.Segmentation.getClient(opts)
        val img = com.google.mlkit.vision.common.InputImage.fromBitmap(b, 0)
        val m = suspendCancellableCoroutine<com.google.mlkit.vision.segmentation.SegmentationMask> { cont ->
            seg.process(img).addOnSuccessListener { cont.resume(it) }.addOnFailureListener { cont.resumeWithException(it) }
        }
        seg.close()
        val buf = m.buffer; buf.rewind()
        val mw = m.width; val mh = m.height
        val raw = FloatArray(mw * mh); buf.asFloatBuffer().get(raw)
        // нашёл ли человека
        if (raw.count { it > 0.5f } < raw.size / 50) return@runCatching null
        if (mw == b.width && mh == b.height) raw else {
            val out = FloatArray(b.width * b.height)
            for (y in 0 until b.height) for (x in 0 until b.width) out[y * b.width + x] = raw[(y * mh / b.height) * mw + (x * mw / b.width)]
            out
        }
    }.getOrNull()

    /** Фон — цвет углов; всё похожее на него и связанное с краем становится прозрачным. */
    private fun colorMask(b: Bitmap): FloatArray {
        val w = b.width; val h = b.height
        val px = IntArray(w * h); b.getPixels(px, 0, w, 0, 0, w, h)
        val corners = listOf(px[0], px[w - 1], px[(h - 1) * w], px[h * w - 1])
        val r0 = corners.map { Color.red(it) }.average(); val g0 = corners.map { Color.green(it) }.average(); val b0 = corners.map { Color.blue(it) }.average()
        fun dist(p: Int) = kotlin.math.sqrt((Color.red(p) - r0).let { it * it } + (Color.green(p) - g0).let { it * it } + (Color.blue(p) - b0).let { it * it })
        val alpha = FloatArray(w * h) { 1f }
        val seen = BooleanArray(w * h)
        val q = ArrayDeque<Int>()
        for (x in 0 until w) { q += x; q += (h - 1) * w + x }
        for (y in 0 until h) { q += y * w; q += y * w + w - 1 }
        while (q.isNotEmpty()) {
            val i = q.removeFirst()
            if (seen[i]) continue
            seen[i] = true
            val d = dist(px[i])
            if (d > 60) continue
            alpha[i] = if (d < 35) 0f else ((d - 35) / 25).toFloat()
            val x = i % w; val y = i / w
            if (x > 0) q += i - 1; if (x < w - 1) q += i + 1; if (y > 0) q += i - w; if (y < h - 1) q += i + w
        }
        return alpha
    }

    /** Коллаж: картинки сеткой на листе A4 (в пикселях 2480×3508 при 300 dpi, здесь 1240×1754). */
    fun collage(files: List<File>, cols: Int): List<Bitmap> {
        val pw = 1240; val ph = 1754; val m = 40; val gap = 20
        val rowsPerPage = when (cols) { 1 -> 2; 2 -> 3; 3 -> 4; else -> 5 }
        val cw = (pw - 2 * m - (cols - 1) * gap) / cols
        val ch = (ph - 2 * m - (rowsPerPage - 1) * gap) / rowsPerPage
        val pages = mutableListOf<Bitmap>()
        files.chunked(cols * rowsPerPage).forEach { chunk ->
            val page = Bitmap.createBitmap(pw, ph, Bitmap.Config.ARGB_8888)
            val c = Canvas(page); c.drawColor(Color.WHITE)
            chunk.forEachIndexed { i, f ->
                val b = load(f, 1600) ?: return@forEachIndexed
                val x = m + (i % cols) * (cw + gap); val y = m + (i / cols) * (ch + gap)
                val k = min(cw.toFloat() / b.width, ch.toFloat() / b.height)
                val w = b.width * k; val h = b.height * k
                c.drawBitmap(b, null, android.graphics.RectF(x + (cw - w) / 2, y + (ch - h) / 2, x + (cw + w) / 2, y + (ch + h) / 2), Paint(Paint.FILTER_BITMAP_FLAG))
                b.recycle()
            }
            pages += page
        }
        return pages
    }

}
