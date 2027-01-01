package ru.officestudio.app.ui

import android.graphics.BitmapFactory
import androidx.activity.compose.BackHandler
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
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
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Add
import androidx.compose.material.icons.filled.AutoAwesome
import androidx.compose.material.icons.filled.Delete
import androidx.compose.material.icons.filled.FormatAlignCenter
import androidx.compose.material.icons.filled.FormatAlignJustify
import androidx.compose.material.icons.filled.FormatAlignLeft
import androidx.compose.material.icons.filled.FormatBold
import androidx.compose.material.icons.filled.FormatItalic
import androidx.compose.material.icons.filled.FormatUnderlined
import androidx.compose.material.icons.filled.KeyboardArrowDown
import androidx.compose.material.icons.filled.KeyboardArrowUp
import androidx.compose.material.icons.filled.Save
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.FloatingActionButton
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.IconToggleButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateListOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextDecoration
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import ru.officestudio.app.Files
import ru.officestudio.app.History
import ru.officestudio.app.ai.Ai
import ru.officestudio.app.tools.Conv
import ru.officestudio.core.Align
import ru.officestudio.core.Block
import ru.officestudio.core.Doc
import ru.officestudio.core.Extract
import ru.officestudio.core.Image
import ru.officestudio.core.PStyle
import ru.officestudio.core.PageBreak
import ru.officestudio.core.Para
import ru.officestudio.core.Run
import ru.officestudio.core.Table
import java.io.File

private val STYLE_NAMES = linkedMapOf(PStyle.NORMAL to "Обычный", PStyle.TITLE to "Название", PStyle.H1 to "Заголовок 1", PStyle.H2 to "Заголовок 2",
    PStyle.H3 to "Заголовок 3", PStyle.BULLET to "Список •", PStyle.NUMBERED to "Список 1.", PStyle.QUOTE to "Цитата", PStyle.CODE to "Код")

/** Блок редактора: хранит ссылку на блок документа и версию для перерисовки. */
private class EdBlock(val block: Block) { val ver = mutableIntStateOf(0) }

