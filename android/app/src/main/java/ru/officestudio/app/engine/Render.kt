package ru.officestudio.app.engine

import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import android.graphics.RectF
import android.graphics.Typeface
import android.graphics.pdf.PdfDocument
import android.text.Layout
import android.text.SpannableStringBuilder
import android.text.Spanned
import android.text.StaticLayout
import android.text.TextPaint
import android.text.style.AbsoluteSizeSpan
import android.text.style.BackgroundColorSpan
import android.text.style.ForegroundColorSpan
import android.text.style.LeadingMarginSpan
import android.text.style.StrikethroughSpan
import android.text.style.StyleSpan
import android.text.style.TypefaceSpan
import android.text.style.UnderlineSpan
import ru.officestudio.core.Align
import ru.officestudio.core.Deck
import ru.officestudio.core.Doc
import ru.officestudio.core.Image
import ru.officestudio.core.PStyle
import ru.officestudio.core.PageBreak
import ru.officestudio.core.Para
import ru.officestudio.core.Slide
import ru.officestudio.core.Table
import ru.officestudio.core.Workbook
import java.io.File
import kotlin.math.max
import kotlin.math.min

/** Документы, таблицы и слайды → PDF (встроенными средствами Android, с кириллицей и переносами). */
object Render {
    const val A4W = 595f
    const val A4H = 842f
    private fun mm(v: Float) = v * 72f / 25.4f

    fun family(font: String?): String {
        val f = (font ?: "").lowercase()
        return when {
            f.contains("courier") || f.contains("mono") || f.contains("consol") -> "monospace"
            f.contains("times") || f.contains("georgia") || f.contains("serif") && !f.contains("sans") || f.contains("cambria") || f.contains("garamond") || f.contains("book") -> "serif"
            else -> "sans-serif"
        }
    }

    fun typeface(font: String?, bold: Boolean = false, italic: Boolean = false): Typeface =
        Typeface.create(family(font), (if (bold) Typeface.BOLD else 0) or (if (italic) Typeface.ITALIC else 0))

    private class Pager(val doc: PdfDocument, val w: Float, val h: Float, val ml: Float, val mr: Float, val mt: Float, val mb: Float, val numbers: Boolean, val numFont: Typeface) {
        var page: PdfDocument.Page? = null
        var canvas: Canvas? = null
        var y = 0f
        var n = 0
        val cw get() = w - ml - mr
        fun newPage() {
            finish()
            n++
            page = doc.startPage(PdfDocument.PageInfo.Builder(w.toInt(), h.toInt(), n).create())
            canvas = page!!.canvas
            y = mt
        }
        fun left() = h - mb - y
        fun finish() {
            val p = page ?: return
            if (numbers) {
                val tp = TextPaint(Paint.ANTI_ALIAS_FLAG).apply { textSize = 10f; color = Color.DKGRAY; typeface = numFont; textAlign = Paint.Align.CENTER }
                p.canvas.drawText(n.toString(), w / 2, h - mb / 2 + 4, tp)
            }
            doc.finishPage(p); page = null
        }
        fun ensure(need: Float) { if (page == null || left() < need) newPage() }
    }

