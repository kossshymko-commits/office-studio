package ru.officestudio.app.ui

import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.selection.SelectionContainer
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.ContentCopy
import androidx.compose.material.icons.filled.Download
import androidx.compose.material.icons.filled.MoreVert
import androidx.compose.material.icons.filled.Share
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.ExtendedFloatingActionButton
import androidx.compose.material3.FilledTonalButton
import androidx.compose.material3.FloatingActionButton
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import ru.officestudio.app.Ads
import ru.officestudio.app.Files
import ru.officestudio.app.MainActivity
import ru.officestudio.app.Prefs
import ru.officestudio.core.Catalog
import java.io.File

private val NEXT = mapOf(
    "pdf" to listOf("pdf_compress", "pdf_protect", "stamp_pages", "pdf_merge", "pdf_numbers", "pdf_watermark", "ocr", "ai_text", "print_file", "cloud_save"),
    "docx" to listOf("office_to_pdf", "spell_check", "doc_translate", "slides_from_doc", "ai_text", "gost_check", "sign_word", "cloud_save"),
    "xlsx" to listOf("office_to_pdf", "sheet_chart", "sheet_pivot", "data_clean", "slides_from_table", "cloud_save"),
    "pptx" to listOf("slides_export", "office_to_pdf", "doc_translate", "cloud_save"),
    "jpg" to listOf("images_to_pdf", "img_compress", "ocr", "img_bg_remove", "img_resize", "qr_read"),
    "png" to listOf("images_to_pdf", "img_compress", "ocr", "img_convert"),
    "txt" to listOf("txt_to_word", "ai_text", "tts", "doc_translate"),
    "mp4" to listOf("media_compress", "media_audio", "audio_transcribe", "media_gif"),
    "m4a" to listOf("audio_transcribe", "media_trim", "media_convert"),
    "wav" to listOf("audio_transcribe", "media_convert"),
)

fun saveAll(c: Context, files: List<File>, scope: kotlinx.coroutines.CoroutineScope) {
    val doSave = {
        scope.launch {
            val r = withContext(Dispatchers.IO) { files.map { f -> runCatching { Files.saveToDownloads(c, f) } } }
            val ok = r.count { it.isSuccess }
            toast(c, if (ok == files.size) "Сохранено в «Загрузки/Office Studio» (${ok})" else "Сохранено $ok из ${files.size}: ${r.firstOrNull { it.isFailure }?.exceptionOrNull()?.message ?: ""}")
        }
        Unit
    }
    val act = MainActivity.current
    if (act != null && !Prefs.noAds) Ads.showThen(act) { doSave() } else doSave()
}

fun copyText(c: Context, text: String) {
    (c.getSystemService(Context.CLIPBOARD_SERVICE) as ClipboardManager).setPrimaryClip(ClipData.newPlainText("Office Studio", text))
    toast(c, "Скопировано")
}

fun openInApp(f: File): Boolean {
    when (f.extension.lowercase()) {
        "docx", "odt", "rtf", "txt", "md" -> Nav.go(Screen.Doc(f))
        "xlsx", "ods", "csv" -> Nav.go(Screen.Sheet(f))
        "pptx", "odp" -> Nav.go(Screen.Deck(f))
        "pdf" -> Nav.go(Screen.Reader(f))
        "epub", "fb2" -> Nav.go(Screen.Reader(f))
        else -> return false
    }
    return true
}

@Composable
fun ResultScreen(s: Screen.Result) {
    val c = LocalContext.current
    val scope = rememberCoroutineScope()
    val files = remember(s) { s.files.filter { it.exists() } }
    Box(Modifier.fillMaxSize()) {
        LazyColumn(contentPadding = PaddingValues(start = 16.dp, end = 16.dp, bottom = 120.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
            item { TopBar("Готово", s.title) }
            item {
                GlassCard(Modifier.fillMaxWidth(), radius = 28.dp) {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        GroupAnim("check", Palette.Green, Modifier.size(64.dp))
                        Column(Modifier.padding(start = 12.dp).weight(1f)) {
                            Text(if (files.isEmpty()) "Результат ниже" else "${files.size} ${plural(files.size, "файл", "файла", "файлов")} готово", style = MaterialTheme.typography.titleLarge)
                            Text(if (files.isEmpty()) "Текст можно скопировать" else "Откройте, отправьте или сохраните в «Загрузки»", style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                        }
                    }
                }
            }
            if (files.isNotEmpty()) item { SendCard(files, scope) }
            if (s.notes.isNotBlank()) item {
                GlassCard(Modifier.fillMaxWidth()) {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Text("Итог", style = MaterialTheme.typography.titleSmall, modifier = Modifier.weight(1f))
                        IconButton({ copyText(c, s.notes) }) { Icon(Icons.Default.ContentCopy, "Копировать") }
                    }
                    SelectionContainer { Text(s.notes, style = MaterialTheme.typography.bodyMedium) }
                }
            }
            items(files.take(300), key = { it.path }) { f -> ResultFile(f, scope) }
            if (files.size > 300) item { Text("И ещё ${files.size - 300} файлов — они сохранятся кнопкой «Сохранить всё».", style = MaterialTheme.typography.bodySmall) }
            val ext = files.firstOrNull()?.extension?.lowercase()
            val next = NEXT[if (ext == "jpeg") "jpg" else ext].orEmpty().mapNotNull { Catalog.toolMap[it] }.filter { it.id != s.toolId }
            if (next.isNotEmpty()) {
                item { SectionTitle("Что дальше") }
                item {
                    FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                        next.forEach { t -> Pill("${t.emoji} ${t.title}") { Nav.openTool(t.id, files.filter { t.accepts(it.extension) }) } }
                    }
                }
            }
        }
        if (files.isNotEmpty()) Row(Modifier.align(Alignment.BottomEnd).navigationBarsPadding().padding(16.dp), verticalAlignment = Alignment.CenterVertically) {
            FloatingActionButton(onClick = { c.startActivity(Files.shareIntent(c, files)) }, shape = RoundedCornerShape(18.dp), containerColor = MaterialTheme.colorScheme.surface) {
                Icon(Icons.Default.Share, "Отправить")
            }
            Spacer(Modifier.width(12.dp))
            ExtendedFloatingActionButton(onClick = { saveAll(c, files, scope) }, shape = RoundedCornerShape(20.dp),
                containerColor = MaterialTheme.colorScheme.primary, contentColor = MaterialTheme.colorScheme.onPrimary,
                icon = { Icon(Icons.Default.Download, null) }, text = { Text(if (files.size == 1) "Сохранить" else "Сохранить всё") })
        }
    }
}

