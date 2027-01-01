package ru.officestudio.app.engine

import android.content.Context
import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import android.graphics.RectF
import android.graphics.pdf.PdfRenderer
import android.os.ParcelFileDescriptor
import com.tom_roush.pdfbox.cos.COSName
import com.tom_roush.pdfbox.io.MemoryUsageSetting
import com.tom_roush.pdfbox.multipdf.LayerUtility
import com.tom_roush.pdfbox.multipdf.PDFMergerUtility
import com.tom_roush.pdfbox.pdmodel.PDDocument
import com.tom_roush.pdfbox.pdmodel.PDPage
import com.tom_roush.pdfbox.pdmodel.PDPageContentStream
import com.tom_roush.pdfbox.pdmodel.PDResources
import com.tom_roush.pdfbox.pdmodel.common.PDRectangle
import com.tom_roush.pdfbox.pdmodel.encryption.AccessPermission
import com.tom_roush.pdfbox.pdmodel.encryption.StandardProtectionPolicy
import com.tom_roush.pdfbox.pdmodel.font.PDFont
import com.tom_roush.pdfbox.pdmodel.font.PDType0Font
import com.tom_roush.pdfbox.pdmodel.graphics.form.PDFormXObject
import com.tom_roush.pdfbox.pdmodel.graphics.image.JPEGFactory
import com.tom_roush.pdfbox.pdmodel.graphics.image.LosslessFactory
import com.tom_roush.pdfbox.pdmodel.graphics.image.PDImageXObject
import com.tom_roush.pdfbox.pdmodel.graphics.state.PDExtendedGraphicsState
import com.tom_roush.pdfbox.rendering.PDFRenderer
import com.tom_roush.pdfbox.text.PDFTextStripper
import com.tom_roush.pdfbox.text.TextPosition
import com.tom_roush.pdfbox.util.Matrix
import java.io.File
import kotlin.math.max
import kotlin.math.min

/** Операции с PDF (PdfBox для Android + встроенный PdfRenderer). */
object PdfTools {
    fun open(f: File, password: String = ""): PDDocument =
        try { PDDocument.load(f, password, MemoryUsageSetting.setupMixed(64L shl 20)) }
        catch (e: com.tom_roush.pdfbox.pdmodel.encryption.InvalidPasswordException) {
            throw ru.officestudio.app.ToolError(if (password.isEmpty()) "PDF защищён паролем — сначала снимите пароль" else "Неверный пароль")
        }

    fun font(c: Context, doc: PDDocument, bold: Boolean = false): PDFont =
        c.assets.open(if (bold) "fonts/DejaVuSans-Bold.ttf" else "fonts/DejaVuSans.ttf").use { PDType0Font.load(doc, it) }

    fun pageCount(f: File): Int = runCatching { open(f).use { it.numberOfPages } }.getOrDefault(0)

    /** «1,3-5,8» → индексы с нуля; пусто — все. */
    fun parsePages(spec: String, n: Int): List<Int> {
        val s = spec.trim()
        if (s.isEmpty()) return (0 until n).toList()
        val out = mutableListOf<Int>()
        for (part in s.split(',', ';', ' ').map { it.trim() }.filter { it.isNotEmpty() }) {
            val m = Regex("^(\\d+)?\\s*[-–]\\s*(\\d+)?$").find(part)
            if (m != null) {
                val a = m.groupValues[1].toIntOrNull() ?: 1; val b = m.groupValues[2].toIntOrNull() ?: n
                val range = if (a <= b) a..b else a downTo b
                for (i in range) if (i in 1..n) out += i - 1
            } else part.toIntOrNull()?.let { if (it in 1..n) out += it - 1 }
        }
        return out
    }

    fun merge(files: List<File>, out: File) {
        val m = PDFMergerUtility()
        files.forEach { m.addSource(it) }
        m.destinationFileName = out.path
        m.mergeDocuments(MemoryUsageSetting.setupMixed(64L shl 20))
    }

    fun extractPages(src: File, pages: List<Int>, out: File) {
        open(src).use { d ->
            PDDocument().use { nd ->
                for (i in pages) nd.importPage(d.getPage(i))
                nd.save(out)
            }
        }
    }

