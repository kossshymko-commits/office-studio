package ru.officestudio.app.ui

import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.Color as AColor
import android.graphics.Paint
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.gestures.detectDragGestures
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
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Delete
import androidx.compose.material.icons.filled.DeleteSweep
import androidx.compose.material.icons.filled.Save
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.ExtendedFloatingActionButton
import androidx.compose.material3.FilledTonalButton
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateListOf
import androidx.compose.runtime.mutableStateMapOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.produceState
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.ImageBitmap
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.StrokeJoin
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import ru.officestudio.app.Files
import ru.officestudio.app.History
import ru.officestudio.app.Jobs
import ru.officestudio.app.Prefs
import ru.officestudio.app.engine.Images
import ru.officestudio.app.tools.Conv
import ru.officestudio.core.Doc
import ru.officestudio.core.Templates
import java.io.File
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

// ───────────────────────── Шаблоны

private val TEMPLATE_ICONS = mapOf("Резюме" to "👤", "Договор" to "📜", "Счёт" to "🧾", "Акт" to "✅", "Письмо" to "✉", "Заявление" to "📝", "Доверенность" to "🤝",
    "Служебная" to "🗒", "Объяснительная" to "💬", "Расписка" to "💵", "Приказ" to "📋", "Протокол" to "🗂")

