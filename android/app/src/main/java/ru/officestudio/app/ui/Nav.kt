package ru.officestudio.app.ui

import androidx.compose.runtime.mutableStateListOf
import androidx.compose.runtime.mutableStateOf
import ru.officestudio.app.JobState
import java.io.File

sealed class Screen {
    object Home : Screen()
    class Group(val id: String) : Screen()
    class Tool(val id: String, val files: List<File> = emptyList(), val params: Map<String, String> = emptyMap(), val autoRun: Boolean = false) : Screen()
    class Result(val job: JobState?, val title: String, val files: List<File>, val notes: String, val toolId: String) : Screen()
    object Settings : Screen()
    object AllTools : Screen()
    class Doc(val file: File?) : Screen()
    class Sheet(val file: File?) : Screen()
    class Deck(val file: File?) : Screen()
    object Scanner : Screen()
    object QrScan : Screen()
    class Chat(val files: List<File>) : Screen()
    object Templates : Screen()
    object Profile : Screen()
    object SignPad : Screen()
    class PdfEdit(val file: File) : Screen()
    class PdfForm(val file: File) : Screen()
    class Reader(val file: File) : Screen()
    object History : Screen()
    object Queue : Screen()
}

object Nav {
    val stack = mutableStateListOf<Screen>(Screen.Home)
    val current get() = stack.last()
    /** Файлы, присланные через «Поделиться» или «Открыть с помощью». */
    val incoming = mutableStateOf<List<File>>(emptyList())

    fun go(s: Screen) { stack.add(s) }
    fun replace(s: Screen) { if (stack.size > 1) stack.removeAt(stack.lastIndex); stack.add(s) }
    fun back(): Boolean { if (stack.size <= 1) return false; stack.removeAt(stack.lastIndex); return true }
    fun home() { while (stack.size > 1) stack.removeAt(stack.lastIndex) }

    /** Открыть функцию: своё окно или общее окно функции. */
    fun openTool(id: String, files: List<File> = emptyList(), params: Map<String, String> = emptyMap(), autoRun: Boolean = false) {
        val f = files.firstOrNull()
        when (id) {
            "word_editor" -> go(Screen.Doc(f))
            "sheet_editor" -> go(Screen.Sheet(f))
            "slides_editor" -> go(Screen.Deck(f))
            "scanner" -> go(Screen.Scanner)
            "qr_scan" -> go(Screen.QrScan)
            "ai_chat" -> go(Screen.Chat(files))
            "templates" -> go(Screen.Templates)
            "autofill" -> go(Screen.Profile)
            "sign_draw" -> go(Screen.SignPad)
            "history" -> go(Screen.History)
            "batch_queue" -> go(Screen.Queue)
            "pdf_editor" -> if (f != null) go(Screen.PdfEdit(f)) else go(Screen.Tool(id))
            "pdf_fill" -> if (f != null) go(Screen.PdfForm(f)) else go(Screen.Tool(id))
            "ebook_reader" -> if (f != null) go(Screen.Reader(f)) else go(Screen.Tool(id))
            else -> go(Screen.Tool(id, files, params, autoRun))
        }
    }
}