    fun paraText(p: Para, num: Int, baseSize: Float, baseFont: String): Pair<CharSequence, TextPaint> {
        val sb = SpannableStringBuilder()
        val prefix = when (p.style) { PStyle.BULLET -> "•  "; PStyle.NUMBERED -> "$num.  "; else -> "" }
        sb.append(prefix)
        for (r in p.runs) {
            val st = sb.length
            sb.append(r.text)
            val en = sb.length
            if (en == st) continue
            val fl = Spanned.SPAN_EXCLUSIVE_EXCLUSIVE
            if (r.bold && r.italic) sb.setSpan(StyleSpan(Typeface.BOLD_ITALIC), st, en, fl)
            else if (r.bold) sb.setSpan(StyleSpan(Typeface.BOLD), st, en, fl)
            else if (r.italic) sb.setSpan(StyleSpan(Typeface.ITALIC), st, en, fl)
            if (r.underline) sb.setSpan(UnderlineSpan(), st, en, fl)
            if (r.strike) sb.setSpan(StrikethroughSpan(), st, en, fl)
            r.sizePt?.let { if (p.style == PStyle.NORMAL || p.style == PStyle.BULLET || p.style == PStyle.NUMBERED) sb.setSpan(AbsoluteSizeSpan(it.toInt()), st, en, fl) }
            r.color?.let { sb.setSpan(ForegroundColorSpan(0xFF000000.toInt() or it), st, en, fl) }
            r.highlight?.let { sb.setSpan(BackgroundColorSpan(0xFF000000.toInt() or it), st, en, fl) }
            r.font?.let { if (family(it) != family(baseFont)) sb.setSpan(TypefaceSpan(family(it)), st, en, fl) }
        }
        val tp = TextPaint(Paint.ANTI_ALIAS_FLAG).apply { color = Color.BLACK }
        val (size, bold, italic) = when (p.style) {
            PStyle.TITLE -> Triple(baseSize * 1.6f, true, false)
            PStyle.H1 -> Triple(baseSize * 1.3f, true, false)
            PStyle.H2 -> Triple(baseSize * 1.15f, true, false)
            PStyle.H3 -> Triple(baseSize * 1.05f, true, true)
            PStyle.QUOTE -> Triple(baseSize, false, true)
            PStyle.CODE -> Triple(baseSize * 0.85f, false, false)
            else -> Triple(baseSize, false, false)
        }
        tp.textSize = size
        tp.typeface = if (p.style == PStyle.CODE) Typeface.MONOSPACE else typeface(baseFont, bold, italic)
        return sb to tp
    }

    private fun layout(text: CharSequence, tp: TextPaint, width: Int, align: Align, spacing: Float, firstIndent: Float, restIndent: Float = 0f): StaticLayout {
        val t: CharSequence = if (firstIndent != 0f || restIndent != 0f) SpannableStringBuilder(text).apply {
            setSpan(LeadingMarginSpan.Standard(firstIndent.toInt(), restIndent.toInt()), 0, length, Spanned.SPAN_INCLUSIVE_INCLUSIVE)
        } else text
        val al = when (align) { Align.CENTER -> Layout.Alignment.ALIGN_CENTER; Align.RIGHT -> Layout.Alignment.ALIGN_OPPOSITE; else -> Layout.Alignment.ALIGN_NORMAL }
        val b = StaticLayout.Builder.obtain(t, 0, t.length, tp, max(20, width)).setAlignment(al).setLineSpacing(0f, spacing).setIncludePad(false)
        if (align == Align.JUSTIFY && android.os.Build.VERSION.SDK_INT >= 26) b.setJustificationMode(Layout.JUSTIFICATION_MODE_INTER_WORD)
        if (android.os.Build.VERSION.SDK_INT >= 23) b.setHyphenationFrequency(Layout.HYPHENATION_FREQUENCY_NORMAL).setBreakStrategy(Layout.BREAK_STRATEGY_HIGH_QUALITY)
        return b.build()
    }

    /** Нарисовать layout, разбивая по страницам. */
    private fun drawFlow(pg: Pager, l: StaticLayout, x: Float, spaceBefore: Float) {
        var line = 0
        pg.ensure(min(l.height.toFloat(), l.getLineBottom(0).toFloat()) + spaceBefore)
        if (pg.y > pg.mt) pg.y += spaceBefore
        while (line < l.lineCount) {
            if (pg.left() < l.getLineBottom(line) - l.getLineTop(line)) pg.newPage()
            val top = l.getLineTop(line)
            var end = line
            while (end < l.lineCount && l.getLineBottom(end) - top <= pg.left()) end++
            if (end == line) end = line + 1
            val bottom = l.getLineBottom(end - 1)
            val c = pg.canvas!!
            c.save()
            c.translate(x, pg.y - top)
            c.clipRect(0f, top.toFloat(), l.width.toFloat() + 2, bottom.toFloat())
            l.draw(c)
            c.restore()
            pg.y += bottom - top
            line = end
        }
    }

