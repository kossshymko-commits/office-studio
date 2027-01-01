package ru.officestudio.app.ui

import android.content.Context
import android.print.PrintAttributes
import android.print.PrintManager
import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.selection.SelectionContainer
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Add
import androidx.compose.material.icons.filled.Cancel
import androidx.compose.material.icons.filled.PlayArrow
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.ExtendedFloatingActionButton
import androidx.compose.material3.Icon
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateListOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import ru.officestudio.app.Files
import ru.officestudio.app.JobState
import ru.officestudio.app.Jobs
import ru.officestudio.app.MainActivity
import ru.officestudio.core.Catalog
import ru.officestudio.core.PKind
import java.io.File

@Composable
fun ToolScreen(s: Screen.Tool) {
    val c = LocalContext.current
    val t = Catalog.toolMap[s.id] ?: return
    val g = Catalog.groupMap[t.group]
    val col = Color(g?.color ?: 0xFF6366F1.toInt()).let { if (isDark() && it == Color(0xFF111827)) Color(0xFFE5E7EB) else it }
    val files = remember(s) { mutableStateListOf<File>().apply { addAll(s.files.filter { f -> t.accepts(f.extension) || t.inputs.isEmpty() }) } }
    val skipped = remember(s) { s.files.count { f -> !(t.accepts(f.extension) || t.inputs.isEmpty()) } }
    val values = remember(s) {
        val base = t.params.associate { it.key to it.default }.toMutableMap()
        base.putAll(s.params.filterKeys { !it.startsWith("__") })
        // своя просьба с главного экрана
        s.params["__request"]?.let { req ->
            if (t.params.any { it.key == "prompt" } && base["prompt"].isNullOrBlank()) base["prompt"] = req
            if (t.id == "ai_text" && !s.params.containsKey("task")) base["task"] = "Своя просьба"
            if (t.params.any { it.key == "text" } && base["text"].isNullOrBlank() && t.group in setOf("qr", "lang")) base["text"] = req.substringAfter(':', req).trim()
        }
        paramState(base)
    }
    var job by remember(s) { mutableStateOf<JobState?>(null) }
    var confirm by remember { mutableStateOf(false) }
    val pick = rememberFilePicker { got ->
        val ok = got.filter { t.accepts(it.extension) || t.inputs.isEmpty() }
        if (ok.size < got.size) toast(c, "Не подходит для этой функции: ${got.size - ok.size} файл(ов)")
        if (!t.multi) { files.clear(); files.addAll(ok.take(1)) } else files.addAll(ok)
        // функции со своим окном — открываем окно с файлом
        if (t.screen != null && files.isNotEmpty()) Nav.replace(when (t.id) {
            "pdf_editor" -> Screen.PdfEdit(files[0]); "pdf_fill" -> Screen.PdfForm(files[0]); "ebook_reader" -> Screen.Reader(files[0]); else -> Screen.Tool(t.id, files.toList())
        })
    }

    fun start() {
        if (t.needsFiles && files.size < t.minFiles) { toast(c, if (t.minFiles > 1) "Нужно файлов: не меньше ${t.minFiles}" else "Добавьте файл"); return }
        val p = values.toMap()
        job = Jobs.start(c, t, files.toList(), p) { st ->
            if (st.status.value == "ok") {
                if (t.id == "share") { c.startActivity(Files.shareIntent(c, st.results)); Nav.back() }
                else {
                    if (t.id == "print_file") st.results.firstOrNull()?.let { printPdf(c, it) }
                    if (Nav.current === s) Nav.replace(Screen.Result(st, t.title, st.results, st.notes, t.id))
                }
            }
        }
    }

    LaunchedEffect(s) {
        if (skipped > 0) toast(c, "Файлы другого типа не добавлены: $skipped")
        if (s.autoRun && files.size >= t.minFiles) { if (t.confirm.isNotEmpty()) confirm = true else start() }
    }

    Box(Modifier.fillMaxSize().imePadding()) {
        LazyColumn(contentPadding = PaddingValues(start = 16.dp, end = 16.dp, bottom = 120.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
            item { TopBar(t.title, g?.title, actions = {}) }
            item {
                GlassCard(Modifier.fillMaxWidth(), radius = 26.dp) {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        EmojiBadge(t.emoji, col, 52.dp)
                        Text(t.desc, style = MaterialTheme.typography.bodyMedium, modifier = Modifier.padding(start = 14.dp).weight(1f))
                    }
                }
            }
            if (t.needsFiles || t.inputs.isNotEmpty() || t.id in setOf("archive_make", "file_encrypt", "cloud_save", "share", "files_rename", "files_dupes", "files_sort")) {
                item {
                    SectionTitle(if (t.multi) "Файлы · ${files.size}" else "Файл", trailing = {
                        TextButton(onClick = { pick(mimeTypes(t.inputs)) }) { Icon(Icons.Default.Add, null); Spacer(Modifier.width(4.dp)); Text("Добавить") }
                    })
                }
                if (files.isEmpty()) item {
                    GlassCard(Modifier.fillMaxWidth(), onClick = { pick(mimeTypes(t.inputs)) }) {
                        Column(Modifier.fillMaxWidth().padding(vertical = 10.dp), horizontalAlignment = Alignment.CenterHorizontally) {
                            Text("📂", style = MaterialTheme.typography.headlineMedium)
                            Text("Нажмите, чтобы выбрать " + if (t.multi) "файлы" else "файл", style = MaterialTheme.typography.titleSmall, modifier = Modifier.padding(top = 6.dp))
                            if (t.inputs.isNotEmpty()) Text(t.inputs.sorted().joinToString(", ") { it.uppercase() }, style = MaterialTheme.typography.bodySmall,
                                color = MaterialTheme.colorScheme.onSurfaceVariant, modifier = Modifier.padding(top = 4.dp))
                        }
                    }
                }
                itemsIndexed(files.toList(), key = { _, f -> f.path }) { i, f ->
                    val order = t.id in setOf("pdf_merge", "images_to_pdf", "img_collage", "data_merge", "compare_docs", "compare_sheets", "mail_merge")
                    FileRow(f, onRemove = { files.remove(f) },
                        onUp = if (order && i > 0) ({ files.add(i - 1, files.removeAt(i)) }) else null,
                        onDown = if (order && i < files.size - 1) ({ files.add(i + 1, files.removeAt(i)) }) else null)
                }
            }
            if (t.params.isNotEmpty()) {
                item { SectionTitle("Настройки") }
                item { GlassCard(Modifier.fillMaxWidth()) { ParamsForm(t.params, values) } }
            }
            job?.let { j -> item { JobCard(j) } }
        }
        val running = job?.status?.value == "run"
        Box(Modifier.align(Alignment.BottomEnd).navigationBarsPadding().padding(16.dp)) {
            if (running) ExtendedFloatingActionButton(onClick = { job?.let { Jobs.cancel(it) } }, shape = RoundedCornerShape(20.dp),
                containerColor = MaterialTheme.colorScheme.errorContainer, icon = { Icon(Icons.Default.Cancel, null) }, text = { Text("Остановить") })
            else ExtendedFloatingActionButton(onClick = { if (t.confirm.isNotEmpty()) confirm = true else start() }, shape = RoundedCornerShape(20.dp),
                containerColor = MaterialTheme.colorScheme.primary, contentColor = MaterialTheme.colorScheme.onPrimary,
                icon = { Icon(Icons.Default.PlayArrow, null) }, text = { Text(if (job?.status?.value == "error") "Ещё раз" else "Запустить") })
        }
    }
    if (confirm) AlertDialog(onDismissRequest = { confirm = false }, title = { Text(t.title) }, text = { Text(t.confirm) },
        confirmButton = { TextButton({ confirm = false; start() }) { Text("Да, выполнить") } }, dismissButton = { TextButton({ confirm = false }) { Text("Отмена") } })
}

