package ru.officestudio.app.ui

import androidx.compose.animation.core.FastOutSlowInEasing
import androidx.compose.animation.core.LinearEasing
import androidx.compose.animation.core.RepeatMode
import androidx.compose.animation.core.animateFloat
import androidx.compose.animation.core.infiniteRepeatable
import androidx.compose.animation.core.rememberInfiniteTransition
import androidx.compose.animation.core.spring
import androidx.compose.animation.core.tween
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.composed
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.drawscope.DrawScope
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.drawscope.rotate
import androidx.compose.ui.graphics.drawscope.translate
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.material3.MaterialTheme
import kotlin.math.PI
import kotlin.math.cos
import kotlin.math.sin

/** Мягкий живой фон: медленно плывущие цветные пятна (как на сайте). */
@Composable
fun AnimatedBackground(modifier: Modifier = Modifier) {
    val dark = isDark()
    val tr = rememberInfiniteTransition(label = "bg")
    val t by tr.animateFloat(0f, 1f, infiniteRepeatable(tween(26000, easing = LinearEasing)), label = "t")
    val base = MaterialTheme.colorScheme.background
    Canvas(modifier.fillMaxSize()) {
        drawRect(base)
        val a = if (dark) 0.30f else 0.22f
        fun blob(cx: Float, cy: Float, r: Float, c: Color) = drawCircle(Brush.radialGradient(listOf(c.copy(alpha = a), Color.Transparent), Offset(cx, cy), r), r, Offset(cx, cy))
        val w = size.width; val h = size.height
        val p = t * 2 * PI.toFloat()
        blob(w * (0.2f + 0.12f * sin(p)), h * (0.12f + 0.05f * cos(p)), w * 0.75f, Palette.Indigo)
        blob(w * (0.85f + 0.1f * cos(p * 1.3f)), h * (0.3f + 0.08f * sin(p)), w * 0.65f, Palette.Violet)
        blob(w * (0.4f + 0.15f * cos(p * 0.7f)), h * (0.75f + 0.06f * sin(p * 1.1f)), w * 0.8f, Palette.Cyan)
        // тонкая сетка — «технический» вид
        val grid = if (dark) Color.White.copy(alpha = 0.025f) else Color(0xFF0F172A).copy(alpha = 0.025f)
        val step = 38f * density
        var x = 0f; while (x < w) { drawLine(grid, Offset(x, 0f), Offset(x, h), 1f); x += step }
        var y = 0f; while (y < h) { drawLine(grid, Offset(0f, y), Offset(w, y), 1f); y += step }
    }
}

/** 3D-наклон карточки при нажатии + лёгкое «парение». */
fun Modifier.tilt3d(phase: Float = 0f, float: Boolean = true, onClick: (() -> Unit)? = null): Modifier = composed {
    var pressed by remember { mutableStateOf(false) }
    val click by androidx.compose.runtime.rememberUpdatedState(onClick)
    var touch by remember { mutableStateOf(Offset(0.5f, 0.5f)) }
    val rx by animateFloatAsState(if (pressed) (touch.y - 0.5f) * -14f else 0f, spring(dampingRatio = 0.55f), label = "rx")
    val ry by animateFloatAsState(if (pressed) (touch.x - 0.5f) * 14f else 0f, spring(dampingRatio = 0.55f), label = "ry")
    val sc by animateFloatAsState(if (pressed) 0.97f else 1f, spring(dampingRatio = 0.5f), label = "sc")
    val tr = rememberInfiniteTransition(label = "float")
    val fl by tr.animateFloat(0f, 1f, infiniteRepeatable(tween(4200, easing = FastOutSlowInEasing), RepeatMode.Reverse), label = "fl")
    this
        .graphicsLayer {
            rotationX = rx; rotationY = ry; scaleX = sc; scaleY = sc
            cameraDistance = 14f * density
            if (float) translationY = (sin((fl + phase) * PI.toFloat()) * 3f) * density
        }
        .pointerInput(Unit) {
            detectTapGestures(onPress = { o ->
                touch = Offset(o.x / size.width, o.y / size.height); pressed = true
                tryAwaitRelease(); pressed = false
            }, onTap = { click?.invoke() })
        }
}