    fun docToPdf(doc: Doc, out: File, images: Boolean = true) {
        val pd = PdfDocument()
        val land = doc.page.landscape
        val pg = Pager(pd, if (land) A4H else A4W, if (land) A4W else A4H, mm(doc.page.marginLeftMm), mm(doc.page.marginRightMm),
            mm(doc.page.marginTopMm), mm(doc.page.marginBottomMm), doc.pageNumbers, typeface(doc.defaultFont))
        pg.newPage()
        val base = doc.defaultSizePt.coerceIn(6f, 40f)
        var num = 0
        var prevStyle: PStyle? = null
        for (b in doc.blocks) {
            when (b) {
                is Para -> {
                    if (b.style == PStyle.NUMBERED) num = if (prevStyle == PStyle.NUMBERED) num + 1 else 1
                    prevStyle = b.style
                    if (b.isEmpty() && b.style == PStyle.NORMAL) { pg.y += base * 0.6f; continue }
                    val (text, tp) = paraText(b, num, base, doc.defaultFont)
                    val heading = b.style in setOf(PStyle.TITLE, PStyle.H1, PStyle.H2, PStyle.H3)
                    val indent = when (b.style) { PStyle.BULLET, PStyle.NUMBERED -> 18f; PStyle.QUOTE -> 24f; else -> 0f }
                    val first = if (heading || indent > 0) 0f else (b.firstIndentCm ?: 0f) * 72f / 2.54f
                    val spacing = (b.lineSpacing ?: 1.15f).coerceIn(0.8f, 3f)
                    val align = if (b.style == PStyle.TITLE && b.align == Align.LEFT) Align.CENTER else b.align
                    val l = layout(text, tp, (pg.cw - indent).toInt(), align, spacing, first)
                    if (heading && pg.left() < l.height + base * 3) pg.newPage()
                    if (b.style == PStyle.CODE) {
                        pg.ensure(l.height + 8f)
                        pg.canvas!!.drawRect(pg.ml, pg.y, pg.ml + pg.cw, pg.y + min(l.height.toFloat(), pg.left()) + 6, Paint().apply { color = 0xFFF1F3F5.toInt() })
                    }
                    if (b.style == PStyle.QUOTE) {
                        pg.ensure(min(l.height.toFloat(), 40f))
                        pg.canvas!!.drawRect(pg.ml + 6, pg.y + 2, pg.ml + 9, pg.y + min(l.height.toFloat(), pg.left()), Paint().apply { color = 0xFF9CA3AF.toInt() })
                    }
                    drawFlow(pg, l, pg.ml + indent, if (heading) base * 0.9f else base * 0.35f)
                    if (heading) pg.y += base * 0.3f
                }
                is Table -> { prevStyle = null; drawTable(pg, b, base * 0.8f, doc.defaultFont) }
                is Image -> {
                    prevStyle = null
                    if (!images) continue
                    val bmp = decodeBytes(b.bytes, 1600) ?: continue
                    var w = min(b.widthCm * 72f / 2.54f, pg.cw)
                    var h = w * bmp.height / bmp.width
                    val maxH = pg.h - pg.mt - pg.mb
                    if (h > maxH) { h = maxH; w = h * bmp.width / bmp.height }
                    pg.ensure(h + 6)
                    pg.canvas!!.drawBitmap(bmp, null, RectF(pg.ml + (pg.cw - w) / 2, pg.y + 3, pg.ml + (pg.cw - w) / 2 + w, pg.y + 3 + h), Paint(Paint.FILTER_BITMAP_FLAG))
                    pg.y += h + 8
                    bmp.recycle()
                }
                is PageBreak -> { prevStyle = null; pg.newPage() }
            }
        }
        pg.finish()
        out.outputStream().use { pd.writeTo(it) }
        pd.close()
    }