    fun rotate(src: File, out: File, angle: Int, spec: String) {
        open(src).use { d ->
            val idx = parsePages(spec, d.numberOfPages).toSet()
            d.pages.forEachIndexed { i, p -> if (i in idx) p.rotation = (p.rotation + angle) % 360 }
            d.save(out)
        }
    }

    fun compress(src: File, out: File, level: String) {
        val (q, maxSide) = when {
            level.startsWith("Слаб") -> 0.8f to 2400
            level.startsWith("Сил") -> 0.45f to 1200
            else -> 0.65f to 1700
        }
        open(src).use { d ->
            val done = HashSet<COSName>()
            for (page in d.pages) recompress(d, page.resources, q, maxSide, done, 0)
            d.documentInformation?.let { it.producer = "Office Studio" }
            d.save(out)
        }
        if (out.length() >= src.length()) src.copyTo(out, overwrite = true)
    }

    private fun recompress(d: PDDocument, res: PDResources?, q: Float, maxSide: Int, done: HashSet<COSName>, depth: Int) {
        if (res == null || depth > 4) return
        for (name in res.xObjectNames.toList()) {
            val x = runCatching { res.getXObject(name) }.getOrNull() ?: continue
            when (x) {
                is PDImageXObject -> {
                    if (x.width * x.height < 40_000) continue
                    val bmp = runCatching { x.image }.getOrNull() ?: continue
                    var b: Bitmap = bmp
                    if (max(b.width, b.height) > maxSide) b = Images.scale(b, maxSide.toFloat() / max(b.width, b.height))
                    val ni = if (bmp.hasAlpha()) LosslessFactory.createFromImage(d, b) else JPEGFactory.createFromImage(d, b, q)
                    res.put(name, ni)
                    b.recycle()
                }
                is PDFormXObject -> recompress(d, x.resources, q, maxSide, done, depth + 1)
            }
        }
    }

    fun protect(src: File, out: File, password: String, noPrint: Boolean, noCopy: Boolean) {
        open(src).use { d ->
            val ap = AccessPermission().apply { setCanPrint(!noPrint); setCanExtractContent(!noCopy) }
            val pol = StandardProtectionPolicy(password + "#owner", password, ap).apply { encryptionKeyLength = 256 }
            d.protect(pol)
            d.save(out)
        }
    }

    fun unprotect(src: File, out: File, password: String) {
        open(src, password).use { d -> d.isAllSecurityToBeRemoved = true; d.save(out) }
    }

    private fun hexColor(s: String): Triple<Float, Float, Float> {
        val c = runCatching { Color.parseColor(if (s.startsWith("#")) s else "#$s") }.getOrDefault(Color.GRAY)
        return Triple(Color.red(c) / 255f, Color.green(c) / 255f, Color.blue(c) / 255f)
    }

    fun watermark(c: Context, src: File, out: File, text: String, opacity: Float, color: String) {
        open(src).use { d ->
            val font = font(c, d, bold = true)
            val (r, g, b) = hexColor(color)
            for (page in d.pages) {
                val box = page.cropBox
                val w = box.width; val h = box.height
                PDPageContentStream(d, page, PDPageContentStream.AppendMode.APPEND, true, true).use { cs ->
                    val gs = PDExtendedGraphicsState().apply { nonStrokingAlphaConstant = opacity }
                    cs.setGraphicsStateParameters(gs)
                    cs.setNonStrokingColor(r, g, b)
                    val diag = kotlin.math.sqrt(w * w + h * h)
                    val size = (diag * 0.75f / max(1f, font.getStringWidth(text) / 1000f)).coerceIn(12f, 140f)
                    val tw = font.getStringWidth(text) / 1000f * size
                    val ang = kotlin.math.atan2(h, w).toDouble()
                    cs.beginText()
                    cs.setFont(font, size)
                    val cx = box.lowerLeftX + w / 2; val cy = box.lowerLeftY + h / 2
                    val m = Matrix.getRotateInstance(ang, cx - (tw / 2) * kotlin.math.cos(ang).toFloat() + (size / 3) * kotlin.math.sin(ang).toFloat(),
                        cy - (tw / 2) * kotlin.math.sin(ang).toFloat() - (size / 3) * kotlin.math.cos(ang).toFloat())
                    cs.setTextMatrix(m)
                    cs.showText(text)
                    cs.endText()
                }
            }
            d.save(out)
        }
    }

