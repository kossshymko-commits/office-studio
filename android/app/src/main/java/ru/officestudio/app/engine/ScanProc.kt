package ru.officestudio.app.engine

import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.ColorMatrix
import android.graphics.ColorMatrixColorFilter
import android.graphics.Matrix
import android.graphics.Paint
import android.graphics.PointF
import kotlin.math.hypot
import kotlin.math.max
import kotlin.math.min

/** Сканер: поиск краёв листа, выравнивание перспективы, «бумажные» фильтры. */
object ScanProc {
    /** Углы листа: tl, tr, br, bl (в пикселях картинки). */
    fun detect(b: Bitmap): List<PointF> {
        val k = 256f / max(b.width, b.height)
        val w = max(8, (b.width * k).toInt()); val h = max(8, (b.height * k).toInt())
        val s = Bitmap.createScaledBitmap(b, w, h, true)
        val px = IntArray(w * h); s.getPixels(px, 0, w, 0, 0, w, h); if (s !== b) s.recycle()
        val g = IntArray(w * h) { val p = px[it]; (((p shr 16) and 255) * 30 + ((p shr 8) and 255) * 59 + (p and 255) * 11) / 100 }
        // порог Оцу
        val hist = IntArray(256); g.forEach { hist[it]++ }
        val total = g.size; var sum = 0.0; for (i in 0..255) sum += i * hist[i].toDouble()
        var sumB = 0.0; var wB = 0; var best = 0.0; var th = 128
        for (i in 0..255) { wB += hist[i]; if (wB == 0) continue; val wF = total - wB; if (wF == 0) break
            sumB += i * hist[i].toDouble(); val mB = sumB / wB; val mF = (sum - sumB) / wF; val v = wB.toDouble() * wF * (mB - mF) * (mB - mF); if (v > best) { best = v; th = i } }
        val fg = BooleanArray(w * h) { g[it] > th }
        // самая большая светлая область
        val lab = IntArray(w * h); var bestLab = 0; var bestSize = 0; var cur = 0
        val q = IntArray(w * h)
        for (i in 0 until w * h) {
            if (!fg[i] || lab[i] != 0) continue
            cur++; var head = 0; var tail = 0; q[tail++] = i; lab[i] = cur; var size = 0
            while (head < tail) { val p = q[head++]; size++; val x = p % w; val y = p / w
                fun push(n: Int) { if (fg[n] && lab[n] == 0) { lab[n] = cur; q[tail++] = n } }
                if (x > 0) push(p - 1); if (x < w - 1) push(p + 1); if (y > 0) push(p - w); if (y < h - 1) push(p + w) }
            if (size > bestSize) { bestSize = size; bestLab = cur }
        }
        if (bestSize < w * h / 10 || bestSize > w * h * 0.97) return inset(b)
        var tl = 0; var tr = 0; var br = 0; var bl = 0
        var mTl = Int.MAX_VALUE; var mTr = Int.MIN_VALUE; var mBr = Int.MIN_VALUE; var mBl = Int.MAX_VALUE
        for (i in 0 until w * h) if (lab[i] == bestLab) { val x = i % w; val y = i / w
            if (x + y < mTl) { mTl = x + y; tl = i }; if (x + y > mBr) { mBr = x + y; br = i }
            if (x - y > mTr) { mTr = x - y; tr = i }; if (x - y < mBl) { mBl = x - y; bl = i } }
        return listOf(tl, tr, br, bl).map { PointF((it % w) / k, (it / w) / k) }
    }

    fun inset(b: Bitmap): List<PointF> { val dx = b.width * 0.05f; val dy = b.height * 0.05f
        return listOf(PointF(dx, dy), PointF(b.width - dx, dy), PointF(b.width - dx, b.height - dy), PointF(dx, b.height - dy)) }