    private fun drawTable(pg: Pager, t: Table, size: Float, font: String, header: List<String>? = null) {
        if (t.rows.isEmpty()) return
        val cols = t.rows.maxOf { it.size }
        val tp = TextPaint(Paint.ANTI_ALIAS_FLAG).apply { textSize = size; typeface = typeface(font); color = Color.BLACK }
        val tb = TextPaint(tp).apply { typeface = typeface(font, bold = true) }
        // ширины: по длине текста, но не меньше 1/4 среднего
        val natural = (0 until cols).map { c -> t.rows.take(200).maxOf { r -> min(60, (r.getOrNull(c) ?: "").length) }.coerceAtLeast(3).toFloat() }
        val sum = natural.sum()
        val widths = natural.map { max(it / sum * pg.cw, pg.cw / cols / 4) }.let { ws -> val k = pg.cw / ws.sum(); ws.map { it * k } }
        val pad = 3f
        val line = Paint().apply { color = 0xFF9CA3AF.toInt(); strokeWidth = 0.6f; style = Paint.Style.STROKE }
        val shade = Paint().apply { color = 0xFFE8EEF7.toInt() }
        pg.ensure(size * 3)
        pg.y += 4
        t.rows.forEachIndexed { ri, r ->
            val isHead = t.header && ri == 0
            val ls = (0 until cols).map { c -> layout(r.getOrNull(c) ?: "", if (isHead) tb else tp, (widths[c] - 2 * pad).toInt(), Align.LEFT, 1.0f, 0f) }
            val h = ls.maxOf { it.height } + 2 * pad
            if (pg.left() < h) pg.newPage()
            val c = pg.canvas!!
            var x = pg.ml
            for (ci in 0 until cols) {
                if (isHead) c.drawRect(x, pg.y, x + widths[ci], pg.y + h, shade)
                c.drawRect(x, pg.y, x + widths[ci], pg.y + h, line)
                c.save(); c.translate(x + pad, pg.y + pad); c.clipRect(0f, 0f, widths[ci], h); ls[ci].draw(c); c.restore()
                x += widths[ci]
            }
            pg.y += h
        }
        pg.y += 6
    }

