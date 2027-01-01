package ru.officestudio.app

import android.content.Context
import androidx.compose.runtime.mutableStateListOf
import androidx.compose.runtime.mutableStateOf
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Job
import kotlinx.coroutines.currentCoroutineContext
import kotlinx.coroutines.ensureActive
import kotlinx.coroutines.launch
import ru.officestudio.core.Catalog
import ru.officestudio.core.Data
import ru.officestudio.core.ToolInfo
import ru.officestudio.app.tools.Tools
import java.io.File

class ToolError(msg: String) : Exception(msg)

fun fail(msg: String): Nothing = throw ToolError(msg)

/** Всё, что нужно функции при запуске. */
class RunCtx(
    val app: Context,
    val tool: ToolInfo,
    val files: List<File>,
    val p: Map<String, String>,
    val out: File,
    private val onProgress: (Float, String) -> Unit,
) {
    val results = mutableListOf<File>()
    /** Текст для показа сразу (подсчёт слов, QR, свойства…). */
    val notes = StringBuilder()

    fun s(k: String): String = p[k] ?: tool.params.firstOrNull { it.key == k }?.default ?: ""
    fun b(k: String): Boolean = s(k).lowercase() in setOf("true", "1", "да", "yes")
    fun i(k: String, def: Int): Int = s(k).trim().replace(" ", "").toIntOrNull() ?: def
    fun f(k: String, def: Float): Float = s(k).trim().replace(',', '.').toFloatOrNull() ?: def

    fun progress(v: Float, text: String = "") = onProgress(v.coerceIn(0f, 1f), text)

    fun outFile(base: String, ext: String): File = Files.unique(out, base, ext.lowercase())
    /** Файл результата (можно вызвать до записи: в итог попадут только существующие файлы). */
    fun add(f: File): File { if (f !in results) results += f; return f }
    fun note(line: String) { notes.append(line).append('\n') }

    fun need(min: Int = 1): List<File> {
        if (files.size < min) fail(if (min == 1) "Добавьте файл" else "Нужно файлов: не меньше $min")
        return files
    }

    suspend fun check() = currentCoroutineContext().ensureActive()

    /** Для каждого файла, с прогрессом. Ошибка одного файла не останавливает остальные. */
    suspend fun each(block: suspend (File, Int) -> Unit) {
        val fs = need()
        var errors = 0
        fs.forEachIndexed { idx, f ->
            check()
            progress(idx.toFloat() / fs.size, f.name)
            try { block(f, idx) } catch (e: CancellationException) { throw e } catch (e: ToolError) {
                if (fs.size == 1) throw e; errors++; note("⚠ ${f.name}: ${e.message}")
            } catch (e: OutOfMemoryError) {
                if (fs.size == 1) fail("Файл слишком большой для памяти телефона"); errors++; note("⚠ ${f.name}: слишком большой")
            } catch (e: Exception) {
                if (fs.size == 1) throw e; errors++; note("⚠ ${f.name}: ${humanError(e)}")
            }
        }
        if (errors == fs.size && fs.size > 1) fail("Ни один файл не обработан")
        progress(1f)
    }
}

fun humanError(e: Throwable): String {
    val m = e.message ?: ""
    return when {
        e is ToolError -> m
        e is OutOfMemoryError -> "Не хватило памяти телефона"
        m.contains("password", true) || e.javaClass.simpleName.contains("InvalidPassword") -> "Неверный пароль или файл защищён паролем"
        e is java.util.zip.ZipException || m.contains("zip", true) -> "Файл повреждён или это не тот формат"
        e is java.io.FileNotFoundException -> "Файл не найден"
        e is java.net.UnknownHostException || e is java.net.ConnectException || e is java.net.SocketTimeoutException -> "Нет соединения с интернетом"
        m.isNotBlank() -> m.take(200)
        else -> e.javaClass.simpleName
    }
}

class JobState(val id: Long, val tool: ToolInfo, val inputs: List<File>) {
    val progress = mutableStateOf(0f)
    val stage = mutableStateOf("")
    val status = mutableStateOf("run")   // run / ok / error / cancel
    val error = mutableStateOf("")
    var results: List<File> = emptyList()
    var notes: String = ""
    var job: Job? = null
    val started = System.currentTimeMillis()
}