    fun numbers(c: Context, src: File, out: File, pos: String, style: String, start: Int) {
        open(src).use { d ->
            val font = font(c, d)
            val n = d.numberOfPages
            d.pages.forEachIndexed { i, page ->
                val num = start + i
                val last = start + n - 1
                val t = when (style) { "Стр. 1" -> "Стр. $num"; "1 из 10" -> "$num из $last"; "Стр. 1 из 10" -> "Стр. $num из $last"; else -> "$num" }
                val box = page.cropBox
                val size = 10f
                val tw = font.getStringWidth(t) / 1000f * size
                val x = when { pos.contains("центр") -> box.lowerLeftX + (box.width - tw) / 2; else -> box.upperRightX - 36f - tw }
                val y = if (pos.startsWith("Вверху")) box.upperRightY - 28f else box.lowerLeftY + 20f
                PDPageContentStream(d, page, PDPageContentStream.AppendMode.APPEND, true, true).use { cs ->
                    cs.beginText(); cs.setFont(font, size); cs.setNonStrokingColor(0.25f, 0.25f, 0.25f)
                    cs.newLineAtOffset(x, y); cs.showText(t); cs.endText()
                }
            }
            d.save(out)
        }
    }

    fun extractImages(src: File, outDir: File, base: String): List<File> {
        val res = mutableListOf<File>()
        open(src).use { d ->
            var k = 0
            fun walk(r: PDResources?, depth: Int) {
                if (r == null || depth > 4) return
                for (name in r.xObjectNames) {
                    val x = runCatching { r.getXObject(name) }.getOrNull() ?: continue
                    if (x is PDImageXObject) {
                        val b = runCatching { x.image }.getOrNull() ?: continue
                        if (b.width < 16 || b.height < 16) continue
                        k++
                        val jpg = x.suffix == "jpg" && !b.hasAlpha()
                        val f = File(outDir, "$base — картинка $k.${if (jpg) "jpg" else "png"}")
                        Images.save(b, f, 95); res += f; b.recycle()
                    } else if (x is PDFormXObject) walk(x.resources, depth + 1)
                }
            }
            for (p in d.pages) walk(p.resources, 0)
        }
        return res
    }

    fun text(src: File, password: String = ""): List<String> = open(src, password).use { d ->
        val st = PDFTextStripper().apply { sortByPosition = true }
        (1..d.numberOfPages).map { i -> st.startPage = i; st.endPage = i; st.getText(d) }
    }

    fun info(src: File): String = open(src).use { d ->
        val i = d.documentInformation
        val sb = StringBuilder()
        sb.append("Страниц: ${d.numberOfPages}\n")
        sb.append("Размер файла: ${ru.officestudio.app.Files.size(src.length())}\n")
        d.pages.firstOrNull()?.mediaBox?.let { sb.append("Формат страницы: ${(it.width / 72 * 25.4).toInt()}×${(it.height / 72 * 25.4).toInt()} мм${pageName(it)}\n") }
        sb.append("Версия PDF: ${d.version}\n")
        sb.append("Защита: ${if (d.isEncrypted) "есть" else "нет"}\n")
        i?.title?.takeIf { it.isNotBlank() }?.let { sb.append("Название: $it\n") }
        i?.author?.takeIf { it.isNotBlank() }?.let { sb.append("Автор: $it\n") }
        i?.creator?.takeIf { it.isNotBlank() }?.let { sb.append("Создан в: $it\n") }
        i?.producer?.takeIf { it.isNotBlank() }?.let { sb.append("Программа: $it\n") }
        i?.creationDate?.let { sb.append("Создан: ${android.text.format.DateFormat.format("dd.MM.yyyy HH:mm", it)}\n") }
        val fonts = HashSet<String>(); var images = 0
        for (p in d.pages) { val r = p.resources ?: continue
            r.fontNames.forEach { n -> runCatching { r.getFont(n)?.name }.getOrNull()?.let { fonts += it.substringAfter('+') } }
            r.xObjectNames.forEach { n -> if (runCatching { r.getXObject(n) }.getOrNull() is PDImageXObject) images++ } }
        sb.append("Картинок: $images\n")
        if (fonts.isNotEmpty()) sb.append("Шрифты: ${fonts.take(12).joinToString()}\n")
        val textLen = runCatching { PDFTextStripper().apply { endPage = min(3, d.numberOfPages) }.getText(d).trim().length }.getOrDefault(0)
        sb.append(if (textLen < 20) "Текста нет — похоже на скан (поможет «Распознать текст»)\n" else "Текст есть, можно искать и копировать\n")
        sb.toString().trim()
    }

