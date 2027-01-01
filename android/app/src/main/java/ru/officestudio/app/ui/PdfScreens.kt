package ru.officestudio.app.ui

import android.graphics.BitmapFactory
import android.speech.tts.TextToSpeech
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.gestures.detectDragGestures
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.gestures.detectTransformGestures
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.Undo
import androidx.compose.material.icons.filled.FormatSize
import androidx.compose.material.icons.filled.Pause
import androidx.compose.material.icons.filled.PlayArrow
import androidx.compose.material.icons.filled.Save
import androidx.compose.material.icons.filled.Toc
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.ExtendedFloatingActionButton
import androidx.compose.material3.FilterChip
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Surface
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableStateListOf
import androidx.compose.runtime.mutableStateMapOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.produceState
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.runtime.snapshotFlow
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.ImageBitmap
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.graphics.nativeCanvas
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import ru.officestudio.app.Files
import ru.officestudio.app.History
import ru.officestudio.app.Prefs
import ru.officestudio.app.engine.PdfTools
import ru.officestudio.app.engine.Speech
import ru.officestudio.app.tools.Conv
import ru.officestudio.core.Doc
import ru.officestudio.core.PStyle
import ru.officestudio.core.Para
import java.io.File

// ───────────────────────── Редактор PDF

private sealed class UiMark(val page: Int) {
    class T(page: Int, val x: Float, val y: Float, val text: String, val size: Float) : UiMark(page)
    class R(page: Int, val x: Float, val y: Float, val w: Float, val h: Float, val kind: String) : UiMark(page)
    class Ink(page: Int, val pts: List<Offset>) : UiMark(page)
    class Sig(page: Int, val x: Float, val y: Float, val w: Float, val h: Float) : UiMark(page)
}

private val PDF_TOOLS = listOf("Листать", "Текст", "Перо", "Маркер", "Закрасить", "Подпись")