@Composable
fun TemplatesScreen() {
    var open by remember { mutableStateOf<String?>(null) }
    val o = open
    if (o != null) { TemplateForm(o) { open = null }; return }
    Column(Modifier.fillMaxSize()) {
        TopBar("Шаблоны документов", "${Templates.ALL.size} шаблонов · поля заполняются из «Моих данных»")
        LazyColumn(contentPadding = PaddingValues(16.dp, 4.dp, 16.dp, 40.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
            item {
                GlassCard(Modifier.fillMaxWidth(), onClick = { Nav.go(Screen.Profile) }) {
                    Text("Мои данные: заполнено ${Prefs.profileFilled()} из ${Templates.PROFILE_FIELDS.size}", style = MaterialTheme.typography.titleSmall)
                    Text("ФИО, компания, реквизиты подставляются во все шаблоны сами", style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                }
            }
            items(Templates.ALL.keys.toList()) { name ->
                val icon = TEMPLATE_ICONS.entries.firstOrNull { name.startsWith(it.key) }?.value ?: "📄"
                GlassCard(Modifier.fillMaxWidth(), onClick = { open = name }, pad = 14.dp) {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        EmojiBadge(icon, Palette.Cyan)
                        Column(Modifier.padding(start = 12.dp)) {
                            Text(name, style = MaterialTheme.typography.titleMedium)
                            Text("Полей: ${Templates.fields(Templates.ALL[name] ?: "").size}", style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                        }
                    }
                }
            }
        }
    }
}

@Composable
private fun TemplateForm(name: String, onBack: () -> Unit) {
    val c = LocalContext.current
    val scope = rememberCoroutineScope()
    val text = Templates.ALL[name] ?: return
    val fields = remember(name) { Templates.fields(text) }
    val today = remember { SimpleDateFormat("dd.MM.yyyy", Locale("ru")).format(Date()) }
    val values = remember(name) { mutableStateMapOf<String, String>().apply {
        val p = Prefs.profile
        for (f in fields) put(f, p[f] ?: if (f.startsWith("Дата")) today else if (f.contains("Город") ) p["Город"].orEmpty() else "")
    } }
    fun make(ext: String) {
        scope.launch {
            val r = withContext(Dispatchers.IO) { runCatching {
                val d = Doc.fromText(Templates.fill(text, values.toMap()), markdown = true)
                d.defaultFont = "Times New Roman"; d.defaultSizePt = 12f
                val who = values["ФИО"]?.takeIf { it.isNotBlank() }?.let { " — $it" } ?: ""
                val f = Files.unique(Files.newOutDir(c, "templates"), name + who, ext); Conv.writeDoc(d, f); f
            } }
            r.onSuccess { f -> History.addFile(c, "templates", f); Nav.go(Screen.Result(null, name, listOf(f), "", "templates")) }.onFailure { toast(c, "Ошибка: ${it.message}") }
        }
    }
    androidx.activity.compose.BackHandler { onBack() }
    Box(Modifier.fillMaxSize().imePadding()) {
        LazyColumn(contentPadding = PaddingValues(16.dp, 0.dp, 16.dp, 120.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
            item { TopBar(name, "Пустые поля останутся линиями ____ для записи от руки", onBack = onBack) }
            items(fields) { f ->
                OutlinedTextField(values[f] ?: "", { values[f] = it }, Modifier.fillMaxWidth(), label = { Text(f) }, shape = RoundedCornerShape(14.dp),
                    singleLine = !(f.contains("Описание") || f.contains("Цель") || f.contains("Текст") || f.contains("Причина")))
            }
            item {
                TextButton({ val p = Prefs.profile.toMutableMap(); for (f in fields) if (f in Templates.PROFILE_FIELDS && !values[f].isNullOrBlank()) p[f] = values[f]!!; Prefs.profile = p; toast(c, "Сохранено в «Мои данные»") }) {
                    Text("Запомнить мои поля для следующих шаблонов")
                }
            }
        }
        Row(Modifier.align(Alignment.BottomEnd).navigationBarsPadding().padding(16.dp), verticalAlignment = Alignment.CenterVertically) {
            FilledTonalButton({ make("pdf") }, shape = RoundedCornerShape(18.dp)) { Text("PDF") }
            Spacer(Modifier.width(10.dp))
            ExtendedFloatingActionButton(onClick = { make("docx") }, shape = RoundedCornerShape(20.dp), containerColor = MaterialTheme.colorScheme.primary, contentColor = MaterialTheme.colorScheme.onPrimary,
                icon = { Icon(Icons.Default.Save, null) }, text = { Text("Создать Word") })
        }
    }
}

// ───────────────────────── Мои данные

@Composable
fun ProfileScreen() {
    val c = LocalContext.current
    val values = remember { mutableStateMapOf<String, String>().apply { putAll(Prefs.profile) } }
    Box(Modifier.fillMaxSize().imePadding()) {
        LazyColumn(contentPadding = PaddingValues(16.dp, 0.dp, 16.dp, 120.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
            item { TopBar("Мои данные", "Хранятся только на этом телефоне") }
            items(Templates.PROFILE_FIELDS) { f ->
                OutlinedTextField(values[f] ?: "", { values[f] = it }, Modifier.fillMaxWidth(), label = { Text(f) }, singleLine = true, shape = RoundedCornerShape(14.dp))
            }
        }
        ExtendedFloatingActionButton(onClick = { Prefs.profile = values.toMap(); toast(c, "Сохранено"); Nav.back() }, modifier = Modifier.align(Alignment.BottomEnd).navigationBarsPadding().padding(16.dp),
            shape = RoundedCornerShape(20.dp), containerColor = MaterialTheme.colorScheme.primary, contentColor = MaterialTheme.colorScheme.onPrimary,
            icon = { Icon(Icons.Default.Save, null) }, text = { Text("Сохранить") })
    }
}

// ───────────────────────── Подпись и печать

@Composable
fun SignPadScreen() {
    val c = LocalContext.current
    val scope = rememberCoroutineScope()
    val strokes = remember { mutableStateListOf<List<Offset>>() }
    var cur by remember { mutableStateOf<List<Offset>>(emptyList()) }
    var padW by remember { mutableStateOf(1) }; var padH by remember { mutableStateOf(1) }
    var ver by remember { mutableStateOf(0) }
    val sig by produceState<ImageBitmap?>(null, ver) { value = withContext(Dispatchers.IO) { Prefs.signaturePath.takeIf { it.isNotBlank() && File(it).exists() }?.let { android.graphics.BitmapFactory.decodeFile(it)?.asImageBitmap() } } }
    val stamp by produceState<ImageBitmap?>(null, ver) { value = withContext(Dispatchers.IO) { Prefs.stampPath.takeIf { it.isNotBlank() && File(it).exists() }?.let { android.graphics.BitmapFactory.decodeFile(it)?.asImageBitmap() } } }
    val pickStamp = rememberFilePicker { fs ->
        val f = fs.firstOrNull() ?: return@rememberFilePicker
        scope.launch {
            withContext(Dispatchers.IO) {
                val b = Images.load(f, 900) ?: return@withContext
                // белый фон → прозрачный, чтобы печать ложилась поверх текста
                val w = b.width; val h = b.height; val px = IntArray(w * h); b.getPixels(px, 0, w, 0, 0, w, h)
                for (i in px.indices) { val p = px[i]; val r = (p shr 16) and 255; val g = (p shr 8) and 255; val bl = p and 255
                    val light = (r + g + bl) / 3; if (light > 200 && maxOf(r, g, bl) - minOf(r, g, bl) < 40) px[i] = 0 else if (light > 170) px[i] = (p and 0xFFFFFF) or (((230 - light).coerceIn(0, 255) * 4).coerceAtMost(255) shl 24) }
                val out = Bitmap.createBitmap(px, w, h, Bitmap.Config.ARGB_8888)
                val dst = File(c.filesDir, "sign/stamp.png").apply { parentFile?.mkdirs() }
                Images.save(Images.trimBorders(out, 4), dst, 100); Prefs.stampPath = dst.path
            }
            ver++; toast(c, "Печать сохранена")
        }
    }
    Column(Modifier.fillMaxSize()) {
        TopBar("Моя подпись и печать", "Используются в «Подпись на страницах» и «Подпись в Word»")
        LazyColumn(contentPadding = PaddingValues(16.dp, 4.dp, 16.dp, 40.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
            item {
                GlassCard(Modifier.fillMaxWidth()) {
                    Text("Распишитесь пальцем", style = MaterialTheme.typography.titleSmall)
                    Box(Modifier.fillMaxWidth().height(220.dp).padding(top = 10.dp).clip(RoundedCornerShape(16.dp)).background(Color.White)) {
                        Canvas(Modifier.fillMaxSize().pointerInput(Unit) {
                            padW = size.width; padH = size.height
                            detectDragGestures(onDragStart = { cur = listOf(it) }, onDragEnd = { strokes += cur; cur = emptyList() }) { ch, _ -> ch.consume(); cur = cur + ch.position }
                        }) {
                            val ink = Color(0xFF1E3A8A)
                            for (s in strokes + listOf(cur)) if (s.size > 1) {
                                val path = androidx.compose.ui.graphics.Path().apply { moveTo(s[0].x, s[0].y); s.drop(1).forEach { lineTo(it.x, it.y) } }
                                drawPath(path, ink, style = Stroke(5.dp.toPx(), cap = StrokeCap.Round, join = StrokeJoin.Round))
                            }
                            drawLine(Color.LightGray, Offset(24f, size.height * 0.75f), Offset(size.width - 24f, size.height * 0.75f), 2f)
                        }
                    }
                    Row(Modifier.padding(top = 10.dp), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        FilledTonalButton({ strokes.clear() }, shape = RoundedCornerShape(14.dp)) { Text("Очистить") }
                        GradientButton("Сохранить подпись", enabled = strokes.isNotEmpty()) {
                            val w = padW.coerceAtLeast(10); val h = padH.coerceAtLeast(10)
                            val b = Bitmap.createBitmap(w, h, Bitmap.Config.ARGB_8888)
                            val cv = Canvas(b); val p = Paint(Paint.ANTI_ALIAS_FLAG).apply { color = AColor.rgb(30, 58, 138); strokeWidth = 5 * c.resources.displayMetrics.density; style = Paint.Style.STROKE; strokeCap = Paint.Cap.ROUND; strokeJoin = Paint.Join.ROUND }
                            for (s in strokes) if (s.size > 1) { val path = android.graphics.Path(); path.moveTo(s[0].x, s[0].y); s.drop(1).forEach { path.lineTo(it.x, it.y) }; cv.drawPath(path, p) }
                            val dst = File(c.filesDir, "sign/signature.png").apply { parentFile?.mkdirs() }
                            Images.save(Images.trimBorders(b, 2), dst, 100); Prefs.signaturePath = dst.path; strokes.clear(); ver++; toast(c, "Подпись сохранена")
                        }
                    }
                }
            }
            item {
                GlassCard(Modifier.fillMaxWidth()) {
                    Text("Сохранённые", style = MaterialTheme.typography.titleSmall)
                    Row(Modifier.padding(top = 10.dp), horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                        Column(Modifier.weight(1f), horizontalAlignment = Alignment.CenterHorizontally) {
                            Box(Modifier.fillMaxWidth().height(100.dp).clip(RoundedCornerShape(12.dp)).background(Color.White), contentAlignment = Alignment.Center) {
                                sig?.let { Image(it, null, Modifier.fillMaxSize().padding(8.dp), contentScale = ContentScale.Fit) } ?: Text("нет подписи", color = Color.Gray)
                            }
                            Text("Подпись", style = MaterialTheme.typography.labelMedium)
                        }
                        Column(Modifier.weight(1f), horizontalAlignment = Alignment.CenterHorizontally) {
                            Box(Modifier.fillMaxWidth().height(100.dp).clip(RoundedCornerShape(12.dp)).background(Color.White), contentAlignment = Alignment.Center) {
                                stamp?.let { Image(it, null, Modifier.fillMaxSize().padding(8.dp), contentScale = ContentScale.Fit) } ?: Text("нет печати", color = Color.Gray)
                            }
                            Text("Печать", style = MaterialTheme.typography.labelMedium)
                        }
                    }
                    FilledTonalButton({ pickStamp(arrayOf("image/*")) }, Modifier.fillMaxWidth().padding(top = 10.dp), shape = RoundedCornerShape(14.dp)) { Text("Загрузить фото печати") }
                    Text("Сфотографируйте оттиск на белой бумаге — фон уберётся сам.", style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                }
            }
        }
    }
}

// ───────────────────────── История

@Composable
fun HistoryScreen() {
    val c = LocalContext.current
    var clear by remember { mutableStateOf(false) }
    val fmt = remember { SimpleDateFormat("d MMMM, HH:mm", Locale("ru")) }
    Column(Modifier.fillMaxSize()) {
        TopBar("История", "${History.items.size} результатов") {
            if (History.items.isNotEmpty()) IconButton({ clear = true }) { Icon(Icons.Default.DeleteSweep, "Очистить") }
        }
        if (History.items.isEmpty()) Empty("🕘", "Пока пусто", "Здесь появятся все результаты: их можно открыть, отправить или вернуть.")
        LazyColumn(contentPadding = PaddingValues(16.dp, 4.dp, 16.dp, 40.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
            items(History.items.toList(), key = { it.time.toString() + it.outputs.firstOrNull() }) { h ->
                val fs = h.files
                GlassCard(Modifier.fillMaxWidth(), pad = 12.dp, onClick = { Nav.go(Screen.Result(null, h.title, fs, h.notes, h.toolId)) }) {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        fs.firstOrNull()?.let { FileThumb(it, 52.dp) } ?: EmojiBadge("📝", Palette.Indigo, 52.dp)
                        Column(Modifier.weight(1f).padding(horizontal = 12.dp)) {
                            Text(h.title, style = MaterialTheme.typography.titleSmall)
                            Text(fmt.format(Date(h.time)) + " · " + if (fs.isEmpty()) "текст" else "${fs.size} ${plural(fs.size, "файл", "файла", "файлов")}",
                                style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                            if (h.inputs.isNotEmpty()) Text("из: " + h.inputs.joinToString(), style = MaterialTheme.typography.bodySmall, maxLines = 1, overflow = TextOverflow.Ellipsis,
                                color = MaterialTheme.colorScheme.onSurfaceVariant)
                        }
                        IconButton({ History.remove(c, h) }) { Icon(Icons.Default.Delete, "Удалить") }
                    }
                }
            }
        }
    }
    if (clear) AlertDialog({ clear = false }, confirmButton = { TextButton({ clear = false; History.items.toList().forEach { History.remove(c, it) } }) { Text("Удалить всё") } },
        dismissButton = { TextButton({ clear = false }) { Text("Отмена") } }, title = { Text("Очистить историю?") },
        text = { Text("Результаты будут удалены из Office Studio. Файлы, которые вы сохранили в «Загрузки» или отправили, останутся.") })
}

// ───────────────────────── Очередь

@Composable
fun QueueScreen() {
    Column(Modifier.fillMaxSize()) {
        TopBar("Очередь задач", "Функции работают в фоне — можно заниматься другим")
        if (Jobs.list.isEmpty()) Empty("⚙", "Задач нет", "Запустите любую функцию — она появится здесь.")
        LazyColumn(contentPadding = PaddingValues(16.dp, 4.dp, 16.dp, 40.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
            items(Jobs.list.toList(), key = { it.id }) { j ->
                GlassCard(Modifier.fillMaxWidth(), pad = 14.dp, onClick = { if (j.status.value == "ok") Nav.go(Screen.Result(j, j.tool.title, j.results, j.notes, j.tool.id)) }) {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        EmojiBadge(j.tool.emoji, Palette.Indigo, 40.dp)
                        Column(Modifier.weight(1f).padding(horizontal = 12.dp)) {
                            Text(j.tool.title, style = MaterialTheme.typography.titleSmall)
                            Text(when (j.status.value) { "run" -> j.stage.value.ifBlank { "Выполняется" }; "ok" -> "Готово · нажмите, чтобы открыть"; "error" -> "Ошибка: ${j.error.value}"; else -> "Остановлено" },
                                style = MaterialTheme.typography.bodySmall, maxLines = 2, overflow = TextOverflow.Ellipsis,
                                color = if (j.status.value == "error") MaterialTheme.colorScheme.error else MaterialTheme.colorScheme.onSurfaceVariant)
                        }
                        if (j.status.value == "run") TextButton({ Jobs.cancel(j) }) { Text("Стоп") }
                    }
                    if (j.status.value == "run") LinearProgressIndicator(progress = { j.progress.value }, modifier = Modifier.fillMaxWidth().padding(top = 8.dp).height(6.dp).clip(RoundedCornerShape(3.dp)))
                }
            }
        }
    }
}