/** Очередь: всё, что запущено, идёт в фоне; результаты попадают в историю. */
object Jobs {
    val list = mutableStateListOf<JobState>()
    private var seq = 0L

    fun start(c: Context, tool: ToolInfo, files: List<File>, params: Map<String, String>, onDone: (JobState) -> Unit = {}): JobState {
        val st = JobState(++seq, tool, files)
        list.add(0, st)
        st.job = App.scope.launch {
            val out = Files.newOutDir(c, tool.id)
            val ctx = RunCtx(c.applicationContext, tool, files, params, out) { v, t -> st.progress.value = v; if (t.isNotEmpty()) st.stage.value = t }
            try {
                val run = Tools.runner(tool.id) ?: fail("Функция ещё не готова")
                run(ctx)
                st.results = ctx.results.filter { it.exists() }
                st.notes = ctx.notes.toString().trim()
                if (st.results.isEmpty() && st.notes.isEmpty()) fail("Нечего сохранить — результат пустой")
                st.status.value = "ok"
                History.add(c, tool, files, st.results, st.notes, params)
            } catch (e: CancellationException) {
                st.status.value = "cancel"; out.deleteRecursively()
            } catch (e: Throwable) {
                st.error.value = humanError(e); st.status.value = "error"
                if (out.listFiles().isNullOrEmpty()) out.delete()
            }
            st.progress.value = 1f
            kotlinx.coroutines.withContext(kotlinx.coroutines.Dispatchers.Main) { onDone(st) }
        }
        return st
    }

    fun cancel(st: JobState) { st.job?.cancel() }
    val running get() = list.count { it.status.value == "run" }
}

/** История результатов: чтобы открыть, вернуть или отправить снова. */
object History {
    class Item(val time: Long, val toolId: String, val title: String, val inputs: List<String>, val outputs: List<String>, val notes: String) {
        val files get() = outputs.map { File(it) }.filter { it.exists() }
    }
    val items = mutableStateListOf<Item>()
    private fun file(c: Context) = File(c.filesDir, "history.json")

    fun load(c: Context) {
        runCatching {
            val f = file(c); if (!f.exists()) return
            @Suppress("UNCHECKED_CAST")
            val arr = Data.parseJson(f.readText()) as? List<Map<String, Any?>> ?: return
            items.clear()
            for (m in arr) items += Item((m["time"] as? Number)?.toLong() ?: 0L, m["tool"]?.toString() ?: "", m["title"]?.toString() ?: "",
                (m["inputs"] as? List<*>)?.map { it.toString() } ?: emptyList(), (m["outputs"] as? List<*>)?.map { it.toString() } ?: emptyList(),
                m["notes"]?.toString() ?: "")
        }
    }

    fun save(c: Context) {
        val arr = items.take(300).map { mapOf("time" to it.time, "tool" to it.toolId, "title" to it.title, "inputs" to it.inputs, "outputs" to it.outputs, "notes" to it.notes) }
        runCatching { file(c).writeText(Data.jsonString(arr, pretty = false)) }
    }

    fun add(c: Context, tool: ToolInfo, inputs: List<File>, outputs: List<File>, notes: String, params: Map<String, String>) {
        App.scope.launch(kotlinx.coroutines.Dispatchers.Main) {
            items.add(0, Item(System.currentTimeMillis(), tool.id, tool.title, inputs.map { it.name }, outputs.map { it.absolutePath }, notes.take(4000)))
            save(c)
        }
    }

    /** Добавить готовый файл (из редактора, сканера…). */
    fun addFile(c: Context, toolId: String, f: File) {
        val t = Catalog.toolMap[toolId] ?: return
        add(c, t, emptyList(), listOf(f), "", emptyMap())
    }

    fun remove(c: Context, it: Item) {
        it.outputs.forEach { p -> File(p).let { f -> f.delete(); f.parentFile?.takeIf { d -> d.listFiles().isNullOrEmpty() }?.delete() } }
        items.remove(it); save(c)
    }

    fun clearAll(c: Context) { items.clear(); save(c) }
}