@Composable
fun DocEditor(file: File?) {
    val c = LocalContext.current
    val scope = rememberCoroutineScope()
    var doc by remember { mutableStateOf<Doc?>(null) }
    val blocks = remember { mutableStateListOf<EdBlock>() }
    var title by remember { mutableStateOf(file?.nameWithoutExtension ?: "Новый документ") }
    var sel by remember { mutableIntStateOf(-1) }
    var dirty by remember { mutableStateOf(false) }
    var saveMenu by remember { mutableStateOf(false) }
    var addMenu by remember { mutableStateOf(false) }
    var aiDialog by remember { mutableStateOf(false) }
    var aiBusy by remember { mutableStateOf(false) }
    var askLeave by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf<String?>(null) }
    val list = rememberLazyListState()

    LaunchedEffect(file) {
        val d = withContext(Dispatchers.IO) { runCatching { if (file == null) Doc(mutableListOf(Para.of("", PStyle.TITLE), Para.of(""))) else Conv.doc(c, file) } }
        d.onSuccess { doc = it; blocks.clear(); blocks.addAll(it.blocks.map { b -> EdBlock(b) }); if (blocks.isEmpty()) blocks += EdBlock(Para.of("")) }
            .onFailure { error = "Не удалось открыть: ${it.message}" }
    }
    val imgPick = rememberFilePicker { fs ->
        val f = fs.firstOrNull() ?: return@rememberFilePicker
        val bytes = f.readBytes(); val (w, h) = ru.officestudio.core.imageSize(bytes)
        if (w <= 0) { toast(c, "Это не картинка JPG или PNG"); return@rememberFilePicker }
        blocks.add((sel + 1).coerceIn(0, blocks.size), EdBlock(Image(bytes, if (f.extension.lowercase() == "png") "png" else "jpeg", w, h))); dirty = true
    }

    fun currentDoc(): Doc {
        val d = doc ?: Doc()
        d.blocks.clear(); d.blocks.addAll(blocks.map { it.block }); d.title = title
        return d
    }

    fun save(ext: String) {
        scope.launch {
            val r = withContext(Dispatchers.IO) { runCatching {
                val dir = Files.newOutDir(c, "word_editor")
                val f = Files.unique(dir, title.ifBlank { "Документ" }, ext)
                Conv.writeDoc(currentDoc(), f); f
            } }
            r.onSuccess { f -> dirty = false; History.addFile(c, "word_editor", f); Nav.go(Screen.Result(null, "Документ сохранён", listOf(f), "", "word_editor")) }
                .onFailure { toast(c, "Не сохранилось: ${it.message}") }
        }
    }

    fun insert(b: Block) { val at = (sel + 1).coerceIn(0, blocks.size); blocks.add(at, EdBlock(b)); sel = at; dirty = true }

    BackHandler(dirty) { askLeave = true }

    Box(Modifier.fillMaxSize().imePadding()) {
        Column(Modifier.fillMaxSize()) {
            TopBar("Документ", if (dirty) "Есть несохранённые изменения" else file?.name, onBack = { if (dirty) askLeave = true else Nav.back() }) {
                Box {
                    IconButton({ saveMenu = true }) { Icon(Icons.Default.Save, "Сохранить") }
                    DropdownMenu(saveMenu, { saveMenu = false }) {
                        for ((e, n) in listOf("docx" to "Word (DOCX)", "pdf" to "PDF", "odt" to "OpenDocument (ODT)", "rtf" to "RTF", "txt" to "Текст (TXT)", "epub" to "Книга EPUB", "md" to "Markdown"))
                            DropdownMenuItem(text = { Text(n) }, onClick = { saveMenu = false; save(e) })
                    }
                }
            }
            error?.let { Empty("⚠", "Ошибка", it); return@Column }
            if (doc == null) { Box(Modifier.fillMaxSize(), contentAlignment = Alignment.Center) { androidx.compose.material3.CircularProgressIndicator() }; return@Column }
            OutlinedTextField(title, { title = it; dirty = true }, Modifier.fillMaxWidth().padding(horizontal = 16.dp), singleLine = true, label = { Text("Имя файла") }, shape = RoundedCornerShape(14.dp))
            // «лист бумаги»
            Surface(Modifier.fillMaxSize().padding(12.dp), shape = RoundedCornerShape(18.dp), color = if (isDark()) Color(0xFF151B2B) else Color.White, shadowElevation = 4.dp) {
                LazyColumn(state = list, contentPadding = PaddingValues(18.dp, 18.dp, 18.dp, 200.dp)) {
                    itemsIndexed(blocks, key = { _, b -> System.identityHashCode(b) }) { i, eb ->
                        BlockView(eb, i, selected = sel == i, onSelect = { sel = i }, onChange = { dirty = true })
                    }
                }
            }
        }
        // плавающая панель форматирования
        val cur = blocks.getOrNull(sel)
        Column(Modifier.align(Alignment.BottomCenter).fillMaxWidth().navigationBarsPadding().padding(12.dp), horizontalAlignment = Alignment.End) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                FloatingActionButton({ aiDialog = true }, shape = RoundedCornerShape(18.dp), containerColor = MaterialTheme.colorScheme.tertiaryContainer) {
                    if (aiBusy) androidx.compose.material3.CircularProgressIndicator(Modifier.size(22.dp), strokeWidth = 2.dp) else Icon(Icons.Default.AutoAwesome, "ИИ")
                }
                Spacer(Modifier.width(10.dp))
                Box {
                    FloatingActionButton({ addMenu = true }, shape = RoundedCornerShape(18.dp), containerColor = MaterialTheme.colorScheme.primary) { Icon(Icons.Default.Add, "Добавить", tint = MaterialTheme.colorScheme.onPrimary) }
                    DropdownMenu(addMenu, { addMenu = false }) {
                        DropdownMenuItem(text = { Text("Абзац") }, onClick = { addMenu = false; insert(Para.of("")) })
                        DropdownMenuItem(text = { Text("Заголовок") }, onClick = { addMenu = false; insert(Para.of("", PStyle.H1)) })
                        DropdownMenuItem(text = { Text("Пункт списка") }, onClick = { addMenu = false; insert(Para.of("", PStyle.BULLET)) })
                        DropdownMenuItem(text = { Text("Таблица 3×3") }, onClick = { addMenu = false; insert(Table(MutableList(3) { MutableList(3) { "" } })) })
                        DropdownMenuItem(text = { Text("Картинка") }, onClick = { addMenu = false; imgPick(arrayOf("image/jpeg", "image/png")) })
                        DropdownMenuItem(text = { Text("Разрыв страницы") }, onClick = { addMenu = false; insert(PageBreak) })
                    }
                }
            }
            if (cur != null && cur.block is Para) {
                val p = cur.block
                cur.ver.intValue
                Spacer(Modifier.height(10.dp))
                Surface(shape = RoundedCornerShape(20.dp), shadowElevation = 8.dp, color = MaterialTheme.colorScheme.surface) {
                    Row(Modifier.horizontalScroll(rememberScrollState()).padding(horizontal = 6.dp), verticalAlignment = Alignment.CenterVertically) {
                        var styleMenu by remember { mutableStateOf(false) }
                        Box {
                            TextButton({ styleMenu = true }) { Text(STYLE_NAMES[p.style] ?: "Стиль") }
                            DropdownMenu(styleMenu, { styleMenu = false }) { STYLE_NAMES.forEach { (st, n) -> DropdownMenuItem(text = { Text(n) }, onClick = { p.style = st; styleMenu = false; cur.ver.intValue++; dirty = true }) } }
                        }
                        val bold = p.runs.isNotEmpty() && p.runs.all { it.bold }; val ital = p.runs.isNotEmpty() && p.runs.all { it.italic }; val und = p.runs.isNotEmpty() && p.runs.all { it.underline }
                        IconToggleButton(bold, { v -> p.runs.forEach { it.bold = v }; cur.ver.intValue++; dirty = true }) { Icon(Icons.Default.FormatBold, "Жирный") }
                        IconToggleButton(ital, { v -> p.runs.forEach { it.italic = v }; cur.ver.intValue++; dirty = true }) { Icon(Icons.Default.FormatItalic, "Курсив") }
                        IconToggleButton(und, { v -> p.runs.forEach { it.underline = v }; cur.ver.intValue++; dirty = true }) { Icon(Icons.Default.FormatUnderlined, "Подчёркнутый") }
                        IconButton({ p.align = when (p.align) { Align.LEFT -> Align.CENTER; Align.CENTER -> Align.JUSTIFY; else -> Align.LEFT }; cur.ver.intValue++; dirty = true }) {
                            Icon(when (p.align) { Align.CENTER -> Icons.Default.FormatAlignCenter; Align.JUSTIFY -> Icons.Default.FormatAlignJustify; else -> Icons.Default.FormatAlignLeft }, "Выравнивание")
                        }
                        IconButton({ if (sel > 0) { blocks.add(sel - 1, blocks.removeAt(sel)); sel--; dirty = true } }) { Icon(Icons.Default.KeyboardArrowUp, "Выше") }
                        IconButton({ if (sel < blocks.size - 1) { blocks.add(sel + 1, blocks.removeAt(sel)); sel++; dirty = true } }) { Icon(Icons.Default.KeyboardArrowDown, "Ниже") }
                        IconButton({ blocks.removeAt(sel); sel = -1; dirty = true }) { Icon(Icons.Default.Delete, "Удалить") }
                    }
                }
            } else if (cur != null) {
                Spacer(Modifier.height(10.dp))
                Surface(shape = RoundedCornerShape(20.dp), shadowElevation = 8.dp) {
                    Row {
                        IconButton({ if (sel > 0) { blocks.add(sel - 1, blocks.removeAt(sel)); sel-- ; dirty = true } }) { Icon(Icons.Default.KeyboardArrowUp, "Выше") }
                        IconButton({ if (sel < blocks.size - 1) { blocks.add(sel + 1, blocks.removeAt(sel)); sel++; dirty = true } }) { Icon(Icons.Default.KeyboardArrowDown, "Ниже") }
                        IconButton({ blocks.removeAt(sel); sel = -1; dirty = true }) { Icon(Icons.Default.Delete, "Удалить") }
                    }
                }
            }
        }
    }

    if (aiDialog) {
        val p = blocks.getOrNull(sel)?.block as? Para
        var ask by remember { mutableStateOf("") }
        AlertDialog(onDismissRequest = { aiDialog = false }, title = { Text("ИИ в документе") }, text = {
            Column {
                Text(if (p != null && !p.isEmpty()) "Выбран абзац: «${p.text.take(60)}…»" else "Напишите, что добавить в документ", style = MaterialTheme.typography.bodySmall)
                Spacer(Modifier.height(8.dp))
                androidx.compose.foundation.layout.FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                    for (q in if (p != null && !p.isEmpty()) listOf("Исправить ошибки", "Переписать проще", "Сделать официальнее", "Продолжить текст", "Сократить") else listOf("Написать вступление", "Составить план"))
                        Pill(q) { ask = q }
                }
                Spacer(Modifier.height(8.dp))
                OutlinedTextField(ask, { ask = it }, Modifier.fillMaxWidth(), label = { Text("Просьба") }, minLines = 2, shape = RoundedCornerShape(14.dp))
            }
        }, confirmButton = {
            TextButton({
                aiDialog = false; aiBusy = true
                val target = p
                val whole = blocks.mapNotNull { (it.block as? Para)?.text }.joinToString("\n").take(6000)
                scope.launch {
                    val r = runCatching {
                        if (target != null && !target.isEmpty()) Ai.ask(c, "Ты редактор текста. Верни только готовый текст, без пояснений и кавычек.", "$ask:\n\n${target.text}", maxTokens = 1200, temp = 0.4f)
                        else Ai.ask(c, "Ты помогаешь писать документ. Пиши по-русски, только текст, абзацы через пустую строку.", "$ask. Документ сейчас:\n$whole", maxTokens = 1200, temp = 0.6f)
                    }
                    aiBusy = false
                    r.onSuccess { text ->
                        val parts = text.split(Regex("\\n\\s*\\n")).map { it.trim() }.filter { it.isNotEmpty() }
                        if (target != null && !target.isEmpty() && !ask.startsWith("Продолж")) {
                            val first = target.runs.firstOrNull()?.copy(text = parts.firstOrNull() ?: text) ?: Run(text)
                            target.runs.clear(); target.runs += first
                            val idx = blocks.indexOfFirst { it.block === target }
                            parts.drop(1).reversed().forEach { blocks.add(idx + 1, EdBlock(Para.of(it))) }
                            blocks.getOrNull(idx)?.ver?.intValue = (blocks.getOrNull(idx)?.ver?.intValue ?: 0) + 1
                        } else parts.forEach { insert(Para.of(it)) }
                        dirty = true
                    }.onFailure { toast(c, "ИИ: ${it.message}") }
                }
            }) { Text("Выполнить") }
        }, dismissButton = { TextButton({ aiDialog = false }) { Text("Отмена") } })
    }
    if (askLeave) AlertDialog(onDismissRequest = { askLeave = false }, title = { Text("Сохранить изменения?") },
        text = { Text("Документ изменён. Сохранить его в Word перед выходом?") },
        confirmButton = { TextButton({ askLeave = false; save("docx") }) { Text("Сохранить") } },
        dismissButton = { TextButton({ askLeave = false; dirty = false; Nav.back() }) { Text("Выйти без сохранения") } })
}

