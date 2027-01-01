package ru.officestudio.app.engine

import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import android.graphics.Path
import android.graphics.RectF
import android.graphics.Typeface
import kotlin.math.max
import kotlin.math.min

/** Простые графики для таблиц: столбцы, линия, круг. */
object Charts {
    val PALETTE = intArrayOf(0xFF3B82F6.toInt(), 0xFF10B981.toInt(), 0xFFF59E0B.toInt(), 0xFFEF4444.toInt(), 0xFF8B5CF6.toInt(), 0xFF06B6D4.toInt(), 0xFFEC4899.toInt(), 0xFF84CC16.toInt())

    /** labels — подписи, series — (название, значения) */
    fun draw(kind: String, title: String, labels: List<String>, series: List<Pair<String, List<Double>>>, w: Int = 1600, h: Int = 1000): Bitmap {
        val b = Bitmap.createBitmap(w, h, Bitmap.Config.ARGB_8888)
        val c = Canvas(b); c.drawColor(Color.WHITE)
        val tp = Paint(Paint.ANTI_ALIAS_FLAG).apply { color = 0xFF111827.toInt(); textSize = 44f; typeface = Typeface.DEFAULT_BOLD }
        c.drawText(title.take(60), 60f, 80f, tp)
        val small = Paint(Paint.ANTI_ALIAS_FLAG).apply { color = 0xFF4B5563.toInt(); textSize = 26f }
        val area = RectF(140f, 130f, w - 60f, h - 160f)
        if (kind.startsWith("Круг")) { pie(c, labels, series.firstOrNull()?.second ?: emptyList(), RectF(80f, 130f, h - 80f, h - 40f), small, w); return b }
        val all = series.flatMap { it.second }
        val maxV = max(0.0, all.maxOrNull() ?: 1.0); val minV = min(0.0, all.minOrNull() ?: 0.0)
        val range = (maxV - minV).takeIf { it > 0 } ?: 1.0
        fun y(v: Double) = (area.bottom - (v - minV) / range * area.height()).toFloat()
        val grid = Paint().apply { color = 0xFFE5E7EB.toInt(); strokeWidth = 2f }
        for (i in 0..5) {
            val v = minV + range * i / 5
            val yy = y(v); c.drawLine(area.left, yy, area.right, yy, grid)
            c.drawText(ru.officestudio.core.Xlsx.fmtNum(Math.round(v * 100) / 100.0), 20f, yy + 9, small)
        }
        val n = labels.size.coerceAtLeast(1)
        val slot = area.width() / n
        if (kind.startsWith("Лин")) {
            series.forEachIndexed { si, (_, vals) ->
                val p = Paint(Paint.ANTI_ALIAS_FLAG).apply { color = PALETTE[si % PALETTE.size]; strokeWidth = 6f; style = Paint.Style.STROKE }
                val path = Path()
                vals.forEachIndexed { i, v -> val x = area.left + slot * (i + 0.5f); if (i == 0) path.moveTo(x, y(v)) else path.lineTo(x, y(v)) }
                c.drawPath(path, p)
                p.style = Paint.Style.FILL
                vals.forEachIndexed { i, v -> c.drawCircle(area.left + slot * (i + 0.5f), y(v), 9f, p) }
            }
        } else {
            val bw = slot * 0.8f / series.size.coerceAtLeast(1)
            series.forEachIndexed { si, (_, vals) ->
                val p = Paint(Paint.ANTI_ALIAS_FLAG).apply { color = PALETTE[si % PALETTE.size] }
                vals.forEachIndexed { i, v ->
                    val x = area.left + slot * i + slot * 0.1f + bw * si
                    c.drawRoundRect(RectF(x, min(y(v), y(0.0)), x + bw - 4, max(y(v), y(0.0))), 6f, 6f, p)
                }
            }
        }
        // подписи снизу
        val step = max(1, (n * 110 / area.width()).toInt() + 1)
        labels.forEachIndexed { i, l -> if (i % step == 0) { c.save(); c.translate(area.left + slot * (i + 0.5f), area.bottom + 20); c.rotate(30f); c.drawText(l.take(16), 0f, 20f, small); c.restore() } }
        // легенда
        if (series.size > 1) series.forEachIndexed { si, (name, _) ->
            val p = Paint().apply { color = PALETTE[si % PALETTE.size] }
            val x = w - 420f; val yy = 40f + si * 36
            c.drawRect(x, yy, x + 24, yy + 24, p); c.drawText(name.take(24), x + 34, yy + 22, small)
        }
        return b
    }

    private fun pie(c: Canvas, labels: List<String>, vals: List<Double>, r: RectF, tp: Paint, w: Int) {
        val pos = vals.map { max(0.0, it) }; val sum = pos.sum().takeIf { it > 0 } ?: return
        var a = -90f
        pos.forEachIndexed { i, v ->
            val sw = (v / sum * 360).toFloat()
            c.drawArc(r, a, sw, true, Paint(Paint.ANTI_ALIAS_FLAG).apply { color = PALETTE[i % PALETTE.size] })
            a += sw
        }
        labels.take(14).forEachIndexed { i, l ->
            val x = r.right + 60; val y = r.top + 20 + i * 48f
            c.drawRect(x, y, x + 28, y + 28, Paint().apply { color = PALETTE[i % PALETTE.size] })
            c.drawText("${l.take(24)} — ${"%.1f".format(pos[i] / sum * 100)}%", x + 40, y + 24, tp)
        }
    }
}
