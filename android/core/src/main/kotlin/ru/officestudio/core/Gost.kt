package ru.officestudio.core

import kotlin.math.abs

/** Проверка оформления по ГОСТ 7.32 (курсовые, дипломы, отчёты). */
object Gost {
    data class Rules(val font: String = "Times New Roman", val size: Float = 14f, val spacing: Float = 1.5f, val indentCm: Float = 1.25f,
                     val left: Float = 30f, val right: Float = 15f, val top: Float = 20f, val bottom: Float = 20f)

    fun check(doc: Doc, r: Rules = Rules()): List<String> {
        val out = mutableListOf<String>()
        val pg = doc.page
        fun m(name: String, have: Float, want: Float) { if (abs(have - want) > 1.5f) out += "Поле $name: ${have.toInt()} мм, нужно ${want.toInt()} мм" }
        m("левое", pg.marginLeftMm, r.left); m("правое", pg.marginRightMm, r.right); m("верхнее", pg.marginTopMm, r.top); m("нижнее", pg.marginBottomMm, r.bottom)
        if (pg.landscape) out += "Лист повёрнут альбомно — основной текст должен быть на книжном листе"
        val body = doc.paragraphs.filter { it.style == PStyle.NORMAL && !it.isEmpty() }
        if (body.isEmpty()) return out + "В документе нет обычного текста для проверки"
        val n = body.size
        var badFont = 0; var badSize = 0; var badSpacing = 0; var badIndent = 0; var badAlign = 0
        val normalSpacing = doc.facts["normalSpacing"]?.toFloatOrNull()
        val normalIndent = doc.facts["normalIndent"]?.toFloatOrNull()
        val normalJc = doc.facts["normalJc"]
        for (p in body) {
            val runs = p.runs.filter { it.text.isNotBlank() }
            if (runs.any { !(it.font ?: doc.defaultFont).equals(r.font, true) }) badFont++
            if (runs.any { abs((it.sizePt ?: doc.defaultSizePt) - r.size) > 0.1f }) badSize++
            if (abs((p.lineSpacing ?: normalSpacing ?: 1f) - r.spacing) > 0.05f) badSpacing++
            if (abs((p.firstIndentCm ?: normalIndent ?: 0f) - r.indentCm) > 0.06f) badIndent++
            val al = if (p.align != Align.LEFT) p.align else when (normalJc) { "both" -> Align.JUSTIFY; "center" -> Align.CENTER; "right" -> Align.RIGHT; else -> Align.LEFT }
            if (al != Align.JUSTIFY) badAlign++
        }
        fun pct(x: Int) = "$x из $n абзацев"
        if (badFont > 0) out += "Шрифт не ${r.font}: ${pct(badFont)}"
        if (badSize > 0) out += "Кегль не ${r.size.toInt()} пт: ${pct(badSize)}"
        if (badSpacing > 0) out += "Межстрочный интервал не ${r.spacing}: ${pct(badSpacing)}"
        if (badIndent > 0) out += "Абзацный отступ не ${r.indentCm} см: ${pct(badIndent)}"
        if (badAlign > 0) out += "Выравнивание не по ширине: ${pct(badAlign)}"
        if (!doc.pageNumbers) out += "Нет номеров страниц (нужны внизу по центру)"
        val heads = doc.paragraphs.filter { it.style in setOf(PStyle.H1, PStyle.H2, PStyle.H3) }
        if (heads.any { it.text.trim().endsWith(".") }) out += "Точка в конце заголовка: ${heads.count { it.text.trim().endsWith(".") }} шт."
        return out
    }

    /** Привести документ к правилам: шрифт, кегль, интервал, отступ, выравнивание, поля, номера страниц. */
    fun fix(doc: Doc, r: Rules = Rules()): Doc {
        doc.page.marginLeftMm = r.left; doc.page.marginRightMm = r.right; doc.page.marginTopMm = r.top; doc.page.marginBottomMm = r.bottom
        doc.page.landscape = false
        doc.defaultFont = r.font; doc.defaultSizePt = r.size; doc.pageNumbers = true
        for (p in doc.paragraphs) {
            p.runs.forEach { it.font = r.font; if (p.style == PStyle.NORMAL || p.style == PStyle.BULLET || p.style == PStyle.NUMBERED) it.sizePt = r.size; it.color = null; it.highlight = null }
            when (p.style) {
                PStyle.NORMAL -> { p.lineSpacing = r.spacing; p.firstIndentCm = r.indentCm; if (p.align == Align.LEFT) p.align = Align.JUSTIFY }
                PStyle.H1, PStyle.H2, PStyle.H3, PStyle.TITLE -> { p.runs.lastOrNull()?.let { it.text = it.text.trimEnd().removeSuffix(".") }; p.lineSpacing = r.spacing }
                else -> p.lineSpacing = r.spacing
            }
        }
        return doc
    }
}