    fun workbookToPdf(wb: Workbook, out: File) {
        val pd = PdfDocument()
        var pageNo = 0
        for (s in wb.sheets) {
            val rows = s.rows()
            if (rows.isEmpty()) continue
            val cols = rows.maxOf { it.size }
            val land = cols > 6
            val w = if (land) A4H else A4W; val h = if (land) A4W else A4H
            val m = 28f
            val natural = (0 until cols).map { c -> rows.take(500).maxOf { r -> (r.getOrNull(c) ?: "").length }.coerceIn(2, 40).toFloat() }
            val fontSize = ((w - 2 * m) / (natural.sum() * 0.55f)).coerceIn(5f, 10f)
            val widths = natural.map { it * fontSize * 0.55f + 6 }.let { ws -> val k = min(1f, (w - 2 * m) / ws.sum()); ws.map { it * k } }
            val tp = TextPaint(Paint.ANTI_ALIAS_FLAG).apply { textSize = fontSize; color = Color.BLACK }
            val tb = TextPaint(tp).apply { typeface = Typeface.DEFAULT_BOLD }
            val grid = Paint().apply { color = 0xFFCBD5E1.toInt(); style = Paint.Style.STROKE; strokeWidth = 0.5f }
            val shade = Paint().apply { color = 0xFFE8F5E9.toInt() }
            var page: PdfDocument.Page? = null
            var y = 0f
            fun np() {
                page?.let { pd.finishPage(it) }
                page = pd.startPage(PdfDocument.PageInfo.Builder(w.toInt(), h.toInt(), ++pageNo).create())
                y = m
                if (wb.sheets.size > 1) { page!!.canvas.drawText(s.name, m, y + 8, tb); y += 14 }
            }
            np()
            rows.forEachIndexed { ri, r ->
                val bold = ri == 0 || s.get(ri, 0)?.bold == true
                val ls = (0 until cols).map { c ->
                    val v = r.getOrNull(c) ?: ""
                    val num = ru.officestudio.core.Xlsx.toNumber(v) != null
                    layout(v, if (bold) tb else tp, (widths[c] - 4).toInt(), if (num && ri > 0) Align.RIGHT else Align.LEFT, 1f, 0f)
                }
                val rh = min(ls.maxOf { it.height } + 4f, h / 3)
                if (y + rh > h - m) np()
                val c = page!!.canvas
                var x = m
                for (ci in 0 until cols) {
                    if (ri == 0) c.drawRect(x, y, x + widths[ci], y + rh, shade)
                    c.drawRect(x, y, x + widths[ci], y + rh, grid)
                    c.save(); c.translate(x + 2, y + 2); c.clipRect(0f, 0f, widths[ci] - 2, rh - 2); ls[ci].draw(c); c.restore()
                    x += widths[ci]
                }
                y += rh
            }
            page?.let { pd.finishPage(it) }
        }
        if (pageNo == 0) { val p = pd.startPage(PdfDocument.PageInfo.Builder(A4W.toInt(), A4H.toInt(), 1).create()); pd.finishPage(p) }
        out.outputStream().use { pd.writeTo(it) }
        pd.close()
    }

    // ───────────── слайды

    const val SW = 960
    const val SH = 540

    fun drawSlide(c: Canvas, s: Slide, deck: Deck, index: Int, w: Float = SW.toFloat(), h: Float = SH.toFloat()) {
        val th = Deck.THEMES[deck.theme.coerceIn(0, Deck.THEMES.size - 1)]
        val k = w / SW
        c.save(); c.scale(k, k)
        c.drawColor(0xFF000000.toInt() or th.bg)
        val p = Paint(Paint.ANTI_ALIAS_FLAG)
        p.color = 0xFF000000.toInt() or th.bg2
        c.drawCircle(SW - 60f, 40f, 180f, p)
        p.color = 0xFF000000.toInt() or th.accent
        c.drawRect(60f, 150f, 160f, 156f, p)
        val img = s.image?.let { decodeBytes(it, 1000) }
        val textW = if (img != null) 480 else 840
        val titleP = TextPaint(Paint.ANTI_ALIAS_FLAG).apply { color = 0xFF000000.toInt() or th.title; typeface = Typeface.create("sans-serif-medium", Typeface.BOLD) }
        val bodyP = TextPaint(Paint.ANTI_ALIAS_FLAG).apply { color = 0xFF000000.toInt() or th.text; typeface = Typeface.create("sans-serif", Typeface.NORMAL) }
        val onlyTitle = s.bullets.isEmpty() && img == null
        var ts = if (onlyTitle) 54f else 38f
        var tl: StaticLayout
        do { titleP.textSize = ts; tl = layout(s.title.ifBlank { " " }, titleP, textW, if (onlyTitle) Align.CENTER else Align.LEFT, 1.05f, 0f); ts -= 2 } while (tl.height > (if (onlyTitle) 260 else 100) && ts > 18)
        c.save()
        if (onlyTitle) c.translate((SW - textW) / 2f, (SH - tl.height) / 2f) else c.translate(60f, 140f - tl.height.toFloat())
        tl.draw(c); c.restore()
        if (s.bullets.isNotEmpty()) {
            var bs = 26f
            var bl: StaticLayout
            val text = s.bullets.joinToString("\n") { "•  $it" }
            do { bodyP.textSize = bs; bl = layout(text, bodyP, textW, Align.LEFT, 1.2f, 0f, bs * 1.1f); bs -= 1 } while (bl.height > 330 && bs > 12)
            c.save(); c.translate(60f, 180f); bl.draw(c); c.restore()
        }
        if (img != null) {
            val maxW = 340f; val maxH = 330f
            val sc = min(maxW / img.width, maxH / img.height)
            val iw = img.width * sc; val ih = img.height * sc
            val x = SW - 60f - iw; val y = 180f + (maxH - ih) / 2
            c.drawBitmap(img, null, RectF(x, y, x + iw, y + ih), Paint(Paint.FILTER_BITMAP_FLAG))
            img.recycle()
        }
        p.color = 0x99000000.toInt() or (th.text and 0xFFFFFF); p.textSize = 14f
        c.drawText("${index + 1}", SW - 50f, SH - 24f, p)
        c.restore()
    }