    private fun pageName(r: PDRectangle): String {
        val w = (min(r.width, r.height) / 72 * 25.4).toInt(); val h = (max(r.width, r.height) / 72 * 25.4).toInt()
        return when { w in 208..212 && h in 295..299 -> " (A4)"; w in 146..150 && h in 208..212 -> " (A5)"; w in 295..299 && h in 418..422 -> " (A3)"; w in 214..218 && h in 277..281 -> " (Letter)"; else -> "" }
    }

    // ───────── картинки страниц

    fun render(src: File, dpi: Int, onPage: (Int, Int, Bitmap) -> Unit) {
        val ok = runCatching {
            ParcelFileDescriptor.open(src, ParcelFileDescriptor.MODE_READ_ONLY).use { fd ->
                PdfRenderer(fd).use { r ->
                    for (i in 0 until r.pageCount) {
                        r.openPage(i).use { p ->
                            val k = dpi / 72f
                            val w = (p.width * k).toInt().coerceIn(1, 5000); val h = (p.height * k).toInt().coerceIn(1, 5000)
                            val b = Bitmap.createBitmap(w, h, Bitmap.Config.ARGB_8888)
                            b.eraseColor(Color.WHITE)
                            p.render(b, null, null, PdfRenderer.Page.RENDER_MODE_FOR_DISPLAY)
                            onPage(i, r.pageCount, b)
                        }
                    }
                }
            }
        }
        if (ok.isFailure) {
            open(src).use { d ->
                val r = PDFRenderer(d)
                for (i in 0 until d.numberOfPages) onPage(i, d.numberOfPages, r.renderImageWithDPI(i, dpi.toFloat()))
            }
        }
    }

    fun renderPage(src: File, index: Int, width: Int): Bitmap? = runCatching {
        ParcelFileDescriptor.open(src, ParcelFileDescriptor.MODE_READ_ONLY).use { fd ->
            PdfRenderer(fd).use { r ->
                r.openPage(index).use { p ->
                    val h = (width.toFloat() * p.height / p.width).toInt()
                    val b = Bitmap.createBitmap(width, max(1, h), Bitmap.Config.ARGB_8888)
                    b.eraseColor(Color.WHITE)
                    p.render(b, null, null, PdfRenderer.Page.RENDER_MODE_FOR_DISPLAY)
                    b
                }
            }
        }
    }.getOrNull()

    fun pageSizes(src: File): List<Pair<Float, Float>> = runCatching {
        ParcelFileDescriptor.open(src, ParcelFileDescriptor.MODE_READ_ONLY).use { fd ->
            PdfRenderer(fd).use { r -> (0 until r.pageCount).map { i -> r.openPage(i).use { it.width.toFloat() to it.height.toFloat() } } }
        }
    }.getOrElse { open(src).use { d -> d.pages.map { it.cropBox.width to it.cropBox.height } } }

    // ───────── подпись и печать

    fun stamp(src: File, out: File, image: Bitmap, pagesMode: String, pos: String, widthPt: Float = 140f) {
        open(src).use { d ->
            val img = LosslessFactory.createFromImage(d, image)
            val n = d.numberOfPages
            val idx = when (pagesMode) { "Все" -> (0 until n).toList(); "Первая" -> listOf(0); else -> listOf(n - 1) }
            for (i in idx) {
                val page = d.getPage(i); val box = page.cropBox
                val w = min(widthPt, box.width / 3); val h = w * image.height / image.width
                val m = 36f
                val x = when { pos.contains("слева") -> box.lowerLeftX + m; pos.contains("центр") -> box.lowerLeftX + (box.width - w) / 2; else -> box.upperRightX - m - w }
                val y = if (pos.startsWith("Вверху")) box.upperRightY - m - h else box.lowerLeftY + m
                PDPageContentStream(d, page, PDPageContentStream.AppendMode.APPEND, true, true).use { it.drawImage(img, x, y, w, h) }
            }
            d.save(out)
        }
    }