/** Своя анимация у каждой группы функций. */
@Composable
fun GroupAnim(kind: String, color: Color, modifier: Modifier = Modifier) {
    val tr = rememberInfiniteTransition(label = kind)
    val t by tr.animateFloat(0f, 1f, infiniteRepeatable(tween(if (kind in setOf("globe", "clock", "spark")) 5000 else 2600, easing = LinearEasing)), label = "a")
    val ink = MaterialTheme.colorScheme.onSurface
    Box(modifier) {
        Canvas(Modifier.fillMaxSize()) { drawAnim(kind, t, color, ink) }
    }
}

private fun DrawScope.sheet(x: Float, y: Float, w: Float, h: Float, c: Color, fill: Color = Color.White) {
    drawRoundRect(fill, Offset(x, y), Size(w, h), CornerRadius(w * 0.12f))
    drawRoundRect(c, Offset(x, y), Size(w, h), CornerRadius(w * 0.12f), style = Stroke(w * 0.07f))
}

private fun DrawScope.lines(x: Float, y: Float, w: Float, n: Int, c: Color, gap: Float, grow: Float = 1f) {
    for (i in 0 until n) drawLine(c, Offset(x, y + i * gap), Offset(x + w * (if (i == n - 1) 0.6f else 1f) * grow, y + i * gap), gap * 0.35f, StrokeCap.Round)
}