@Composable
fun JobCard(j: JobState) {
    val p by animateFloatAsState(j.progress.value, label = "p")
    GlassCard(Modifier.fillMaxWidth()) {
        when (j.status.value) {
            "run" -> {
                Text("Выполняю…", style = MaterialTheme.typography.titleSmall)
                if (j.stage.value.isNotEmpty()) Text(j.stage.value, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant, maxLines = 1)
                Spacer(Modifier.height(10.dp))
                if (p <= 0.001f) LinearProgressIndicator(Modifier.fillMaxWidth().height(8.dp).clip(RoundedCornerShape(4.dp)))
                else LinearProgressIndicator(progress = { p }, modifier = Modifier.fillMaxWidth().height(8.dp).clip(RoundedCornerShape(4.dp)))
                Text("${(p * 100).toInt()}%", style = MaterialTheme.typography.labelSmall, modifier = Modifier.padding(top = 4.dp))
            }
            "error" -> {
                Text("Не получилось", style = MaterialTheme.typography.titleSmall, color = MaterialTheme.colorScheme.error)
                SelectionContainer { Text(j.error.value, style = MaterialTheme.typography.bodyMedium, modifier = Modifier.padding(top = 4.dp)) }
            }
            "cancel" -> Text("Остановлено", style = MaterialTheme.typography.titleSmall)
            else -> Text("Готово", style = MaterialTheme.typography.titleSmall, color = Palette.Green)
        }
    }
}