    /** Текстовая картинка (дата, инициалы) для штампа. */
    fun textStamp(text: String, color: Int = 0xFF1E3A8A.toInt()): Bitmap {
        val p = Paint(Paint.ANTI_ALIAS_FLAG).apply { textSize = 64f; this.color = color; typeface = android.graphics.Typeface.create("serif", android.graphics.Typeface.ITALIC) }
        val w = (p.measureText(text) + 20).toInt(); val h = 90
        val b = Bitmap.createBitmap(max(w, 10), h, Bitmap.Config.ARGB_8888)
        Canvas(b).drawText(text, 10f, 66f, p)
        return b
    }

    // ───────── зачернение

    class Hit(val page: Int, val x: Float, val y: Float, val w: Float, val h: Float)

    fun findText(src: File, matcher: (String) -> List<IntRange>): List<Hit> {
        val hits = mutableListOf<Hit>()
        open(src).use { d ->
            for (pi in 0 until d.numberOfPages) {
                val positions = mutableListOf<TextPosition>()
                val sb = StringBuilder()
                val st = object : PDFTextStripper() {
                    override fun writeString(text: String?, textPositions: MutableList<TextPosition>?) {
                        textPositions?.forEach { tp -> sb.append(tp.unicode); repeat(tp.unicode.length) { positions += tp } }
                        sb.append(' '); positions += positions.lastOrNull() ?: return
                    }
                }
                st.sortByPosition = true; st.startPage = pi + 1; st.endPage = pi + 1
                st.getText(d)
                val text = sb.toString()
                for (r in matcher(text)) {
                    val ps = (r.first..min(r.last, positions.size - 1)).map { positions[it] }
                    if (ps.isEmpty()) continue
                    // по строкам
                    ps.groupBy { (it.yDirAdj / 2).toInt() }.values.forEach { line ->
                        val x0 = line.minOf { it.xDirAdj }; val x1 = line.maxOf { it.xDirAdj + it.widthDirAdj }
                        val top = line.minOf { it.yDirAdj - it.heightDir }; val bot = line.maxOf { it.yDirAdj }
                        hits += Hit(pi, x0 - 1, top - 2, x1 - x0 + 2, bot - top + 4)
                    }
                }
            }
        }
        return hits
    }

    /** Закрасить области: страницы с пометками превращаются в картинку, чтобы текст под ними точно исчез. */
    fun redact(src: File, out: File, hits: List<Hit>, dpi: Int = 200) {
        val byPage = hits.groupBy { it.page }
        val tmp = File(out.parentFile, ".red_${System.nanoTime()}.pdf")
        open(src).use { d ->
            val sizes = d.pages.map { it.cropBox }
            PDDocument().use { nd ->
                render(src, dpi) { i, _, bmp ->
                    val ph = byPage[i]
                    if (ph == null) { nd.importPage(d.getPage(i)); bmp.recycle(); return@render }
                    val box = sizes[i]
                    val kx = bmp.width / box.width; val ky = bmp.height / box.height
                    val c = Canvas(bmp); val p = Paint().apply { color = Color.BLACK }
                    for (h in ph) c.drawRect(RectF(h.x * kx, h.y * ky, (h.x + h.w) * kx, (h.y + h.h) * ky), p)
                    val page = PDPage(PDRectangle(box.width, box.height)); nd.addPage(page)
                    val img = JPEGFactory.createFromImage(nd, bmp, 0.85f)
                    PDPageContentStream(nd, page).use { it.drawImage(img, 0f, 0f, box.width, box.height) }
                    bmp.recycle()
                }
                nd.save(tmp)
            }
        }
        tmp.renameTo(out)
    }

    // ───────── несколько страниц на листе и буклет