@Composable
private fun BlockView(eb: EdBlock, index: Int, selected: Boolean, onSelect: () -> Unit, onChange: () -> Unit) {
    val ink = MaterialTheme.colorScheme.onSurface
    val border = if (selected) MaterialTheme.colorScheme.primary.copy(alpha = 0.5f) else Color.Transparent
    eb.ver.intValue
    Box(Modifier.fillMaxWidth().padding(vertical = 2.dp).clip(RoundedCornerShape(8.dp)).border(1.dp, border, RoundedCornerShape(8.dp)).clickable { onSelect() }.padding(4.dp)) {
        when (val b = eb.block) {
            is Para -> {
                var text by remember(eb, eb.ver.intValue) { mutableStateOf(b.text) }
                val first = b.runs.firstOrNull()
                val size = when (b.style) { PStyle.TITLE -> 24.sp; PStyle.H1 -> 20.sp; PStyle.H2 -> 18.sp; PStyle.H3 -> 16.sp; PStyle.CODE -> 13.sp; else -> 15.sp }
                val style = TextStyle(color = ink, fontSize = size, lineHeight = size * 1.35f,
                    fontWeight = if (b.style in setOf(PStyle.TITLE, PStyle.H1, PStyle.H2, PStyle.H3) || first?.bold == true) FontWeight.Bold else FontWeight.Normal,
                    fontStyle = if (first?.italic == true || b.style == PStyle.QUOTE) FontStyle.Italic else FontStyle.Normal,
                    textDecoration = if (first?.underline == true) TextDecoration.Underline else null,
                    fontFamily = if (b.style == PStyle.CODE) FontFamily.Monospace else FontFamily.Serif,
                    textAlign = when (if (b.style == PStyle.TITLE && b.align == Align.LEFT) Align.CENTER else b.align) { Align.CENTER -> TextAlign.Center; Align.RIGHT -> TextAlign.End; Align.JUSTIFY -> TextAlign.Justify; else -> TextAlign.Start })
                Row {
                    when (b.style) {
                        PStyle.BULLET -> Text("•  ", style = style)
                        PStyle.NUMBERED -> Text("${index + 1}.  ", style = style.copy(color = ink.copy(alpha = 0.6f)))
                        PStyle.QUOTE -> Box(Modifier.width(3.dp).height(22.dp).background(MaterialTheme.colorScheme.primary))
                        else -> {}
                    }
                    BasicTextField(text, { v ->
                        text = v
                        val base = b.runs.firstOrNull()?.copy(text = v) ?: Run(v)
                        // если в абзаце было несколько кусков разного вида — после правки он станет однородным
                        if (b.runs.size == 1) b.runs[0].text = v else { b.runs.clear(); b.runs += base }
                        onChange()
                    }, Modifier.fillMaxWidth().padding(start = if (b.style == PStyle.QUOTE) 8.dp else 0.dp), textStyle = style, cursorBrush = SolidColor(MaterialTheme.colorScheme.primary),
                        decorationBox = { inner -> Box { if (text.isEmpty()) Text(if (b.style == PStyle.TITLE) "Название документа" else "Текст…", style = style.copy(color = ink.copy(alpha = 0.3f))); inner() } })
                }
            }
            is Table -> Column(Modifier.horizontalScroll(rememberScrollState())) {
                b.rows.forEachIndexed { ri, row ->
                    Row {
                        row.forEachIndexed { ci, v ->
                            var cell by remember(eb, ri, ci, eb.ver.intValue) { mutableStateOf(v) }
                            BasicTextField(cell, { cell = it; row[ci] = it; onChange() },
                                Modifier.width(120.dp).border(0.5.dp, MaterialTheme.colorScheme.outline).background(if (ri == 0 && b.header) MaterialTheme.colorScheme.primary.copy(alpha = 0.08f) else Color.Transparent).padding(6.dp),
                                textStyle = TextStyle(color = ink, fontSize = 13.sp, fontWeight = if (ri == 0 && b.header) FontWeight.Bold else FontWeight.Normal), cursorBrush = SolidColor(MaterialTheme.colorScheme.primary))
                        }
                    }
                }
                if (selected) Row {
                    TextButton({ b.rows += MutableList(b.rows.firstOrNull()?.size ?: 1) { "" }; eb.ver.intValue++; onChange() }) { Text("+ строка") }
                    TextButton({ b.rows.forEach { it += "" }; eb.ver.intValue++; onChange() }) { Text("+ столбец") }
                    TextButton({ if (b.rows.size > 1) { b.rows.removeAt(b.rows.lastIndex); eb.ver.intValue++; onChange() } }) { Text("− строка") }
                }
            }
            is Image -> {
                val bmp = remember(b) { runCatching { BitmapFactory.decodeByteArray(b.bytes, 0, b.bytes.size, BitmapFactory.Options().apply { inSampleSize = 2 })?.asImageBitmap() }.getOrNull() }
                if (bmp != null) Image(bmp, null, Modifier.fillMaxWidth(b.widthCm / 17f).clip(RoundedCornerShape(6.dp)), contentScale = ContentScale.FillWidth)
                else Text("🖼 Картинка")
                if (selected) Row(verticalAlignment = Alignment.CenterVertically) {
                    Text("Ширина: ${b.widthCm.toInt()} см", style = MaterialTheme.typography.labelMedium)
                    TextButton({ b.widthCm = (b.widthCm - 2).coerceAtLeast(2f); eb.ver.intValue++; onChange() }) { Text("−") }
                    TextButton({ b.widthCm = (b.widthCm + 2).coerceAtMost(17f); eb.ver.intValue++; onChange() }) { Text("+") }
                }
            }
            is PageBreak -> Row(verticalAlignment = Alignment.CenterVertically) {
                HorizontalDivider(Modifier.weight(1f)); Text("  разрыв страницы  ", style = MaterialTheme.typography.labelSmall, color = ink.copy(alpha = 0.5f)); HorizontalDivider(Modifier.weight(1f))
            }
        }
    }
}