@Composable
fun ResultFile(f: File, scope: kotlinx.coroutines.CoroutineScope) {
    val c = LocalContext.current
    var menu by remember { mutableStateOf(false) }
    GlassCard(Modifier.fillMaxWidth(), radius = 22.dp, pad = 12.dp) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            FileThumb(f, 64.dp, 14.dp)
            Column(Modifier.weight(1f).padding(horizontal = 12.dp)) {
                Text(f.name, style = MaterialTheme.typography.titleSmall, maxLines = 2, overflow = TextOverflow.Ellipsis)
                Text("${f.extension.uppercase()} · ${Files.size(f.length())}", style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
            }
            Box {
                IconButton({ menu = true }) { Icon(Icons.Default.MoreVert, "Ещё") }
                DropdownMenu(menu, { menu = false }) {
                    DropdownMenuItem(text = { Text("Открыть в Office Studio") }, onClick = { menu = false; if (!openInApp(f)) toast(c, "Этот файл откройте в другом приложении") })
                    DropdownMenuItem(text = { Text("Сохранить в «Загрузки»") }, onClick = { menu = false; saveAll(c, listOf(f), scope) })
                    if (f.extension.lowercase() in setOf("pdf", "docx", "xlsx", "pptx", "txt", "jpg", "png", "odt"))
                        DropdownMenuItem(text = { Text("Печать") }, onClick = { menu = false; if (f.extension.lowercase() == "pdf") printPdf(c, f) else Nav.openTool("print_file", listOf(f), autoRun = true) })
                    for ((k, n) in Files.TARGETS) DropdownMenuItem(text = { Text("Отправить: $n") }, onClick = { menu = false; Files.sendTo(c, listOf(f), k) })
                    DropdownMenuItem(text = { Text("В Яндекс Диск") }, onClick = { menu = false; Nav.openTool("cloud_save", listOf(f)) })
                    DropdownMenuItem(text = { Text("Другие функции") }, onClick = { menu = false; Nav.home(); Nav.incoming.value = listOf(f) })
                }
            }
        }
        Row(Modifier.fillMaxWidth().padding(top = 10.dp), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            FilledTonalButton(onClick = { runCatching { c.startActivity(Files.openIntent(c, f)) }.onFailure { if (!openInApp(f)) toast(c, "Нет приложения, чтобы открыть .${f.extension}") } },
                modifier = Modifier.weight(1f), shape = RoundedCornerShape(14.dp), contentPadding = PaddingValues(horizontal = 6.dp)) { Text("Открыть") }
            FilledTonalButton(onClick = { c.startActivity(Files.shareIntent(c, listOf(f))) }, modifier = Modifier.weight(1f), shape = RoundedCornerShape(14.dp), contentPadding = PaddingValues(horizontal = 6.dp)) { Text("Поделиться") }
            FilledTonalButton(onClick = { saveAll(c, listOf(f), scope) }, modifier = Modifier.weight(1f), shape = RoundedCornerShape(14.dp), contentPadding = PaddingValues(horizontal = 6.dp)) { Text("Скачать") }
        }
        Spacer(Modifier.height(2.dp))
    }
}

/** Отправить и сохранить: на телефон, в свою папку, почта, мессенджеры, облако. */
@Composable
fun SendCard(files: List<File>, scope: kotlinx.coroutines.CoroutineScope) {
    val c = LocalContext.current
    val one = files.singleOrNull()
    val saveAs = androidx.activity.compose.rememberLauncherForActivityResult(androidx.activity.result.contract.ActivityResultContracts.CreateDocument("*/*")) { uri ->
        if (uri != null && one != null) scope.launch {
            val r = withContext(Dispatchers.IO) { runCatching { Files.writeTo(c, one, uri) } }
            toast(c, if (r.isSuccess) "Сохранено" else "Не сохранилось: ${r.exceptionOrNull()?.message}")
        }
    }
    GlassCard(Modifier.fillMaxWidth()) {
        Text("Отправить или сохранить", style = MaterialTheme.typography.titleSmall)
        Spacer(Modifier.height(8.dp))
        FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            Pill("📱 На телефон", Palette.Green) { saveAll(c, files, scope) }
            if (one != null) Pill("📂 В папку…", Palette.Green) { saveAs.launch(one.name) }
            for ((k, n) in Files.TARGETS) Pill(n) { Files.sendTo(c, files, k) }
            Pill("☁ Яндекс Диск", Palette.Cyan) { Nav.openTool("cloud_save", files) }
            Pill("⋯ Другое") { c.startActivity(Files.shareIntent(c, files)) }
        }
    }
}
