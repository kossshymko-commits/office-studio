package ru.officestudio.core

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

class TextToolsTest {
    @Test fun spell() {
        val dir = File("../../assets/dict")
        if (!dir.exists()) return
        val t0 = System.currentTimeMillis()
        val h = Hunspell(File(dir, "ru_RU.aff").inputStream(), File(dir, "ru_RU.dic").inputStream())
        println("ru dict load ms=" + (System.currentTimeMillis() - t0))
        for (w in listOf("дом", "домами", "красивая", "программами", "переделать", "прочитанного", "Москва", "пошёл", "выполнили", "по-русски"))
            assertTrue(w, h.check(w))
        for (w in listOf("карова", "превет", "домамми")) assertFalse(w, h.check(w))
        val t1 = System.currentTimeMillis()
        println("sugg карова=" + h.suggest("карова") + " превет=" + h.suggest("превет") + " ms=" + (System.currentTimeMillis() - t1))
        assertTrue(h.suggest("карова").contains("корова"))
        val en = Hunspell(File(dir, "en_US.aff").inputStream(), File(dir, "en_US.dic").inputStream())
        assertTrue(en.check("running")); assertTrue(en.check("houses")); assertFalse(en.check("hoouse"))
    }

    @Test fun style() {
        val (marks, st) = TextTools.styleCheck("Данный документ является очень важным. Необходимо отметить, что в настоящее время работа осуществляется.")
        println(marks.map { it.why }); println(st)
        assertTrue(marks.size >= 4)
    }

    @Test fun translit() {
        assertEquals("Ivanov Petr", TextTools.translit("Иванов Пётр"))
        assertEquals("SHCHUKIN", TextTools.translit("ЩУКИН"))
        assertEquals("Привет", TextTools.detranslit("Privet"))
    }

    @Test fun diff() {
        val p = TextTools.diff("Мама мыла раму.\nВторая строка.", "Мама мыла окно.\nВторая строка.")
        println(p)
        assertTrue(p.any { it.op == TextTools.DiffOp.ADD && it.text.contains("окно") })
        assertTrue(p.any { it.op == TextTools.DiffOp.DEL && it.text.contains("раму") })
    }
}