@Composable
fun PdfEditScreen(file: File) {
    val c = LocalContext.current
    val scope = rememberCoroutineScope()
    val sizes by produceState<List<Pair<Float, Float>>?>(null, file) { value = withContext(Dispatchers.IO) { runCatching { PdfTools.pageSizes(file) }.getOrElse { emptyList() } } }
    val marks = remember { mutableStateListOf<UiMark>() }
    var tool by remember { mutableStateOf("Листать") }
    var textAt by remember { mutableStateOf<Triple<Int, Float, Float>?>(null) }
    var saving by remember { mutableStateOf(false) }
    val sigBmp = remember { Prefs.signaturePath.takeIf { it.isNotBlank() && File(it).exists() }?.let { BitmapFactory.decodeFile(it) } }

    fun save() {
        saving = true
        scope.launch {
            val r = withContext(Dispatchers.IO) { runCatching {
                val dir = Files.newOutDir(c, "pdf_editor")
                val out = Files.unique(dir, file.nameWithoutExtension + " (правка)", "pdf")
                val pm = marks.mapNotNull { m -> when (m) {
                    is UiMark.T -> PdfTools.Mark.Text(m.page, m.x, m.y, m.text, m.size, 0xFF111827.toInt())
                    is UiMark.R -> if (m.kind == "Маркер") PdfTools.Mark.Rect(m.page, m.x, m.y, m.w, m.h, 0xFFFFEB3B.toInt(), 0.4f) else null
                    is UiMark.Ink -> PdfTools.Mark.Ink(m.page, m.pts.map { it.x to it.y }, 0xFF1D4ED8.toInt(), 2f)
                    is UiMark.Sig -> sigBmp?.let { PdfTools.Mark.Picture(m.page, m.x, m.y, m.w, m.h, it) }
                } }
                val step1 = if (pm.isNotEmpty()) File(dir, ".step1.pdf").also { PdfTools.applyMarks(c, file, it, pm) } else file
                val black = marks.filterIsInstance<UiMark.R>().filter { it.kind == "Закрасить" }.map { PdfTools.Hit(it.page, it.x, it.y, it.w, it.h) }
                if (black.isNotEmpty()) PdfTools.redact(step1, out, black) else step1.copyTo(out, true)
                if (step1 != file) step1.delete()
                out
            } }
            saving = false
            r.onSuccess { f -> History.addFile(c, "pdf_editor", f); Nav.replace(Screen.Result(null, "PDF изменён", listOf(f),
                if (marks.any { it is UiMark.R && it.kind == "Закрасить" }) "Закрашенные места удалены насовсем: страницы с ними сохранены картинкой." else "", "pdf_editor")) }
                .onFailure { toast(c, "Не сохранилось: ${it.message}") }
        }
    }

    Box(Modifier.fillMaxSize()) {
        Column(Modifier.fillMaxSize()) {
            TopBar("Редактор PDF", file.name) {
                IconButton({ if (marks.isNotEmpty()) marks.removeAt(marks.lastIndex) }) { Icon(Icons.AutoMirrored.Filled.Undo, "Отменить") }
            }
            LazyRow(contentPadding = PaddingValues(horizontal = 12.dp), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                items(PDF_TOOLS) { t -> FilterChip(tool == t, { if (t == "Подпись" && sigBmp == null) toast(c, "Сначала нарисуйте подпись: Настройки → Моя подпись") else tool = t }, { Text(t) }, shape = RoundedCornerShape(12.dp)) }
            }
            Text(when (tool) { "Текст" -> "Нажмите на место, куда вписать текст"; "Перо" -> "Рисуйте пальцем"; "Маркер" -> "Проведите по строке, чтобы выделить"
                "Закрасить" -> "Проведите по области — она будет закрашена и удалена из файла"; "Подпись" -> "Нажмите, где поставить подпись"; else -> "Листайте страницы. Выберите инструмент сверху." },
                style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant, modifier = Modifier.padding(horizontal = 16.dp, vertical = 6.dp))
            val ss = sizes
            if (ss == null) { Box(Modifier.fillMaxSize(), contentAlignment = Alignment.Center) { androidx.compose.material3.CircularProgressIndicator() }; return@Column }
            LazyColumn(contentPadding = PaddingValues(12.dp, 4.dp, 12.dp, 120.dp), verticalArrangement = Arrangement.spacedBy(12.dp), userScrollEnabled = tool == "Листать" || tool == "Текст" || tool == "Подпись") {
                itemsIndexed(ss) { pi, (pw, ph) ->
                    BoxWithConstraints(Modifier.fillMaxWidth().aspectRatio(pw / ph).clip(RoundedCornerShape(6.dp)).background(Color.White)) {
                        val img by produceState<ImageBitmap?>(null, file, pi) { value = withContext(Dispatchers.IO) { PdfTools.renderPage(file, pi, 1080)?.asImageBitmap() } }
                        img?.let { Image(it, null, Modifier.fillMaxSize(), contentScale = ContentScale.FillBounds) }
                        var drag by remember { mutableStateOf<Pair<Offset, Offset>?>(null) }
                        var ink by remember { mutableStateOf<List<Offset>>(emptyList()) }
                        Canvas(Modifier.fillMaxSize().pointerInput(tool) {
                            val k = pw / size.width   // точек PDF на пиксель
                            when (tool) {
                                "Текст" -> detectTapGestures { o -> textAt = Triple(pi, o.x * k, o.y * k) }
                                "Подпись" -> detectTapGestures { o -> sigBmp?.let { b -> val w = 130f; val h = w * b.height / b.width; marks += UiMark.Sig(pi, o.x * k - w / 2, o.y * k - h / 2, w, h) } }
                                "Перо" -> detectDragGestures(onDragStart = { ink = listOf(it) }, onDragEnd = { marks += UiMark.Ink(pi, ink.map { Offset(it.x * k, it.y * k) }); ink = emptyList() }) { ch, _ -> ch.consume(); ink = ink + ch.position }
                                "Маркер", "Закрасить" -> detectDragGestures(onDragStart = { drag = it to it }, onDragEnd = {
                                    drag?.let { (a, b) -> val x = minOf(a.x, b.x) * k; val y = minOf(a.y, b.y) * k; val w = kotlin.math.abs(a.x - b.x) * k; val h = kotlin.math.abs(a.y - b.y) * k
                                        if (w > 2 && h > 2) marks += UiMark.R(pi, x, y, w, if (tool == "Маркер") maxOf(h, 10f) else h, tool) }
                                    drag = null }) { ch, _ -> ch.consume(); drag = drag?.let { it.first to ch.position } }
                                else -> {}
                            }
                        }) {
                            val k = size.width / pw
                            for (m in marks) if (m.page == pi) when (m) {
                                is UiMark.R -> drawRect(if (m.kind == "Маркер") Color(0x66FFEB3B) else Color.Black, Offset(m.x * k, m.y * k), Size(m.w * k, m.h * k))
                                is UiMark.Ink -> for (i in 1 until m.pts.size) drawLine(Color(0xFF1D4ED8), m.pts[i - 1] * k, m.pts[i] * k, 2f * k, StrokeCap.Round)
                                is UiMark.T -> drawContext.canvas.nativeCanvas.apply {
                                    val p = android.graphics.Paint(android.graphics.Paint.ANTI_ALIAS_FLAG).apply { textSize = m.size * k; color = 0xFF111827.toInt() }
                                    m.text.split('\n').forEachIndexed { li, line -> drawText(line, m.x * k, (m.y + m.size * (li + 1) * 1.15f) * k, p) }
                                }
                                is UiMark.Sig -> sigBmp?.let { b -> drawContext.canvas.nativeCanvas.drawBitmap(b, null, android.graphics.RectF(m.x * k, m.y * k, (m.x + m.w) * k, (m.y + m.h) * k), null) }
                            }
                            drag?.let { (a, b) -> drawRect(if (tool == "Маркер") Color(0x66FFEB3B) else Color(0x99000000), Offset(minOf(a.x, b.x), minOf(a.y, b.y)), Size(kotlin.math.abs(a.x - b.x), kotlin.math.abs(a.y - b.y))) }
                            for (i in 1 until ink.size) drawLine(Color(0xFF1D4ED8), ink[i - 1], ink[i], 2f * k, StrokeCap.Round)
                        }
                        Text("${pi + 1}", Modifier.align(Alignment.BottomEnd).padding(6.dp).background(Color.Black.copy(alpha = 0.35f), RoundedCornerShape(6.dp)).padding(horizontal = 6.dp), color = Color.White, fontSize = 11.sp)
                    }
                }
            }
        }
        ExtendedFloatingActionButton(onClick = { if (!saving) save() }, modifier = Modifier.align(Alignment.BottomEnd).navigationBarsPadding().padding(16.dp), shape = RoundedCornerShape(20.dp),
            containerColor = MaterialTheme.colorScheme.primary, contentColor = MaterialTheme.colorScheme.onPrimary,
            icon = { if (saving) androidx.compose.material3.CircularProgressIndicator(Modifier.size(20.dp), strokeWidth = 2.dp, color = Color.White) else Icon(Icons.Default.Save, null) },
            text = { Text(if (marks.isEmpty()) "Сохранить" else "Сохранить (${marks.size})") })
    }
    val ta = textAt
    if (ta != null) {
        var t by remember { mutableStateOf("") }
        var sz by remember { mutableFloatStateOf(12f) }
        AlertDialog({ textAt = null }, confirmButton = { TextButton({ if (t.isNotBlank()) marks += UiMark.T(ta.first, ta.second, ta.third - sz, t, sz); textAt = null }) { Text("Вставить") } },
            dismissButton = { TextButton({ textAt = null }) { Text("Отмена") } }, title = { Text("Текст на странице ${ta.first + 1}") }, text = {
                Column {
                    OutlinedTextField(t, { t = it }, Modifier.fillMaxWidth(), minLines = 2, shape = RoundedCornerShape(12.dp))
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Text("Размер: ${sz.toInt()}")
                        TextButton({ sz = (sz - 2).coerceAtLeast(6f) }) { Text("−") }; TextButton({ sz = (sz + 2).coerceAtMost(48f) }) { Text("+") }
                    }
                }
            })
    }
}