    fun nUp(src: File, out: File, n: Int) {
        open(src).use { d ->
            PDDocument().use { nd ->
                val lu = LayerUtility(nd)
                val (cols, rows) = when (n) { 2 -> 2 to 1; 4 -> 2 to 2; 6 -> 3 to 2; else -> 3 to 3 }
                val landscape = n == 2 || n == 6
                val pw = if (landscape) PDRectangle.A4.height else PDRectangle.A4.width
                val ph = if (landscape) PDRectangle.A4.width else PDRectangle.A4.height
                val forms = (0 until d.numberOfPages).map { lu.importPageAsForm(d, it) }
                forms.chunked(n).forEach { chunk ->
                    val page = PDPage(PDRectangle(pw, ph)); nd.addPage(page)
                    PDPageContentStream(nd, page).use { cs ->
                        val cw = pw / cols; val chh = ph / rows
                        chunk.forEachIndexed { i, f ->
                            val bb = f.bBox
                            val k = min((cw - 12) / bb.width, (chh - 12) / bb.height)
                            val col = i % cols; val row = i / cols
                            val x = col * cw + (cw - bb.width * k) / 2 - bb.lowerLeftX * k
                            val y = ph - (row + 1) * chh + (chh - bb.height * k) / 2 - bb.lowerLeftY * k
                            cs.saveGraphicsState()
                            cs.transform(Matrix(k, 0f, 0f, k, x, y))
                            cs.drawForm(f)
                            cs.restoreGraphicsState()
                        }
                    }
                }
                nd.save(out)
            }
        }
    }

    /** Буклет: A4 альбомный, по 2 страницы A5 с каждой стороны, порядок для сгиба. */
    fun booklet(src: File, out: File) {
        open(src).use { d ->
            PDDocument().use { nd ->
                val lu = LayerUtility(nd)
                val n = d.numberOfPages
                val total = ((n + 3) / 4) * 4
                val forms = (0 until n).map { lu.importPageAsForm(d, it) }
                val pw = PDRectangle.A4.height; val ph = PDRectangle.A4.width
                for (s in 0 until total / 2) {
                    val (l, r) = if (s % 2 == 0) (total - 1 - s) to s else s to (total - 1 - s)
                    val page = PDPage(PDRectangle(pw, ph)); nd.addPage(page)
                    PDPageContentStream(nd, page).use { cs ->
                        for ((slot, idx) in listOf(0 to l, 1 to r)) {
                            val f = forms.getOrNull(idx) ?: continue
                            val bb = f.bBox
                            val cw = pw / 2
                            val k = min((cw - 16) / bb.width, (ph - 16) / bb.height)
                            val x = slot * cw + (cw - bb.width * k) / 2 - bb.lowerLeftX * k
                            val y = (ph - bb.height * k) / 2 - bb.lowerLeftY * k
                            cs.saveGraphicsState(); cs.transform(Matrix(k, 0f, 0f, k, x, y)); cs.drawForm(f); cs.restoreGraphicsState()
                        }
                    }
                }
                nd.save(out)
            }
        }
    }

    // ───────── формы

    fun formFields(src: File): List<Triple<String, String, String>> = open(src).use { d ->
        val af = d.documentCatalog.acroForm ?: return@use emptyList()
        af.fieldTree.mapNotNull { f ->
            when (f) {
                is com.tom_roush.pdfbox.pdmodel.interactive.form.PDTextField -> Triple(f.fullyQualifiedName, "text", f.valueAsString ?: "")
                is com.tom_roush.pdfbox.pdmodel.interactive.form.PDCheckBox -> Triple(f.fullyQualifiedName, "check", if (f.isChecked) "true" else "false")
                is com.tom_roush.pdfbox.pdmodel.interactive.form.PDChoice -> Triple(f.fullyQualifiedName, "choice:" + f.options.joinToString("|"), f.valueAsString ?: "")
                else -> null
            }
        }
    }