/** Плашка «идут задачи» поверх всех экранов. */
@Composable
fun JobsPill() {
    val running = Jobs.list.filter { it.status.value == "run" }
    val onQueue = Nav.current is Screen.Queue || Nav.current is Screen.Tool
    AnimatedVisibility(running.isNotEmpty() && !onQueue, modifier = Modifier.fillMaxSize()) {
        Box(Modifier.fillMaxSize()) {
            val j = running.firstOrNull() ?: return@Box
            Row(Modifier.align(Alignment.TopCenter).padding(top = 56.dp).clip(RoundedCornerShape(50)).background(MaterialTheme.colorScheme.inverseSurface)
                .padding(horizontal = 14.dp, vertical = 8.dp).let { m -> m }, verticalAlignment = Alignment.CenterVertically) {
                androidx.compose.material3.CircularProgressIndicator(progress = { j.progress.value }, modifier = Modifier.size(18.dp), strokeWidth = 2.dp, color = MaterialTheme.colorScheme.inversePrimary)
                Text(" ${j.tool.title}" + if (running.size > 1) " и ещё ${running.size - 1}" else "", color = MaterialTheme.colorScheme.inverseOnSurface,
                    style = MaterialTheme.typography.labelLarge, fontWeight = FontWeight.Medium, modifier = Modifier.padding(start = 6.dp))
                OutlinedButton(onClick = { Nav.go(Screen.Queue) }, modifier = Modifier.padding(start = 8.dp).height(30.dp), contentPadding = PaddingValues(horizontal = 10.dp)) {
                    Text("Очередь", color = MaterialTheme.colorScheme.inverseOnSurface, style = MaterialTheme.typography.labelSmall)
                }
            }
        }
    }
}

/** Печать PDF через систему (принтер, PDF, облачная печать). */
fun printPdf(c: Context, f: File) {
    val act = MainActivity.current ?: return
    val pm = act.getSystemService(Context.PRINT_SERVICE) as PrintManager
    val adapter = object : android.print.PrintDocumentAdapter() {
        override fun onLayout(old: PrintAttributes?, new: PrintAttributes?, cancel: android.os.CancellationSignal?, cb: LayoutResultCallback, extras: android.os.Bundle?) {
            if (cancel?.isCanceled == true) { cb.onLayoutCancelled(); return }
            cb.onLayoutFinished(android.print.PrintDocumentInfo.Builder(f.name).setContentType(android.print.PrintDocumentInfo.CONTENT_TYPE_DOCUMENT).build(), true)
        }
        override fun onWrite(pages: Array<out android.print.PageRange>?, dest: android.os.ParcelFileDescriptor, cancel: android.os.CancellationSignal?, cb: WriteResultCallback) {
            try {
                f.inputStream().use { i -> java.io.FileOutputStream(dest.fileDescriptor).use { o -> i.copyTo(o) } }
                cb.onWriteFinished(arrayOf(android.print.PageRange.ALL_PAGES))
            } catch (e: Exception) { cb.onWriteFailed(e.message) }
        }
    }
    pm.print(f.nameWithoutExtension, adapter, PrintAttributes.Builder().setMediaSize(PrintAttributes.MediaSize.ISO_A4).build())
}