fun DrawScope.drawAnim(kind: String, t: Float, c: Color, ink: Color) {
    val s = size.minDimension
    val cx = size.width / 2; val cy = size.height / 2
    val wave = sin(t * 2 * PI.toFloat())
    val soft = c.copy(alpha = 0.18f)
    when (kind) {
        "flip" -> { // документ переворачивается и меняет формат
            val k = cos(t * 2 * PI.toFloat())
            val w = s * 0.5f * kotlin.math.abs(k).coerceAtLeast(0.08f)
            sheet(cx - w / 2, cy - s * 0.32f, w, s * 0.64f, c, if (k > 0) Color.White else soft)
            if (kotlin.math.abs(k) > 0.4f) lines(cx - w * 0.3f, cy - s * 0.15f, w * 0.6f, 3, c, s * 0.1f)
        }
        "pages" -> for (i in 0..2) { // листы раскладываются веером
            val a = (i - 1) * 12f * (0.5f + 0.5f * wave)
            rotate(a, Offset(cx, cy + s * 0.3f)) { sheet(cx - s * 0.22f, cy - s * 0.3f, s * 0.44f, s * 0.58f, c); lines(cx - s * 0.13f, cy - s * 0.15f, s * 0.26f, 3, c.copy(alpha = 0.6f), s * 0.09f) }
        }
        "scan" -> { // луч сканера бегает по листу
            sheet(cx - s * 0.26f, cy - s * 0.33f, s * 0.52f, s * 0.66f, c)
            lines(cx - s * 0.16f, cy - s * 0.18f, s * 0.32f, 4, c.copy(alpha = 0.45f), s * 0.1f)
            val y = cy - s * 0.3f + s * 0.6f * (0.5f + 0.5f * wave)
            drawLine(Brush.horizontalGradient(listOf(Color.Transparent, c, Color.Transparent)), Offset(cx - s * 0.38f, y), Offset(cx + s * 0.38f, y), s * 0.04f)
        }
        "type" -> { // текст «печатается»
            sheet(cx - s * 0.28f, cy - s * 0.34f, s * 0.56f, s * 0.68f, c)
            val n = (t * 5).toInt().coerceIn(1, 4)
            lines(cx - s * 0.18f, cy - s * 0.18f, s * 0.36f, n, c, s * 0.11f, grow = if (n == 4) 1f else ((t * 5) % 1f).coerceAtLeast(0.2f))
        }
        "bars" -> for (i in 0..3) { // столбики растут
            val h = s * (0.2f + 0.45f * (0.5f + 0.5f * sin((t + i * 0.2f) * 2 * PI.toFloat())))
            drawRoundRect(if (i % 2 == 0) c else c.copy(alpha = 0.55f), Offset(cx - s * 0.32f + i * s * 0.17f, cy + s * 0.32f - h), Size(s * 0.12f, h), CornerRadius(s * 0.03f))
        }
        "slides" -> { // слайды сменяют друг друга
            val off = (t * 2f) % 1f
            for (i in 0..1) {
                val x = cx - s * 0.3f + (i - off) * s * 0.7f
                drawRoundRect(if (i == 0) c else c.copy(alpha = 0.6f), Offset(x, cy - s * 0.2f), Size(s * 0.6f, s * 0.38f), CornerRadius(s * 0.05f))
                drawRoundRect(Color.White.copy(alpha = 0.85f), Offset(x + s * 0.06f, cy - s * 0.12f), Size(s * 0.25f, s * 0.04f), CornerRadius(s * 0.02f))
            }
            drawLine(ink.copy(alpha = 0.35f), Offset(cx, cy + s * 0.18f), Offset(cx, cy + s * 0.34f), s * 0.03f)
        }
        "spark" -> { // звезда ИИ вращается и мерцает
            rotate(t * 360f) {
                val r = s * (0.3f + 0.05f * wave)
                val p = Path()
                for (i in 0 until 8) { val a = i * PI.toFloat() / 4; val rr = if (i % 2 == 0) r else r * 0.32f
                    if (i == 0) p.moveTo(cx + rr * cos(a), cy + rr * sin(a)) else p.lineTo(cx + rr * cos(a), cy + rr * sin(a)) }
                p.close(); drawPath(p, Brush.linearGradient(listOf(c, Palette.Cyan)))
            }
            drawCircle(c.copy(alpha = 0.6f * (0.5f + 0.5f * wave)), s * 0.06f, Offset(cx + s * 0.3f, cy - s * 0.28f))
        }
        "stack" -> for (i in 2 downTo 0) { // шаблоны выезжают стопкой
            val dy = i * s * 0.1f * (0.6f + 0.4f * wave)
            sheet(cx - s * 0.25f + i * s * 0.05f, cy - s * 0.3f + dy, s * 0.46f, s * 0.5f, c)
        }
        "zoom" -> { // лупа / картинка приближается
            val k = 0.85f + 0.15f * wave
            drawRoundRect(soft, Offset(cx - s * 0.32f, cy - s * 0.3f), Size(s * 0.64f, s * 0.5f), CornerRadius(s * 0.06f))
            val p = Path().apply { moveTo(cx - s * 0.3f, cy + s * 0.18f); lineTo(cx - s * 0.1f, cy - s * 0.05f); lineTo(cx + s * 0.02f, cy + s * 0.08f); lineTo(cx + s * 0.14f, cy - s * 0.04f); lineTo(cx + s * 0.3f, cy + s * 0.18f); close() }
            drawPath(p, c.copy(alpha = 0.7f))
            drawCircle(c, s * 0.16f * k, Offset(cx + s * 0.12f, cy - s * 0.02f), style = Stroke(s * 0.045f))
            drawLine(c, Offset(cx + s * 0.24f, cy + s * 0.1f), Offset(cx + s * 0.36f, cy + s * 0.24f), s * 0.06f, StrokeCap.Round)
        }
        "qr" -> { // клетки QR мигают
            val n = 5; val cell = s * 0.6f / n
            for (i in 0 until n) for (j in 0 until n) {
                val on = ((i * 7 + j * 3 + (t * 10).toInt()) % 5) < 3 || (i < 2 && j < 2) || (i > 2 && j < 2) || (i < 2 && j > 2)
                if (on) drawRoundRect(if ((i + j) % 3 == 0) c else ink.copy(alpha = 0.85f), Offset(cx - s * 0.3f + i * cell, cy - s * 0.3f + j * cell), Size(cell * 0.86f, cell * 0.86f), CornerRadius(cell * 0.2f))
            }
        }
        "pen" -> { // перо рисует подпись
            val p = Path()
            val steps = (t * 40).toInt().coerceAtLeast(2)
            for (i in 0..steps) { val x = cx - s * 0.32f + i * s * 0.016f; val y = cy + s * 0.08f + sin(i * 0.5f) * s * 0.1f; if (i == 0) p.moveTo(x, y) else p.lineTo(x, y) }
            drawPath(p, c, style = Stroke(s * 0.04f, cap = StrokeCap.Round))
            val px = cx - s * 0.32f + steps * s * 0.016f; val py = cy + s * 0.08f + sin(steps * 0.5f) * s * 0.1f
            rotate(-40f, Offset(px, py)) { drawRoundRect(ink.copy(alpha = 0.8f), Offset(px - s * 0.03f, py - s * 0.36f), Size(s * 0.06f, s * 0.34f), CornerRadius(s * 0.03f)) }
        }
        "box" -> { // коробка-архив, крышка подпрыгивает
            val lid = s * 0.08f * (0.5f + 0.5f * wave)
            drawRoundRect(c.copy(alpha = 0.85f), Offset(cx - s * 0.3f, cy - s * 0.05f), Size(s * 0.6f, s * 0.36f), CornerRadius(s * 0.04f))
            drawRoundRect(c, Offset(cx - s * 0.34f, cy - s * 0.17f - lid), Size(s * 0.68f, s * 0.12f), CornerRadius(s * 0.04f))
            drawRoundRect(Color.White.copy(alpha = 0.8f), Offset(cx - s * 0.08f, cy + s * 0.03f), Size(s * 0.16f, s * 0.05f), CornerRadius(s * 0.02f))
        }
        "scale" -> { // весы качаются
            rotate(wave * 10f, Offset(cx, cy - s * 0.2f)) {
                drawLine(ink.copy(alpha = 0.8f), Offset(cx - s * 0.34f, cy - s * 0.2f), Offset(cx + s * 0.34f, cy - s * 0.2f), s * 0.04f, StrokeCap.Round)
                drawArc(c, 0f, 180f, true, Offset(cx - s * 0.44f, cy - s * 0.1f), Size(s * 0.22f, s * 0.16f))
                drawArc(c.copy(alpha = 0.6f), 0f, 180f, true, Offset(cx + s * 0.22f, cy - s * 0.1f), Size(s * 0.22f, s * 0.16f))
            }
            drawLine(ink.copy(alpha = 0.8f), Offset(cx, cy - s * 0.22f), Offset(cx, cy + s * 0.3f), s * 0.04f)
        }
        "grid" -> { // ячейки подсвечиваются волной
            for (i in 0 until 4) for (j in 0 until 3) {
                val ph = ((t * 4 - i * 0.4f - j * 0.3f) % 1f + 1f) % 1f
                drawRoundRect(c.copy(alpha = 0.15f + 0.75f * (1 - ph)), Offset(cx - s * 0.34f + i * s * 0.17f, cy - s * 0.24f + j * s * 0.17f), Size(s * 0.15f, s * 0.15f), CornerRadius(s * 0.03f))
            }
        }
        "wave" -> { // звуковая волна
            for (i in 0 until 9) {
                val h = s * (0.08f + 0.28f * kotlin.math.abs(sin(t * 2 * PI.toFloat() * 2 + i * 0.7f)))
                drawLine(if (i % 2 == 0) c else c.copy(alpha = 0.6f), Offset(cx - s * 0.36f + i * s * 0.09f, cy - h), Offset(cx - s * 0.36f + i * s * 0.09f, cy + h), s * 0.045f, StrokeCap.Round)
            }
        }
        "book" -> { // страница книги переворачивается
            drawRoundRect(c.copy(alpha = 0.8f), Offset(cx - s * 0.36f, cy - s * 0.26f), Size(s * 0.72f, s * 0.52f), CornerRadius(s * 0.04f))
            val k = cos(t * PI.toFloat())
            val w = s * 0.33f * k
            drawRoundRect(Color.White, Offset(cx + minOf(0f, w), cy - s * 0.23f), Size(kotlin.math.abs(w).coerceAtLeast(2f), s * 0.46f), CornerRadius(s * 0.02f))
            drawRoundRect(Color.White.copy(alpha = 0.9f), Offset(cx - s * 0.33f, cy - s * 0.23f), Size(s * 0.31f, s * 0.46f), CornerRadius(s * 0.02f))
        }
        "print" -> { // лист выходит из принтера
            val out = s * 0.25f * ((t * 1.3f) % 1f)
            sheet(cx - s * 0.18f, cy - s * 0.05f + out - s * 0.12f, s * 0.36f, s * 0.3f, c)
            drawRoundRect(ink.copy(alpha = 0.85f), Offset(cx - s * 0.34f, cy - s * 0.22f), Size(s * 0.68f, s * 0.22f), CornerRadius(s * 0.05f))
            drawCircle(c, s * 0.025f, Offset(cx + s * 0.24f, cy - s * 0.11f))
        }
        "lock" -> { // замок защёлкивается
            val up = s * 0.08f * (0.5f + 0.5f * wave)
            drawArc(ink.copy(alpha = 0.85f), 180f, 180f, false, Offset(cx - s * 0.16f, cy - s * 0.3f - up), Size(s * 0.32f, s * 0.34f), style = Stroke(s * 0.06f))
            drawLine(ink.copy(alpha = 0.85f), Offset(cx + s * 0.16f, cy - s * 0.13f - up), Offset(cx + s * 0.16f, cy - s * 0.05f), s * 0.06f)
            drawRoundRect(c, Offset(cx - s * 0.26f, cy - s * 0.06f), Size(s * 0.52f, s * 0.38f), CornerRadius(s * 0.07f))
            drawCircle(Color.White, s * 0.05f, Offset(cx, cy + s * 0.11f))
        }
        "cloud" -> { // облако плывёт, стрелка вверх
            translate(wave * s * 0.05f, 0f) {
                drawCircle(c, s * 0.16f, Offset(cx - s * 0.12f, cy)); drawCircle(c, s * 0.2f, Offset(cx + s * 0.06f, cy - s * 0.06f))
                drawRoundRect(c, Offset(cx - s * 0.3f, cy), Size(s * 0.56f, s * 0.16f), CornerRadius(s * 0.08f))
            }
            val ay = cy + s * 0.32f - s * 0.2f * ((t * 1.5f) % 1f)
            drawLine(Color.White, Offset(cx, ay), Offset(cx, ay - s * 0.14f), s * 0.05f, StrokeCap.Round)
        }
        "check" -> { // галочка рисуется
            drawCircle(soft, s * 0.36f, Offset(cx, cy))
            val k = (t * 1.6f).coerceAtMost(1f)
            val p = Path().apply { moveTo(cx - s * 0.17f, cy); lineTo(cx - s * 0.04f, cy + s * 0.13f); lineTo(cx + s * 0.2f, cy - s * 0.14f) }
            val m = androidx.compose.ui.graphics.PathMeasure(); m.setPath(p, false)
            val seg = Path(); m.getSegment(0f, m.length * k, seg, true)
            drawPath(seg, c, style = Stroke(s * 0.07f, cap = StrokeCap.Round))
        }
        "globe" -> { // глобус вращается
            drawCircle(c.copy(alpha = 0.9f), s * 0.32f, Offset(cx, cy), style = Stroke(s * 0.04f))
            for (i in 0 until 3) { val ph = ((t + i / 3f) % 1f); val w = s * 0.64f * sin(ph * PI.toFloat())
                drawOval(c.copy(alpha = 0.7f), Offset(cx - w / 2, cy - s * 0.32f), Size(w.coerceAtLeast(1f), s * 0.64f), style = Stroke(s * 0.025f)) }
            drawLine(c.copy(alpha = 0.7f), Offset(cx - s * 0.32f, cy), Offset(cx + s * 0.32f, cy), s * 0.025f)
        }
        "clock" -> { // стрелки идут
            drawCircle(soft, s * 0.34f, Offset(cx, cy)); drawCircle(c, s * 0.34f, Offset(cx, cy), style = Stroke(s * 0.045f))
            rotate(t * 360f, Offset(cx, cy)) { drawLine(c, Offset(cx, cy), Offset(cx, cy - s * 0.24f), s * 0.04f, StrokeCap.Round) }
            rotate(t * 30f, Offset(cx, cy)) { drawLine(ink.copy(alpha = 0.8f), Offset(cx, cy), Offset(cx + s * 0.15f, cy), s * 0.05f, StrokeCap.Round) }
        }
        else -> drawCircle(c, s * 0.3f * (0.9f + 0.1f * wave), Offset(cx, cy))
    }
}