    fun warp(src: Bitmap, c: List<PointF>): Bitmap {
        val wTop = hypot(c[1].x - c[0].x, c[1].y - c[0].y); val wBot = hypot(c[2].x - c[3].x, c[2].y - c[3].y)
        val hL = hypot(c[3].x - c[0].x, c[3].y - c[0].y); val hR = hypot(c[2].x - c[1].x, c[2].y - c[1].y)
        var w = max(wTop, wBot); var h = max(hL, hR)
        val cap = 3000f / max(w, h); if (cap < 1) { w *= cap; h *= cap }
        val out = Bitmap.createBitmap(max(16, w.toInt()), max(16, h.toInt()), Bitmap.Config.ARGB_8888)
        val m = Matrix()
        m.setPolyToPoly(floatArrayOf(c[0].x, c[0].y, c[1].x, c[1].y, c[2].x, c[2].y, c[3].x, c[3].y), 0,
            floatArrayOf(0f, 0f, w, 0f, w, h, 0f, h), 0, 4)
        Canvas(out).drawBitmap(src, m, Paint(Paint.FILTER_BITMAP_FLAG or Paint.ANTI_ALIAS_FLAG))
        return out
    }

    /** mode: Оригинал / Документ / Ч/б / Цвет+ */
    fun filter(b: Bitmap, mode: String): Bitmap {
        if (mode == "Оригинал") return b.copy(Bitmap.Config.ARGB_8888, false)
        if (mode == "Цвет+") {
            val out = Bitmap.createBitmap(b.width, b.height, Bitmap.Config.ARGB_8888)
            val cm = ColorMatrix().apply { setSaturation(1.35f) }
            val ct = 1.2f; val t = (-0.5f * ct + 0.5f) * 255f + 12
            cm.postConcat(ColorMatrix(floatArrayOf(ct, 0f, 0f, 0f, t, 0f, ct, 0f, 0f, t, 0f, 0f, ct, 0f, t, 0f, 0f, 0f, 1f, 0f)))
            Canvas(out).drawBitmap(b, 0f, 0f, Paint().apply { colorFilter = ColorMatrixColorFilter(cm) }); return out
        }
        val w = b.width; val h = b.height
        val px = IntArray(w * h); b.getPixels(px, 0, w, 0, 0, w, h)
        val gray = IntArray(w * h) { val p = px[it]; (((p shr 16) and 255) * 30 + ((p shr 8) and 255) * 59 + (p and 255) * 11) / 100 }
        // фон бумаги: сильно уменьшенная и размытая копия
        val sw = max(4, w / 24); val sh = max(4, h / 24)
        val small = IntArray(sw * sh)
        for (y in 0 until sh) for (x in 0 until sw) {
            var mx = 0
            val x0 = x * w / sw; val x1 = min(w, (x + 1) * w / sw); val y0 = y * h / sh; val y1 = min(h, (y + 1) * h / sh)
            var yy = y0; while (yy < y1) { var xx = x0; while (xx < x1) { val v = gray[yy * w + xx]; if (v > mx) mx = v; xx += 2 }; yy += 2 }
            small[y * sw + x] = mx
        }
        val bw = mode == "Ч/б"
        for (y in 0 until h) for (x in 0 until w) {
            val fx = (x.toFloat() / w * sw - 0.5f).coerceIn(0f, sw - 1f); val fy = (y.toFloat() / h * sh - 0.5f).coerceIn(0f, sh - 1f)
            val ix = fx.toInt(); val iy = fy.toInt(); val ax = fx - ix; val ay = fy - iy
            val ix1 = min(ix + 1, sw - 1); val iy1 = min(iy + 1, sh - 1)
            val bg = (small[iy * sw + ix] * (1 - ax) * (1 - ay) + small[iy * sw + ix1] * ax * (1 - ay) + small[iy1 * sw + ix] * (1 - ax) * ay + small[iy1 * sw + ix1] * ax * ay).coerceAtLeast(40f)
            var v = (gray[y * w + x] * 255f / bg).coerceAtMost(255f)
            v = if (bw) (if (v > 185) 255f else if (v < 135) 0f else (v - 135) * 5.1f) else ((v - 30) * 1.15f).coerceIn(0f, 255f)
            val iv = v.toInt()
            px[y * w + x] = (0xFF shl 24) or (iv shl 16) or (iv shl 8) or iv
        }
        return Bitmap.createBitmap(px, w, h, Bitmap.Config.ARGB_8888)
    }
}
