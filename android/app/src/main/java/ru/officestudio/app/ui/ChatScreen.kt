package ru.officestudio.app.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.selection.SelectionContainer
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.Send
import androidx.compose.material.icons.filled.AttachFile
import androidx.compose.material.icons.filled.Close
import androidx.compose.material.icons.filled.DeleteSweep
import androidx.compose.material.icons.filled.Stop
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateListOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import ru.officestudio.app.Files
import ru.officestudio.app.History
import ru.officestudio.app.ai.Ai
import ru.officestudio.app.ai.LocalAi
import ru.officestudio.app.tools.Conv
import ru.officestudio.core.Doc
import java.io.File

private class Msg(val role: String, text: String) { val text = mutableStateOf(text) }
private val chat = mutableStateListOf<Msg>()
private val chatFiles = mutableStateListOf<File>()

/** Для снимков экрана магазина: показать готовый диалог. */
internal fun showChatExample(turns: List<Pair<String, String>>, files: List<File> = emptyList()) {
    chat.clear(); chatFiles.clear(); chatFiles.addAll(files)
    turns.forEach { (r, t) -> chat += Msg(r, t) }
}

@Composable
fun ChatScreen(files: List<File>) {
    val c = LocalContext.current
    val scope = rememberCoroutineScope()
    var input by remember { mutableStateOf("") }
    var job by remember { mutableStateOf<Job?>(null) }
    val list = rememberLazyListState()
    LaunchedEffect(files) { files.forEach { if (it !in chatFiles) chatFiles += it } }
    val pick = rememberFilePicker { chatFiles.addAll(it) }
    LaunchedEffect(chat.size) { if (chat.isNotEmpty()) list.animateScrollToItem(chat.size - 1) }

    fun send(textIn: String) {
        val text = textIn.trim(); if (text.isEmpty() || job != null) return
        input = ""
        val history = chat.filter { it.text.value.isNotBlank() }.takeLast(8).map { it.role to it.text.value }
        chat += Msg("user", text)
        val ans = Msg("assistant", ""); chat += ans
        job = scope.launch {
            val context = withContext(Dispatchers.IO) {
                chatFiles.joinToString("\n\n") { f -> "Файл «${f.name}»:\n" + runCatching { Conv.text(c, f) }.getOrDefault("(не удалось прочитать)").take(12000 / chatFiles.size.coerceAtLeast(1)) }
            }
            val sys = "Ты — ИИ-помощник в программе Office Studio на телефоне. Отвечай по-русски, понятно и по делу. Если просят документ — пиши готовый текст." +
                if (context.isNotBlank()) "\n\nПользователь приложил файлы:\n$context" else ""
            val buf = StringBuilder()
            runCatching {
                Ai.ask(c, sys, text, maxTokens = 1500, temp = 0.6f, history = history) { piece ->
                    buf.append(piece); val shown = LocalAi.clean(buf.toString())
                    scope.launch(Dispatchers.Main) { ans.text.value = shown }
                }
            }.onSuccess { ans.text.value = it.ifBlank { LocalAi.clean(buf.toString()) } }
                .onFailure { ans.text.value = if (buf.isNotEmpty()) LocalAi.clean(buf.toString()) + "\n\n(остановлено)" else "⚠ ${it.message}" }
            job = null
        }
    }

    Column(Modifier.fillMaxSize().imePadding()) {
        TopBar("Чат с ИИ", Ai.status(c)) {
            IconButton({ chat.clear(); chatFiles.clear() }) { Icon(Icons.Default.DeleteSweep, "Новый чат") }
        }
        if (chatFiles.isNotEmpty()) LazyRow(contentPadding = PaddingValues(horizontal = 16.dp), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            items(chatFiles.toList(), key = { it.path }) { f ->
                Row(Modifier.clip(RoundedCornerShape(12.dp)).background(MaterialTheme.colorScheme.surfaceVariant).padding(start = 8.dp), verticalAlignment = Alignment.CenterVertically) {
                    Text(Files.icon(f.extension) + " " + f.name, maxLines = 1, overflow = TextOverflow.Ellipsis, style = MaterialTheme.typography.bodySmall, modifier = Modifier.widthIn(max = 180.dp))
                    IconButton({ chatFiles.remove(f) }, Modifier.size(30.dp)) { Icon(Icons.Default.Close, "Убрать", Modifier.size(16.dp)) }
                }
            }
        }
        LazyColumn(Modifier.weight(1f), state = list, contentPadding = PaddingValues(16.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
            if (chat.isEmpty()) item {
                Column {
                    Empty("💬", "Спросите что угодно", "ИИ работает прямо на телефоне. Приложите документ — и спросите по нему.")
                    androidx.compose.foundation.layout.FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                        for (q in listOf("Составь письмо о переносе встречи на понедельник", "Объясни простыми словами, что такое НДС", "Придумай 5 названий для кофейни", "Перескажи приложенный файл"))
                            Pill(q) { send(q) }
                    }
                }
            }
            itemsIndexed(chat.toList()) { _, m -> Bubble(m) }
        }
        Surface(Modifier.fillMaxWidth(), color = MaterialTheme.colorScheme.surface, shadowElevation = 10.dp) {
            Row(Modifier.navigationBarsPadding().padding(10.dp), verticalAlignment = Alignment.Bottom) {
                IconButton({ pick(arrayOf("*/*")) }) { Icon(Icons.Default.AttachFile, "Приложить файл") }
                OutlinedTextField(input, { input = it }, Modifier.weight(1f), placeholder = { Text("Сообщение…") }, maxLines = 6, shape = RoundedCornerShape(20.dp))
                Spacer(Modifier.size(6.dp))
                val running = job != null
                Box(Modifier.size(52.dp).clip(RoundedCornerShape(18.dp)).background(if (running) Palette.Red else MaterialTheme.colorScheme.primary), contentAlignment = Alignment.Center) {
                    IconButton({ if (running) { LocalAi.stop(); job?.cancel(); job = null } else send(input) }) {
                        Icon(if (running) Icons.Default.Stop else Icons.AutoMirrored.Filled.Send, if (running) "Стоп" else "Отправить", tint = Color.White)
                    }
                }
            }
        }
    }
}