    fun slideBitmap(s: Slide, deck: Deck, index: Int, width: Int = 1920): Bitmap {
        val h = width * SH / SW
        val b = Bitmap.createBitmap(width, h, Bitmap.Config.ARGB_8888)
        drawSlide(Canvas(b), s, deck, index, width.toFloat(), h.toFloat())
        return b
    }

    fun deckToPdf(deck: Deck, out: File) {
        val pd = PdfDocument()
        deck.slides.forEachIndexed { i, s ->
            val p = pd.startPage(PdfDocument.PageInfo.Builder(SW, SH, i + 1).create())
            drawSlide(p.canvas, s, deck, i)
            pd.finishPage(p)
        }
        out.outputStream().use { pd.writeTo(it) }
        pd.close()
    }

    // ───────────── картинки

    fun decodeBytes(bytes: ByteArray, maxSide: Int): Bitmap? {
        val o = BitmapFactory.Options().apply { inJustDecodeBounds = true }
        BitmapFactory.decodeByteArray(bytes, 0, bytes.size, o)
        var s = 1
        while (max(o.outWidth, o.outHeight) / (s * 2) >= maxSide) s *= 2
        return BitmapFactory.decodeByteArray(bytes, 0, bytes.size, BitmapFactory.Options().apply { inSampleSize = s })
    }

    /** Картинки → PDF. fit: 0 без полей, 1 небольшие, 2 большие; byImage — страница по размеру картинки. */
    fun imagesToPdf(files: List<File>, out: File, byImage: Boolean, margin: Int, letter: Boolean = false, onEach: (Int) -> Unit = {}) {
        val pd = PdfDocument()
        files.forEachIndexed { i, f ->
            onEach(i)
            val bmp = Images.load(f, 2400) ?: return@forEachIndexed
            val m = when (margin) { 0 -> 0f; 1 -> 20f; else -> 48f }
            val (pw, ph) = if (byImage) { val k = 595f / max(bmp.width, bmp.height) * 1.414f; (bmp.width * k + 2 * m) to (bmp.height * k + 2 * m) }
                else { val bw = if (letter) 612f else A4W; val bh = if (letter) 792f else A4H; if (bmp.width > bmp.height) bh to bw else bw to bh }
            val page = pd.startPage(PdfDocument.PageInfo.Builder(pw.toInt(), ph.toInt(), i + 1).create())
            val sc = min((pw - 2 * m) / bmp.width, (ph - 2 * m) / bmp.height)
            val w = bmp.width * sc; val h = bmp.height * sc
            page.canvas.drawBitmap(bmp, null, RectF((pw - w) / 2, (ph - h) / 2, (pw + w) / 2, (ph + h) / 2), Paint(Paint.FILTER_BITMAP_FLAG))
            pd.finishPage(page)
            bmp.recycle()
        }
        out.outputStream().use { pd.writeTo(it) }
        pd.close()
    }
}
