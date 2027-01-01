package ru.officestudio.app.ui

import androidx.activity.compose.BackHandler
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.pager.HorizontalPager
import androidx.compose.foundation.pager.rememberPagerState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Add
import androidx.compose.material.icons.filled.AutoAwesome
import androidx.compose.material.icons.filled.ContentCopy
import androidx.compose.material.icons.filled.Delete
import androidx.compose.material.icons.filled.KeyboardArrowDown
import androidx.compose.material.icons.filled.KeyboardArrowUp
import androidx.compose.material.icons.filled.PlayArrow
import androidx.compose.material.icons.filled.Save
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.FloatingActionButton
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.produceState
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.ImageBitmap
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import androidx.compose.ui.window.Dialog
import androidx.compose.ui.window.DialogProperties
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import ru.officestudio.app.Files
import ru.officestudio.app.History
import ru.officestudio.app.ai.Ai
import ru.officestudio.app.engine.Render
import ru.officestudio.app.tools.Conv
import ru.officestudio.core.Deck
import ru.officestudio.core.Extract
import ru.officestudio.core.Slide
import java.io.File

@Composable
fun DeckEditor(file: File?) {
    val c = LocalContext.current
    val scope = rememberCoroutineScope()
    var deck by remember { mutableStateOf<Deck?>(null) }
    var ver by remember { mutableIntStateOf(0) }
    var editing by remember { mutableStateOf<Int?>(null) }
    var dirty by remember { mutableStateOf(false) }
    var title by remember { mutableStateOf(file?.nameWithoutExtension ?: "Новая презентация") }
    var saveMenu by remember { mutableStateOf(false) }
    var aiOpen by remember { mutableStateOf(false) }
    var aiBusy by remember { mutableStateOf(false) }
    var play by remember { mutableStateOf(false) }
    var askLeave by remember { mutableStateOf(false) }

    LaunchedEffect(file) {
        deck = withContext(Dispatchers.IO) { runCatching { if (file == null) Deck(mutableListOf(Slide(title = "Название презентации", bullets = mutableListOf("Подзаголовок")))) else Extract.deck(file) }
            .getOrElse { toast(c, "Не удалось открыть: ${it.message}"); Deck(mutableListOf(Slide(title = ""))) } }
    }
    fun save(ext: String) {
        val d = deck ?: return
        d.title = title
        scope.launch {
            val r = withContext(Dispatchers.IO) { runCatching { val f = Files.unique(Files.newOutDir(c, "slides_editor"), title.ifBlank { "Презентация" }, ext); Conv.writeDeck(d, f); f } }
            r.onSuccess { f -> dirty = false; History.addFile(c, "slides_editor", f); Nav.go(Screen.Result(null, "Презентация сохранена", listOf(f), "", "slides_editor")) }
                .onFailure { toast(c, "Не сохранилось: ${it.message}") }
        }
    }
    BackHandler(dirty) { askLeave = true }
    val d = deck
    ver.hashCode()

    Box(Modifier.fillMaxSize().imePadding()) {
        Column(Modifier.fillMaxSize()) {
            TopBar(title, if (dirty) "Есть несохранённые изменения" else "${d?.slides?.size ?: 0} ${plural(d?.slides?.size ?: 0, "слайд", "слайда", "слайдов")}", onBack = { if (dirty) askLeave = true else Nav.back() }) {
                IconButton({ if ((d?.slides?.size ?: 0) > 0) play = true }) { Icon(Icons.Default.PlayArrow, "Показ") }
                Box {
                    IconButton({ saveMenu = true }) { Icon(Icons.Default.Save, "Сохранить") }
                    DropdownMenu(saveMenu, { saveMenu = false }) {
                        for ((e, n) in listOf("pptx" to "PowerPoint (PPTX)", "pdf" to "PDF", "docx" to "Word (текст слайдов)"))
                            DropdownMenuItem(text = { Text(n) }, onClick = { saveMenu = false; save(e) })
                    }
                }
            }
            if (d == null) { Box(Modifier.fillMaxSize(), contentAlignment = Alignment.Center) { androidx.compose.material3.CircularProgressIndicator() }; return@Column }
            LazyRow(Modifier.padding(vertical = 4.dp), contentPadding = PaddingValues(horizontal = 16.dp), horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                itemsIndexed(Deck.THEMES) { i, th ->
                    Column(horizontalAlignment = Alignment.CenterHorizontally, modifier = Modifier.clickable { d.theme = i; ver++; dirty = true }) {
                        Box(Modifier.size(48.dp, 30.dp).clip(RoundedCornerShape(8.dp)).background(Color(0xFF000000 or th.bg.toLong()))
                            .border(if (d.theme == i) 2.dp else 0.dp, MaterialTheme.colorScheme.primary, RoundedCornerShape(8.dp))) {
                            Box(Modifier.padding(6.dp).size(18.dp, 4.dp).background(Color(0xFF000000 or th.accent.toLong())))
                        }
                        Text(th.name, style = MaterialTheme.typography.labelSmall)
                    }
                }
            }
            LazyColumn(contentPadding = PaddingValues(16.dp, 8.dp, 16.dp, 140.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
                itemsIndexed(d.slides, key = { _, s -> System.identityHashCode(s) }) { i, s ->
                    GlassCard(Modifier.fillMaxWidth(), radius = 20.dp, pad = 10.dp) {
                        SlidePreview(s, d, i, ver, Modifier.fillMaxWidth().clickable { editing = i })
                        Row(verticalAlignment = Alignment.CenterVertically) {
                            Text("Слайд ${i + 1}", style = MaterialTheme.typography.labelLarge, modifier = Modifier.weight(1f).padding(start = 6.dp))
                            IconButton({ if (i > 0) { d.slides.add(i - 1, d.slides.removeAt(i)); ver++; dirty = true } }) { Icon(Icons.Default.KeyboardArrowUp, "Выше") }
                            IconButton({ if (i < d.slides.size - 1) { d.slides.add(i + 1, d.slides.removeAt(i)); ver++; dirty = true } }) { Icon(Icons.Default.KeyboardArrowDown, "Ниже") }
                            IconButton({ d.slides.add(i + 1, Slide(s.title, s.bullets.toMutableList(), s.image, s.imageExt, s.notes)); ver++; dirty = true }) { Icon(Icons.Default.ContentCopy, "Копия") }
                            IconButton({ d.slides.removeAt(i); ver++; dirty = true }) { Icon(Icons.Default.Delete, "Удалить") }
                        }
                    }
                }
            }
        }
        Row(Modifier.align(Alignment.BottomEnd).navigationBarsPadding().padding(16.dp)) {
            FloatingActionButton({ aiOpen = true }, shape = RoundedCornerShape(18.dp), containerColor = MaterialTheme.colorScheme.tertiaryContainer) {
                if (aiBusy) androidx.compose.material3.CircularProgressIndicator(Modifier.size(22.dp), strokeWidth = 2.dp) else Icon(Icons.Default.AutoAwesome, "ИИ")
            }
            Spacer(Modifier.width(12.dp))
            FloatingActionButton({ d?.let { it.slides += Slide(title = "Новый слайд"); ver++; dirty = true; editing = it.slides.size - 1 } }, shape = RoundedCornerShape(18.dp),
                containerColor = MaterialTheme.colorScheme.primary) { Icon(Icons.Default.Add, "Слайд", tint = MaterialTheme.colorScheme.onPrimary) }
        }
    }

    val ei = editing
    if (d != null && ei != null && ei < d.slides.size) {
        val s = d.slides[ei]
        var t by remember(ei) { mutableStateOf(s.title) }
        var b by remember(ei) { mutableStateOf(s.bullets.joinToString("\n")) }
        var n by remember(ei) { mutableStateOf(s.notes) }
        var img by remember(ei) { mutableStateOf(s.image) }
        val pick = rememberFilePicker { fs -> fs.firstOrNull()?.let { f -> img = f.readBytes(); s.imageExt = if (f.extension.lowercase() == "png") "png" else "jpeg" } }
        AlertDialog(onDismissRequest = { editing = null }, title = { Text("Слайд ${ei + 1}") }, text = {
            Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                OutlinedTextField(t, { t = it }, Modifier.fillMaxWidth(), label = { Text("Заголовок") }, shape = RoundedCornerShape(12.dp))
                OutlinedTextField(b, { b = it }, Modifier.fillMaxWidth(), label = { Text("Пункты (каждый с новой строки)") }, minLines = 4, shape = RoundedCornerShape(12.dp))
                OutlinedTextField(n, { n = it }, Modifier.fillMaxWidth(), label = { Text("Заметки докладчика") }, minLines = 2, shape = RoundedCornerShape(12.dp))
                Row {
                    TextButton({ pick(arrayOf("image/jpeg", "image/png")) }) { Text(if (img == null) "Добавить картинку" else "Заменить картинку") }
                    if (img != null) TextButton({ img = null }) { Text("Убрать") }
                }
            }
        }, confirmButton = {
            TextButton({ s.title = t; s.bullets.clear(); s.bullets += b.lines().map { it.trim() }.filter { it.isNotEmpty() }; s.notes = n; s.image = img; editing = null; ver++; dirty = true }) { Text("Готово") }
        }, dismissButton = { TextButton({ editing = null }) { Text("Отмена") } })
    }

    if (aiOpen && d != null) {
        var topic by remember { mutableStateOf("") }
        var count by remember { mutableStateOf("8") }
        AlertDialog(onDismissRequest = { aiOpen = false }, title = { Text("ИИ: презентация по теме") }, text = {
            Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Text("ИИ составит слайды с заголовками и пунктами. Текущие слайды останутся, новые добавятся в конец.", style = MaterialTheme.typography.bodySmall)
                OutlinedTextField(topic, { topic = it }, Modifier.fillMaxWidth(), label = { Text("Тема") }, minLines = 2, shape = RoundedCornerShape(12.dp))
                OutlinedTextField(count, { count = it.filter { ch -> ch.isDigit() }.take(2) }, Modifier.fillMaxWidth(), label = { Text("Слайдов") }, singleLine = true, shape = RoundedCornerShape(12.dp))
            }
        }, confirmButton = {
            TextButton({
                aiOpen = false; aiBusy = true
                scope.launch {
                    val r = runCatching {
                        Ai.ask(c, "Ты составляешь презентации. Формат ответа строго такой: каждый слайд начинается строкой «# Заголовок», затем 3–5 строк «- пункт» (до 12 слов). Без пояснений.",
                            "Тема: $topic. Слайдов: ${count.toIntOrNull()?.coerceIn(3, 20) ?: 8}.", maxTokens = 1800, temp = 0.6f)
                    }
                    aiBusy = false
                    r.onSuccess { text ->
                        var cur: Slide? = null; var added = 0
                        for (line in text.lines().map { it.trim() }) {
                            when {
                                line.startsWith("#") -> { cur = Slide(title = line.trimStart('#', ' ')); d.slides += cur!!; added++ }
                                (line.startsWith("-") || line.startsWith("•") || line.startsWith("*")) && cur != null -> cur!!.bullets += line.trimStart('-', '•', '*', ' ')
                            }
                        }
                        if (added == 0) toast(c, "ИИ ответил не по формату — попробуйте ещё раз") else { if (title.startsWith("Новая")) title = topic.take(50); ver++; dirty = true }
                    }.onFailure { toast(c, "ИИ: ${it.message}") }
                }
            }) { Text("Составить") }
        }, dismissButton = { TextButton({ aiOpen = false }) { Text("Отмена") } })
    }

    if (play && d != null) Dialog({ play = false }, DialogProperties(usePlatformDefaultWidth = false)) {
        val ps = rememberPagerState { d.slides.size }
        Box(Modifier.fillMaxSize().background(Color.Black), contentAlignment = Alignment.Center) {
            HorizontalPager(ps, Modifier.fillMaxSize()) { i -> Box(Modifier.fillMaxSize(), contentAlignment = Alignment.Center) { SlidePreview(d.slides[i], d, i, ver, Modifier.fillMaxWidth()) } }
            Text("${ps.currentPage + 1} / ${d.slides.size}", color = Color.White, modifier = Modifier.align(Alignment.BottomCenter).padding(24.dp))
            IconButton({ play = false }, Modifier.align(Alignment.TopEnd).padding(24.dp).clip(CircleShape).background(Color.White.copy(alpha = 0.15f))) { Text("✕", color = Color.White) }
        }
    }
    if (askLeave) AlertDialog(onDismissRequest = { askLeave = false }, title = { Text("Сохранить изменения?") }, text = { Text("Презентация изменена. Сохранить в PowerPoint?") },
        confirmButton = { TextButton({ askLeave = false; save("pptx") }) { Text("Сохранить") } },
        dismissButton = { TextButton({ askLeave = false; dirty = false; Nav.back() }) { Text("Выйти без сохранения") } })
}

@Composable
fun SlidePreview(s: Slide, d: Deck, i: Int, ver: Int, modifier: Modifier) {
    val img by produceState<ImageBitmap?>(null, s, ver, d.theme) {
        value = withContext(Dispatchers.Default) { runCatching { Render.slideBitmap(s, d, i, 960).asImageBitmap() }.getOrNull() }
    }
    Box(modifier.aspectRatio(16f / 9f).clip(RoundedCornerShape(14.dp)).background(MaterialTheme.colorScheme.surfaceVariant)) {
        img?.let { Image(it, null, Modifier.fillMaxSize(), contentScale = ContentScale.Fit) }
    }
}