@Composable
private fun Bubble(m: Msg) {
    val c = LocalContext.current
    val me = m.role == "user"
    var menu by remember { mutableStateOf(false) }
    Row(Modifier.fillMaxWidth(), horizontalArrangement = if (me) Arrangement.End else Arrangement.Start) {
        Box {
            Surface(shape = RoundedCornerShape(20.dp, 20.dp, if (me) 6.dp else 20.dp, if (me) 20.dp else 6.dp),
                color = if (me) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.surface, shadowElevation = if (me) 0.dp else 2.dp,
                modifier = Modifier.widthIn(max = 320.dp)) {
                Column(Modifier.padding(horizontal = 14.dp, vertical = 10.dp)) {
                    val t = m.text.value
                    if (t.isEmpty()) Text("Думаю…", color = MaterialTheme.colorScheme.onSurfaceVariant)
                    else SelectionContainer { Text(t, color = if (me) MaterialTheme.colorScheme.onPrimary else MaterialTheme.colorScheme.onSurface) }
                    if (!me && t.length > 20) Row {
                        TextButton({ copyText(c, t) }) { Text("Копировать") }
                        TextButton({ menu = true }) { Text("Сохранить…") }
                    }
                }
            }
            DropdownMenu(menu, { menu = false }) {
                for ((e, n) in listOf("docx" to "В Word", "pdf" to "В PDF", "txt" to "В TXT")) DropdownMenuItem(text = { Text(n) }, onClick = {
                    menu = false
                    val f = Files.unique(Files.newOutDir(c, "ai_chat"), m.text.value.lineSequence().first().take(40).ifBlank { "Ответ ИИ" }, e)
                    runCatching { Conv.writeDoc(Doc.fromText(m.text.value, markdown = true), f) }.onSuccess {
                        History.addFile(c, "ai_chat", f); Nav.go(Screen.Result(null, "Ответ ИИ", listOf(f), "", "ai_chat"))
                    }.onFailure { toast(c, "Не сохранилось: ${it.message}") }
                })
            }
        }
    }
}