    fun fillForm(c: Context, src: File, out: File, values: Map<String, String>, flatten: Boolean) {
        open(src).use { d ->
            val af = d.documentCatalog.acroForm ?: throw ru.officestudio.app.ToolError("В этом PDF нет полей формы")
            val font = c.assets.open("fonts/DejaVuSans.ttf").use { PDType0Font.load(d, it, false) }
            val res = af.defaultResources ?: PDResources().also { af.defaultResources = it }
            val fname = res.add(font)
            for (f in af.fieldTree) {
                val v = values[f.fullyQualifiedName] ?: continue
                runCatching {
                    when (f) {
                        is com.tom_roush.pdfbox.pdmodel.interactive.form.PDTextField -> { f.defaultAppearance = "/${fname.name} 0 Tf 0 g"; f.value = v }
                        is com.tom_roush.pdfbox.pdmodel.interactive.form.PDCheckBox -> if (v == "true") f.check() else f.unCheck()
                        is com.tom_roush.pdfbox.pdmodel.interactive.form.PDChoice -> f.setValue(v)
                        else -> {}
                    }
                }
            }
            if (flatten) runCatching { af.flatten() }
            d.save(out)
        }
    }

    // ───────── правка: пометки поверх страниц (из редактора PDF)

    sealed class Mark(val page: Int) {
        class Text(page: Int, val x: Float, val y: Float, val text: String, val size: Float, val color: Int) : Mark(page)
        class Rect(page: Int, val x: Float, val y: Float, val w: Float, val h: Float, val color: Int, val alpha: Float) : Mark(page)
        class Ink(page: Int, val points: List<Pair<Float, Float>>, val color: Int, val width: Float) : Mark(page)
        class Picture(page: Int, val x: Float, val y: Float, val w: Float, val h: Float, val bmp: Bitmap) : Mark(page)
    }

    /** Координаты пометок — в точках страницы, отсчёт сверху слева. */
    fun applyMarks(c: Context, src: File, out: File, marks: List<Mark>) {
        open(src).use { d ->
            val font = font(c, d)
            for ((pi, ms) in marks.groupBy { it.page }) {
                val page = d.getPage(pi); val box = page.cropBox
                fun fy(y: Float) = box.upperRightY - y
                fun fx(x: Float) = box.lowerLeftX + x
                PDPageContentStream(d, page, PDPageContentStream.AppendMode.APPEND, true, true).use { cs ->
                    for (m in ms) {
                        when (m) {
                            is Mark.Text -> {
                                cs.setNonStrokingColor(Color.red(m.color) / 255f, Color.green(m.color) / 255f, Color.blue(m.color) / 255f)
                                m.text.split('\n').forEachIndexed { li, line ->
                                    cs.beginText(); cs.setFont(font, m.size); cs.newLineAtOffset(fx(m.x), fy(m.y + m.size * (li + 1) * 1.15f)); cs.showText(line); cs.endText()
                                }
                            }
                            is Mark.Rect -> {
                                cs.saveGraphicsState()
                                if (m.alpha < 1f) cs.setGraphicsStateParameters(PDExtendedGraphicsState().apply { nonStrokingAlphaConstant = m.alpha })
                                cs.setNonStrokingColor(Color.red(m.color) / 255f, Color.green(m.color) / 255f, Color.blue(m.color) / 255f)
                                cs.addRect(fx(m.x), fy(m.y + m.h), m.w, m.h); cs.fill()
                                cs.restoreGraphicsState()
                            }
                            is Mark.Ink -> {
                                if (m.points.size < 2) continue
                                cs.setStrokingColor(Color.red(m.color) / 255f, Color.green(m.color) / 255f, Color.blue(m.color) / 255f)
                                cs.setLineWidth(m.width); cs.setLineCapStyle(1); cs.setLineJoinStyle(1)
                                cs.moveTo(fx(m.points[0].first), fy(m.points[0].second))
                                for (pt in m.points.drop(1)) cs.lineTo(fx(pt.first), fy(pt.second))
                                cs.stroke()
                            }
                            is Mark.Picture -> {
                                val img = LosslessFactory.createFromImage(d, m.bmp)
                                cs.drawImage(img, fx(m.x), fy(m.y + m.h), m.w, m.h)
                            }
                        }
                    }
                }
            }
            d.save(out)
        }
    }

    fun cleanMeta(src: File, out: File) {
        open(src).use { d ->
            d.documentInformation = com.tom_roush.pdfbox.pdmodel.PDDocumentInformation()
            d.documentCatalog.metadata = null
            d.save(out)
        }
    }
}