// ───────────────────────── Форма PDF

@Composable
fun PdfFormScreen(file: File) {
    val c = LocalContext.current
    val scope = rememberCoroutineScope()
    val fields by produceState<List<Triple<String, String, String>>?>(null, file) { value = withContext(Dispatchers.IO) { runCatching { PdfTools.formFields(file) }.getOrElse { emptyList() } } }
    val values = remember { mutableStateMapOf<String, String>() }
    var flatten by remember { mutableStateOf(false) }
    LaunchedEffect(fields) {
        val p = Prefs.profile
        fields?.forEach { (n, _, v) ->
            val low = n.lowercase()
            val guess = when {
                v.isNotBlank() -> v
                low.contains("фио") || low.contains("name") || low.contains("имя") -> p["ФИО"]
                low.contains("тел") || low.contains("phone") -> p["Телефон"]
                low.contains("mail") || low.contains("почт") -> p["Email"]
                low.contains("адрес") || low.contains("address") -> p["Адрес"]
                low.contains("город") || low.contains("city") -> p["Город"]
                low.contains("компан") || low.contains("организац") || low.contains("company") -> p["Компания"]
                low.contains("должн") -> p["Должность"]
                else -> null
            }
            values[n] = guess ?: ""
        }
    }
    Box(Modifier.fillMaxSize().imePadding()) {
        LazyColumn(contentPadding = PaddingValues(16.dp, 0.dp, 16.dp, 120.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
            item { TopBar("Заполнить форму", file.name) }
            val fs = fields
            if (fs == null) item { androidx.compose.material3.LinearProgressIndicator(Modifier.fillMaxWidth()) }
            else if (fs.isEmpty()) item { Empty("🧾", "В этом PDF нет полей формы", "Впишите текст вручную в «Редакторе PDF» — инструмент «Текст».") ;
                TextButton({ Nav.replace(Screen.PdfEdit(file)) }) { Text("Открыть редактор PDF") } }
            else {
                items(fs) { (n, kind, _) ->
                    when {
                        kind == "check" -> Row(verticalAlignment = Alignment.CenterVertically) { Text(n, Modifier.weight(1f)); Switch(values[n] == "true", { values[n] = it.toString() }) }
                        kind.startsWith("choice:") -> Dropdown(values[n] ?: "", kind.removePrefix("choice:").split('|'), Modifier.fillMaxWidth(), n) { values[n] = it }
                        else -> OutlinedTextField(values[n] ?: "", { values[n] = it }, Modifier.fillMaxWidth(), label = { Text(n) }, shape = RoundedCornerShape(14.dp))
                    }
                }
                item { Row(verticalAlignment = Alignment.CenterVertically) { Text("Закрепить (поля больше нельзя менять)", Modifier.weight(1f)); Switch(flatten, { flatten = it }) } }
            }
        }
        if (!fields.isNullOrEmpty()) ExtendedFloatingActionButton(onClick = {
            scope.launch {
                val r = withContext(Dispatchers.IO) { runCatching { val f = Files.unique(Files.newOutDir(c, "pdf_fill"), file.nameWithoutExtension + " (заполнено)", "pdf"); PdfTools.fillForm(c, file, f, values.toMap(), flatten); f } }
                r.onSuccess { f -> History.addFile(c, "pdf_fill", f); Nav.replace(Screen.Result(null, "Форма заполнена", listOf(f), "", "pdf_fill")) }.onFailure { toast(c, "Ошибка: ${it.message}") }
            }
        }, modifier = Modifier.align(Alignment.BottomEnd).navigationBarsPadding().padding(16.dp), shape = RoundedCornerShape(20.dp), containerColor = MaterialTheme.colorScheme.primary,
            contentColor = MaterialTheme.colorScheme.onPrimary, icon = { Icon(Icons.Default.Save, null) }, text = { Text("Сохранить PDF") })
    }
}

// ───────────────────────── Читалка

@Composable
fun ReaderScreen(file: File) {
    val c = LocalContext.current
    val isPdf = file.extension.lowercase() == "pdf"
    val key = file.name + file.length()
    var font by remember { mutableFloatStateOf(Prefs.readerFont.toFloat()) }
    var theme by remember { mutableStateOf(Prefs.readerTheme) }
    var toc by remember { mutableStateOf(false) }
    var speaking by remember { mutableStateOf(false) }
    val list = rememberLazyListState(initialFirstVisibleItemIndex = Prefs.bookmark(key))
    LaunchedEffect(list) { snapshotFlow { list.firstVisibleItemIndex }.collect { Prefs.setBookmark(key, it) } }
    val (bg, ink) = when (theme) { "dark" -> Color(0xFF111418) to Color(0xFFD7DCE2); "sepia" -> Color(0xFFF4ECD8) to Color(0xFF433422); else -> Color.White to Color(0xFF1B1F24) }

    if (isPdf) {
        val sizes by produceState<List<Pair<Float, Float>>?>(null, file) { value = withContext(Dispatchers.IO) { runCatching { PdfTools.pageSizes(file) }.getOrElse { emptyList() } } }
        var scale by remember { mutableFloatStateOf(1f) }
        Column(Modifier.fillMaxSize()) {
            TopBar(file.nameWithoutExtension, "${sizes?.size ?: 0} стр. · два пальца — увеличить")
            val ss = sizes ?: return@Column
            if (ss.isEmpty()) { Empty("⚠", "Не открылся", "Возможно, PDF защищён паролем — снимите его функцией «Снять пароль»."); return@Column }
            LazyColumn(Modifier.fillMaxSize().pointerInput(Unit) { detectTransformGestures { _, _, zoom, _ -> scale = (scale * zoom).coerceIn(1f, 4f) } },
                state = list, contentPadding = PaddingValues(8.dp, 4.dp, 8.dp, 40.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                itemsIndexed(ss) { i, (w, h) ->
                    val img by produceState<ImageBitmap?>(null, file, i) { value = withContext(Dispatchers.IO) { PdfTools.renderPage(file, i, 1400)?.asImageBitmap() } }
                    Box(Modifier.fillMaxWidth().aspectRatio(w / h).graphicsLayer { scaleX = scale; scaleY = scale }.background(Color.White)) {
                        img?.let { Image(it, null, Modifier.fillMaxSize(), contentScale = ContentScale.FillBounds) }
                    }
                }
            }
        }
        return
    }

    val doc by produceState<Doc?>(null, file) { value = withContext(Dispatchers.IO) { runCatching { Conv.doc(c, file) }.getOrNull() } }
    val paras = remember(doc) { doc?.blocks?.filterIsInstance<Para>()?.filter { !it.isEmpty() } ?: emptyList() }
    var tts by remember { mutableStateOf<TextToSpeech?>(null) }
    DisposableEffect(Unit) { onDispose { tts?.stop(); tts?.shutdown() } }
    val scope = rememberCoroutineScope()

    fun speakFrom(i: Int) {
        val t = tts ?: return
        t.stop()
        paras.drop(i).take(80).forEachIndexed { k, p -> t.speak(p.text, if (k == 0) TextToSpeech.QUEUE_FLUSH else TextToSpeech.QUEUE_ADD, null, "p${i + k}") }
        speaking = true
    }

    Box(Modifier.fillMaxSize().background(bg)) {
        Column(Modifier.fillMaxSize()) {
            Surface(color = bg) {
                TopBar(doc?.title?.ifBlank { null } ?: file.nameWithoutExtension, if (paras.isEmpty()) null else "${(list.firstVisibleItemIndex * 100 / paras.size.coerceAtLeast(1))}% прочитано") {
                    IconButton({ toc = true }) { Icon(Icons.Default.Toc, "Оглавление") }
                    var fm by remember { mutableStateOf(false) }
                    Box {
                        IconButton({ fm = true }) { Icon(Icons.Default.FormatSize, "Шрифт и тема") }
                        DropdownMenu(fm, { fm = false }) {
                            DropdownMenuItem(text = { Text("Шрифт крупнее") }, onClick = { font = (font + 2).coerceAtMost(34f); Prefs.readerFont = font.toInt() })
                            DropdownMenuItem(text = { Text("Шрифт мельче") }, onClick = { font = (font - 2).coerceAtLeast(12f); Prefs.readerFont = font.toInt() })
                            for ((k, n) in listOf("light" to "Светлая тема", "sepia" to "Сепия", "dark" to "Ночная")) DropdownMenuItem(text = { Text(n) }, onClick = { theme = k; Prefs.readerTheme = k; fm = false })
                        }
                    }
                }
            }
            if (doc == null) { Box(Modifier.fillMaxSize(), contentAlignment = Alignment.Center) { androidx.compose.material3.CircularProgressIndicator() }; return@Column }
            LazyColumn(state = list, contentPadding = PaddingValues(22.dp, 8.dp, 22.dp, 120.dp)) {
                itemsIndexed(paras) { i, p ->
                    val head = p.style in setOf(PStyle.TITLE, PStyle.H1, PStyle.H2, PStyle.H3)
                    Text((if (p.style == PStyle.BULLET) "•  " else "") + p.text, color = ink, fontFamily = FontFamily.Serif,
                        fontSize = (if (head) font * 1.3f else font).sp, lineHeight = (font * 1.55f).sp,
                        fontWeight = if (head) androidx.compose.ui.text.font.FontWeight.Bold else null,
                        textAlign = when (p.style) { PStyle.TITLE -> TextAlign.Center; PStyle.NORMAL, PStyle.QUOTE -> if (font >= 20) TextAlign.Start else TextAlign.Justify; else -> TextAlign.Start },
                        modifier = Modifier.fillMaxWidth().padding(top = if (head) 22.dp else 0.dp, bottom = 10.dp).clickable { if (speaking) speakFrom(i) })
                }
            }
        }
        ExtendedFloatingActionButton(onClick = {
            if (speaking) { tts?.stop(); speaking = false }
            else if (tts == null) { tts = Speech.speaker(c) { t -> tts = t; speakFrom(list.firstVisibleItemIndex) } } else speakFrom(list.firstVisibleItemIndex)
        }, modifier = Modifier.align(Alignment.BottomEnd).navigationBarsPadding().padding(16.dp), shape = RoundedCornerShape(20.dp),
            icon = { Icon(if (speaking) Icons.Default.Pause else Icons.Default.PlayArrow, null) }, text = { Text(if (speaking) "Пауза" else "Читать вслух") })
    }
    if (toc) {
        val heads = paras.withIndex().filter { it.value.style in setOf(PStyle.TITLE, PStyle.H1, PStyle.H2) }
        AlertDialog({ toc = false }, confirmButton = { TextButton({ toc = false }) { Text("Закрыть") } }, title = { Text("Оглавление") }, text = {
            LazyColumn {
                if (heads.isEmpty()) item { Text("В книге нет заголовков") }
                items(heads) { (i, p) -> Text(p.text, Modifier.fillMaxWidth().clickable { toc = false; scope.launch { list.scrollToItem(i) } }.padding(vertical = 10.dp)) }
            }
        })
    }
}
